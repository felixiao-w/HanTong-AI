"""Logika utama Hanzi Stroke & Character Agent."""

from typing import Any, Dict, List, Optional

from backend.core.db import search_table_ranked
from backend.core.llm_gateway import build_relay_query, run_tool_augmented_agent

from .prompts import SYSTEM_PROMPT
from .tools import SELECTED_COLUMNS, get_hanzi_stats, get_hanzi_strokes

AGENT_NAME = "hanzi_stroke"


def _build_fallback_query(message: str, context: Optional[Dict[str, Any]]) -> str:
    """Menggabungkan pesan user dengan karakter Hanzi dari output & referensi sub-agent sebelumnya."""
    return build_relay_query(message, context, prioritize_cjk=True)


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Hanzi Stroke & Character Agent dengan tool SQLite `get_hanzi_strokes` & `get_hanzi_stats`."""
    fallback_query = _build_fallback_query(message, context)

    def _fallback_lookup() -> List[Dict[str, Any]]:
        rows = search_table_ranked(
            table_name="hanzi_strokes",
            query=fallback_query,
            selected_columns=SELECTED_COLUMNS,
            sort_desc=False,
            limit=5,
            extract_cjk_chars=True,
        )
        return [{**r, "_agent": AGENT_NAME, "_table": "hanzi_strokes"} for r in rows]

    return run_tool_augmented_agent(
        agent_name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        user_message=message,
        tools=[get_hanzi_strokes, get_hanzi_stats],
        fallback_tool=get_hanzi_strokes,
        fallback_args={"query": fallback_query, "limit": 5},
        fallback_fn=_fallback_lookup,
        history=history,
        context=context,
    )
