"""防濫用測試：Email 未驗證的限制、信任分防刷、顯示名稱審核、候選人雙向偏好"""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from dateutil.relativedelta import relativedelta
from geoalchemy2.functions import ST_MakePoint, ST_SetSRID
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.match import Like
from app.models.moderation import SensitiveWord
from app.models.profile import Profile
from app.models.trust_score_log import TrustScoreLog
from app.models.user import User
from app.services.trust_score import TrustScoreService

REGISTER = {"email": "newbie@example.com", "password": "Newbie123", "date_of_birth": "1995-01-01"}


# ==================== Email 未驗證 ====================


async def _register(client: AsyncClient) -> dict:
    response = await client.post("/api/auth/register", json=REGISTER)
    assert response.status_code == 201
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.mark.unverified_email
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/profile", None),
        ("POST", "/api/profile", {"display_name": "Newbie", "gender": "male"}),
        ("GET", "/api/discovery/browse", None),
        ("GET", "/api/discovery/likes-you", None),
        ("POST", f"/api/discovery/like/{uuid.uuid4()}", None),
        ("GET", "/api/discovery/matches", None),
        ("GET", "/api/messages/conversations", None),
        ("GET", "/api/notifications", None),
        ("POST", f"/api/safety/block/{uuid.uuid4()}", {"reason": "x"}),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
async def test_unverified_account_cannot_use_app_features(
    client: AsyncClient, method: str, path: str, body: dict | None
):
    """Email 未驗證的帳號直接呼叫 API 也用不了交友功能（不能只靠前端擋）"""
    headers = await _register(client)

    response = await client.request(method, path, headers=headers, json=body)

    assert response.status_code == 403
    assert response.json()["detail"] == {
        "code": "EMAIL_NOT_VERIFIED",
        "message": "請先完成 Email 驗證",
    }


@pytest.mark.unverified_email
async def test_unverified_account_can_still_manage_own_login(client: AsyncClient):
    """未驗證的帳號仍可重寄驗證碼、改密碼與登出，否則會卡在無法完成驗證的狀態"""
    headers = await _register(client)

    resend = await client.post("/api/auth/resend-verification", json={"email": REGISTER["email"]})
    change = await client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": REGISTER["password"], "new_password": "Newbie456"},
    )

    assert resend.status_code == 200
    assert change.status_code == 200


@pytest.mark.unverified_email
async def test_features_open_up_once_email_is_verified(client: AsyncClient, test_db: AsyncSession):
    """同一個 Token：驗證完成後立即可用（依資料庫的狀態判斷，不看 Token 裡的舊值）"""
    headers = await _register(client)
    assert (await client.get("/api/notifications", headers=headers)).status_code == 403

    await test_db.execute(
        update(User).where(User.email == REGISTER["email"]).values(email_verified=True)
    )
    await test_db.commit()

    assert (await client.get("/api/notifications", headers=headers)).status_code == 200


@pytest.mark.unverified_email
async def test_unverified_admin_is_not_locked_out(client: AsyncClient, test_db: AsyncSession):
    """管理員帳號由維運人員直接建立，不受 Email 驗證限制"""
    headers = await _register(client)
    await test_db.execute(update(User).where(User.email == REGISTER["email"]).values(is_admin=True))
    await test_db.commit()

    assert (await client.get("/api/notifications", headers=headers)).status_code == 200


# ==================== 信任分防刷 ====================


async def _make_user(test_db: AsyncSession, name: str, **fields) -> User:
    user = User(
        email=f"{name}@abuse.example",
        password_hash="x",
        date_of_birth=fields.pop("date_of_birth", date(1995, 1, 1)),
        email_verified=True,
        **fields,
    )
    test_db.add(user)
    await test_db.commit()
    return user


async def _score(test_db: AsyncSession, user: User) -> int:
    return await TrustScoreService.get_score(test_db, user.id)


async def test_same_peer_is_rewarded_only_once(test_db: AsyncSession):
    """同一個人重複喜歡（封鎖後解除、取消配對再來一次）不會重複加分"""
    target = await _make_user(test_db, "target")
    fan = await _make_user(test_db, "fan")

    first = await TrustScoreService.award_from_peer(test_db, target.id, "received_like", fan.id)
    second = await TrustScoreService.award_from_peer(test_db, target.id, "received_like", fan.id)

    assert (first, second) == (51, None)
    assert await _score(test_db, target) == 51


async def test_received_like_reward_is_capped_per_day(test_db: AsyncSession):
    """一天內再多分身帳號來喜歡，也只加到每日上限"""
    target = await _make_user(test_db, "target")
    limit = TrustScoreService.DAILY_AWARD_LIMITS["received_like"]

    results = []
    for index in range(limit + 4):
        sybil = await _make_user(test_db, f"sybil{index}")
        results.append(
            await TrustScoreService.award_from_peer(test_db, target.id, "received_like", sybil.id)
        )

    assert results == [51, 52, 53, None, None, None, None]
    assert await _score(test_db, target) == 50 + limit


async def test_daily_cap_resets_the_next_day_and_is_per_action(test_db: AsyncSession):
    """上限以 UTC 日期計；喜歡與配對各自計算"""
    target = await _make_user(test_db, "target")
    peers = [await _make_user(test_db, f"peer{index}") for index in range(5)]
    for peer in peers[:3]:
        await TrustScoreService.award_from_peer(test_db, target.id, "received_like", peer.id)
    assert (
        await TrustScoreService.award_from_peer(test_db, target.id, "received_like", peers[3].id)
        is None
    )

    # 配對加分不受喜歡的上限影響
    assert (
        await TrustScoreService.award_from_peer(test_db, target.id, "match_created", peers[0].id)
        == 55
    )

    # 把今天的記錄挪到昨天 → 今天的額度恢復
    await test_db.execute(
        update(TrustScoreLog)
        .where(TrustScoreLog.user_id == target.id)
        .values(created_at=datetime.now(UTC) - timedelta(days=1, minutes=1))
    )
    await test_db.commit()

    assert (
        await TrustScoreService.award_from_peer(test_db, target.id, "received_like", peers[4].id)
        == 56
    )
    # 但昨天已經算過的人今天再來仍不重複
    assert (
        await TrustScoreService.award_from_peer(test_db, target.id, "received_like", peers[0].id)
        is None
    )


# ==================== 顯示名稱審核 ====================


@pytest.fixture
async def banned_word(test_db: AsyncSession) -> None:
    test_db.add(
        SensitiveWord(
            word="約炮", category="HARASSMENT", severity="HIGH", action="REJECT", is_active=True
        )
    )
    await test_db.commit()


@pytest.mark.usefixtures("banned_word")
async def test_create_profile_rejects_banned_display_name(client: AsyncClient, auth_user: dict):
    response = await client.post(
        "/api/profile",
        headers=auth_user["headers"],
        json={"display_name": "約炮找我", "gender": "male", "bio": "正常的自介"},
    )

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["message"] == "顯示名稱包含不當內容"
    assert all(violation.startswith("顯示名稱") for violation in detail["violations"])


@pytest.mark.usefixtures("banned_word")
async def test_update_profile_rejects_banned_display_name(client: AsyncClient, auth_user: dict):
    created = await client.post(
        "/api/profile",
        headers=auth_user["headers"],
        json={"display_name": "小明", "gender": "male"},
    )
    assert created.status_code == 201

    response = await client.patch(
        "/api/profile", headers=auth_user["headers"], json={"display_name": "來約炮"}
    )

    assert response.status_code == 400
    assert response.json()["detail"]["message"] == "顯示名稱包含不當內容"
    profile = (await client.get("/api/profile", headers=auth_user["headers"])).json()
    assert profile["display_name"] == "小明"


# ==================== 候選人雙向偏好 ====================

VIEWER_LOCATION = {"latitude": 25.0330, "longitude": 121.5654, "location_name": "台北市信義區"}


@pytest.fixture
async def viewer(client: AsyncClient, auth_user: dict, test_db: AsyncSession) -> dict:
    """30 歲女性瀏覽者，自己不設限"""
    response = await client.post(
        "/api/profile",
        headers=auth_user["headers"],
        json={"display_name": "Viewer", "gender": "female", "location": VIEWER_LOCATION},
    )
    assert response.status_code == 201
    user = (
        await test_db.execute(select(User).where(User.email == auth_user["email"]))
    ).scalar_one()
    user.date_of_birth = date.today() - relativedelta(years=30, days=10)
    await test_db.commit()
    return {**auth_user, "id": user.id}


async def _candidate(test_db: AsyncSession, name: str, **preferences) -> User:
    user = await _make_user(test_db, name)
    test_db.add(
        Profile(
            user_id=user.id,
            display_name=name,
            gender="male",
            location=ST_SetSRID(ST_MakePoint(121.5654, 25.034), 4326),
            is_complete=True,
            is_visible=True,
            last_active=datetime.now(UTC),
            **preferences,
        )
    )
    await test_db.commit()
    return user


async def _browse_names(client: AsyncClient, viewer: dict) -> list[str]:
    response = await client.get("/api/discovery/browse?limit=20", headers=viewer["headers"])
    assert response.status_code == 200
    return sorted(card["display_name"] for card in response.json())


async def test_browse_hides_candidates_who_would_not_accept_me(
    client: AsyncClient, viewer: dict, test_db: AsyncSession
):
    """對方的年齡／性別偏好不接受我的話，不推薦給我（喜歡了也不可能配對）"""
    await _candidate(test_db, "open")  # 偏好皆為預設
    await _candidate(test_db, "wants-women", gender_preference="female")
    await _candidate(test_db, "wants-both", gender_preference="both")
    await _candidate(test_db, "wants-anyone", gender_preference="all")
    await _candidate(test_db, "age-30-exactly", min_age_preference=30, max_age_preference=30)
    await _candidate(test_db, "wants-men", gender_preference="male")
    await _candidate(test_db, "wants-younger", max_age_preference=29)
    await _candidate(test_db, "wants-older", min_age_preference=31)

    assert await _browse_names(client, viewer) == [
        "age-30-exactly",
        "open",
        "wants-anyone",
        "wants-both",
        "wants-women",
    ]


async def test_both_preference_excludes_non_binary_viewer(
    client: AsyncClient, viewer: dict, test_db: AsyncSession
):
    """對方選「男女皆可」時不含非二元性別；選「不限」才包含"""
    await _candidate(test_db, "wants-both", gender_preference="both")
    await _candidate(test_db, "wants-anyone", gender_preference="all")
    await test_db.execute(
        update(Profile).where(Profile.user_id == viewer["id"]).values(gender="non_binary")
    )
    await test_db.commit()

    assert await _browse_names(client, viewer) == ["wants-anyone"]


async def test_candidate_who_already_liked_me_is_shown_regardless(
    client: AsyncClient, viewer: dict, test_db: AsyncSession
):
    """已經喜歡我的人不受反向偏好限制：對方已經用行動表態"""
    admirer = await _candidate(test_db, "admirer", gender_preference="male")
    await _candidate(test_db, "stranger", gender_preference="male")
    test_db.add(Like(from_user_id=admirer.id, to_user_id=viewer["id"]))
    await test_db.commit()

    assert await _browse_names(client, viewer) == ["admirer"]


async def test_distance_preference_is_not_checked_in_reverse(
    client: AsyncClient, viewer: dict, test_db: AsyncSession
):
    """對方的距離上限比較小時，我仍然看得到對方"""
    await _candidate(test_db, "homebody", max_distance_km=1)
    await test_db.execute(
        update(Profile)
        .where(Profile.display_name == "homebody")
        .values(location=ST_SetSRID(ST_MakePoint(121.5654, 25.20), 4326))
    )
    await test_db.commit()

    assert await _browse_names(client, viewer) == ["homebody"]
