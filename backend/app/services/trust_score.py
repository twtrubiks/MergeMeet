"""信任分數服務

管理用戶信任分數的調整、查詢和限制功能。

Redis Key 設計:
- trust:daily_messages:{user_id}:{YYYY-MM-DD} - 每日訊息計數 (TTL: 86400 秒)
- chat:last_sender:{match_id} - 配對最後發送者 (TTL: 86400 秒)
- trust:positive_interaction:{match_id}:{YYYY-MM-DD} - 配對每日正向互動狀態 (TTL: 86400 秒)
- trust:positive_daily_total:{user_id}:{YYYY-MM-DD} - 用戶每日正向互動總獲得量 (TTL: 86400 秒)

分數範圍: 0-100
- 100: 高度信任用戶
- 50: 新用戶預設值
- 20: 限制閾值
- 0: 最低分（高度可疑）
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.expression import func

from app.models.trust_score_log import TrustScoreLog
from app.models.user import User


class TrustScoreService:
    """信任分數管理服務"""

    # 分數邊界
    MIN_SCORE = 0
    MAX_SCORE = 100
    DEFAULT_SCORE = 50

    # 限制閾值
    RESTRICTION_THRESHOLD = 20

    # 低信任用戶每日訊息上限
    LOW_TRUST_MESSAGE_LIMIT = 20

    # 分數調整值
    ADJUSTMENTS = {
        # 正向行為
        "email_verified": +5,
        "received_like": +1,
        "match_created": +2,
        # 配對內雙向回訊（websocket 觸發，每配對每日 3 次、每人每日 +3 上限）
        "positive_interaction": +1,
        # 負向行為（舉報需管理員確認後才扣分）
        "report_confirmed": -10,
        "content_violation": -3,
        "blocked": -2,
        # 恢復行為（上限為預設分 50，不降低現有分數）
        "report_rejected": +5,  # 舉報被駁回的補償
        "daily_recovery": +1,  # 每日自動恢復（由 trust_score_recovery 批次套用）
        # 誤判救濟：content_violation 的鏡像退還，不設 50 分上限
        "appeal_approved": +3,
    }

    # 來自「其他帳號」的加分每日上限（次數）。沒有上限的話，開幾個分身帳號互相喜歡、
    # 配對就能把信任分刷滿，讓「低分排序靠後、低分限制訊息」的機制失效
    DAILY_AWARD_LIMITS = {
        "received_like": 3,  # 每日最多 +3
        "match_created": 2,  # 每日最多 +4
    }

    # 恢復類行為：加分以 DEFAULT_SCORE 為上限，避免違規者輕易恢復高信任狀態
    RECOVERY_ACTIONS = frozenset({"report_rejected", "daily_recovery"})

    @classmethod
    async def adjust_score(
        cls, db: AsyncSession, user_id: uuid.UUID, action: str, reason: str | None = None
    ) -> int:
        """
        調整用戶信任分數

        Args:
            db: 資料庫 Session
            user_id: 用戶 ID
            action: 行為類型（見 ADJUSTMENTS）
            reason: 調整原因（可選，寫入審計日誌）

        Returns:
            調整後的分數

        Raises:
            ValueError: 未知的行為類型
        """
        if action not in cls.ADJUSTMENTS:
            raise ValueError(f"未知的行為類型: {action}")

        adjustment = cls.ADJUSTMENTS[action]

        if action in cls.RECOVERY_ACTIONS:
            # 恢復類行為：以預設分為上限，且不降低已高於上限的分數
            new_score_expr = func.greatest(
                User.trust_score,
                func.least(cls.DEFAULT_SCORE, User.trust_score + adjustment),
            )
        else:
            new_score_expr = func.least(
                cls.MAX_SCORE,
                func.greatest(cls.MIN_SCORE, User.trust_score + adjustment),
            )

        # 原子更新：在資料庫端計算新分數，避免 read-then-write 競態條件
        result = await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(trust_score=new_score_expr)
            .returning(User.trust_score)
        )
        row = result.scalar_one_or_none()

        if row is None:
            raise ValueError(f"用戶不存在: {user_id}")

        # 審計日誌與分數更新在同一交易提交
        db.add(
            TrustScoreLog(
                user_id=user_id,
                action=action,
                adjustment=adjustment,
                new_score=row,
                reason=reason,
            )
        )
        await db.commit()

        return row

    @classmethod
    async def award_from_peer(
        cls, db: AsyncSession, user_id: uuid.UUID, action: str, peer_id: uuid.UUID
    ) -> int | None:
        """因另一位用戶的行為（喜歡、配對）而加分，防止分身帳號互刷

        - 同一位對象的同一種加分終身只算一次（取消配對再配對、封鎖後重新喜歡都不重複計）
        - 每日加分次數有上限（DAILY_AWARD_LIMITS，以 UTC 日期計）

        以審計日誌為依據，不依賴 Redis，重啟或快取清空後仍然成立。

        Returns:
            調整後的分數；未加分（重複或已達每日上限）時回傳 None
        """
        reason = f"{action}:{peer_id}"
        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

        already_awarded, awarded_today = (
            await db.execute(
                select(
                    func.count().filter(TrustScoreLog.reason == reason),
                    func.count().filter(TrustScoreLog.created_at >= day_start),
                ).where(TrustScoreLog.user_id == user_id, TrustScoreLog.action == action)
            )
        ).one()

        if already_awarded or awarded_today >= cls.DAILY_AWARD_LIMITS[action]:
            return None

        return await cls.adjust_score(db, user_id, action, reason=reason)

    @classmethod
    async def get_score(cls, db: AsyncSession, user_id: uuid.UUID) -> int:
        """
        獲取用戶當前信任分數

        Args:
            db: 資料庫 Session
            user_id: 用戶 ID

        Returns:
            信任分數（用戶不存在時返回預設值）
        """
        result = await db.execute(select(User.trust_score).where(User.id == user_id))
        score = result.scalar_one_or_none()

        return score if score is not None else cls.DEFAULT_SCORE

    @classmethod
    async def is_restricted(cls, db: AsyncSession, user_id: uuid.UUID) -> bool:
        """
        檢查用戶是否處於受限狀態

        Args:
            db: 資料庫 Session
            user_id: 用戶 ID

        Returns:
            True 表示受限，False 表示正常
        """
        score = await cls.get_score(db, user_id)
        return score < cls.RESTRICTION_THRESHOLD

    @classmethod
    async def check_message_rate_limit(
        cls, user_id: uuid.UUID, trust_score: int, redis
    ) -> tuple[bool, int]:
        """
        檢查低信任用戶的訊息速率限制

        Args:
            user_id: 用戶 ID
            trust_score: 用戶當前信任分數
            redis: Redis 連線

        Returns:
            (can_send, remaining): 是否可發送, 剩餘可發送數量
            - can_send: True 表示可以發送
            - remaining: 剩餘可發送數量（-1 表示無限制）
        """
        # 正常用戶無限制
        if trust_score >= cls.RESTRICTION_THRESHOLD:
            return True, -1

        # 獲取今日已發送數量
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        key = f"trust:daily_messages:{user_id}:{today}"

        count_str = await redis.get(key)
        current_count = int(count_str) if count_str else 0

        remaining = cls.LOW_TRUST_MESSAGE_LIMIT - current_count
        can_send = remaining > 0

        return can_send, max(0, remaining)

    @classmethod
    async def record_message_sent(cls, user_id: uuid.UUID, redis) -> int:
        """
        記錄用戶發送訊息（用於限制計數）

        Args:
            user_id: 用戶 ID
            redis: Redis 連線

        Returns:
            今日已發送的訊息數量
        """
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        key = f"trust:daily_messages:{user_id}:{today}"

        # 增加計數
        count = await redis.incr(key)

        # 設定過期時間（24 小時）
        await redis.expire(key, 86400)

        return count
