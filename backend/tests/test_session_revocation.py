"""全裝置登出測試：改密碼、重置密碼、停權後，舊的 Access / Refresh Token 都必須失效"""

import asyncio
import json
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.websocket import _validate_image_content, handle_read_receipt
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.match import Match, Message
from app.models.report import Report
from app.models.user import User
from app.websocket.manager import manager

PASSWORD = "Password123"
NEW_PASSWORD = "NewPassword456"


def _new_client() -> AsyncClient:
    """另一台裝置：不共用 Cookie 的獨立 client"""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _wait_for_next_second() -> None:
    """全局失效以秒為單位比對 iat，撤銷動作需與 Token 簽發錯開一秒"""
    await asyncio.sleep(1.1)


@pytest_asyncio.fixture
async def two_devices(client: AsyncClient) -> dict:
    """同一帳號在兩台裝置登入：A（註冊）與 B（登入）"""
    email = f"revoke_{uuid.uuid4().hex[:8]}@example.com"
    resp_a = await client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "date_of_birth": "1995-01-01"},
    )
    assert resp_a.status_code == 201
    client.cookies.clear()
    resp_b = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert resp_b.status_code == 200
    client.cookies.clear()
    return {"email": email, "a": resp_a.json(), "b": resp_b.json()}


@pytest_asyncio.fixture
async def admin_headers(test_db: AsyncSession) -> dict:
    admin = User(
        id=uuid.uuid4(),
        email=f"admin_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=get_password_hash("Admin1234"),
        date_of_birth=date(1990, 1, 1),
        is_active=True,
        is_admin=True,
    )
    test_db.add(admin)
    await test_db.commit()
    return {"Authorization": f"Bearer {create_access_token({'sub': str(admin.id)})}"}


async def _user_by_email(db: AsyncSession, email: str) -> User:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one()


async def _assert_all_tokens_rejected(tokens: dict) -> None:
    async with _new_client() as other:
        access = await other.get(
            "/api/profile", headers={"Authorization": f"Bearer {tokens['access_token']}"}
        )
        assert access.status_code == 401
        refresh = await other.post(
            "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        assert refresh.status_code == 401
        assert "失效" in refresh.json()["detail"]


# ==================== 改密碼 ====================


async def test_change_password_revokes_other_devices(client: AsyncClient, two_devices: dict):
    """A 裝置改密碼後，B 裝置的 Access Token 與 Refresh Token 都不能再用

    帳號被盜時，改密碼必須能把對方趕走；舊實作只黑名單當下那一個 Access Token，
    對方用 Refresh Token 可以一直換新。
    """
    await _wait_for_next_second()

    response = await client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {two_devices['a']['access_token']}"},
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["tokens_invalidated"] is True

    await _assert_all_tokens_rejected(two_devices["b"])
    await _assert_all_tokens_rejected(two_devices["a"])


async def test_change_password_works_in_cookie_mode(client: AsyncClient):
    """網頁版只送 Cookie + X-CSRF-Token（沒有 Authorization header）也要能改密碼"""
    email = f"cookie_pwd_{uuid.uuid4().hex[:8]}@example.com"
    register = await client.post(
        "/api/auth/register",
        json={"email": email, "password": PASSWORD, "date_of_birth": "1995-01-01"},
    )
    assert register.status_code == 201
    old_tokens = register.json()

    response = await client.post(
        "/api/auth/change-password",
        headers={"X-CSRF-Token": client.cookies.get("csrf_token")},
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 200
    # 當前裝置也登出：Cookie 被清除，且同一秒內簽發的 Token 由黑名單擋下
    set_cookie = response.headers.get_list("set-cookie")
    for name in ("access_token", "refresh_token", "csrf_token"):
        assert any(c.startswith(f'{name}="";') or c.startswith(f"{name}=;") for c in set_cookie)
    await _assert_all_tokens_rejected(old_tokens)

    client.cookies.clear()
    login = await client.post("/api/auth/login", json={"email": email, "password": NEW_PASSWORD})
    assert login.status_code == 200


async def test_change_password_disconnects_websockets(
    client: AsyncClient, two_devices: dict, test_db: AsyncSession
):
    """改密碼後既有 WebSocket 連接要被斷開（WebSocket 只在連線時驗證 Token）"""
    user_id = str((await _user_by_email(test_db, two_devices["email"])).id)
    websocket = AsyncMock()
    manager.active_connections[user_id] = {websocket}
    manager._socket_users[websocket] = user_id

    try:
        response = await client.post(
            "/api/auth/change-password",
            headers={"Authorization": f"Bearer {two_devices['a']['access_token']}"},
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 200
        websocket.close.assert_awaited_once_with(code=1008, reason="Session revoked")
        assert user_id not in manager.active_connections
    finally:
        await manager.disconnect(user_id)


# ==================== 重置密碼 ====================


async def test_reset_password_revokes_refresh_tokens(
    client: AsyncClient, two_devices: dict, test_db: AsyncSession
):
    """「忘記密碼」重置後，舊的 Refresh Token 不能再換出新的 Access Token"""
    user = await _user_by_email(test_db, two_devices["email"])
    reset_token = secrets.token_urlsafe(32)
    user.password_reset_token = reset_token
    user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
    await test_db.commit()
    await _wait_for_next_second()

    response = await client.post(
        "/api/auth/reset-password", json={"token": reset_token, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 200

    await _assert_all_tokens_rejected(two_devices["a"])
    await _assert_all_tokens_rejected(two_devices["b"])


async def test_tokens_issued_after_revocation_still_work(client: AsyncClient, two_devices: dict):
    """撤銷只影響之前簽發的 Token：改完密碼重新登入拿到的 Token 可正常換發"""
    await _wait_for_next_second()
    await client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {two_devices['a']['access_token']}"},
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    client.cookies.clear()

    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": NEW_PASSWORD}
    )
    assert login.status_code == 200
    client.cookies.clear()

    refresh = await client.post(
        "/api/auth/refresh", json={"refresh_token": login.json()["refresh_token"]}
    )
    assert refresh.status_code == 200


# ==================== 停權 ====================


async def test_ban_revokes_tokens_and_blocks_login(
    client: AsyncClient, two_devices: dict, admin_headers: dict, test_db: AsyncSession
):
    user = await _user_by_email(test_db, two_devices["email"])
    await _wait_for_next_second()

    response = await client.post(
        "/api/admin/users/ban",
        headers=admin_headers,
        json={"user_id": str(user.id), "reason": "多次騷擾其他用戶，經查證屬實"},
    )
    assert response.status_code == 200

    await _assert_all_tokens_rejected(two_devices["a"])
    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": PASSWORD}
    )
    assert login.status_code == 403


async def test_timed_ban_lifts_itself_after_expiry(
    client: AsyncClient, two_devices: dict, admin_headers: dict, test_db: AsyncSession
):
    """限時封禁到期後，用戶重新登入即自動解除（舊實作 is_active 永遠不會被設回來）"""
    user = await _user_by_email(test_db, two_devices["email"])
    response = await client.post(
        "/api/admin/users/ban",
        headers=admin_headers,
        json={"user_id": str(user.id), "reason": "違反社群守則，暫時停權七天", "duration_days": 7},
    )
    assert response.status_code == 200

    # 封禁期間：登入被拒，訊息帶到期時間
    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": PASSWORD}
    )
    assert login.status_code == 403
    assert "封禁至" in login.json()["detail"]

    # 到期後
    await test_db.refresh(user)
    user.banned_until = datetime.now(UTC) - timedelta(minutes=1)
    await test_db.commit()

    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": PASSWORD}
    )
    assert login.status_code == 200
    await test_db.refresh(user)
    assert user.is_active is True
    assert user.ban_reason is None
    assert user.banned_until is None


@pytest.mark.parametrize("duration_days", [0, -1, 100000])
async def test_ban_rejects_invalid_duration(
    client: AsyncClient, admin_headers: dict, duration_days: int
):
    response = await client.post(
        "/api/admin/users/ban",
        headers=admin_headers,
        json={
            "user_id": str(uuid.uuid4()),
            "reason": "違反社群守則，暫時停權",
            "duration_days": duration_days,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("endpoint", ["ban", "unban"])
async def test_ban_endpoints_reject_malformed_user_id(
    client: AsyncClient, admin_headers: dict, endpoint: str
):
    """非 UUID 的 user_id 應回 422，而不是讓資料庫查詢丟例外變成 500"""
    response = await client.post(
        f"/api/admin/users/{endpoint}",
        headers=admin_headers,
        json={"user_id": "not-a-uuid", "reason": "違反社群守則，暫時停權"},
    )
    assert response.status_code == 422


async def test_self_deleted_account_cannot_escape_ban_by_logging_in(
    client: AsyncClient, two_devices: dict, admin_headers: dict, test_db: AsyncSession
):
    """自行刪除帳號後被永久停權：寬限期內重新登入不可以把停權一併解除"""
    delete = await client.post(
        "/api/auth/delete-account",
        headers={"Authorization": f"Bearer {two_devices['a']['access_token']}"},
        json={"password": PASSWORD},
    )
    assert delete.status_code == 200
    client.cookies.clear()
    user = await _user_by_email(test_db, two_devices["email"])

    ban = await client.post(
        "/api/admin/users/ban",
        headers=admin_headers,
        json={"user_id": str(user.id), "reason": "刪除帳號前多次騷擾其他用戶"},
    )
    assert ban.status_code == 200

    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": PASSWORD}
    )
    assert login.status_code == 403
    await test_db.refresh(user)
    assert user.is_active is False
    assert user.deleted_at is not None


async def test_unban_keeps_self_deleted_account_inactive(
    client: AsyncClient, two_devices: dict, admin_headers: dict, test_db: AsyncSession
):
    """解封仍在刪除寬限期的帳號：維持停用，否則清理任務會刪掉一個啟用中的帳號"""
    user = await _user_by_email(test_db, two_devices["email"])
    user.is_active = False
    user.deleted_at = datetime.now(UTC)
    user.ban_reason = "測試停權原因"
    await test_db.commit()

    response = await client.post(
        "/api/admin/users/unban", headers=admin_headers, json={"user_id": str(user.id)}
    )
    assert response.status_code == 200
    await test_db.refresh(user)
    assert user.is_active is False
    assert user.ban_reason is None

    # 用戶自己登入即可復原
    login = await client.post(
        "/api/auth/login", json={"email": two_devices["email"], "password": PASSWORD}
    )
    assert login.status_code == 200
    assert login.json()["account_restored"] is True


# ==================== 舉報審核 ====================


@pytest_asyncio.fixture
async def pending_report(test_db: AsyncSession, two_devices: dict) -> dict:
    reported = await _user_by_email(test_db, two_devices["email"])
    reporter = User(
        id=uuid.uuid4(),
        email=f"reporter_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="x",
        date_of_birth=date(1990, 1, 1),
    )
    test_db.add(reporter)
    await test_db.flush()
    report = Report(
        reporter_id=reporter.id,
        reported_user_id=reported.id,
        report_type="HARASSMENT",
        reason="持續傳送騷擾訊息",
    )
    test_db.add(report)
    await test_db.commit()
    return {"report": report, "reported": reported}


async def test_report_ban_action_revokes_sessions(
    client: AsyncClient, two_devices: dict, admin_headers: dict, pending_report: dict
):
    await _wait_for_next_second()

    response = await client.post(
        f"/api/admin/reports/{pending_report['report'].id}/review",
        headers=admin_headers,
        json={"status": "APPROVED", "action": "BAN_USER"},
    )
    assert response.status_code == 200

    await _assert_all_tokens_rejected(two_devices["a"])


async def test_closed_report_verdict_cannot_be_flipped(
    client: AsyncClient, admin_headers: dict, pending_report: dict, test_db: AsyncSession
):
    """結案後不可改判：來回切換會重複扣 10 分／補 5 分"""
    url = f"/api/admin/reports/{pending_report['report'].id}/review"
    first = await client.post(url, headers=admin_headers, json={"status": "APPROVED"})
    assert first.status_code == 200
    await test_db.refresh(pending_report["reported"])
    score_after_approval = pending_report["reported"].trust_score

    flipped = await client.post(url, headers=admin_headers, json={"status": "REJECTED"})

    assert flipped.status_code == 400
    await test_db.refresh(pending_report["reported"])
    assert pending_report["reported"].trust_score == score_after_approval


@pytest.mark.parametrize(
    "body", [{"status": "approved"}, {"status": "APPROVED", "action": "DELETE_USER"}]
)
async def test_report_review_rejects_unknown_values(
    client: AsyncClient, admin_headers: dict, pending_report: dict, body: dict
):
    response = await client.post(
        f"/api/admin/reports/{pending_report['report'].id}/review", headers=admin_headers, json=body
    )
    assert response.status_code == 422


# ==================== WebSocket：已讀回條與圖片訊息 ====================


async def test_read_receipt_ignored_for_non_member(test_db: AsyncSession, monkeypatch):
    """非配對成員不可把別人對話中的訊息標成已讀"""

    @asynccontextmanager
    async def fake_session_factory():
        yield test_db

    monkeypatch.setattr("app.api.websocket.AsyncSessionLocal", fake_session_factory)
    send_mock = AsyncMock()
    monkeypatch.setattr(manager, "send_personal_message", send_mock)

    users = [
        User(
            id=uuid.uuid4(),
            email=f"rr_{i}_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="x",
            date_of_birth=date(1990, 1, 1),
        )
        for i in range(3)
    ]
    test_db.add_all(users)
    await test_db.flush()
    alice, bob, outsider = users
    user1, user2 = sorted((alice.id, bob.id))
    match = Match(user1_id=user1, user2_id=user2, status="ACTIVE")
    test_db.add(match)
    await test_db.flush()
    message = Message(match_id=match.id, sender_id=alice.id, content="嗨", message_type="TEXT")
    test_db.add(message)
    await test_db.commit()

    await handle_read_receipt({"message_id": str(message.id)}, str(outsider.id))
    await test_db.refresh(message)
    assert message.is_read is None
    send_mock.assert_not_awaited()

    await handle_read_receipt({"message_id": str(message.id)}, str(bob.id))
    await test_db.refresh(message)
    assert message.is_read is not None
    send_mock.assert_awaited_once()


class TestImageMessageContent:
    MATCH_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
    IMAGE_ID = "22222222-2222-2222-2222-222222222222"

    def _content(self, image_url: str, thumbnail_url: str | None = None, **extra) -> str:
        return json.dumps(
            {"image_url": image_url, "thumbnail_url": thumbnail_url or image_url, **extra}
        )

    def _validate(self, content: str) -> bool:
        is_valid, _ = _validate_image_content(content, uuid.uuid4(), self.MATCH_ID)
        return is_valid

    def test_accepts_urls_produced_by_upload_endpoint(self):
        base = f"/uploads/chat/{self.MATCH_ID}/{self.IMAGE_ID}"
        assert self._validate(self._content(f"{base}.jpg", f"{base}_thumb.jpg", width=800))
        assert self._validate(self._content(f"{base}.gif", f"{base}_thumb.jpg", is_gif=True))

    @pytest.mark.parametrize(
        "url",
        [
            "https://evil.example/track.png",
            "//evil.example/track.png",
            "/uploads/chat/33333333-3333-3333-3333-333333333333/22222222-2222-2222-2222-222222222222.jpg",
            "/uploads/chat/11111111-1111-1111-1111-111111111111/../../photos/x.jpg",
            "/uploads/chat/11111111-1111-1111-1111-111111111111/22222222-2222-2222-2222-222222222222.jpg?x=https://evil.example",
            "/uploads/photos/22222222-2222-2222-2222-222222222222.jpg",
        ],
        ids=[
            "external",
            "protocol-relative",
            "other-match",
            "path-traversal",
            "query-string",
            "not-chat-dir",
        ],
    )
    def test_rejects_urls_outside_this_match_upload_dir(self, url: str):
        """外部網址會讓對方一開聊天室就向攻擊者的伺服器發請求（洩漏 IP）"""
        good = f"/uploads/chat/{self.MATCH_ID}/{self.IMAGE_ID}.jpg"
        assert not self._validate(self._content(url, good))
        assert not self._validate(self._content(good, url))

    @pytest.mark.parametrize("content", ["not json", "[]", '"text"', "{}", '{"image_url": 1}'])
    def test_rejects_malformed_content(self, content: str):
        assert not self._validate(content)

    def test_rejects_oversized_content(self):
        """圖片訊息不可用來夾帶超長文字、繞過文字訊息的長度限制與內容審核"""
        base = f"/uploads/chat/{self.MATCH_ID}/{self.IMAGE_ID}"
        assert not self._validate(self._content(f"{base}.jpg", caption="A" * 2000))
