"""Logika utama Mandarin Shopping Assistant Agent."""

from typing import Any, Dict, List, Optional

from backend.core.db import search_table_ranked
from backend.core.llm_gateway import build_relay_query, run_tool_augmented_agent

from .prompts import SYSTEM_PROMPT
from .tools import SELECTED_COLUMNS, get_product_stats, search_products

AGENT_NAME = "shopping_assistant"


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Mandarin Shopping Assistant Agent dengan tool SQLite `search_products` & `get_product_stats`."""
    relay_query = build_relay_query(message, context, prioritize_cjk=False)

    def _fallback_lookup() -> List[Dict[str, Any]]:
        rows = search_table_ranked(
            table_name="products",
            query=relay_query,
            selected_columns=SELECTED_COLUMNS,
            limit=5,
        )
        return [{**r, "_agent": AGENT_NAME, "_table": "products"} for r in rows]

    return run_tool_augmented_agent(
        agent_name=AGENT_NAME,
        system_prompt=SYSTEM_PROMPT,
        user_message=message,
        tools=[search_products, get_product_stats],
        fallback_tool=search_products,
        fallback_args={"query": relay_query, "limit": 5},
        fallback_fn=_fallback_lookup,
        history=history,
        context=context,
    )
