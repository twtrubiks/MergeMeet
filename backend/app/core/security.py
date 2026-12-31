"""安全相關工具：JWT 認證、密碼加密"""

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from jwt.exceptions import PyJWTError

from app.core.config import settings


def _pre_hash_password(password: str) -> str:
    """
    對密碼進行預處理（SHA256），避免 bcrypt 的 72 bytes 限制

    Args:
        password: 原始密碼

    Returns:
        SHA256 哈希後的十六進制字串

    Raises:
        ValueError: 密碼長度超過限制
    """
    # 防止 DoS 攻擊：限制密碼最大長度
    MAX_PASSWORD_LENGTH = 128
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"密碼長度不能超過 {MAX_PASSWORD_LENGTH} 字元")

    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    驗證密碼

    Args:
        plain_password: 明文密碼
        hashed_password: bcrypt 加密後的密碼

    Returns:
        密碼是否正確
    """
    # 先對密碼進行 SHA256 預處理，再用 bcrypt 驗證
    # 超過長度上限的密碼不可能是有效密碼（預處理拋 ValueError），視為驗證失敗而非 500
    try:
        pre_hashed = _pre_hash_password(plain_password)
        return bcrypt.checkpw(pre_hashed.encode("utf-8"), hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def get_password_hash(password: str) -> str:
    """
    將密碼加密

    Args:
        password: 明文密碼

    Returns:
        bcrypt 加密後的密碼
    """
    # 先對密碼進行 SHA256 預處理，避免 bcrypt 的 72 bytes 限制
    pre_hashed = _pre_hash_password(password)
    return bcrypt.hashpw(pre_hashed.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# bcrypt 是刻意設計成耗時的同步運算（驗證一次約 0.25 秒），直接在 async 端點呼叫
# 會卡住 event loop，期間所有其他請求與 WebSocket 訊息都得等。API 端點一律用這兩個版本。


async def verify_password_async(plain_password: str, hashed_password: str) -> bool:
    """在執行緒中驗證密碼（見 verify_password）"""
    return await asyncio.to_thread(verify_password, plain_password, hashed_password)


async def get_password_hash_async(password: str) -> str:
    """在執行緒中加密密碼（見 get_password_hash）"""
    return await asyncio.to_thread(get_password_hash, password)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    建立 JWT Access Token

    Args:
        data: 要編碼的資料（通常包含 sub: user_id）
        expires_delta: 過期時間（預設從設定檔讀取）

    Returns:
        JWT Token 字串
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    # iat / iat_ms (issued at) 用於 Token 全局失效檢查（密碼重置後）
    # jti 確保同一秒內簽發的 Token 字串不同，避免黑名單誤封新 Token
    to_encode.update({"exp": expire, "type": "access", "jti": uuid.uuid4().hex, **_issued_at()})

    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    return encoded_jwt


def _issued_at() -> dict:
    """簽發時間的 claims

    iat 依 JWT 慣例為秒；iat_ms 是同一時刻的毫秒值，供全局失效比對。
    只有秒的話，撤銷登入狀態的同一秒內簽發的 Token 無法判斷先後。
    """
    now = datetime.now(UTC).timestamp()
    return {"iat": int(now), "iat_ms": int(now * 1000)}


def create_refresh_token(data: dict) -> str:
    """
    建立 JWT Refresh Token

    Args:
        data: 要編碼的資料（通常包含 sub: user_id）

    Returns:
        JWT Refresh Token 字串
    """
    to_encode = data.copy()
    expire = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    # iat / iat_ms (issued at) 用於 Token 全局失效檢查（密碼重置後）
    # jti 確保同一秒內輪換出的新 Token 與舊 Token 不同，否則舊 Token 進黑名單會連新 Token 一起封掉
    to_encode.update({"exp": expire, "type": "refresh", "jti": uuid.uuid4().hex, **_issued_at()})

    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    return encoded_jwt


def decode_token(token: str) -> dict | None:
    """
    解碼 JWT Token

    Args:
        token: JWT Token 字串

    Returns:
        解碼後的資料，若失敗則返回 None
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except PyJWTError:
        return None
