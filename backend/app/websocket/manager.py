"""WebSocket 連接管理器

TODO [Redis 擴展] 多實例部署時需整合 Redis

目前使用內存管理連接，僅支援單實例部署（同一用戶可有多條連接：多分頁、多裝置）。
生產環境如需水平擴展，需要整合 Redis Pub/Sub 和在線狀態存儲：

1. Redis Pub/Sub（跨實例訊息廣播）：
   - 發送訊息: await redis.publish(f"ws:match:{match_id}", json.dumps(message))
   - 訂閱頻道: pubsub = redis.pubsub(); await pubsub.subscribe(f"ws:match:{match_id}")
   - 每個實例訂閱自己管理的 match 頻道，收到訊息後轉發給本地連接

2. 用戶在線狀態（跨實例查詢）：
   Redis Key 設計：
   - ws:online:{user_id} - 用戶在線狀態 (value: instance_id, TTL: 心跳間隔*2)
   - ws:instance:{instance_id}:users - 該實例管理的用戶集合 (Set)

3. 配對房間成員（跨實例管理）：
   Redis Key 設計：
   - ws:room:{match_id} - 房間成員 (Set: user_ids)

實現參考：
class RedisConnectionManager:
    async def is_online(self, user_id: str) -> bool:
        return await redis.exists(f"ws:online:{user_id}") > 0

    async def send_to_match(self, match_id: str, message: dict):
        # 發布到 Redis 頻道，所有實例都會收到
        await redis.publish(f"ws:match:{match_id}", json.dumps(message))
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import WebSocket

from app.core.security import decode_token
from app.services.token_blacklist import token_blacklist
from app.services.token_invalidator import TokenInvalidator

logger = logging.getLogger(__name__)


class ConnectionManager:
    """WebSocket 連接管理器

    管理所有活躍的 WebSocket 連接，並提供訊息發送功能

    使用 asyncio.Lock 保護並發安全

    心跳機制：
    - 伺服器每 30 秒發送 ping 給所有連接
    - 客戶端收到 ping 後應回應 pong
    - 超過 90 秒無回應的連接將被清理
    """

    # 心跳配置
    HEARTBEAT_INTERVAL = 30  # 發送 ping 的間隔（秒）
    HEARTBEAT_TIMEOUT = 90  # 無回應超時時間（秒）

    def __init__(self):
        # 用戶ID -> 該用戶所有 WebSocket 連接（多分頁、多裝置各一條）
        self.active_connections: dict[str, set[WebSocket]] = {}

        # 配對ID -> 已加入聊天室的連接（以連接為單位：同一用戶的 A 分頁在聊天室、B 分頁不在）
        self.match_rooms: dict[str, set[WebSocket]] = {}

        # 連接 -> 最後心跳時間 (用於檢測異常斷線)
        self.connection_heartbeats: dict[WebSocket, datetime] = {}

        # 連接 -> 用戶ID（反查用）
        self._socket_users: dict[WebSocket, str] = {}

        # 並發安全鎖
        self._connections_lock = asyncio.Lock()
        self._rooms_lock = asyncio.Lock()

        # 定期任務
        self._cleanup_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None

    async def connect(
        self, websocket: WebSocket, user_id: str, token: str, already_accepted: bool = False
    ) -> bool:
        """建立 WebSocket 連接

        Args:
            websocket: WebSocket 連接實例
            user_id: 用戶 ID
            token: JWT Token
            already_accepted: 是否已經接受連接（首次訊息認證時為 True）

        Returns:
            bool: 連接是否成功
        """
        # 檢查 Token 是否在黑名單中（已登出）
        if await token_blacklist.is_blacklisted(token):
            if not already_accepted:
                await websocket.close(code=1008, reason="Token revoked")
            logger.warning(f"WebSocket connection with blacklisted token for user {user_id}")
            return False

        # 驗證 Token
        payload = decode_token(token)
        if not payload or payload.get("sub") != user_id:
            if not already_accepted:
                await websocket.close(code=1008, reason="Invalid token")
            logger.warning(f"Invalid token for user {user_id}")
            return False

        # 檢查 Token 類型（必須是 access token）
        if payload.get("type") != "access":
            if not already_accepted:
                await websocket.close(code=1008, reason="Invalid token type")
            logger.warning(f"WebSocket connection with wrong token type for user {user_id}")
            return False

        # 明確檢查 Token 過期時間（雙重保險）
        exp = payload.get("exp")
        exp_time = datetime.fromtimestamp(exp, tz=UTC) if exp else None
        if exp_time and exp_time < datetime.now(UTC):
            if not already_accepted:
                await websocket.close(code=1008, reason="Token expired")
            logger.warning(f"WebSocket connection with expired token for user {user_id}")
            return False

        # 檢查 Token 是否已被全局失效（改密碼、密碼重置、停權、刪除帳號）
        iat = payload.get("iat")
        if iat is not None and not await TokenInvalidator.is_token_valid(
            user_id, iat, payload.get("iat_ms")
        ):
            if not already_accepted:
                await websocket.close(code=1008, reason="Token revoked")
            logger.warning(f"WebSocket connection with invalidated token for user {user_id}")
            return False

        # 接受連接（如果尚未接受）
        if not already_accepted:
            await websocket.accept()

        # 並發安全：使用鎖保護字典操作
        async with self._connections_lock:
            self.active_connections.setdefault(user_id, set()).add(websocket)
            self._socket_users[websocket] = user_id
            # 初始化心跳時間（防止異常斷線）
            self.connection_heartbeats[websocket] = datetime.now(UTC)
        logger.info(f"User {user_id} connected via WebSocket")

        return True

    async def disconnect(
        self,
        user_id: str,
        websocket: WebSocket | None = None,
        code: int = 1000,
        reason: str | None = None,
    ):
        """斷開連接

        Args:
            user_id: 用戶 ID
            websocket: 要斷開的那一條連接；None 表示斷開該用戶的所有連接
                （停權、改密碼等需要全裝置登出的情境）
            code: WebSocket 關閉碼（1008 讓前端辨識為認證失效）
            reason: 關閉原因
        """
        # 並發安全：使用鎖保護字典操作
        async with self._connections_lock:
            user_sockets = self.active_connections.get(user_id, set())
            targets = [websocket] if websocket is not None else list(user_sockets)

            for ws in targets:
                user_sockets.discard(ws)
                self._socket_users.pop(ws, None)
                # 清除心跳時間（無論連接是否仍登記都要清除）
                self.connection_heartbeats.pop(ws, None)

            if user_id in self.active_connections and not user_sockets:
                del self.active_connections[user_id]

        if not targets:
            return

        # 只把這些連接移出聊天室，同一用戶的其他連接不受影響
        async with self._rooms_lock:
            for match_id in list(self.match_rooms.keys()):
                room = self.match_rooms[match_id]
                room.difference_update(targets)
                if not room:
                    del self.match_rooms[match_id]

        for ws in targets:
            try:
                await ws.close(code=code, reason=reason)
            except Exception as e:
                # 對端已先關閉時 close 會失敗，屬正常情況
                logger.debug(f"Error closing connection for user {user_id}: {e}")

        logger.info(f"User {user_id} disconnected ({len(targets)} connection(s))")

    async def _send_to_socket(self, user_id: str, websocket: WebSocket, message: dict) -> None:
        """對單一連接發送訊息；失敗時只移除該連接"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Error sending message to {user_id}: {e}")
            await self.disconnect(user_id, websocket)

    async def send_personal_message(self, user_id: str, message: dict):
        """發送個人訊息（送到該用戶的所有連接）

        Args:
            user_id: 用戶 ID
            message: 訊息內容 (dict)
        """
        for websocket in list(self.active_connections.get(user_id, ())):
            await self._send_to_socket(user_id, websocket, message)

    async def send_to_match(self, match_id: str, message: dict, exclude_user: str | None = None):
        """發送訊息給配對聊天室中的所有連接

        Args:
            match_id: 配對 ID
            message: 訊息內容 (dict)
            exclude_user: 要排除的用戶 ID (通常是發送者)
        """
        room = self.match_rooms.get(match_id)
        if not room:
            logger.debug(f"Match room {match_id} has no connections")
            return

        # 複製一份再迭代：發送失敗會移除連接並修改 room
        for websocket in list(room):
            user_id = self._socket_users.get(websocket)
            if user_id is None or user_id == exclude_user:
                continue
            await self._send_to_socket(user_id, websocket, message)

    async def join_match_room(self, match_id: str, user_id: str, websocket: WebSocket):
        """加入配對聊天室

        Args:
            match_id: 配對 ID
            user_id: 用戶 ID
            websocket: 要加入的連接
        """
        # 並發安全：使用鎖保護字典操作
        async with self._rooms_lock:
            # 驗證成員資格期間連接可能已斷開，不要把失效連接放進聊天室
            if self._socket_users.get(websocket) != user_id:
                return
            self.match_rooms.setdefault(match_id, set()).add(websocket)
            logger.info(f"User {user_id} joined match room {match_id}")

    async def leave_match_room(self, match_id: str, user_id: str, websocket: WebSocket):
        """離開配對聊天室

        Args:
            match_id: 配對 ID
            user_id: 用戶 ID
            websocket: 要離開的連接
        """
        # 並發安全：使用鎖保護字典操作
        async with self._rooms_lock:
            room = self.match_rooms.get(match_id)
            if room and websocket in room:
                room.discard(websocket)
                if not room:
                    del self.match_rooms[match_id]
                logger.info(f"User {user_id} left match room {match_id}")

    def is_user_in_room(self, match_id: str, user_id: str) -> bool:
        """用戶是否有任一連接在指定聊天室內"""
        return any(
            self._socket_users.get(ws) == user_id for ws in self.match_rooms.get(match_id, ())
        )

    async def is_online(self, user_id: str) -> bool:
        """檢查用戶是否在線

        Args:
            user_id: 用戶 ID

        Returns:
            bool: 是否在線
        """
        # 並發安全：讀取時也使用鎖
        async with self._connections_lock:
            return bool(self.active_connections.get(user_id))

    async def get_online_users(self) -> list[str]:
        """獲取所有在線用戶

        Returns:
            List[str]: 在線用戶 ID 列表
        """
        # 並發安全：讀取時也使用鎖
        async with self._connections_lock:
            return list(self.active_connections.keys())

    async def start_background_tasks(self):
        """啟動背景任務（心跳和清理）"""
        if self._heartbeat_task is None:
            self._heartbeat_task = asyncio.create_task(self._periodic_heartbeat())
            logger.info("Started WebSocket heartbeat task")

        if self._cleanup_task is None:
            self._cleanup_task = asyncio.create_task(self._periodic_cleanup())
            logger.info("Started WebSocket cleanup task")

    async def start_cleanup_task(self):
        """啟動定期清理任務（清理異常斷線的連接）

        注意：建議使用 start_background_tasks() 同時啟動心跳和清理任務
        """
        await self.start_background_tasks()

    async def _periodic_heartbeat(self):
        """定期發送心跳 ping 給所有連接"""
        while True:
            try:
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)
                await self._send_heartbeat_to_all()
            except asyncio.CancelledError:
                logger.info("Periodic heartbeat task cancelled")
                break
            except Exception as e:
                logger.error(f"Error in periodic heartbeat: {e}", exc_info=True)

    async def _send_heartbeat_to_all(self):
        """向所有活躍連接發送心跳 ping"""
        async with self._connections_lock:
            sockets = list(self._socket_users.items())

        if not sockets:
            return

        ping_message = {"type": "ping", "timestamp": datetime.now(UTC).isoformat()}

        for websocket, user_id in sockets:
            await self._send_to_socket(user_id, websocket, ping_message)

        logger.debug(f"Sent heartbeat ping to {len(sockets)} connections")

    async def _periodic_cleanup(self):
        """定期清理超時連接（每分鐘執行一次）"""
        while True:
            try:
                await asyncio.sleep(60)  # 每分鐘檢查一次
                await self._cleanup_stale_connections()
            except asyncio.CancelledError:
                logger.info("Periodic cleanup task cancelled")
                break
            except Exception as e:
                logger.error(f"Error in periodic cleanup: {e}", exc_info=True)

    async def _cleanup_stale_connections(self):
        """清理超過 HEARTBEAT_TIMEOUT 秒無心跳的連接

        檢測並移除異常斷線的 WebSocket 連接，防止資源洩漏
        """
        now = datetime.now(UTC)
        stale: list[tuple[str | None, WebSocket]] = []

        # 找出所有過期的連接（使用鎖保護）
        async with self._connections_lock:
            for websocket, last_heartbeat in self.connection_heartbeats.items():
                if now - last_heartbeat > timedelta(seconds=self.HEARTBEAT_TIMEOUT):
                    stale.append((self._socket_users.get(websocket), websocket))

        # 斷開過期連接（只斷開逾時的那一條，同一用戶的其他連接不受影響）
        for user_id, websocket in stale:
            logger.warning(
                f"Cleaning up stale connection for user {user_id} (no heartbeat response)"
            )
            await self.disconnect(user_id, websocket)

        if stale:
            logger.info(f"Cleaned up {len(stale)} stale connections")

    async def update_heartbeat(self, websocket: WebSocket):
        """更新心跳時間（收到客戶端 pong 時調用）

        Args:
            websocket: 回應心跳的連接
        """
        if websocket in self.connection_heartbeats:
            self.connection_heartbeats[websocket] = datetime.now(UTC)


# 全局單例實例
manager = ConnectionManager()
