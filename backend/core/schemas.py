"""Kontrak skema Pydantic dan TypedDict state untuk LangGraph & FastAPI."""

import re
from typing import Any, Dict, List, Literal, Optional, Tuple, TypedDict

from pydantic import BaseModel, Field, field_validator

VALID_AGENTS: Tuple[str, ...] = (
    "hsk_quiz",
    "sentence_translator",
    "hanzi_stroke",
    "drama_recommender",
    "culinary_menu",
    "shopping_assistant",
)

_EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def _validate_and_normalize_email(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if not cleaned or len(cleaned) > 254 or not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Format email tidak valid.")
    return cleaned


# ---------------------------------------------------------------------------
# Auth Schemas
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    """Payload registrasi pengguna baru."""

    name: str = Field(..., min_length=2, max_length=80, description="Nama tampilan pengguna.")
    email: str = Field(..., description="Alamat email valid pengguna.")
    password: str = Field(..., min_length=8, max_length=128, description="Password minimal 8 karakter.")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 2 or len(cleaned) > 80:
            raise ValueError("Nama harus terdiri dari 2 hingga 80 karakter.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _validate_and_normalize_email(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Password tidak boleh hanya berisi spasi.")
        if len(v) < 8 or len(v) > 128:
            raise ValueError("Password harus terdiri dari 8 hingga 128 karakter.")
        return v


class LoginRequest(BaseModel):
    """Payload login pengguna."""

    email: str = Field(..., description="Alamat email terdaftar.")
    password: str = Field(..., min_length=1, max_length=128, description="Password pengguna.")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _validate_and_normalize_email(v)


class UserPublic(BaseModel):
    """Data publik pengguna tanpa password_hash."""

    id: str
    name: str
    email: str
    created_at: str


class AuthResponse(BaseModel):
    """Respons autentikasi berisi JWT access token dan profil user."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserPublic


# ---------------------------------------------------------------------------
# Session & Chat Log Schemas
# ---------------------------------------------------------------------------

class SessionCreateRequest(BaseModel):
    """Payload pembuatan sesi percakapan baru."""

    title: Optional[str] = Field(
        default=None,
        max_length=120,
        description="Judul opsional sesi percakapan.",
    )

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class SessionRenameRequest(BaseModel):
    """Payload pembaruan judul sesi percakapan."""

    title: str = Field(..., min_length=1, max_length=120, description="Judul baru sesi.")

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Judul sesi tidak boleh kosong.")
        return cleaned


class SessionItem(BaseModel):
    """Ringkasan metadata 1 sesi percakapan."""

    id: str
    title: str
    message_count: int = 0
    created_at: str
    updated_at: str


class SessionListResponse(BaseModel):
    """Daftar sesi percakapan milik user."""

    sessions: List[SessionItem] = Field(default_factory=list)
    total: int = 0


class ChatMessageItem(BaseModel):
    """Item riwayat pesan dalam suatu sesi."""

    id: str
    role: Literal["user", "assistant"]
    content: str
    agents_used: List[str] = Field(default_factory=list)
    routing_mode: Optional[str] = None
    data_references: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: str


class SessionMessagesResponse(BaseModel):
    """Respons detail sesi beserta seluruh pesan kronologisnya."""

    session: SessionItem
    messages: List[ChatMessageItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Orchestrator Chat & LangGraph State Schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    """Payload permintaan chat ke endpoint orkestrator multi-agent."""

    session_id: Optional[str] = Field(
        default=None,
        description="ID sesi percakapan milik user (opsional; otomatis dibuat baru jika None).",
    )
    message: str = Field(
        ...,
        min_length=1,
        description="Pesan atau pertanyaan Bahasa Indonesia / Mandarin dari pengguna.",
    )
    history: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Opsional/diabaikan: history resmi diambil dari app_users.db di sisi server.",
    )

    @field_validator("session_id")
    @classmethod
    def clean_session_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Pesan tidak boleh kosong.")
        return cleaned


class ChatResponse(BaseModel):
    """Payload respons standar dari endpoint orkestrator multi-agent."""

    session_id: str = Field(..., description="ID sesi percakapan yang aktif.")
    session_title: str = Field(..., description="Judul sesi percakapan.")
    message_id: str = Field(..., description="ID pesan asisten yang tersimpan di database.")
    response: str = Field(..., description="Jawaban akhir terintegrasi untuk pengguna.")
    agents_used: List[str] = Field(
        default_factory=list,
        description="Daftar berurutan sub-agent yang aktif mengeksekusi permintaan.",
    )
    routing_mode: Literal["python_rule", "llm_router"] = Field(
        ...,
        description="Mode routing yang dipakai Supervisor: aturan Python deterministik atau LLM router.",
    )
    data_references: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Referensi baris data SQLite yang dipakai sub-agent.",
    )
    created_at: str = Field(..., description="Timestamp ISO-8601 UTC penyimpanan pesan.")


class RouteDecision(BaseModel):
    """Skema Structured Output untuk Layer 2 Supervisor Router."""

    agents: List[str] = Field(
        ...,
        min_length=1,
        description=(
            "Daftar berurutan nama sub-agent yang harus dijalankan dari: "
            "hsk_quiz, sentence_translator, hanzi_stroke, "
            "drama_recommender, culinary_menu, shopping_assistant."
        ),
    )
    reasoning: str = Field(
        default="",
        description="Alasan singkat mengapa urutan sub-agent tersebut dipilih.",
    )


class GraphState(TypedDict):
    """State bersama yang mengalir antar node pada LangGraph StateGraph."""

    message: str
    session_id: str
    history: List[Dict[str, Any]]
    route: List[str]
    routing_mode: str
    agents_used: List[str]
    results: Dict[str, Any]
    data_references: List[Dict[str, Any]]
    response: str
