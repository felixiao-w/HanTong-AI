"""Orkestrasi Multi-Agent LangGraph StateGraph: Hybrid Supervisor -> 6 Sub-Agents -> Finish."""

import re
from typing import Any, Callable, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.agents.culinary_menu import run as run_culinary_menu
from backend.agents.drama_recommender import run as run_drama_recommender
from backend.agents.hanzi_stroke import run as run_hanzi_stroke
from backend.agents.hsk_quiz import run as run_hsk_quiz
from backend.agents.sentence_translator import run as run_sentence_translator
from backend.agents.shopping_assistant import run as run_shopping_assistant
from backend.core.guardrail import check_domain_scope
from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    _merge_data_references,
    extract_text_content,
    get_llm,
    invoke_with_retry,
)
from backend.core.schemas import GraphState, RouteDecision, VALID_AGENTS

AGENT_KEYWORD_PATTERNS: Dict[str, re.Pattern[str]] = {
    "hsk_quiz": re.compile(
        r"\b(hsk|kuis|quiz|flashcard|kosakata|vocab|vocabulary|ujian mandarin|soal hsk|hafalan kata)\b",
        re.IGNORECASE,
    ),
    "sentence_translator": re.compile(
        r"\b(terjemah\w*|translate|artikan|arti kalimat|contoh kalimat|cara bilang|cara mengatakan|cara memesan|kalimat\s+\w*pesan|kalimat mandarin|bahasa mandarinnya|tata bahasa|grammar)\b",
        re.IGNORECASE,
    ),
    "hanzi_stroke": re.compile(
        r"\b(goresan|stroke|radikal|radical|bushou|bedah hanzi|bedah karakter|cara menulis|urutan tulis|urutan goresan|komponen hanzi|jumlah goresan|mnemonik|hanzi-?nya)\b",
        re.IGNORECASE,
    ),
    "drama_recommender": re.compile(
        r"\b(drama|c-?drama|film|movie|serial|tontonan|nonton|aktor|aktris|sinopsis|xianxia|wuxia)\b",
        re.IGNORECASE,
    ),
    "culinary_menu": re.compile(
        r"\b(kuliner|makanan|masakan|menu|hidangan|restoran|resep|pedas|sichuan|dimsum|hotpot|tofu|tahu|bebek peking|mi sapi|lapar)\b",
        re.IGNORECASE,
    ),
    "shopping_assistant": re.compile(
        r"\b(belanja|shopping|produk|taobao|1688|tmall|jd\.com|e-?commerce|harga|tawar|menawar|diskon|stok|ongkir|beli|penjual|seller|toko online)\b",
        re.IGNORECASE,
    ),
}

_ROUTER_SYSTEM_PROMPT = """
Kamu adalah **Supervisor Hybrid Router** untuk platform **HanTong AI** (Smart Multi-Agent Mandarin Assistant).
Tugasmu adalah menentukan urutan sub-agent yang paling tepat untuk menjawab permintaan pengguna.

Daftar sub-agent yang tersedia (gunakan nama ID persis seperti berikut):
1. `hsk_quiz`: Kuis kosakata HSK, flashcard, hafalan kata, level HSK 1-6.
2. `sentence_translator`: Terjemahan Bahasa Indonesia <-> Mandarin, contoh kalimat, cara memesan/berbicara, tata bahasa.
3. `hanzi_stroke`: Bedah karakter Hanzi, radikal (bushou), jumlah goresan (strokes), urutan tulis, mnemonik.
4. `drama_recommender`: Rekomendasi drama atau film Tiongkok (C-Drama / C-Movie) dan pembelajaran lewat tontonan.
5. `culinary_menu`: Rekomendasi kuliner khas Tiongkok, menu restoran, bahan masakan, rasa pedas/daerah, catatan halal.
6. `shopping_assistant`: Pencarian produk e-commerce Tiongkok (Taobao, 1688, Tmall, JD), harga, tips menawar & bertanya ke penjual.

Aturan pemilihan:
- Pilih 1 hingga 4 sub-agent dalam urutan logis pengerjaan.
- Contoh: "Rekomendasikan makanan pedas khas Sichuan, bedah goresan Hanzi-nya, lalu beri contoh kalimat memesan" -> `["culinary_menu", "hanzi_stroke", "sentence_translator"]`.
- Contoh: "Cari headset bluetooth di Taobao lalu terjemahkan kalimat menanyakan stok" -> `["shopping_assistant", "sentence_translator"]`.
- Hanya pilih sub-agent yang benar-benar relevan.
""".strip()

_FINISH_SYNTHESIS_PROMPT = """
Kamu adalah **Koordinator Akhir (Finish Node)** untuk HanTong AI (Smart Multi-Agent Mandarin Assistant).
Gabungkan hasil dari beberapa sub-agent spesialis di bawah ini menjadi **satu jawaban terpadu yang rapi, koheren, dan ramah**.

Aturan penyusunan:
1. Pertahankan urutan alur sesuai permintaan pengguna tanpa membuang fakta penting dari database SQLite.
2. Pastikan setiap istilah/kalimat Mandarin penting menampilkan **Aksara Mandarin (Hanzi)**, **Pinyin bernada**, dan **Arti Bahasa Indonesia**.
3. Gunakan format Markdown yang bersih (subjudul ringkas per bagian atau poin berurutan).
4. Jangan mengarang fakta baru di luar output sub-agent; rangkai agar terasa seperti satu asisten yang utuh.
""".strip()


def find_matching_agents_by_rules(message: str) -> List[str]:
    """Mengembalikan daftar sub-agent yang cocok dengan aturan regex Layer 1."""
    text = (message or "").strip()
    if not text:
        return []
    return [agent for agent, pattern in AGENT_KEYWORD_PATTERNS.items() if pattern.search(text)]


def detect_single_agent_by_rules(message: str) -> Optional[str]:
    """Layer 1 Deterministik: kembalikan nama agent hanya jika tepat 1 bidang cocok."""
    matched = find_matching_agents_by_rules(message)
    if len(matched) == 1:
        return matched[0]
    return None


def _sanitize_route(agents: List[str], fallback_hints: Optional[List[str]] = None) -> List[str]:
    """Memvalidasi dan menghapus duplikasi daftar rute sub-agent."""
    cleaned: List[str] = []
    seen = set()
    for agent in agents:
        norm = str(agent).strip().lower()
        if norm in VALID_AGENTS and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
        if len(cleaned) >= 4:
            break

    if cleaned:
        return cleaned

    if fallback_hints:
        hinted = [a for a in fallback_hints if a in VALID_AGENTS]
        if hinted:
            return hinted[:4]

    return ["sentence_translator"]


def route_with_llm(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    matched_hints: Optional[List[str]] = None,
) -> List[str]:
    """Layer 2 LLM Router: menentukan urutan sub-agent via Pydantic Structured Output."""
    history_preview = ""
    if history:
        recent = history[-4:]
        history_preview = "\n".join(
            f"- {item.get('role', 'user')}: {str(item.get('content', ''))[:160]}"
            for item in recent
            if item.get("content")
        )

    user_prompt = f"Pesan pengguna:\n{message}"
    if history_preview:
        user_prompt += f"\n\nKonteks percakapan terakhir:\n{history_preview}"
    if matched_hints:
        user_prompt += f"\n\nIndikasi awal kata kunci: {', '.join(matched_hints)}"

    try:
        llm = get_llm(temperature=0.0)
        structured_router = llm.with_structured_output(RouteDecision)
        decision = invoke_with_retry(
            structured_router,
            [
                SystemMessage(content=_ROUTER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ],
        )
        raw_agents = getattr(decision, "agents", []) if decision is not None else []
        return _sanitize_route(raw_agents, fallback_hints=matched_hints)
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
    except Exception:
        return _sanitize_route(matched_hints or [])


def supervisor_node(state: GraphState) -> Dict[str, Any]:
    """Node Supervisor: menerapkan Hybrid Routing (Layer 1 Python Rule -> Layer 2 LLM Router)."""
    message = state.get("message", "")
    history = state.get("history", []) or []

    is_allowed, rejection_message = check_domain_scope(message)
    if not is_allowed:
        return {
            "route": [],
            "routing_mode": "python_rule",
            "agents_used": [],
            "results": {},
            "data_references": [],
            "response": rejection_message,
        }

    matched_hints = find_matching_agents_by_rules(message)
    if len(matched_hints) == 1:
        route = [matched_hints[0]]
        routing_mode = "python_rule"
    else:
        route = route_with_llm(message=message, history=history, matched_hints=matched_hints)
        routing_mode = "llm_router"

    return {
        "route": route,
        "routing_mode": routing_mode,
        "agents_used": [],
        "results": {},
        "data_references": [],
        "response": "",
    }


def _build_relay_context(state: GraphState) -> Optional[Dict[str, Any]]:
    """Menyiapkan ringkasan results dan data_references sub-agent sebelumnya untuk estafet."""
    prior_results = dict(state.get("results", {}) or {})
    prior_refs = list(state.get("data_references", []) or [])
    if not prior_results and not prior_refs:
        return None
    return {
        "results": prior_results,
        "data_references": prior_refs,
    }


def _make_agent_node(
    agent_name: str,
    runner: Callable[..., Dict[str, Any]],
) -> Callable[[GraphState], Dict[str, Any]]:
    """Membuat node LangGraph untuk sub-agent dan menghapus dirinya dari antrean route."""

    def _node(state: GraphState) -> Dict[str, Any]:
        output = runner(
            message=state["message"],
            history=state.get("history", []),
            context=_build_relay_context(state),
        )

        updated_results = dict(state.get("results", {}))
        updated_results[agent_name] = output

        updated_agents = list(state.get("agents_used", []))
        if agent_name not in updated_agents:
            updated_agents.append(agent_name)

        updated_refs = _merge_data_references(
            state.get("data_references", []),
            output.get("data_references", []) or [],
        )

        current_route = list(state.get("route", []))
        if current_route and current_route[0] == agent_name:
            remaining_route = current_route[1:]
        else:
            remaining_route = [item for item in current_route if item != agent_name]

        return {
            "results": updated_results,
            "agents_used": updated_agents,
            "data_references": updated_refs,
            "route": remaining_route,
        }

    return _node


def route_next(state: GraphState) -> str:
    """Conditional edge: arahkan ke sub-agent berikutnya atau ke node finish bila route kosong."""
    route = state.get("route", []) or []
    if route:
        next_agent = route[0]
        if next_agent in VALID_AGENTS:
            return next_agent
    return "finish"


def finish_node(state: GraphState) -> Dict[str, Any]:
    """Node Finish: langsung pakai hasil jika 1 agent, atau rangkum jika multi-agent."""
    agents_used = state.get("agents_used", []) or []
    results = state.get("results", {}) or {}

    if not agents_used:
        existing_response = str(state.get("response", "")).strip()
        if existing_response:
            return {"response": existing_response}
        return {
            "response": (
                "Halo! Saya asisten **HanTong AI** (Smart Multi-Agent Mandarin Assistant). Silakan tanyakan seputar "
                "kuis HSK, terjemahan kalimat, goresan Hanzi, rekomendasi drama Tiongkok, "
                "kuliner khas Tiongkok, atau bantuan belanja e-commerce Mandarin."
            )
        }

    if len(agents_used) == 1:
        sole_agent = agents_used[0]
        content = str(results.get(sole_agent, {}).get("content", "")).strip()
        return {"response": content}

    sections: List[str] = []
    for idx, agent_name in enumerate(agents_used, start=1):
        content = str(results.get(agent_name, {}).get("content", "")).strip()
        if content:
            sections.append(f"### Bagian {idx} — Sub-Agent `{agent_name}`\n{content}")

    combined_raw = "\n\n".join(sections)

    try:
        llm = get_llm(temperature=0.2)
        ai_msg = invoke_with_retry(
            llm,
            [
                SystemMessage(content=_FINISH_SYNTHESIS_PROMPT),
                HumanMessage(
                    content=(
                        f"Permintaan asli pengguna:\n{state.get('message', '')}\n\n"
                        f"Keluaran berurutan dari {len(agents_used)} sub-agent:\n\n{combined_raw}"
                    )
                ),
            ],
        )
        synthesized = extract_text_content(getattr(ai_msg, "content", ""))
        if synthesized:
            return {"response": synthesized}
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
    except Exception:
        pass

    return {"response": combined_raw}


def build_graph():
    """Membangun dan mengompilasi LangGraph StateGraph Multi-Agent."""
    workflow = StateGraph(GraphState)

    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("hsk_quiz", _make_agent_node("hsk_quiz", run_hsk_quiz))
    workflow.add_node("sentence_translator", _make_agent_node("sentence_translator", run_sentence_translator))
    workflow.add_node("hanzi_stroke", _make_agent_node("hanzi_stroke", run_hanzi_stroke))
    workflow.add_node("drama_recommender", _make_agent_node("drama_recommender", run_drama_recommender))
    workflow.add_node("culinary_menu", _make_agent_node("culinary_menu", run_culinary_menu))
    workflow.add_node("shopping_assistant", _make_agent_node("shopping_assistant", run_shopping_assistant))
    workflow.add_node("finish", finish_node)

    routing_map = {
        "hsk_quiz": "hsk_quiz",
        "sentence_translator": "sentence_translator",
        "hanzi_stroke": "hanzi_stroke",
        "drama_recommender": "drama_recommender",
        "culinary_menu": "culinary_menu",
        "shopping_assistant": "shopping_assistant",
        "finish": "finish",
    }

    workflow.add_edge(START, "supervisor")
    workflow.add_conditional_edges("supervisor", route_next, routing_map)

    for agent_name in VALID_AGENTS:
        workflow.add_conditional_edges(agent_name, route_next, routing_map)

    workflow.add_edge("finish", END)
    return workflow.compile()


mandarin_graph = build_graph()
