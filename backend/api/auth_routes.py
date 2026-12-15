"""Router FastAPI untuk Autentikasi: Register, Login, Refresh Rotation, Me, dan Logout."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from backend.core import config
from backend.core.auth import (
    bearer_scheme,
    clear_auth_cookies,
    create_access_token,
    decode_access_token_allow_expired,
    enforce_auth_rate_limit,
    enforce_refresh_rate_limit,
    generate_refresh_token,
    get_current_user,
    hash_password,
    hash_refresh_token,
    set_auth_cookies,
    verify_password,
)
from backend.core.schemas import AuthResponse, LoginRequest, RegisterRequest, UserPublic
from backend.core.user_db import (
    EmailAlreadyExistsError,
    cleanup_expired_refresh_tokens,
    create_user,
    get_refresh_token,
    get_user_by_email,
    get_user_by_id,
    revoke_refresh_family,
    revoke_refresh_token,
    revoke_token,
    store_refresh_token,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class RefreshTokenRequest(BaseModel):
    """Body opsional untuk pengujian atau klien non-browser yang mengirim refresh token."""

    refresh_token: Optional[str] = None


def _to_user_public(user: Dict[str, Any]) -> UserPublic:
    return UserPublic(
        id=user["id"],
        name=user["name"],
        email=user["email"],
        created_at=user["created_at"],
    )


def _issue_auth_session(
    response: Response,
    user: Dict[str, Any],
    family_id: Optional[str] = None,
) -> AuthResponse:
    """Menerbitkan pasangan access token + refresh token, menyimpan hash, dan menyetel HttpOnly cookies."""
    token, expires_in, _jti, _exp_iso = create_access_token(user["id"])
    raw_refresh, refresh_hash, refresh_exp_iso = generate_refresh_token()
    active_family = family_id or str(uuid.uuid4())
    store_refresh_token(
        token_hash=refresh_hash,
        family_id=active_family,
        user_id=user["id"],
        expires_at=refresh_exp_iso,
    )
    set_auth_cookies(response, token, raw_refresh)
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=_to_user_public(user),
    )


def _unauthorized_clear_cookies(detail: str) -> JSONResponse:
    err_resp = JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": detail},
        headers={"WWW-Authenticate": "Bearer"},
    )
    clear_auth_cookies(err_resp)
    return err_resp


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register_user(payload: RegisterRequest, response: Response) -> AuthResponse:
    """Mendaftarkan pengguna baru, menyetel HttpOnly cookies, dan mengembalikan AuthResponse."""
    pw_hash = hash_password(payload.password)
    try:
        user = create_user(
            name=payload.name,
            email=payload.email,
            password_hash=pw_hash,
        )
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email sudah terdaftar.",
        ) from exc

    return _issue_auth_session(response, user)


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login_user(payload: LoginRequest, response: Response) -> AuthResponse:
    """Memverifikasi kredensial email & password, menyetel HttpOnly cookies + refresh family baru."""
    user = get_user_by_email(payload.email)
    if user is None or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password salah.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return _issue_auth_session(response, user)


@router.post(
    "/refresh",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_refresh_rate_limit)],
)
def refresh_auth_tokens(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = Body(default=None),
) -> Any:
    """Memutar refresh token dalam family_id yang sama dengan deteksi reuse attack."""
    cleanup_expired_refresh_tokens()

    raw_refresh = (
        request.cookies.get(config.REFRESH_COOKIE_NAME)
        or (payload.refresh_token if payload else "")
        or ""
    ).strip()
    if not raw_refresh:
        return _unauthorized_clear_cookies(
            "Sesi refresh tidak ditemukan. Silakan masuk kembali."
        )

    token_hash = hash_refresh_token(raw_refresh)
    record = get_refresh_token(token_hash)
    if record is None:
        return _unauthorized_clear_cookies(
            "Sesi refresh tidak valid. Silakan masuk kembali."
        )

    if record.get("revoked_at") is not None:
        revoke_refresh_family(record["family_id"])
        return _unauthorized_clear_cookies(
            "Sesi dicabut demi keamanan. Silakan login ulang."
        )

    try:
        exp_dt = datetime.fromisoformat(str(record["expires_at"]))
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
    except ValueError:
        revoke_refresh_token(token_hash)
        return _unauthorized_clear_cookies(
            "Sesi refresh tidak valid. Silakan masuk kembali."
        )

    if exp_dt <= datetime.now(timezone.utc):
        revoke_refresh_token(token_hash)
        return _unauthorized_clear_cookies(
            "Sesi refresh telah kedaluwarsa. Silakan login ulang."
        )

    user = get_user_by_id(record["user_id"])
    if user is None:
        revoke_refresh_family(record["family_id"])
        return _unauthorized_clear_cookies(
            "Pengguna tidak ditemukan. Silakan masuk kembali."
        )

    revoke_refresh_token(token_hash)
    return _issue_auth_session(response, user, family_id=record["family_id"])


@router.get("/me", response_model=UserPublic)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserPublic:
    """Mengembalikan profil pengguna yang sedang terautentikasi."""
    return _to_user_public(current_user)


@router.post("/logout")
def logout_user(
    request: Request,
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, str]:
    """Menonaktifkan access JWT, mencabut keluarga refresh token, dan menghapus HttpOnly cookies."""
    access_candidates = []
    if (
        credentials is not None
        and credentials.scheme.lower() == "bearer"
        and credentials.credentials
    ):
        access_candidates.append(credentials.credentials.strip())
    cookie_access = (request.cookies.get(config.ACCESS_COOKIE_NAME) or "").strip()
    if cookie_access and cookie_access not in access_candidates:
        access_candidates.append(cookie_access)

    for raw_access in access_candidates:
        token_payload = decode_access_token_allow_expired(raw_access)
        if not token_payload:
            continue
        jti = str(token_payload.get("jti", "")).strip()
        if not jti:
            continue
        exp_ts = int(token_payload.get("exp", 0))
        exp_iso = datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat(
            timespec="microseconds"
        )
        revoke_token(jti=jti, expires_at=exp_iso)

    raw_refresh = (request.cookies.get(config.REFRESH_COOKIE_NAME) or "").strip()
    if raw_refresh:
        refresh_hash = hash_refresh_token(raw_refresh)
        record = get_refresh_token(refresh_hash)
        if record is not None:
            revoke_refresh_family(record["family_id"])
        else:
            revoke_refresh_token(refresh_hash)

    clear_auth_cookies(response)
    return {"detail": "Berhasil logout."}
