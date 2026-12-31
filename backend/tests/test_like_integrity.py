"""喜歡流程的完整性測試：封鎖、每日額度退還、封鎖扣分去重"""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.match import Like, Match
from app.models.trust_score_log import TrustScoreLog
from app.models.user import User
from app.services.redis_client import redis_client
from tests.test_discovery import completed_profiles  # noqa: F401  (fixture)


@pytest.fixture
async def pair(completed_profiles: dict, test_db: AsyncSession) -> dict:  # noqa: F811
    """兩位檔案完整的用戶，附上 user_id"""
    for name in ("alice", "bob"):
        user_id = (
            await test_db.execute(
                select(User.id).where(User.email == completed_profiles[name]["email"])
            )
        ).scalar_one()
        completed_profiles[name]["id"] = user_id
    return completed_profiles


async def _like(client: AsyncClient, liker: dict, target: dict):
    return await client.post(f"/api/discovery/like/{target['id']}", headers=liker["headers"])


async def _block(client: AsyncClient, blocker: dict, target: dict):
    return await client.post(
        f"/api/safety/block/{target['id']}", headers=blocker["headers"], json={"reason": "騷擾"}
    )


async def _daily_like_count(user_id) -> int:
    conn = await redis_client.get_connection()
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    return int(await conn.get(f"like:daily:{user_id}:{today}") or 0)


@pytest.fixture(autouse=True)
async def _reset_daily_like_counters(client: AsyncClient):
    """清掉前一次執行殘留的額度計數（依賴 client：由 conftest 先在正確的 loop 初始化 Redis）"""
    conn = await redis_client.get_connection()
    keys = [key async for key in conn.scan_iter(match="like:daily:*")]
    if keys:
        await conn.delete(*keys)


# ==================== 封鎖 ====================


async def test_blocked_user_cannot_like_blocker(client: AsyncClient, pair: dict):
    """被封鎖者不能再對封鎖者送出喜歡（回應與「不存在」相同，不透露封鎖狀態）"""
    assert (await _block(client, pair["alice"], pair["bob"])).status_code == 201

    response = await _like(client, pair["bob"], pair["alice"])

    assert response.status_code == 404
    assert response.json()["detail"] == "用戶不存在或不可見"


async def test_blocker_cannot_like_blocked_user(client: AsyncClient, pair: dict):
    assert (await _block(client, pair["alice"], pair["bob"])).status_code == 201

    response = await _like(client, pair["alice"], pair["bob"])

    assert response.status_code == 404


async def test_block_does_not_leave_a_like_that_completes_a_match(
    client: AsyncClient, pair: dict, test_db: AsyncSession
):
    """A 喜歡 B 之後封鎖 B：B 再按喜歡不可以湊成配對

    舊實作封鎖時不清喜歡記錄、喜歡時也不查封鎖，B 一按喜歡就成立配對並能傳訊息給 A。
    """
    assert (await _like(client, pair["alice"], pair["bob"])).json()["is_match"] is False
    assert (await _block(client, pair["alice"], pair["bob"])).status_code == 201

    response = await _like(client, pair["bob"], pair["alice"])

    assert response.status_code == 404
    likes = (await test_db.execute(select(func.count()).select_from(Like))).scalar_one()
    matches = (
        await test_db.execute(
            select(func.count()).select_from(Match).where(Match.status == "ACTIVE")
        )
    ).scalar_one()
    assert (likes, matches) == (0, 0)


async def test_unblock_gives_a_clean_slate(client: AsyncClient, pair: dict):
    """解除封鎖後雙方可以重新喜歡並配對（封鎖前的喜歡記錄已清除，不會卡在「已經喜歡過」）"""
    await _like(client, pair["alice"], pair["bob"])
    await _block(client, pair["alice"], pair["bob"])
    unblock = await client.delete(
        f"/api/safety/block/{pair['bob']['id']}", headers=pair["alice"]["headers"]
    )
    assert unblock.status_code == 200

    assert (await _like(client, pair["alice"], pair["bob"])).status_code == 200
    response = await _like(client, pair["bob"], pair["alice"])

    assert response.status_code == 200
    assert response.json()["is_match"] is True


async def test_repeated_block_unblock_penalizes_only_once(
    client: AsyncClient, pair: dict, test_db: AsyncSession
):
    """反覆「封鎖 → 解除」不可以重複扣對方信任分"""
    for _ in range(3):
        assert (await _block(client, pair["alice"], pair["bob"])).status_code == 201
        unblock = await client.delete(
            f"/api/safety/block/{pair['bob']['id']}", headers=pair["alice"]["headers"]
        )
        assert unblock.status_code == 200

    penalties = (
        (
            await test_db.execute(
                select(TrustScoreLog).where(
                    TrustScoreLog.user_id == pair["bob"]["id"], TrustScoreLog.action == "blocked"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(penalties) == 1
    assert penalties[0].adjustment == -2


async def test_block_by_different_users_each_count(
    client: AsyncClient, pair: dict, test_db: AsyncSession
):
    """去重只針對同一封鎖者：不同人封鎖同一個人，各扣一次"""
    assert (await _block(client, pair["alice"], pair["bob"])).status_code == 201
    register = await client.post(
        "/api/auth/register",
        json={
            "email": "carol@example.com",
            "password": "Carol1234!",
            "date_of_birth": "1994-03-03",
        },
    )
    assert register.status_code == 201
    client.cookies.clear()
    response = await client.post(
        f"/api/safety/block/{pair['bob']['id']}",
        headers={"Authorization": f"Bearer {register.json()['access_token']}"},
        json={"reason": "騷擾"},
    )
    assert response.status_code == 201

    count = (
        await test_db.execute(
            select(func.count())
            .select_from(TrustScoreLog)
            .where(TrustScoreLog.user_id == pair["bob"]["id"], TrustScoreLog.action == "blocked")
        )
    ).scalar_one()
    assert count == 2


# ==================== 每日喜歡額度 ====================


async def test_successful_like_consumes_daily_quota(client: AsyncClient, pair: dict):
    assert (await _like(client, pair["alice"], pair["bob"])).status_code == 200
    assert await _daily_like_count(pair["alice"]["id"]) == 1


async def test_failed_likes_do_not_consume_daily_quota(client: AsyncClient, pair: dict):
    """重複喜歡、喜歡自己、對方不存在都不該扣每日次數（雙擊就會平白少掉額度）"""
    assert (await _like(client, pair["alice"], pair["bob"])).status_code == 200

    duplicate = await _like(client, pair["alice"], pair["bob"])
    myself = await _like(client, pair["alice"], pair["alice"])
    missing = await client.post(
        "/api/discovery/like/00000000-0000-0000-0000-000000000001",
        headers=pair["alice"]["headers"],
    )

    assert (duplicate.status_code, myself.status_code, missing.status_code) == (400, 400, 404)
    assert await _daily_like_count(pair["alice"]["id"]) == 1
