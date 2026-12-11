"""Konfigurasi terpusat aplikasi dari environment variables (.env) secara model-agnostic."""

import logging
import os
import secrets
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent

load_dotenv(BASE_DIR / ".env")

_logger = logging.getLogger("hantong.config")

_PLACEHOLDER_KEYS = {"", "your_api_key_here", "YOUR_API_KEY_HERE"}
_JWT_PLACEHOLDER_SECRETS = {
    "",
    "change-this-to-a-long-random-secret-key-min-32-chars",
    "your_jwt_secret_here",
    "YOUR_JWT_SECRET_HERE",
}

LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai").strip().lower() or "openai"
LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL: Optional[str] = os.getenv("LLM_BASE_URL", "").strip() or None

LLM_MAX_RETRIES: int = max(0, int(os.getenv("LLM_MAX_RETRIES", "3")))
LLM_RETRY_BASE_DELAY: float = max(0.2, float(os.getenv("LLM_RETRY_BASE_DELAY", "1.5")))

_raw_data_dir = os.getenv("DATA_DIR", "data").strip() or "data"
_data_dir_path = Path(_raw_data_dir)
DATA_DIR: Path = _data_dir_path if _data_dir_path.is_absolute() else (BASE_DIR / _data_dir_path)

_raw_db_path = os.getenv("DB_PATH", "backend/mandarin.db").strip() or "backend/mandarin.db"
_db_path_obj = Path(_raw_db_path)
DB_PATH: Path = _db_path_obj if _db_path_obj.is_absolute() else (BASE_DIR / _db_path_obj)

_raw_user_db_path = (
    os.getenv("USER_DB_PATH", "backend/app_users.db").strip() or "backend/app_users.db"
)
_user_db_path_obj = Path(_raw_user_db_path)
USER_DB_PATH: Path = (
    _user_db_path_obj if _user_db_path_obj.is_absolute() else (BASE_DIR / _user_db_path_obj)
)

ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").strip().lower() or "development"

_raw_jwt_secret = os.getenv("JWT_SECRET_KEY", "").strip()
if _raw_jwt_secret in _JWT_PLACEHOLDER_SECRETS or len(_raw_jwt_secret) < 16:
    if ENVIRONMENT == "production":
        raise RuntimeError(
            "JWT_SECRET_KEY wajib dikonfigurasi dengan secret acak kuat (>= 16 karakter) saat ENVIRONMENT=production."
        )
    JWT_SECRET_KEY: str = secrets.token_urlsafe(48)
    JWT_SECRET_IS_EPHEMERAL: bool = True
    _logger.warning(
        "JWT_SECRET_KEY belum diatur atau masih placeholder/terlalu pendek; "
        "menggunakan dev secret acak per-proses (token akan direset saat server restart)."
    )
else:
    JWT_SECRET_KEY = _raw_jwt_secret
    JWT_SECRET_IS_EPHEMERAL = False

try:
    JWT_EXPIRE_HOURS: int = max(1, int(os.getenv("JWT_EXPIRE_HOURS", "24").strip() or "24"))
except ValueError:
    JWT_EXPIRE_HOURS = 24

try:
    JWT_ACCESS_EXPIRE_MINUTES: int = max(
        1, int(os.getenv("JWT_ACCESS_EXPIRE_MINUTES", "30").strip() or "30")
    )
except ValueError:
    JWT_ACCESS_EXPIRE_MINUTES = 30

try:
    JWT_REFRESH_EXPIRE_DAYS: int = max(
        1, int(os.getenv("JWT_REFRESH_EXPIRE_DAYS", "7").strip() or "7")
    )
except ValueError:
    JWT_REFRESH_EXPIRE_DAYS = 7

_raw_cookie_secure = os.getenv("COOKIE_SECURE", "").strip().lower()
if _raw_cookie_secure in {"1", "true", "yes", "on"}:
    COOKIE_SECURE: bool = True
elif _raw_cookie_secure in {"0", "false", "no", "off"}:
    COOKIE_SECURE = False
else:
    COOKIE_SECURE = ENVIRONMENT == "production"

_raw_cookie_samesite = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()
COOKIE_SAMESITE: str = (
    _raw_cookie_samesite if _raw_cookie_samesite in {"lax", "strict", "none"} else "lax"
)

ACCESS_COOKIE_NAME: str = "hantong_access_token"
REFRESH_COOKIE_NAME: str = "hantong_refresh_token"

_raw_cors = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
CORS_ORIGINS: List[str] = [
    origin.strip()
    for origin in _raw_cors.split(",")
    if origin.strip() and origin.strip() != "*"
]
if not CORS_ORIGINS:
    CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def get_data_path(filename: str) -> Path:
    """Mengembalikan path absolut ke file dataset CSV di dalam DATA_DIR."""
    return DATA_DIR / filename


def is_api_key_configured() -> bool:
    """Memeriksa apakah kredensial LLM telah dikonfigurasi atau menggunakan endpoint lokal."""
    if LLM_API_KEY not in _PLACEHOLDER_KEYS:
        return True
    if LLM_PROVIDER == "openai_compatible" and LLM_BASE_URL:
        lower_url = LLM_BASE_URL.lower()
        return "localhost" in lower_url or "127.0.0.1" in lower_url
    return False
