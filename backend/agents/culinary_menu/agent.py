"""Logika utama Chinese Culinary & Menu Agent."""

from typing import Any, Dict, List, Optional

from backend.core.db import search_table_ranked
from backend.core.llm_gateway import build_relay_query, run_tool_augmented_agent

from .prompts import SYSTEM_PROMPT
from .tools import SELECTED_COLUMNS, calculate_order, get_culinary_stats, search_culinary

AGENT_NAME = "culinary_menu"


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Chinese Culinary & Menu Agent dengan tool SQLite `search_culinary`, `get_culinary_stats` & `calculate_order`."""
    relay_query = build_relay_query(message, context, prioritize_cjk=False)

    def _fallback_lookup() -> List[Dict[str, Any]]:
        rows = search_table_ranked(
            table_name="culinary",
            query=relay_query,
            selected_columns=SELECTED_COLUMNS,
            limit=5,
        )
        return [{**r, "_agent": AGENT_NAME, "_table": "culinary"} for r in rows]

    return run_tool_augmented_agent(
        agent_name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        user_message=message,
        tools=[search_culinary, get_culinary_stats, calculate_order],
        fallback_tool=search_culinary,
        fallback_args={"query": relay_query, "limit": 5},
        fallback_fn=_fallback_lookup,
        history=history,
        context=context,
    )
