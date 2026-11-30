"""Logika utama HSK Flashcard & Quiz Agent."""

import re
from typing import Any, Dict, List, Optional

from backend.core.db import search_table_ranked
from backend.core.llm_gateway import build_relay_query, run_tool_augmented_agent

from .prompts import SYSTEM_PROMPT
from .tools import SELECTED_COLUMNS, get_hsk_stats, get_hsk_vocab

AGENT_NAME = "hsk_quiz"
_GENERIC_QUIZ_WORDS = {
    "buat", "buatkan", "kasih", "beri", "berikan", "tampilkan", "tunjukkan", "sebutkan",
    "coba", "ajari", "kuis", "quiz", "flashcard", "soal", "latihan", "ujian", "materi",
    "belajar", "kosakata", "vocab", "vocabulary", "hafalan", "hafal", "dihafal",
    "menghafal", "mudah", "pemula", "beserta", "dasar", "kata", "katanya", "mandarin",
    "lengkap", "dengan", "pinyin", "dan", "artinya", "arti", "hsk", "level", "tingkat",
    "untuk", "tolong", "saya", "dong", "ya", "yang",
}


def _extract_hsk_level(message: str) -> Optional[str]:
    match = re.search(r"\bhsk\s*([1-6])\b", message, re.IGNORECASE)
    if match:
        return f"HSK {match.group(1)}"
    return None


def _build_hsk_fallback_query(
    message: str,
    context: Optional[Dict[str, Any]],
    hsk_level: Optional[str],
) -> str:
    relay_query = build_relay_query(message, context, prioritize_cjk=False)
    if not hsk_level or context:
        return relay_query
    if re.search(r"[\u4e00-\u9fff]", relay_query):
        return relay_query
    tokens = [
        tok
        for tok in re.findall(r"[A-Za-z0-9_]+", relay_query.lower())
        if tok not in _GENERIC_QUIZ_WORDS and not re.fullmatch(r"[1-6]", tok)
    ]
    return " ".join(tokens)


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan HSK Flashcard & Quiz Agent dengan tool SQLite `get_hsk_vocab` & `get_hsk_stats`."""
    hsk_level = _extract_hsk_level(message)
    fallback_query = _build_hsk_fallback_query(message, context, hsk_level)
    fallback_args: Dict[str, Any] = {
        "query": fallback_query,
        "limit": 5,
    }
    if hsk_level:
        fallback_args["level"] = hsk_level

    def _fallback_lookup() -> List[Dict[str, Any]]:
        rows = search_table_ranked(
            table_name="hsk_vocab",
            query=fallback_query,
            selected_columns=SELECTED_COLUMNS,
            filters={"hsk_level": hsk_level} if hsk_level else None,
            sort_desc=False,
            limit=5,
        )
        return [{**r, "_agent": AGENT_NAME, "_table": "hsk_vocab"} for r in rows]

    return run_tool_augmented_agent(
        agent_name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        user_message=message,
        tools=[get_hsk_vocab, get_hsk_stats],
        fallback_tool=get_hsk_vocab,
        fallback_args=fallback_args,
        fallback_fn=_fallback_lookup,
        history=history,
        context=context,
    )
