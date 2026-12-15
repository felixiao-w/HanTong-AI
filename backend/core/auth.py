"""Keamanan autentikasi HanTong AI: PBKDF2-HMAC-SHA256, PyJWT (HS256), & AuthRateLimiter."""

import hashlib
import hmac
import math
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, Literal, Optional, Tuple

import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.core import config
from backend.core.user_db import get_user_by_id, is_token_revoked

_HASH_ALGORITHM = "pbkdf2_sha256"
_PBKDF2_ITERATIONS = 600_000
_SALT_BYTES = 16
_JWT_ALGORITHM = "HS256"

bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Password Hashing (stdlib hashlib.pbkdf2_hmac + hmac.compare_digest)
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Menghasilkan hash PBKDF2-HMAC-SHA256 (600.000 iterasi) dengan 16-byte random salt."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"{_HASH_ALGORITHM}${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Memverifikasi password terhadap hash PBKDF2 secara aman (anti timing-attack)."""
    if not password or not stored_hash or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False

    algo, iter_str, salt_hex, digest_hex = parts
    if algo != _HASH_ALGORITHM:
        return False

    try:
        iterations = int(iter_str)
        if iterations <= 0:
            return False
        salt = bytes.fromhex(salt_hex)
        expected_digest = bytes.fromhex(digest_hex)
    except ValueError:
        return False

    computed_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(computed_digest, expected_digest)


# ---------------------------------------------------------------------------
# JWT Management (PyJWT HS256)
# ---------------------------------------------------------------------------

def create_access_token(user_id: str) -> Tuple[str, int, str, str]:
    """Membuat JWT access token pendek dan mengembalikan (token, expires_in_seconds, jti, expires_at_iso)."""
    now_dt = datetime.now(timezone.utc)
    expire_minutes = max(1, int(config.JWT_ACCESS_EXPIRE_MINUTES))
    expires_in_seconds = expire_minutes * 60
    exp_dt = now_dt + timedelta(seconds=expires_in_seconds)
    jti = str(uuid.uuid4())

    payload: Dict[str, Any] = {
        "sub": user_id,
        "jti": jti,
        "type": "access",
        "iat": int(now_dt.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    token = jwt.encode(payload, config.JWT_SECRET_KEY, algorithm=_JWT_ALGORITHM)
    if isinstance(token, bytes):
        token = token.decode("utf-8")

    return token, expires_in_seconds, jti, exp_dt.isoformat(timespec="microseconds")


def decode_access_token(token: str) -> Dict[str, Any]:
    """Mendekode dan memvalidasi JWT access token; melempar HTTP 401 jika tidak valid."""
    try:
        payload = jwt.decode(
            token,
            config.JWT_SECRET_KEY,
            algorithms=[_JWT_ALGORITHM],
            options={"require": ["sub", "jti", "exp", "iat"]},
        )
        token_type = payload.get("type")
        if token_type is not None and token_type != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Jenis token autentikasi tidak valid.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return dict(payload)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid atau telah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def decode_access_token_allow_expired(token: str) -> Optional[Dict[str, Any]]:
    """Mendekode JWT untuk proses logout aman walau access token baru kedaluwarsa (tetap cek signature)."""
    if not token:
        return None
    try:
        payload = jwt.decode(
            token,
            config.JWT_SECRET_KEY,
            algorithms=[_JWT_ALGORITHM],
            options={"verify_exp": False, "require": ["sub", "jti", "exp"]},
        )
        token_type = payload.get("type")
        if token_type is not None and token_type != "access":
            return None
        return dict(payload)
    except jwt.PyJWTError:
        return None


def hash_refresh_token(raw_token: str) -> str:
    """Menghasilkan hash SHA-256 hex untuk menyimpan refresh token secara aman di database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> Tuple[str, str, str]:
    """Membuat opaque refresh token aman dan mengembalikan (raw_token, token_hash, expires_at_iso)."""
    raw_token = secrets.token_urlsafe(48)
    token_hash = hash_refresh_token(raw_token)
    expire_days = max(1, int(config.JWT_REFRESH_EXPIRE_DAYS))
    exp_dt = datetime.now(timezone.utc) + timedelta(days=expire_days)
    return raw_token, token_hash, exp_dt.isoformat(timespec="microseconds")


def _cookie_samesite() -> Literal["lax", "strict", "none"]:
    raw = str(getattr(config, "COOKIE_SAMESITE", "lax")).strip().lower()
    if raw == "strict":
        return "strict"
    if raw == "none":
        return "none"
    return "lax"


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    """Menetapkan HttpOnly cookies untuk access token (30m) & refresh token (7d)."""
    access_max_age = max(1, int(config.JWT_ACCESS_EXPIRE_MINUTES)) * 60
    refresh_max_age = max(1, int(config.JWT_REFRESH_EXPIRE_DAYS)) * 86400
    samesite = _cookie_samesite()

    response.set_cookie(
        key=config.ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=bool(config.COOKIE_SECURE),
        samesite=samesite,
        path="/",
        max_age=access_max_age,
    )
    response.set_cookie(
        key=config.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=bool(config.COOKIE_SECURE),
        samesite=samesite,
        path="/api/v1/auth",
        max_age=refresh_max_age,
    )


def clear_auth_cookies(response: Response) -> None:
    """Menghapus kedua cookie autentikasi dengan path & atribut yang identik."""
    samesite = _cookie_samesite()
    response.delete_cookie(
        key=config.ACCESS_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=bool(config.COOKIE_SECURE),
        samesite=samesite,
    )
    response.delete_cookie(
        key=config.REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        httponly=True,
        secure=bool(config.COOKIE_SECURE),
        samesite=samesite,
    )


# ---------------------------------------------------------------------------
# FastAPI Dependencies
# ---------------------------------------------------------------------------

def get_current_token_payload(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """Mengambil & memverifikasi JWT dari header Bearer (prioritas 1) atau HttpOnly cookie."""
    raw_token = ""
    if (
        credentials is not None
        and credentials.scheme.lower() == "bearer"
        and credentials.credentials
    ):
        raw_token = credentials.credentials.strip()
    else:
        raw_token = (request.cookies.get(config.ACCESS_COOKIE_NAME) or "").strip()

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan. Silakan masuk terlebih dahulu.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(raw_token)
    jti = str(payload.get("jti", "")).strip()
    if not jti or is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi login sudah berakhir atau token telah di-logout.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    payload: Dict[str, Any] = Depends(get_current_token_payload),
) -> Dict[str, Any]:
    """Mengambil data user aktif dari app_users.db berdasarkan `sub` pada JWT."""
    user_id = str(payload.get("sub", "")).strip()
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak memuat identitas pengguna.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pengguna tidak ditemukan atau akun sudah tidak aktif.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


# ---------------------------------------------------------------------------
# In-Memory Sliding Window Auth Rate Limiter
# ---------------------------------------------------------------------------

class AuthRateLimiter:
    """Sliding-window rate limiter per IP client untuk endpoint register & login."""

    def __init__(self, max_requests: int = 15, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Menghapus seluruh riwayat hit (berguna untuk isolasi unit test)."""
        with self._lock:
            self._hits.clear()

    def check_and_consume(self, client_key: str) -> Tuple[bool, int]:
        """Mengembalikan (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                oldest = bucket[0]
                retry_after = max(1, int(math.ceil(self.window_seconds - (now - oldest))))
                return False, retry_after

            bucket.append(now)
            return True, 0


auth_rate_limiter = AuthRateLimiter(max_requests=15, window_seconds=60)
refresh_rate_limiter = AuthRateLimiter(max_requests=30, window_seconds=60)


def reset_auth_rate_limiter() -> None:
    """Mereset singleton auth_rate_limiter & refresh_rate_limiter untuk pengujian."""
    auth_rate_limiter.reset()
    refresh_rate_limiter.reset()


def enforce_refresh_rate_limit(request: Request) -> None:
    """Rate limiter ringan untuk endpoint /auth/refresh agar rotasi aman dari abuse."""
    client_ip = _extract_client_ip(request)
    allowed, retry_after = refresh_rate_limiter.check_and_consume(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Terlalu banyak permintaan pembaruan sesi dari IP ini. "
                f"Silakan coba lagi dalam {retry_after} detik."
            ),
            headers={"Retry-After": str(retry_after)},
        )


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_auth_rate_limit(request: Request) -> None:
    """Dependency FastAPI yang membatasi percobaan register/login per IP (HTTP 429)."""
    client_ip = _extract_client_ip(request)
    allowed, retry_after = auth_rate_limiter.check_and_consume(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Terlalu banyak percobaan autentikasi dari IP ini. "
                f"Silakan coba lagi dalam {retry_after} detik."
            ),
            headers={"Retry-After": str(retry_after)},
        )
