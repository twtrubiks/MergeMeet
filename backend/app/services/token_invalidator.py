"""Token 全局失效服務

用於密碼重置等場景，使該用戶所有現有 Token 失效。

Redis Key 設計：
- token_invalidated:{user_id} - 失效時間戳 (Unix 毫秒, TTL: Refresh Token 有效期 + 1 天)

原理：
- 撤銷登入狀態時，記錄當前時間（毫秒）
- Token 驗證時，比對 Token 的簽發時間（iat_ms，毫秒）
- 在失效時間「當下或之前」簽發的 Token 一律拒絕，之後簽發的才有效
"""

import logging
from datetime import UTC, datetime

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

# 失效記錄必須活得比最長壽的 Token（Refresh Token）久，
# 否則記錄過期後，失效前簽發、尚未到期的 Refresh Token 會重新變成有效
INVALIDATION_TTL = (settings.REFRESH_TOKEN_EXPIRE_DAYS + 1) * 24 * 60 * 60


# 小於此值的失效記錄是「秒」（改用毫秒之前寫入的舊資料）；毫秒值遠大於它
_SECONDS_VALUE_CEILING = 100_000_000_000


class TokenInvalidator:
    """Token 全局失效管理器"""

    _redis: aioredis.Redis | None = None

    @classmethod
    def set_redis(cls, redis_conn: aioredis.Redis) -> None:
        """設置 Redis 連線"""
        cls._redis = redis_conn
        logger.info("TokenInvalidator Redis connection configured")

    @classmethod
    def _get_key(cls, user_id: str) -> str:
        """獲取 Redis Key"""
        return f"token_invalidated:{user_id}"

    @classmethod
    async def invalidate_all_tokens(cls, user_id: str) -> None:
        """使該用戶所有 Token 失效

        Args:
            user_id: 用戶 ID
        """
        if not cls._redis:
            logger.critical("TokenInvalidator: Redis not configured, cannot invalidate tokens")
            raise RuntimeError("Redis is required for token invalidation")

        key = cls._get_key(user_id)
        timestamp = int(datetime.now(UTC).timestamp() * 1000)

        try:
            await cls._redis.set(key, str(timestamp), ex=INVALIDATION_TTL)
            logger.info(f"All tokens invalidated for user {user_id}")
        except aioredis.RedisError as e:
            logger.error(f"Failed to invalidate tokens for user {user_id}: {e}")

    @classmethod
    async def is_token_valid(
        cls, user_id: str, token_iat: int, token_iat_ms: int | None = None
    ) -> bool:
        """檢查 Token 是否有效（未被全局失效）

        Args:
            user_id: 用戶 ID
            token_iat: Token 的 issued at 時間戳（秒）
            token_iat_ms: Token 的簽發時間（毫秒）。舊版 Token 沒有這個 claim，
                此時以 iat 所在那一秒的起點計算，同一秒內的一律視為失效（寧可要求重新登入）

        Returns:
            bool: True 如果 Token 有效，False 如果已被失效
        """
        if not cls._redis:
            logger.critical("TokenInvalidator: Redis not configured, rejecting token for safety")
            return False

        key = cls._get_key(user_id)

        try:
            invalidated_at = await cls._redis.get(key)
            if invalidated_at is None:
                # 沒有失效記錄，Token 有效
                return True

            invalidated_ms = int(invalidated_at)
            if invalidated_ms < _SECONDS_VALUE_CEILING:
                # 改用毫秒之前寫入的記錄是秒，涵蓋那一整秒
                invalidated_ms = invalidated_ms * 1000 + 999

            issued_ms = token_iat_ms if token_iat_ms is not None else int(token_iat) * 1000
            # 失效時間當下或之前簽發的 Token 無效
            if issued_ms <= invalidated_ms:
                logger.debug(
                    f"Token rejected for user {user_id}: issued at {issued_ms}, invalidated at {invalidated_ms}"
                )
                return False

            return True
        except aioredis.RedisError as e:
            logger.critical(f"TokenInvalidator: Redis error, rejecting token for safety: {e}")
            return False


# 全局實例（供 main.py 初始化）
token_invalidator = TokenInvalidator()
