"""Router FastAPI untuk Autentikasi: Register, Login, Me, dan Logout."""

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.auth import (
    create_access_token,
    enforce_auth_rate_limit,
    get_current_token_payload,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.core.schemas import AuthResponse, LoginRequest, RegisterRequest, UserPublic
from backend.core.user_db import (
    EmailAlreadyExistsError,
    create_user,
    get_user_by_email,
    revoke_token,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _to_user_public(user: Dict[str, Any]) -> UserPublic:
    return UserPublic(
        id=user["id"],
        name=user["name"],
        email=user["email"],
        created_at=user["created_at"],
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register_user(payload: RegisterRequest) -> AuthResponse:
    """Mendaftarkan pengguna baru dan langsung mengembalikan JWT access token."""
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

    token, expires_in, _jti, _exp_iso = create_access_token(user["id"])
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=_to_user_public(user),
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login_user(payload: LoginRequest) -> AuthResponse:
    """Memverifikasi kredensial email & password dengan error generik anti-enumerasi."""
    user = get_user_by_email(payload.email)
    if user is None or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email atau password salah.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_in, _jti, _exp_iso = create_access_token(user["id"])
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=_to_user_public(user),
    )


@router.get("/me", response_model=UserPublic)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserPublic:
    """Mengembalikan profil pengguna yang sedang terautentikasi."""
    return _to_user_public(current_user)


@router.post("/logout")
def logout_user(
    token_payload: Dict[str, Any] = Depends(get_current_token_payload),
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str]:
    """Menonaktifkan token JWT aktif dengan mencatat `jti` ke tabel `revoked_tokens`."""
    jti = str(token_payload.get("jti", ""))
    exp_ts = int(token_payload.get("exp", 0))
    exp_iso = datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat(timespec="microseconds")
    revoke_token(jti=jti, expires_at=exp_iso)
    return {"detail": "Berhasil logout."}
