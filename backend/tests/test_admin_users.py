"""管理後台用戶列表 API 測試

驗證：
- total 是符合條件的總筆數，不是本頁筆數
- 建立時間相同的用戶換頁時不重複、不遺漏
- 搜尋與狀態篩選會反映在 total
"""

import uuid
from datetime import UTC, date, datetime

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_password_hash
from app.models.user import User

ADMIN_EMAIL = "user_list_admin@example.com"


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient, test_db: AsyncSession) -> dict:
    """創建管理員並取得認證 Headers"""
    test_db.add(
        User(
            email=ADMIN_EMAIL,
            password_hash=get_password_hash("Admin123"),
            date_of_birth=date(1990, 1, 1),
            is_active=True,
            is_admin=True,
        )
    )
    await test_db.commit()

    response = await client.post(
        "/api/auth/admin-login", json={"email": ADMIN_EMAIL, "password": "Admin123"}
    )
    token = response.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def members(test_db: AsyncSession) -> list[User]:
    """25 位建立時間完全相同的用戶，其中 5 位已封禁（批次匯入時就會是這種資料）"""
    created_at = datetime(2026, 1, 1, tzinfo=UTC)
    users = [
        User(
            id=uuid.uuid4(),
            email=f"member{index:02d}@example.com",
            password_hash="dummy_hash",
            date_of_birth=date(1995, 1, 1),
            is_active=index >= 5,
            created_at=created_at,
        )
        for index in range(25)
    ]
    test_db.add_all(users)
    await test_db.commit()
    return users


@pytest.mark.asyncio
class TestGetAllUsers:
    """GET /api/admin/users"""

    async def test_pages_cover_every_user_once(
        self, client: AsyncClient, admin_headers: dict, members: list[User]
    ):
        """total 為全部筆數，各頁合起來剛好是所有用戶"""
        seen = []
        for page, expected_count in ((1, 10), (2, 10), (3, 6)):
            response = await client.get(
                "/api/admin/users", headers=admin_headers, params={"page": page, "page_size": 10}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 26  # 25 位用戶 + 管理員
            assert len(data["users"]) == expected_count
            seen += [user["email"] for user in data["users"]]

        assert sorted(seen) == sorted([ADMIN_EMAIL, *(user.email for user in members)])

    async def test_same_created_at_is_ordered_by_id(
        self, client: AsyncClient, admin_headers: dict, members: list[User]
    ):
        """建立時間相同時以 id 排序，順序固定"""
        response = await client.get(
            "/api/admin/users", headers=admin_headers, params={"search": "member", "page_size": 100}
        )

        ids = [user["id"] for user in response.json()["users"]]
        assert ids == sorted(str(user.id) for user in members)

    @pytest.mark.parametrize(
        ("params", "expected_total"),
        [
            ({"search": "member0"}, 10),
            ({"is_active": False}, 5),
            ({"search": "member0", "is_active": True}, 5),
            ({"search": "nobody"}, 0),
        ],
    )
    async def test_total_follows_filters(
        self,
        client: AsyncClient,
        admin_headers: dict,
        members: list[User],
        params: dict,
        expected_total: int,
    ):
        """total 只計算符合搜尋與狀態篩選的用戶"""
        response = await client.get(
            "/api/admin/users", headers=admin_headers, params={**params, "page_size": 3}
        )

        data = response.json()
        assert data["total"] == expected_total
        assert len(data["users"]) == min(expected_total, 3)

    async def test_page_past_the_end_keeps_total(
        self, client: AsyncClient, admin_headers: dict, members: list[User]
    ):
        """頁碼超過最後一頁時清單為空，但 total 仍正確（前端靠它退回最後一頁）"""
        response = await client.get(
            "/api/admin/users", headers=admin_headers, params={"page": 9, "page_size": 10}
        )

        assert response.json() == {"users": [], "total": 26}
