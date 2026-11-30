"""Manajemen SQLite persisten terpisah (app_users.db) untuk Autentikasi & Riwayat Chat."""

import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.core import config

DEFAULT_SESSION_TITLE = "Percakapan Baru"
DEMO_USER_NAME = "Demo HanTong"
DEMO_USER_EMAIL = "demo@hantong.ai"
DEMO_USER_PASSWORD = "hantong123"


class EmailAlreadyExistsError(ValueError):
    """Muncul saat mencoba mendaftarkan email yang sudah tersimpan di database."""


def _utc_now(offset_microseconds: int = 0) -> str:
    """Mengembalikan timestamp ISO-8601 UTC presisi mikrodetik yang konsisten."""
    dt = datetime.now(timezone.utc) + timedelta(microseconds=offset_microseconds)
    return dt.isoformat(timespec="microseconds")


def normalize_email(email: str) -> str:
    """Menormalisasi email menjadi strip + lowercase."""
    return (email or "").strip().lower()


def generate_session_title(message: str, max_len: int = 50) -> str:
    """Membuat judul sesi ringkas dari potongan pesan awal (0 panggilan LLM)."""
    cleaned = re.sub(r"\s+", " ", (message or "")).strip()
    if not cleaned:
        return DEFAULT_SESSION_TITLE
    if len(cleaned) <= max_len:
        return cleaned

    cutoff = max(1, max_len - 3)
    sliced = cleaned[:cutoff]
    if " " in sliced:
        word_bound = sliced.rsplit(" ", 1)[0].strip()
        if len(word_bound) >= max(8, cutoff // 2):
            sliced = word_bound
    return sliced.rstrip(".,;:!? ") + "..."


def _connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Membuka koneksi sqlite3 ke app_users.db dengan WAL, timeout 15s, dan FK aktif."""
    target = db_path or config.USER_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_user_db(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Membuat 4 tabel relasional (users, revoked_tokens, chat_sessions, chat_messages) & indeks."""
    target = db_path or config.USER_DB_PATH
    conn = _connect(target)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS revoked_tokens (
                    jti TEXT PRIMARY KEY,
                    expires_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL DEFAULT 'Percakapan Baru',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_sessions_user_updated
                ON chat_sessions(user_id, updated_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    agents_used TEXT NOT NULL DEFAULT '[]',
                    routing_mode TEXT,
                    data_references TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_session_created
                ON chat_messages(session_id, created_at ASC)
                """
            )
            conn.execute(
                "DELETE FROM revoked_tokens WHERE expires_at <= ?",
                (_utc_now(),),
            )

            demo_exists = conn.execute(
                "SELECT 1 FROM users WHERE email = ? LIMIT 1",
                (DEMO_USER_EMAIL,),
            ).fetchone()
            if demo_exists is None:
                from backend.core.auth import hash_password

                now_demo = _utc_now()
                conn.execute(
                    """
                    INSERT OR IGNORE INTO users (
                        id, name, email, password_hash, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        DEMO_USER_NAME,
                        DEMO_USER_EMAIL,
                        hash_password(DEMO_USER_PASSWORD),
                        now_demo,
                        now_demo,
                    ),
                )
    finally:
        conn.close()

    return {"status": "ok", "db_path": str(target)}


def ensure_user_db_initialized(db_path: Optional[Path] = None) -> None:
    """Memastikan seluruh 4 tabel di app_users.db tersedia sebelum query."""
    target = db_path or config.USER_DB_PATH
    if not target.exists():
        init_user_db(target)
        return

    conn = _connect(target)
    try:
        existing = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    finally:
        conn.close()

    required = {"users", "revoked_tokens", "chat_sessions", "chat_messages"}
    if not required.issubset(existing):
        init_user_db(target)


def check_user_db_connection(db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Memeriksa kesehatan koneksi ke SQLite app_users.db."""
    target = db_path or config.USER_DB_PATH
    try:
        ensure_user_db_initialized(target)
        conn = _connect(target)
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
        return {"status": "connected", "path": str(target)}
    except Exception as exc:  # pragma: no cover - defensive health report
        return {"status": "error", "path": str(target), "detail": str(exc)}


# ---------------------------------------------------------------------------
# User CRUD
# ---------------------------------------------------------------------------

def create_user(
    name: str,
    email: str,
    password_hash: str,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menyimpan user baru ke tabel `users` dan melempar EmailAlreadyExistsError jika duplikat."""
    ensure_user_db_initialized(db_path)
    user_id = str(uuid.uuid4())
    clean_name = name.strip()
    norm_email = normalize_email(email)
    now = _utc_now()

    conn = _connect(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, clean_name, norm_email, password_hash, now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise EmailAlreadyExistsError("Email sudah terdaftar.") from exc
    finally:
        conn.close()

    return {
        "id": user_id,
        "name": clean_name,
        "email": norm_email,
        "created_at": now,
        "updated_at": now,
    }


def get_user_by_email(
    email: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Mengambil data user lengkap (termasuk password_hash) berdasarkan email ternormalisasi."""
    ensure_user_db_initialized(db_path)
    norm_email = normalize_email(email)
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT id, name, email, password_hash, created_at, updated_at
            FROM users
            WHERE email = ?
            """,
            (norm_email,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(
    user_id: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Mengambil data publik user (tanpa password_hash) berdasarkan user_id."""
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT id, name, email, created_at, updated_at
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Token Revocation
# ---------------------------------------------------------------------------

def cleanup_expired_revoked_tokens(db_path: Optional[Path] = None) -> int:
    """Menghapus token kedaluwarsa dari tabel `revoked_tokens`."""
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM revoked_tokens WHERE expires_at <= ?",
                (_utc_now(),),
            )
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def revoke_token(
    jti: str,
    expires_at: str,
    db_path: Optional[Path] = None,
) -> None:
    """Menandai `jti` JWT sebagai revoked saat logout dan membersihkan token kedaluwarsa."""
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        with conn:
            conn.execute(
                "DELETE FROM revoked_tokens WHERE expires_at <= ?",
                (_utc_now(),),
            )
            conn.execute(
                """
                INSERT INTO revoked_tokens (jti, expires_at)
                VALUES (?, ?)
                ON CONFLICT(jti) DO UPDATE SET expires_at = excluded.expires_at
                """,
                (jti, expires_at),
            )
    finally:
        conn.close()


def is_token_revoked(
    jti: str,
    db_path: Optional[Path] = None,
) -> bool:
    """Memeriksa apakah `jti` token sudah masuk daftar revoked."""
    if not jti:
        return True
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM revoked_tokens WHERE jti = ? LIMIT 1",
            (jti,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Chat Sessions (Anti-IDOR: seluruh query terikat `AND user_id = ?`)
# ---------------------------------------------------------------------------

def list_user_sessions(
    user_id: str,
    limit: int = 30,
    offset: int = 0,
    db_path: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Mengembalikan daftar sesi milik user beserta `message_count` dan total sesi."""
    ensure_user_db_initialized(db_path)
    safe_limit = max(1, min(int(limit), 100))
    safe_offset = max(0, int(offset))

    conn = _connect(db_path)
    try:
        total_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chat_sessions WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        total = int(total_row["cnt"]) if total_row else 0

        rows = conn.execute(
            """
            SELECT
                s.id,
                s.title,
                s.created_at,
                s.updated_at,
                COUNT(m.id) AS message_count
            FROM chat_sessions AS s
            LEFT JOIN chat_messages AS m
                ON m.session_id = s.id AND m.user_id = s.user_id
            WHERE s.user_id = ?
            GROUP BY s.id, s.title, s.created_at, s.updated_at
            ORDER BY s.updated_at DESC, s.rowid DESC
            LIMIT ? OFFSET ?
            """,
            (user_id, safe_limit, safe_offset),
        ).fetchall()

        sessions = [
            {
                "id": row["id"],
                "title": row["title"],
                "message_count": int(row["message_count"] or 0),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]
        return sessions, total
    finally:
        conn.close()


def create_session(
    user_id: str,
    title: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Membuat sesi percakapan baru untuk user."""
    ensure_user_db_initialized(db_path)
    session_id = str(uuid.uuid4())
    clean_title = (title or "").strip() or DEFAULT_SESSION_TITLE
    now = _utc_now()

    conn = _connect(db_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO chat_sessions (id, user_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, user_id, clean_title[:120], now, now),
            )
    finally:
        conn.close()

    return {
        "id": session_id,
        "title": clean_title[:120],
        "message_count": 0,
        "created_at": now,
        "updated_at": now,
    }


def get_user_session(
    session_id: str,
    user_id: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Mengambil 1 sesi milik user (anti-IDOR: None jika tidak ada atau milik user lain)."""
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT
                s.id,
                s.user_id,
                s.title,
                s.created_at,
                s.updated_at,
                COUNT(m.id) AS message_count
            FROM chat_sessions AS s
            LEFT JOIN chat_messages AS m
                ON m.session_id = s.id AND m.user_id = s.user_id
            WHERE s.id = ? AND s.user_id = ?
            GROUP BY s.id, s.user_id, s.title, s.created_at, s.updated_at
            """,
            (session_id, user_id),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "title": row["title"],
            "message_count": int(row["message_count"] or 0),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def rename_session(
    session_id: str,
    user_id: str,
    new_title: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Mengubah judul sesi milik user; mengembalikan None jika sesi bukan milik user."""
    ensure_user_db_initialized(db_path)
    clean_title = new_title.strip()[:120]
    now = _utc_now()

    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                """
                UPDATE chat_sessions
                SET title = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (clean_title, now, session_id, user_id),
            )
            if cur.rowcount == 0:
                return None
    finally:
        conn.close()

    return get_user_session(session_id, user_id, db_path=db_path)


def delete_session(
    session_id: str,
    user_id: str,
    db_path: Optional[Path] = None,
) -> bool:
    """Menghapus sesi milik user beserta pesan terkait (ON DELETE CASCADE)."""
    ensure_user_db_initialized(db_path)
    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM chat_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            )
            return int(cur.rowcount or 0) > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Chat Messages & Atomic Persistence
# ---------------------------------------------------------------------------

def _safe_json_loads(raw_text: Any) -> List[Any]:
    if isinstance(raw_text, list):
        return raw_text
    if not raw_text:
        return []
    try:
        parsed = json.loads(str(raw_text))
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def get_session_messages(
    session_id: str,
    user_id: str,
    limit: int = 100,
    offset: int = 0,
    db_path: Optional[Path] = None,
) -> Optional[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    """Mengambil metadata sesi + daftar pesan kronologis milik user (None jika bukan milik user)."""
    session = get_user_session(session_id, user_id, db_path=db_path)
    if session is None:
        return None

    safe_limit = max(1, min(int(limit), 500))
    safe_offset = max(0, int(offset))

    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                id,
                role,
                content,
                agents_used,
                routing_mode,
                data_references,
                created_at
            FROM chat_messages
            WHERE session_id = ? AND user_id = ?
            ORDER BY created_at ASC, rowid ASC
            LIMIT ? OFFSET ?
            """,
            (session_id, user_id, safe_limit, safe_offset),
        ).fetchall()

        messages = [
            {
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "agents_used": _safe_json_loads(row["agents_used"]),
                "routing_mode": row["routing_mode"],
                "data_references": _safe_json_loads(row["data_references"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
        return session, messages
    finally:
        conn.close()


def get_recent_history_for_graph(
    session_id: str,
    user_id: str,
    max_messages: int = 10,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Mengambil maksimal `max_messages` pesan terakhir dalam urutan kronologis ASC untuk LangGraph."""
    ensure_user_db_initialized(db_path)
    safe_max = max(1, min(int(max_messages), 50))
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT role, content
            FROM chat_messages
            WHERE session_id = ? AND user_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (session_id, user_id, safe_max),
        ).fetchall()
        chronological = list(reversed(rows))
        return [{"role": row["role"], "content": row["content"]} for row in chronological]
    finally:
        conn.close()


def save_chat_turn_atomic(
    user_id: str,
    session_id: Optional[str],
    user_message: str,
    assistant_response: str,
    agents_used: List[str],
    routing_mode: str,
    data_references: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menyimpan sesi (jika baru/auto-title) + pasangan pesan user & assistant dalam 1 transaksi atomik."""
    ensure_user_db_initialized(db_path)
    user_ts = _utc_now(offset_microseconds=0)
    assistant_ts = _utc_now(offset_microseconds=1)
    auto_title = generate_session_title(user_message)

    conn = _connect(db_path)
    try:
        with conn:
            if session_id is None:
                active_session_id = str(uuid.uuid4())
                active_title = auto_title
                conn.execute(
                    """
                    INSERT INTO chat_sessions (id, user_id, title, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (active_session_id, user_id, active_title, user_ts, assistant_ts),
                )
            else:
                sess_row = conn.execute(
                    """
                    SELECT id, title
                    FROM chat_sessions
                    WHERE id = ? AND user_id = ?
                    """,
                    (session_id, user_id),
                ).fetchone()
                if not sess_row:
                    raise PermissionError("Sesi percakapan tidak ditemukan atau bukan milik pengguna.")

                active_session_id = str(sess_row["id"])
                active_title = str(sess_row["title"])

                msg_count_row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM chat_messages
                    WHERE session_id = ? AND user_id = ?
                    """,
                    (active_session_id, user_id),
                ).fetchone()
                msg_count = int(msg_count_row["cnt"]) if msg_count_row else 0

                if msg_count == 0 and active_title == DEFAULT_SESSION_TITLE:
                    active_title = auto_title

                conn.execute(
                    """
                    UPDATE chat_sessions
                    SET title = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (active_title, assistant_ts, active_session_id, user_id),
                )

            user_msg_id = str(uuid.uuid4())
            assistant_msg_id = str(uuid.uuid4())
            agents_json = json.dumps(list(agents_used or []), ensure_ascii=False)
            refs_json = json.dumps(list(data_references or []), ensure_ascii=False)

            conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, user_id, role, content,
                    agents_used, routing_mode, data_references, created_at
                )
                VALUES (?, ?, ?, 'user', ?, '[]', NULL, '[]', ?)
                """,
                (user_msg_id, active_session_id, user_id, user_message, user_ts),
            )
            conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, user_id, role, content,
                    agents_used, routing_mode, data_references, created_at
                )
                VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?)
                """,
                (
                    assistant_msg_id,
                    active_session_id,
                    user_id,
                    assistant_response,
                    agents_json,
                    routing_mode,
                    refs_json,
                    assistant_ts,
                ),
            )
    finally:
        conn.close()

    return {
        "session_id": active_session_id,
        "session_title": active_title,
        "assistant_message_id": assistant_msg_id,
        "created_at": assistant_ts,
    }
