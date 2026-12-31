"""Token 全局失效（密碼重置後使舊 Token 失效）單元測試

API 整合（修改密碼後舊 Token 被拒）見 test_auth.py。
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
import redis.asyncio as aioredis

from app.services.token_invalidator import INVALIDATION_TTL, TokenInvalidator


@pytest.fixture
def mock_redis(monkeypatch):
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    monkeypatch.setattr(TokenInvalidator, "_redis", redis)
    return redis


@pytest.fixture
def no_redis(monkeypatch):
    monkeypatch.setattr(TokenInvalidator, "_redis", None)


class TestInvalidateAllTokens:
    async def test_records_current_utc_timestamp_with_ttl(self, mock_redis):
        """寫入目前時間戳並帶 TTL（Refresh Token 效期 + 1 天），否則 key 永不過期"""
        before = int(datetime.now(UTC).timestamp() * 1000)

        await TokenInvalidator.invalidate_all_tokens("user-1")

        after = int(datetime.now(UTC).timestamp() * 1000)
        [call] = mock_redis.set.await_args_list
        key, value = call.args
        assert key == "token_invalidated:user-1"
        assert before <= int(value) <= after
        assert call.kwargs == {"ex": INVALIDATION_TTL}
        # 失效記錄必須比 Refresh Token（30 天）長壽，否則過期後舊 Token 會復活
        assert INVALIDATION_TTL == 31 * 24 * 60 * 60

    async def test_without_redis_refuses(self, no_redis):
        """沒有 Redis 時無法使舊 Token 失效，必須明確失敗而非假裝成功"""
        with pytest.raises(RuntimeError, match="^Redis is required for token invalidation$"):
            await TokenInvalidator.invalidate_all_tokens("user-1")

    async def test_redis_error_is_logged_not_raised(self, mock_redis):
        mock_redis.set.side_effect = aioredis.RedisError("down")

        await TokenInvalidator.invalidate_all_tokens("user-1")


class TestIsTokenValid:
    async def test_no_record_is_valid(self, mock_redis):
        assert await TokenInvalidator.is_token_valid("user-1", 100) is True
        mock_redis.get.assert_awaited_once_with("token_invalidated:user-1")

    # 失效時間：2027-01-01 00:00:00.500 UTC（毫秒）
    INVALIDATED_MS = 1_798_761_600_500

    @pytest.mark.parametrize(
        ("offset_ms", "expected"),
        [(-1, False), (0, False), (1, True), (400, True)],
        ids=["issued-before", "same-millisecond", "next-millisecond", "same-second-after"],
    )
    async def test_compares_issued_at_in_milliseconds(self, mock_redis, offset_ms, expected):
        """失效當下或之前簽發的無效；之後簽發的有效——即使在同一秒內也分得出先後"""
        mock_redis.get.return_value = str(self.INVALIDATED_MS)
        issued_ms = self.INVALIDATED_MS + offset_ms

        result = await TokenInvalidator.is_token_valid("user-1", issued_ms // 1000, issued_ms)

        assert result is expected

    @pytest.mark.parametrize(
        ("offset_s", "expected"),
        [(-1, False), (0, False), (1, True)],
        ids=["second-before", "same-second", "second-after"],
    )
    async def test_token_without_millisecond_claim(self, mock_redis, offset_s, expected):
        """舊版 Token 只有秒：同一秒內分不出先後，一律視為失效"""
        mock_redis.get.return_value = str(self.INVALIDATED_MS)
        iat = self.INVALIDATED_MS // 1000 + offset_s

        assert await TokenInvalidator.is_token_valid("user-1", iat) is expected

    @pytest.mark.parametrize(
        ("issued_ms", "expected"),
        [(999_999, False), (1_000_999, False), (1_001_000, True)],
        ids=["before", "within-recorded-second", "after"],
    )
    async def test_record_written_in_seconds_before_upgrade(self, mock_redis, issued_ms, expected):
        """升級前寫入的失效記錄是秒，需涵蓋那一整秒"""
        mock_redis.get.return_value = "1000"

        result = await TokenInvalidator.is_token_valid("user-1", issued_ms // 1000, issued_ms)

        assert result is expected

    async def test_without_redis_rejects(self, no_redis):
        assert await TokenInvalidator.is_token_valid("user-1", 100) is False

    async def test_redis_error_rejects(self, mock_redis):
        """Redis 故障時無法確認，安全起見拒絕"""
        mock_redis.get.side_effect = aioredis.RedisError("down")

        assert await TokenInvalidator.is_token_valid("user-1", 100) is False
