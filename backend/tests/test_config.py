"""設定檢查測試：正式環境的不安全設定必須在啟動時就被擋下"""

import pytest

from app.core.config import Settings

PROD_SECRET = "a" * 64


def _settings(**overrides) -> Settings:
    # _env_file=None：不讀開發用的 .env，只測這裡給的值
    return Settings(_env_file=None, **overrides)


def test_cookie_secure_defaults_to_false_outside_production():
    assert _settings(ENVIRONMENT="development").COOKIE_SECURE is False


def test_cookie_secure_defaults_to_true_in_production():
    """照 .env.example 部署（沒有特別設定 COOKIE_SECURE）時 Cookie 也要帶 Secure"""
    assert _settings(ENVIRONMENT="production", SECRET_KEY=PROD_SECRET).COOKIE_SECURE is True


def test_production_refuses_insecure_cookies():
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        _settings(ENVIRONMENT="production", SECRET_KEY=PROD_SECRET, COOKIE_SECURE=False)


def test_explicit_cookie_secure_is_kept_in_development():
    assert _settings(ENVIRONMENT="development", COOKIE_SECURE=True).COOKIE_SECURE is True


def test_production_refuses_default_secret_key():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        _settings(ENVIRONMENT="production", SECRET_KEY="dev-secret-key-" + "x" * 40)
