"""認證相關 API

提供用戶註冊、登入、登出、Token 刷新、Email 驗證等功能。

已實現功能:
- ✅ 登入失敗次數限制：5 次失敗後鎖定 15 分鐘（使用 Redis）
- ✅ 密碼重置功能：發送郵件 + 重置 Token
- ✅ 密碼修改功能：POST /change-password（需舊密碼驗證，修改後所有裝置登出）
"""

import logging
import secrets
import string
from datetime import UTC, date, datetime, timedelta

import redis.asyncio as aioredis
from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.cookie_utils import clear_auth_cookies, generate_csrf_token, set_auth_cookies
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import limiter as ip_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash_async,
    verify_password_async,
)
from app.core.utils import mask_email
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ChangePasswordResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    EmailVerificationRequest,
    EmailVerificationResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResendVerificationResponse,
    ResetPasswordRequest,
    ResetPasswordResponse,
    TokenResponse,
    VerifyResetTokenResponse,
)
from app.services.account_cleanup import GRACE_PERIOD_DAYS
from app.services.email import EmailService
from app.services.email_rate_limiter import EmailRateLimiter
from app.services.login_limiter import LoginLimiter
from app.services.redis_client import get_redis
from app.services.session import revoke_all_sessions
from app.services.token_blacklist import token_blacklist
from app.services.token_invalidator import TokenInvalidator
from app.services.trust_score import TrustScoreService
from app.services.verification_code import verification_codes
from app.services.verification_limiter import VerificationLimiter

router = APIRouter()
logger = logging.getLogger(__name__)


def _generate_auth_tokens(
    user_id: str,
    email: str | None = None,
    email_verified: bool | None = None,
    is_admin: bool | None = None,
) -> tuple[str, str]:
    """生成認證 token (access + refresh)

    Args:
        user_id: 用戶 ID (字串格式)
        email: 用戶 Email (可選)
        email_verified: Email 是否已驗證 (可選)
        is_admin: 是否為管理員 (可選)

    Returns:
        Tuple[str, str]: (access_token, refresh_token)
    """
    token_data = {"sub": user_id}
    if email is not None:
        token_data["email"] = email
    if email_verified is not None:
        token_data["email_verified"] = email_verified
    if is_admin is not None:
        token_data["is_admin"] = is_admin

    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data={"sub": user_id})
    return access_token, refresh_token


_dummy_password_hash: str | None = None


async def _verify_login_password(user: User | None, password: str) -> bool:
    """驗證登入密碼

    帳號不存在時仍對假雜湊做一次 bcrypt：否則「不存在」立刻回應、「密碼錯誤」
    要多花約 0.25 秒，從回應時間就能判斷某個 Email 是否已註冊。
    """
    global _dummy_password_hash
    if user is None:
        if _dummy_password_hash is None:
            _dummy_password_hash = await get_password_hash_async(secrets.token_urlsafe(16))
        await verify_password_async(password, _dummy_password_hash)
        return False
    return await verify_password_async(password, user.password_hash)


async def _blacklist_current_tokens(
    credentials: HTTPAuthorizationCredentials | None,
    access_token_cookie: str | None,
    refresh_token_cookie: str | None,
) -> list[str]:
    """把當前請求帶來的 Access / Refresh Token 加入黑名單

    Access Token 優先取 Cookie、回退 Bearer（與 get_current_user 一致）；
    Refresh Token 只存在於 Cookie。

    Returns:
        已加入黑名單的 Token 種類
    """
    blacklisted = []
    candidates = (
        (
            "access_token",
            access_token_cookie or (credentials.credentials if credentials else None),
            timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        ),
        (
            "refresh_token",
            refresh_token_cookie,
            timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ),
    )
    for name, token, default_ttl in candidates:
        if not token:
            continue
        payload = decode_token(token)
        if payload and payload.get("exp"):
            expires_at = datetime.fromtimestamp(payload["exp"], tz=UTC)
        else:
            expires_at = datetime.now(UTC) + default_ttl
        await token_blacklist.add(token, expires_at)
        blacklisted.append(name)
    return blacklisted


async def check_email_rate_limit(redis_conn: aioredis.Redis, email: str) -> None:
    """
    檢查 Email 發送速率限制

    規則:
    - 60 秒內只能發送 1 次
    - 每天最多發送 5 次

    Raises:
        HTTPException 如果超過限制
    """
    limiter = EmailRateLimiter(redis_conn)
    result = await limiter.check_and_record(email)

    if result.allowed:
        return

    if result.daily_limit_reached:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="今日發送次數已達上限（5 次），請明天再試",
        )

    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"發送過於頻繁，請等待 {result.cooldown_seconds} 秒後再試",
    )


def generate_verification_code() -> str:
    """生成 6 位數驗證碼（使用加密安全隨機數）"""
    return "".join(secrets.choice(string.digits) for _ in range(6))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@ip_limiter.limit(settings.RATE_LIMIT_AUTH)
async def register(
    request: Request,
    payload: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    用戶註冊（支援 HttpOnly Cookie + Bearer Token 雙模式）

    - IP 速率限制：10 次/5 分鐘（slowapi）
    - 驗證年齡（必須 >= 18）
    - 檢查 Email 唯一性
    - 建立用戶帳號
    - 發送驗證碼
    - 設置 HttpOnly Cookie（Web 前端 XSS 防護）
    - 同時返回 JWT Token（API 客戶端 / 移動端）
    """
    # 年齡驗證
    today = date.today()
    age = relativedelta(today, payload.date_of_birth).years

    if age < 18:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="必須年滿 18 歲才能註冊"
        )

    # 檢查 Email 是否已註冊
    result = await db.execute(select(User).where(User.email == payload.email))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        # 防止用戶枚舉：不透露 Email 是否已註冊
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="註冊失敗，請檢查輸入資料",  # 模糊訊息
        )

    # 建立用戶（修復：使用資料庫唯一約束處理並發註冊）
    new_user = User(
        email=payload.email,
        password_hash=await get_password_hash_async(payload.password),
        date_of_birth=payload.date_of_birth,
        email_verified=False,
        is_active=True,  # 明確設置為啟用狀態
    )

    db.add(new_user)

    try:
        await db.commit()
        await db.refresh(new_user)
    except IntegrityError:
        # 並發情況下，另一個請求已創建了同樣的用戶
        await db.rollback()
        logger.warning(f"Concurrent registration attempt for email: {mask_email(payload.email)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="註冊失敗，請檢查輸入資料"
        ) from None

    # 生成驗證碼並發送 Email
    verification_code = generate_verification_code()
    await verification_codes.set(payload.email, verification_code)

    # 發送驗證郵件
    username = payload.email.split("@")[0]
    email_sent = await EmailService.send_verification_email(
        to_email=payload.email, username=username, verification_code=verification_code
    )

    if email_sent:
        logger.info(f"Verification email sent to {mask_email(payload.email)}")
    else:
        logger.error(f"Failed to send verification email to {mask_email(payload.email)}")

    # 生成 JWT Token（包含 email 和 is_admin 資訊供前端使用）
    access_token, refresh_token = _generate_auth_tokens(
        str(new_user.id),
        email=new_user.email,
        email_verified=new_user.email_verified,
        is_admin=new_user.is_admin if new_user.is_admin else None,
    )

    # 生成 CSRF Token 並設置 Cookie（HttpOnly Cookie 模式）
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, access_token, refresh_token, csrf_token)

    # 同時返回 Token（向後兼容 Bearer Token 模式）
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/login", response_model=TokenResponse)
@ip_limiter.limit(settings.RATE_LIMIT_AUTH)
async def login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    用戶登入（支援 HttpOnly Cookie + Bearer Token 雙模式）

    - IP 速率限制：10 次/5 分鐘（slowapi，與 email-based 登入失敗限制互補）
    - 驗證 Email 和密碼
    - 檢查帳號狀態
    - 登入失敗限制：5 次失敗後鎖定 15 分鐘
    - 設置 HttpOnly Cookie（Web 前端 XSS 防護）
    - 同時返回 JWT Token（API 客戶端 / 移動端）

    Response Headers:
        X-RateLimit-Remaining: 剩餘嘗試次數
        X-Lockout-Seconds: 鎖定剩餘秒數（鎖定時）

    Cookie 設置:
        access_token: HttpOnly Cookie
        refresh_token: HttpOnly Cookie（限 /api/auth 路徑）
        csrf_token: 非 HttpOnly（前端需讀取放入 Header）
    """
    limiter = LoginLimiter(redis_conn)

    # 檢查是否被鎖定
    limit_status = await limiter.check_status(payload.email)
    if limit_status.is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登入嘗試次數過多，帳號已暫時鎖定",
            headers={
                "X-RateLimit-Remaining": "0",
                "X-Lockout-Seconds": str(limit_status.lockout_seconds),
            },
        )

    # 查找用戶
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    # 驗證用戶存在且密碼正確
    if not await _verify_login_password(user, payload.password):
        # 記錄失敗並獲取更新狀態
        attempt_result = await limiter.record_failure(payload.email)

        # 根據是否觸發鎖定決定狀態碼
        if attempt_result.is_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="登入嘗試次數過多，帳號已暫時鎖定",
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-Lockout-Seconds": str(attempt_result.lockout_seconds),
                },
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email 或密碼錯誤",
                headers={
                    "WWW-Authenticate": "Bearer",
                    "X-RateLimit-Remaining": str(attempt_result.remaining_attempts),
                    "X-Lockout-Seconds": "0",
                },
            )

    now = datetime.now(UTC)

    # 限時封禁到期：自動解除（封禁時 is_active 已設為 False，沒有其他流程會把它設回來）
    ban_expired = (
        user.ban_reason is not None and user.banned_until is not None and user.banned_until <= now
    )
    if ban_expired:
        user.ban_reason = None
        user.banned_until = None
        if user.deleted_at is None:
            user.is_active = True
        await db.commit()
        logger.info(f"Expired ban lifted for user: {mask_email(user.email)}")

    # 軟刪除帳號：寬限期內登入自動復原，逾期拒絕
    # 停權與自行刪除共用 is_active=False，以 ban_reason 區分；停權中的帳號不可藉復原解除停權
    account_restored = False
    if user.deleted_at is not None and user.ban_reason is None:
        if now - user.deleted_at > timedelta(days=GRACE_PERIOD_DAYS):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="帳號已刪除，無法復原"
            )
        user.deleted_at = None
        user.is_active = True
        await db.commit()
        account_restored = True
        logger.info(f"Account restored for user: {mask_email(user.email)}")

    # 檢查帳號是否啟用
    if not user.is_active:
        if user.banned_until:
            detail = f"帳號已被封禁至 {user.banned_until:%Y-%m-%d %H:%M} (UTC)"
        else:
            detail = "帳號已被停用"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)

    # 登入成功，清除失敗記錄
    await limiter.clear_attempts(payload.email)

    # 生成 JWT Token（包含 email 和 is_admin 資訊供前端使用）
    access_token, refresh_token = _generate_auth_tokens(
        str(user.id),
        email=user.email,
        email_verified=user.email_verified,
        is_admin=user.is_admin if user.is_admin else None,
    )

    # 生成 CSRF Token 並設置 Cookie（HttpOnly Cookie 模式）
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, access_token, refresh_token, csrf_token)

    # 同時返回 Token（向後兼容 Bearer Token 模式）
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        account_restored=account_restored,
    )


@router.post("/admin-login", response_model=TokenResponse)
@ip_limiter.limit(settings.RATE_LIMIT_AUTH)
async def admin_login(
    request: Request,
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    管理員登入（支援 HttpOnly Cookie + Bearer Token 雙模式）

    - IP 速率限制：10 次/5 分鐘（slowapi）
    - 驗證 Email 和密碼
    - 檢查管理員權限
    - 登入失敗限制：5 次失敗後鎖定 15 分鐘
    - 設置 HttpOnly Cookie（Web 前端 XSS 防護）
    - 同時返回 JWT Token（API 客戶端 / 移動端）

    Response Headers:
        X-RateLimit-Remaining: 剩餘嘗試次數
        X-Lockout-Seconds: 鎖定剩餘秒數（鎖定時）
    """
    limiter = LoginLimiter(redis_conn)

    # 檢查是否被鎖定
    limit_status = await limiter.check_status(payload.email)
    if limit_status.is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登入嘗試次數過多，帳號已暫時鎖定",
            headers={
                "X-RateLimit-Remaining": "0",
                "X-Lockout-Seconds": str(limit_status.lockout_seconds),
            },
        )

    # 查找用戶
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    # 驗證用戶存在且密碼正確
    if not await _verify_login_password(user, payload.password):
        # 記錄失敗並獲取更新狀態
        attempt_result = await limiter.record_failure(payload.email)

        if attempt_result.is_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="登入嘗試次數過多，帳號已暫時鎖定",
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-Lockout-Seconds": str(attempt_result.lockout_seconds),
                },
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email 或密碼錯誤",
                headers={
                    "WWW-Authenticate": "Bearer",
                    "X-RateLimit-Remaining": str(attempt_result.remaining_attempts),
                    "X-Lockout-Seconds": "0",
                },
            )

    # 檢查是否為管理員
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="沒有管理員權限")

    # 檢查帳號是否啟用
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="帳號已被停用")

    # 檢查是否被封禁（修復：使用 datetime 而非 date）
    if user.banned_until and user.banned_until > datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=f"帳號已被封禁至 {user.banned_until}"
        )

    # 登入成功，清除失敗記錄
    await limiter.clear_attempts(payload.email)

    # 生成 JWT Token（包含 email 和 is_admin 資訊供前端使用）
    access_token, refresh_token = _generate_auth_tokens(
        str(user.id), email=user.email, email_verified=user.email_verified, is_admin=True
    )

    # 生成 CSRF Token 並設置 Cookie（HttpOnly Cookie 模式）
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, access_token, refresh_token, csrf_token)

    # 同時返回 Token（向後兼容 Bearer Token 模式）
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token_endpoint(
    response: Response,
    request: RefreshTokenRequest | None = None,
    refresh_token_cookie: str | None = Cookie(None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
):
    """
    刷新 Access Token（支援 HttpOnly Cookie + Bearer Token 雙模式）

    - 優先從 Cookie 讀取 Refresh Token
    - 回退到請求體中的 Refresh Token
    - 驗證並返回新的 Token
    - 設置新的 HttpOnly Cookie
    """
    # 獲取 Refresh Token（優先 Cookie，回退 Request Body）
    token = refresh_token_cookie or (request.refresh_token if request else None)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供 Refresh Token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 檢查 Token 是否在黑名單中
    if await token_blacklist.is_blacklisted(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh Token 已失效，請重新登入",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 解碼 Refresh Token
    payload = decode_token(token)

    if not payload or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無效的 Refresh Token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無效的 Token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 檢查 Token 是否被全局失效（改密碼、密碼重置、停權、刪除帳號）
    # 少了這一步，舊的 Refresh Token 在有效期內可以一直換出新的 Access Token
    if not await TokenInvalidator.is_token_valid(
        user_id, payload.get("iat", 0), payload.get("iat_ms")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh Token 已失效，請重新登入",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 驗證用戶存在
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用戶不存在或已停用",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 將舊的 Refresh Token 加入黑名單（Token 輪換，增強安全性）
    if payload.get("exp"):
        old_expires_at = datetime.fromtimestamp(payload["exp"], tz=UTC)
    else:
        old_expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    await token_blacklist.add(token, old_expires_at)

    # 生成新的 Token（包含 email 和 is_admin 資訊供前端使用）
    new_access_token, new_refresh_token = _generate_auth_tokens(
        str(user.id),
        email=user.email,
        email_verified=user.email_verified,
        is_admin=user.is_admin if user.is_admin else None,
    )

    # 生成 CSRF Token 並設置新 Cookie
    csrf_token = generate_csrf_token()
    set_auth_cookies(response, new_access_token, new_refresh_token, csrf_token)

    # 同時返回 Token（向後兼容 Bearer Token 模式）
    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    response: Response,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    access_token_cookie: str | None = Cookie(None, alias="access_token"),
    refresh_token_cookie: str | None = Cookie(None, alias="refresh_token"),
):
    """
    用戶登出（支援 HttpOnly Cookie + Bearer Token 雙模式）

    - 將 Access Token 和 Refresh Token 加入黑名單
    - Token 在過期前都無法再使用
    - 清除所有認證 Cookie
    - 被黑名單的 Access Token 無法再用來建立 WebSocket 連接
    """
    # 1. 黑名單化 Access Token 與 Refresh Token
    tokens_blacklisted = await _blacklist_current_tokens(
        credentials, access_token_cookie, refresh_token_cookie
    )

    # 2. 清除所有認證 Cookie
    clear_auth_cookies(response)

    logger.info(f"User {current_user.id} logged out, tokens blacklisted: {tokens_blacklisted}")

    return {
        "message": "登出成功",
        "user_id": str(current_user.id),
        "tokens_invalidated": tokens_blacklisted,
    }


@router.post("/verify-email", response_model=EmailVerificationResponse)
async def verify_email(
    request: EmailVerificationRequest,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    驗證 Email

    - 檢查暴力破解防護（5 次失敗後鎖定 15 分鐘）
    - 檢查驗證碼是否正確
    - 更新用戶的 email_verified 狀態
    """
    limiter = VerificationLimiter(redis_conn)

    # 檢查是否被鎖定
    limit_status = await limiter.check_status(request.email)
    if limit_status.is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"驗證嘗試次數過多，請等待 {limit_status.lockout_seconds // 60} 分鐘後再試",
            headers={
                "X-RateLimit-Remaining": "0",
                "X-Lockout-Seconds": str(limit_status.lockout_seconds),
            },
        )

    # 檢查驗證碼
    stored_code = await verification_codes.get(request.email)

    if not stored_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="驗證碼不存在或已過期（10分鐘有效期），請重新發送",
        )

    if stored_code != request.verification_code:
        # 記錄失敗並獲取更新狀態
        attempt_result = await limiter.record_failure(request.email)

        if attempt_result.is_locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="驗證嘗試次數過多，請等待 15 分鐘後再試",
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-Lockout-Seconds": str(attempt_result.lockout_seconds),
                },
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"驗證碼錯誤，剩餘 {attempt_result.remaining_attempts} 次嘗試機會",
                headers={"X-RateLimit-Remaining": str(attempt_result.remaining_attempts)},
            )

    # 更新用戶狀態
    result = await db.execute(select(User).where(User.email == request.email))
    user = result.scalar_one_or_none()

    if not user:
        # 安全考量：返回與驗證碼錯誤相同的訊息，防止用戶枚舉
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="驗證碼錯誤或已過期")

    user.email_verified = True
    await db.commit()

    # 驗證成功，清除嘗試記錄
    await limiter.clear_attempts(request.email)

    # 信任分數加分：Email 驗證完成 +5
    await TrustScoreService.adjust_score(db, user.id, "email_verified")
    logger.info(f"Trust score increased for user {user.id} (email_verified)")

    # 刪除已使用的驗證碼
    await verification_codes.delete(request.email)

    return {"message": "Email 驗證成功", "email": request.email, "verified": True}


@router.post("/resend-verification", response_model=ResendVerificationResponse)
async def resend_verification(
    request: ResendVerificationRequest,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    重新發送驗證碼

    - 檢查速率限制（60 秒冷卻 + 每日 5 次限制）
    - 生成新的驗證碼
    - 發送 Email

    安全設計：
    - 無論用戶是否存在，都返回相同訊息（防止用戶枚舉）
    """
    email = request.email
    # 檢查速率限制（會自動拋出 HTTPException 如果超過限制）
    await check_email_rate_limit(redis_conn, email)

    # 統一回應訊息（防止用戶枚舉）
    success_message = {"message": "如果該信箱已註冊且未驗證，驗證碼已發送", "email": email}

    # 檢查用戶
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    # 用戶不存在或已驗證，直接返回成功訊息（不洩露資訊）
    if not user:
        logger.info(f"Resend verification requested for non-existent email: {mask_email(email)}")
        return success_message

    if user.email_verified:
        logger.info(
            f"Resend verification requested for already verified email: {mask_email(email)}"
        )
        return success_message

    # 生成新的驗證碼並發送 Email
    verification_code = generate_verification_code()
    await verification_codes.set(email, verification_code)

    # 發送驗證郵件
    username = email.split("@")[0]
    email_sent = await EmailService.send_verification_email(
        to_email=email, username=username, verification_code=verification_code
    )

    if email_sent:
        logger.info(f"Verification email resent to {mask_email(email)}")
    else:
        logger.error(f"Failed to resend verification email to {mask_email(email)}")

    return success_message


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    request: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    忘記密碼 - 發送密碼重置郵件

    - 檢查速率限制（60 秒冷卻 + 每日 5 次限制）
    - 生成重置 Token（32 字符，30 分鐘有效）
    - 發送密碼重置郵件到 Mailpit

    安全設計：
    - 無論 Email 是否存在，都返回相同訊息（防止用戶枚舉）
    - 使用 secrets.token_urlsafe() 生成強 Token
    - Token 存儲在資料庫，支援多實例部署
    """
    # 檢查速率限制
    await check_email_rate_limit(redis_conn, request.email)

    # 查找用戶
    result = await db.execute(select(User).where(User.email == request.email))
    user = result.scalar_one_or_none()

    # 即使用戶不存在也返回成功（安全考量，不洩漏用戶是否存在）
    if not user:
        logger.info(f"Password reset requested for non-existent email: {mask_email(request.email)}")
        return {"message": "如果該信箱已註冊，我們已發送密碼重置郵件"}

    # 檢查帳號狀態
    if not user.is_active:
        logger.warning(f"Password reset requested for inactive user: {mask_email(request.email)}")
        return {"message": "如果該信箱已註冊，我們已發送密碼重置郵件"}

    # 生成重置 Token
    reset_token = secrets.token_urlsafe(32)
    user.password_reset_token = reset_token
    user.password_reset_expires = datetime.now(UTC) + timedelta(
        minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    )

    await db.commit()

    # 發送郵件
    username = request.email.split("@")[0]  # 使用 Email 前綴作為暫時用戶名
    email_sent = await EmailService.send_password_reset_email(
        to_email=request.email, username=username, reset_token=reset_token
    )

    if email_sent:
        logger.info(f"Password reset email sent to {mask_email(request.email)}")
    else:
        logger.error(f"Failed to send password reset email to {mask_email(request.email)}")

    return {"message": "如果該信箱已註冊，我們已發送密碼重置郵件"}


@router.get("/verify-reset-token", response_model=VerifyResetTokenResponse)
async def verify_reset_token(token: str, db: AsyncSession = Depends(get_db)):
    """
    驗證密碼重置 Token 是否有效

    用於前端在顯示重置密碼表單前，先驗證 Token 是否有效。

    Returns:
        - valid=True: Token 有效，返回關聯的 Email
        - valid=False: Token 無效或已過期
    """
    # 查找擁有此 Token 的用戶
    result = await db.execute(select(User).where(User.password_reset_token == token))
    user = result.scalar_one_or_none()

    if not user:
        return VerifyResetTokenResponse(valid=False, email=None)

    # 檢查 Token 是否過期
    if user.password_reset_expires < datetime.now(UTC):
        # 清除過期的 Token
        user.password_reset_token = None
        user.password_reset_expires = None
        await db.commit()

        return VerifyResetTokenResponse(valid=False, email=None)

    # 返回遮罩 email 避免洩露完整地址
    return VerifyResetTokenResponse(valid=True, email=mask_email(user.email))


@router.post("/reset-password", response_model=ResetPasswordResponse)
async def reset_password(request: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """
    重置密碼 - 使用重置 Token 設定新密碼

    安全設計：
    - Token 一次性使用，使用後立即清除
    - 驗證 Token 有效期
    - 使用 bcrypt 加密新密碼
    """
    # 查找擁有此 Token 的用戶
    result = await db.execute(select(User).where(User.password_reset_token == request.token))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="無效的重置鏈接")

    # 檢查 Token 是否過期
    if user.password_reset_expires < datetime.now(UTC):
        # 清除過期的 Token
        user.password_reset_token = None
        user.password_reset_expires = None
        await db.commit()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="重置鏈接已過期，請重新申請"
        )

    # 更新密碼
    user.password_hash = await get_password_hash_async(request.new_password)
    user.password_reset_token = None
    user.password_reset_expires = None

    await db.commit()

    # 使該用戶所有現有 Token 失效並斷開 WebSocket（強制所有裝置重新登入）
    await revoke_all_sessions(str(user.id))

    logger.info(f"Password reset successful for user: {mask_email(user.email)}")

    return {"message": "密碼重置成功，請使用新密碼登入"}


@router.post("/change-password", response_model=ChangePasswordResponse)
async def change_password(
    request: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    access_token_cookie: str | None = Cookie(None, alias="access_token"),
    refresh_token_cookie: str | None = Cookie(None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
):
    """
    修改密碼

    已登入用戶修改自己的密碼：
    - 驗證當前密碼
    - 檢查新密碼不能與舊密碼相同
    - 更新密碼
    - 使所有裝置的 Token 失效並斷開 WebSocket（含當前裝置，強制重新登入）
    - 發送密碼變更通知 Email

    支援 HttpOnly Cookie + Bearer Token 雙模式。
    """
    # 1. 驗證當前密碼
    if not await verify_password_async(request.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="當前密碼錯誤")

    # 2. 檢查新密碼不能與舊密碼相同
    if await verify_password_async(request.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="新密碼不能與當前密碼相同"
        )

    # 3. 更新密碼
    current_user.password_hash = await get_password_hash_async(request.new_password)
    await db.commit()

    # 4. 全裝置登出：帳號被盜時，改密碼必須能把對方的登入狀態一併趕走
    await revoke_all_sessions(str(current_user.id))

    # 5. 黑名單化當前 Token 並清除 Cookie
    #    （全局失效已涵蓋，黑名單是第二道防線：Redis 寫入失效記錄失敗時仍能擋下當前裝置）
    await _blacklist_current_tokens(credentials, access_token_cookie, refresh_token_cookie)
    clear_auth_cookies(response)

    # 6. 發送密碼變更通知 Email
    username = current_user.email.split("@")[0]
    email_sent = await EmailService.send_password_changed_email(
        to_email=current_user.email, username=username
    )

    if email_sent:
        logger.info(f"Password changed notification sent to {mask_email(current_user.email)}")
    else:
        logger.warning(
            f"Failed to send password changed notification to {mask_email(current_user.email)}"
        )

    logger.info(f"Password changed for user: {mask_email(current_user.email)}")

    return ChangePasswordResponse(message="密碼修改成功，請重新登入", tokens_invalidated=True)


@router.post("/delete-account", response_model=DeleteAccountResponse)
async def delete_account(
    request: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    access_token_cookie: str | None = Cookie(None, alias="access_token"),
    refresh_token_cookie: str | None = Cookie(None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
):
    """
    刪除帳號（軟刪除 + 30 天寬限期）

    - 驗證當前密碼
    - 標記 deleted_at 並停用帳號，寬限期內重新登入可自動復原
    - 使所有 Token 失效、斷開 WebSocket、發送通知 Email
    - 寬限期過後由背景清理任務永久刪除所有資料與照片

    已知限制：寬限期內「忘記密碼」流程會因帳號停用而不可用，
    需先重新登入復原帳號。
    """
    # 1. 驗證當前密碼
    if not await verify_password_async(request.password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="密碼錯誤")

    # 2. 防禦檢查
    if current_user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="帳號已在刪除程序中")
    if current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="管理員帳號無法自行刪除")

    # 3. 標記軟刪除並停用（先 commit，後續任一步失敗時 is_active=False 仍會擋住所有請求）
    deleted_at = datetime.now(UTC)
    current_user.deleted_at = deleted_at
    current_user.is_active = False
    await db.commit()

    # 4. 使該用戶所有現有 Token 失效並斷開 WebSocket（全裝置登出）
    await revoke_all_sessions(str(current_user.id))

    # 5. 黑名單化當前 Token 並清除 Cookie
    await _blacklist_current_tokens(credentials, access_token_cookie, refresh_token_cookie)
    clear_auth_cookies(response)

    # 6. 發送刪除通知 Email（best-effort，失敗不影響刪除流程）
    restore_deadline = deleted_at + timedelta(days=GRACE_PERIOD_DAYS)
    username = current_user.email.split("@")[0]
    email_sent = await EmailService.send_account_deleted_email(
        to_email=current_user.email, username=username, restore_deadline=restore_deadline
    )
    if not email_sent:
        logger.warning(
            f"Failed to send account deleted notification to {mask_email(current_user.email)}"
        )

    logger.info(f"Account deletion scheduled for user: {mask_email(current_user.email)}")

    return DeleteAccountResponse(
        message=f"帳號已排定刪除，{GRACE_PERIOD_DAYS} 天內重新登入可復原",
        deleted_at=deleted_at,
        restore_deadline=restore_deadline,
    )
