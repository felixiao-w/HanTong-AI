"""Entry point FastAPI untuk HanTong AI — Smart Multi-Agent Mandarin Assistant."""

from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from backend.api import auth_router, session_router, studio_router
from backend.core.auth import get_current_user
from backend.core.config import (
    CORS_ORIGINS,
    LLM_MODEL,
    LLM_PROVIDER,
    is_api_key_configured,
)
from backend.core.db import check_db_connection, get_db_stats, init_db
from backend.core.graph import mandarin_graph
from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    classify_transient_error,
)
from backend.core.schemas import ChatRequest, ChatResponse, VALID_AGENTS
from backend.core.user_db import (
    check_user_db_connection,
    get_recent_history_for_graph,
    get_user_session,
    init_user_db,
    save_chat_turn_atomic,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inisialisasi otomatis SQLite (mandarin.db & app_users.db) saat FastAPI startup."""
    init_db()
    init_user_db()
    yield


app = FastAPI(
    title="HanTong AI",
    description=(
        "HanTong AI — Smart Multi-Agent Mandarin Assistant berbasis LangGraph StateGraph "
        "(Hybrid Supervisor Router + 6 Sub-Agents), SQLite FTS5 Precision Retrieval, "
        "Autentikasi JWT, Persistent Chat Log, dan Universal LLM Gateway."
    ),
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\]|192\.168\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(session_router)
app.include_router(studio_router)


@app.get("/api/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    """Mengembalikan status server, provider LLM aktif, dan status koneksi kedua SQLite DB."""
    db_status = check_db_connection()
    user_db_status = check_user_db_connection()
    all_connected = (
        db_status.get("status") == "connected"
        and user_db_status.get("status") == "connected"
    )
    return {
        "status": "ok" if all_connected else "degraded",
        "service": "HanTong AI",
        "subtitle": "Smart Multi-Agent Mandarin Assistant",
        "version": "0.4.0",
        "llm": {
            "provider": LLM_PROVIDER,
            "model": LLM_MODEL,
            "api_key_configured": is_api_key_configured(),
        },
        "database": db_status,
        "user_database": user_db_status,
        "agents": list(VALID_AGENTS),
    }


@app.get("/api/v1/db/stats", tags=["Database"])
def database_stats() -> Dict[str, Any]:
    """Mengembalikan row_count, source (csv/dummy_fallback), dan daftar columns aktual per tabel SQLite."""
    return get_db_stats()


@app.post("/api/v1/agent/chat", response_model=ChatResponse, tags=["Orchestrator"])
def agent_chat(
    request: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> ChatResponse:
    """Menjalankan orkestrasi LangGraph secara terproteksi dengan persistent chat log atomik."""
    user_id = current_user["id"]

    # Fail-fast: validasi kepemilikan sesi sebelum memanggil LangGraph/LLM
    if request.session_id is not None:
        existing_session = get_user_session(request.session_id, user_id)
        if existing_session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sesi percakapan tidak ditemukan.",
            )
        server_history = get_recent_history_for_graph(
            session_id=request.session_id,
            user_id=user_id,
            max_messages=10,
        )
    else:
        server_history = []

    initial_state = {
        "message": request.message,
        "session_id": request.session_id or "pending-new-session",
        "history": server_history,
        "route": [],
        "routing_mode": "python_rule",
        "agents_used": [],
        "results": {},
        "data_references": [],
        "response": "",
    }

    try:
        final_state = mandarin_graph.invoke(initial_state)
        assistant_response = str(final_state.get("response", "")).strip()
        agents_used = list(final_state.get("agents_used", []) or [])
        routing_mode = str(final_state.get("routing_mode", "python_rule") or "python_rule")
        data_references = list(final_state.get("data_references", []) or [])
    except LLMRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail=(
                "Batas kuota atau rate limit provider LLM tercapai (HTTP 429). "
                f"Silakan coba lagi beberapa saat. Detail: {exc}"
            ),
        ) from exc
    except (LLMServiceUnavailableError, LLMConfigurationError) as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Layanan LLM tidak tersedia atau belum dikonfigurasi dengan benar (HTTP 503). "
                f"Detail: {exc}"
            ),
        ) from exc
    except Exception as exc:
        transient_code = classify_transient_error(exc)
        if transient_code == 429:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit API LLM tercapai (HTTP 429). Detail: {exc}",
            ) from exc
        if transient_code == 503:
            raise HTTPException(
                status_code=503,
                detail=f"Layanan LLM sementara tidak tersedia (HTTP 503). Detail: {exc}",
            ) from exc
        raise HTTPException(
            status_code=500,
            detail=f"Terjadi kesalahan internal saat memproses orkestrasi multi-agent: {exc}",
        ) from exc

    saved = save_chat_turn_atomic(
        user_id=user_id,
        session_id=request.session_id,
        user_message=request.message,
        assistant_response=assistant_response,
        agents_used=agents_used,
        routing_mode=routing_mode,
        data_references=data_references,
    )

    return ChatResponse(
        session_id=saved["session_id"],
        session_title=saved["session_title"],
        message_id=saved["assistant_message_id"],
        response=assistant_response,
        agents_used=agents_used,
        routing_mode=routing_mode,
        data_references=data_references,
        created_at=saved["created_at"],
    )
