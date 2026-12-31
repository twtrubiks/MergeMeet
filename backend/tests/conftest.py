"""測試配置與 Fixtures"""

import asyncio
import json
import os
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

import bcrypt
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# 載入 .env 檔案（讓 os.getenv 可以讀取）
load_dotenv()

# bcrypt 預設 12 rounds，每次雜湊或比對約 0.3 秒；註冊／登入密集的測試大半時間花在這裡。
# 測試只驗證雜湊與比對的行為，不需要正式環境的運算成本（rounds 會記在雜湊值內，比對不受影響）
_bcrypt_gensalt = bcrypt.gensalt
bcrypt.gensalt = lambda rounds=4, prefix=b"2b": _bcrypt_gensalt(rounds, prefix)

from app.core.database import Base, get_db  # noqa: E402
from app.core.rate_limit import limiter as ip_limiter  # noqa: E402
from app.main import app  # noqa: E402
from app.middleware.last_active import (  # noqa: E402
    reset_session_factory,
    reset_throttle_seconds,
    set_session_factory,
    set_throttle_seconds,
)
from app.services.content_moderation import ContentModerationService  # noqa: E402
from app.services.photo_moderation import PhotoModerationService  # noqa: E402
from app.services.redis_client import INTEREST_TAGS_CACHE_KEY, get_redis  # noqa: E402
from app.services.token_blacklist import token_blacklist  # noqa: E402
from app.services.token_invalidator import TokenInvalidator  # noqa: E402

# 測試資料庫 URL（使用獨立的 PostgreSQL 測試資料庫）
# 優先從環境變數讀取，預設值僅作為提醒
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://mergemeet:YOUR_DB_PASSWORD_HERE@localhost:5432/mergemeet_test",
)

# 同步版本 URL（用於清除殘留連線，使用 psycopg3 同步驅動）
TEST_DATABASE_URL_SYNC = TEST_DATABASE_URL.replace("+asyncpg", "+psycopg")


@pytest.fixture(scope="session", autouse=True)
def cleanup_stale_connections():
    """測試開始前清除殘留的 DB 連線

    防止先前被中斷的測試留下殭屍連線，導致 DDL 死鎖。
    """
    from sqlalchemy import create_engine

    engine = create_engine(TEST_DATABASE_URL_SYNC)
    with engine.connect() as conn:
        conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) "
                "FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid != pg_backend_pid()"
            )
        )
        conn.commit()
    engine.dispose()


@pytest.fixture(scope="session")
def event_loop():
    """建立事件循環"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_schema(cleanup_stale_connections):
    """整個 pytest session 只建立一次資料表，每個測試結束後由 db_session 以 TRUNCATE 清空

    每個測試都 create_all／drop_all 約 0.3–0.4 秒，TRUNCATE 約 0.1 秒（API 測試整體約快 25%）。
    開始時先 drop_all，清掉上次中斷殘留或模型修改前的舊結構。
    """
    from sqlalchemy import create_engine

    engine = create_engine(TEST_DATABASE_URL_SYNC)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)
    yield ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
    engine.dispose()


@pytest.fixture(scope="function")
async def db_session(test_schema: str) -> AsyncGenerator[AsyncSession]:
    """測試資料庫 Session（主要使用名稱）"""
    # 建立測試引擎
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        poolclass=NullPool,
    )

    TestSessionLocal = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    ContentModerationService.set_session_factory(TestSessionLocal)
    PhotoModerationService.set_session_factory(TestSessionLocal)
    set_session_factory(TestSessionLocal)
    set_throttle_seconds(0)  # 測試時禁用節流，確保每次請求都更新 DB

    async with TestSessionLocal() as session:
        yield session
        await session.rollback()

    ContentModerationService.reset_session_factory()
    PhotoModerationService.reset_session_factory()
    reset_session_factory()
    reset_throttle_seconds()

    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {test_schema} RESTART IDENTITY CASCADE"))

    await engine.dispose()


@pytest.fixture(scope="function")
async def test_db(db_session: AsyncSession) -> AsyncGenerator[AsyncSession]:
    """測試資料庫 Session（別名，向後兼容）"""
    yield db_session


@pytest.fixture(scope="function")
async def client(
    test_db: AsyncSession, request: pytest.FixtureRequest
) -> AsyncGenerator[AsyncClient]:
    """測試 HTTP Client

    Note:
        httpx AsyncClient 不會觸發 ASGI lifespan 事件，
        因此需要手動初始化 Redis 相關服務（模擬 main.py lifespan 的行為）。

        個人檔案、探索、聊天等功能要求 Email 已驗證。為了不讓每個測試都重走一次驗證流程，
        透過這個 client 註冊成功的帳號會自動標記為已驗證。
        要測試「未驗證」行為的測試請加上 ``@pytest.mark.unverified_email``。
    """
    auto_verify = request.node.get_closest_marker("unverified_email") is None

    async def _verify_registered_email(response) -> None:
        if (
            auto_verify
            and response.request.method == "POST"
            and response.request.url.path == "/api/auth/register"
            and response.status_code == 201
        ):
            email = json.loads(response.request.content)["email"]
            await test_db.execute(
                text("UPDATE users SET email_verified = true WHERE email = :email"),
                {"email": email},
            )
            await test_db.commit()

    async def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db

    # 測試一律停用全域 IP 速率限制（test_rate_limit.py 會自行啟用）
    ip_limiter.enabled = False

    # 手動初始化 Redis（httpx 不觸發 lifespan，需模擬 main.py 的啟動邏輯）
    try:
        redis_conn = await get_redis()
        await token_blacklist.set_redis(redis_conn)
        TokenInvalidator.set_redis(redis_conn)
        # 清除興趣標籤快取與各種限流計數，避免殘留狀態干擾測試：
        # 測試用固定 email，計數跨 pytest session 累積（例如登入失敗 5 次即鎖定 15 分鐘，
        # 連續跑 5 次 test_login_wrong_password 第 5 次就會收到 429）
        for pattern in (
            f"{INTEREST_TAGS_CACHE_KEY}*",
            "login_attempts:*",
            "login_lockout:*",
            "verify_attempts:*",
            "verify_lockout:*",
            "email_rate:*",
        ):
            keys = [key async for key in redis_conn.scan_iter(match=pattern)]
            if keys:
                await redis_conn.delete(*keys)
    except Exception:
        pass  # Redis 不可用時回退到內存模式

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        follow_redirects=True,
        event_hooks={"response": [_verify_registered_email]},
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def sample_user_data():
    """範例用戶資料"""
    return {"email": "test@example.com", "password": "Test1234!", "date_of_birth": "1995-01-01"}


# ==================== Redis Mock Fixtures ====================


@pytest.fixture
def mock_redis():
    """建立 Mock Redis 連線

    模擬 Redis 的基本操作：set, get, exists, delete, ttl
    """
    redis = AsyncMock()
    # 內部存儲（模擬 Redis 行為）
    _storage = {}

    async def mock_set(key: str, value: str, ex: int | None = None):
        _storage[key] = value
        return True

    async def mock_get(key: str):
        return _storage.get(key)

    async def mock_exists(key: str):
        return 1 if key in _storage else 0

    async def mock_delete(key: str):
        if key in _storage:
            del _storage[key]
            return 1
        return 0

    async def mock_ttl(key: str):
        return 300 if key in _storage else -2

    redis.set = AsyncMock(side_effect=mock_set)
    redis.get = AsyncMock(side_effect=mock_get)
    redis.exists = AsyncMock(side_effect=mock_exists)
    redis.delete = AsyncMock(side_effect=mock_delete)
    redis.ttl = AsyncMock(side_effect=mock_ttl)
    redis._storage = _storage  # 暴露存儲供測試使用

    return redis


@pytest.fixture
def mock_redis_error():
    """建立會拋出 RedisError 的 Mock Redis

    用於測試 Redis 不可用時的回退行為
    """
    import redis.asyncio as aioredis

    redis = AsyncMock()
    redis.set = AsyncMock(side_effect=aioredis.RedisError("Connection refused"))
    redis.get = AsyncMock(side_effect=aioredis.RedisError("Connection refused"))
    redis.exists = AsyncMock(side_effect=aioredis.RedisError("Connection refused"))
    redis.delete = AsyncMock(side_effect=aioredis.RedisError("Connection refused"))

    return redis


# ==================== 認證 Fixtures ====================


@pytest_asyncio.fixture
async def auth_token(client: AsyncClient, sample_user_data: dict) -> str:
    """取得認證 Token（純 Bearer Token 模式）

    自動處理 Cookie 清除，確保測試使用 Bearer Token 認證。
    用於測試業務邏輯，不測試認證機制本身。

    Note:
        Cookie + CSRF 認證的測試請參考 test_cookie_auth.py
    """
    response = await client.post("/api/auth/register", json=sample_user_data)
    assert response.status_code == 201
    token = response.json()["access_token"]
    client.cookies.clear()
    return token


@pytest_asyncio.fixture
async def auth_headers(auth_token: str) -> dict:
    """認證 Headers（便捷用法）

    Example:
        async def test_get_profile(client, auth_headers):
            response = await client.get("/api/profile", headers=auth_headers)
            assert response.status_code == 200
    """
    return {"Authorization": f"Bearer {auth_token}"}


@pytest_asyncio.fixture
async def auth_user(client: AsyncClient, sample_user_data: dict) -> dict:
    """取得認證用戶完整資訊

    Returns:
        dict: {"token": str, "email": str, "headers": dict}
    """
    response = await client.post("/api/auth/register", json=sample_user_data)
    assert response.status_code == 201
    token = response.json()["access_token"]
    client.cookies.clear()
    return {
        "token": token,
        "email": sample_user_data["email"],
        "headers": {"Authorization": f"Bearer {token}"},
    }


@pytest_asyncio.fixture
async def auth_user_pair(client: AsyncClient) -> dict:
    """建立兩個已認證用戶（Alice & Bob）

    Returns:
        dict: {"alice": {...}, "bob": {...}}
    """
    alice_data = {
        "email": "alice@example.com",
        "password": "Alice1234!",
        "date_of_birth": "1995-01-01",
    }
    bob_data = {"email": "bob@example.com", "password": "Bob12345!", "date_of_birth": "1996-06-15"}

    # 註冊 Alice
    resp_a = await client.post("/api/auth/register", json=alice_data)
    assert resp_a.status_code == 201
    token_a = resp_a.json()["access_token"]
    client.cookies.clear()

    # 註冊 Bob
    resp_b = await client.post("/api/auth/register", json=bob_data)
    assert resp_b.status_code == 201
    token_b = resp_b.json()["access_token"]
    client.cookies.clear()

    return {
        "alice": {
            "token": token_a,
            "email": alice_data["email"],
            "headers": {"Authorization": f"Bearer {token_a}"},
        },
        "bob": {
            "token": token_b,
            "email": bob_data["email"],
            "headers": {"Authorization": f"Bearer {token_b}"},
        },
    }


@pytest_asyncio.fixture
async def auth_user_trio(client: AsyncClient) -> dict:
    """建立三個已認證用戶（Alice, Bob, Charlie）

    用於需要三方互動的測試場景（如封鎖功能）

    Returns:
        dict: {"alice": {...}, "bob": {...}, "charlie": {...}}
    """
    users_data = [
        {"email": "alice@example.com", "password": "Alice1234!", "date_of_birth": "1995-01-01"},
        {"email": "bob@example.com", "password": "Bob12345!", "date_of_birth": "1996-06-15"},
        {"email": "charlie@example.com", "password": "Charlie1!", "date_of_birth": "1994-03-20"},
    ]

    result = {}
    for user_data, name in zip(users_data, ["alice", "bob", "charlie"], strict=True):
        resp = await client.post("/api/auth/register", json=user_data)
        assert resp.status_code == 201
        token = resp.json()["access_token"]
        client.cookies.clear()
        result[name] = {
            "token": token,
            "email": user_data["email"],
            "headers": {"Authorization": f"Bearer {token}"},
        }

    return result
