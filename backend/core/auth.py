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
from typing import Any, Deque, Dict, Optional, Tuple

import jwt
from fastapi import Depends, HTTPException, Request, status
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
    """Membuat JWT access token dan mengembalikan (token, expires_in_seconds, jti, expires_at_iso)."""
    now_dt = datetime.now(timezone.utc)
    expire_hours = max(1, int(config.JWT_EXPIRE_HOURS))
    expires_in_seconds = expire_hours * 3600
    exp_dt = now_dt + timedelta(seconds=expires_in_seconds)
    jti = str(uuid.uuid4())

    payload: Dict[str, Any] = {
        "sub": user_id,
        "jti": jti,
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
        return dict(payload)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid atau telah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ---------------------------------------------------------------------------
# FastAPI Dependencies
# ---------------------------------------------------------------------------

def get_current_token_payload(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """Mengambil & memverifikasi Bearer token termasuk status revocation."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan. Sertakan header Authorization: Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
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


def reset_auth_rate_limiter() -> None:
    """Mereset singleton auth_rate_limiter untuk pengujian."""
    auth_rate_limiter.reset()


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
