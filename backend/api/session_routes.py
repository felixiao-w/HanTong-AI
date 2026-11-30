"""Router FastAPI terproteksi untuk Manajemen Sesi & Riwayat Pesan Chat."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.core.auth import get_current_user
from backend.core.schemas import (
    ChatMessageItem,
    SessionCreateRequest,
    SessionItem,
    SessionListResponse,
    SessionMessagesResponse,
    SessionRenameRequest,
)
from backend.core.user_db import (
    create_session,
    delete_session,
    get_session_messages,
    list_user_sessions,
    rename_session,
)

router = APIRouter(prefix="/api/v1/sessions", tags=["Chat Sessions"])


def _to_session_item(session: Dict[str, Any]) -> SessionItem:
    return SessionItem(
        id=session["id"],
        title=session["title"],
        message_count=int(session.get("message_count", 0)),
        created_at=session["created_at"],
        updated_at=session["updated_at"],
    )


@router.get("", response_model=SessionListResponse)
def get_sessions(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> SessionListResponse:
    """Mengembalikan daftar sesi percakapan milik user aktif."""
    rows, total = list_user_sessions(
        user_id=current_user["id"],
        limit=limit,
        offset=offset,
    )
    return SessionListResponse(
        sessions=[_to_session_item(row) for row in rows],
        total=total,
    )


@router.post("", response_model=SessionItem, status_code=status.HTTP_201_CREATED)
def create_new_session(
    payload: SessionCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> SessionItem:
    """Membuat sesi percakapan baru milik user aktif."""
    created = create_session(user_id=current_user["id"], title=payload.title)
    return _to_session_item(created)


@router.patch("/{session_id}", response_model=SessionItem)
def update_session_title(
    session_id: str,
    payload: SessionRenameRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> SessionItem:
    """Mengganti judul sesi percakapan (HTTP 404 jika tidak ditemukan / bukan milik user)."""
    updated = rename_session(
        session_id=session_id,
        user_id=current_user["id"],
        new_title=payload.title,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sesi percakapan tidak ditemukan.",
        )
    return _to_session_item(updated)


@router.delete("/{session_id}")
def remove_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, str]:
    """Menghapus sesi percakapan beserta seluruh pesannya (anti-IDOR 404)."""
    deleted = delete_session(session_id=session_id, user_id=current_user["id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sesi percakapan tidak ditemukan.",
        )
    return {"detail": "Sesi percakapan berhasil dihapus."}


@router.get("/{session_id}/messages", response_model=SessionMessagesResponse)
def get_messages_for_session(
    session_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> SessionMessagesResponse:
    """Mengambil riwayat pesan kronologis dalam suatu sesi milik user (anti-IDOR 404)."""
    result = get_session_messages(
        session_id=session_id,
        user_id=current_user["id"],
        limit=limit,
        offset=offset,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sesi percakapan tidak ditemukan.",
        )

    session, messages = result
    return SessionMessagesResponse(
        session=_to_session_item(session),
        messages=[ChatMessageItem(**msg) for msg in messages],
    )
