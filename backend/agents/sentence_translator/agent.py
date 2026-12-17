"""Logika utama Mandarin Sentence & Translator Agent."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    build_relay_query,
    run_tool_augmented_agent,
)

from .prompts import SYSTEM_PROMPT
from .tools import (
    SELECTED_COLUMNS,
    TABLE,
    dedupe_sentences,
    detect_cjk_script,
    get_sentences_stats,
    query_sentences,
    search_sentences,
)

AGENT_NAME = "sentence_translator"

# Alias kompatibilitas langsung ke Single Source of Truth `tools.dedupe_sentences`
remove_duplicate_sentences = dedupe_sentences

_STATS_KEYWORDS = (
    "berapa jumlah",
    "jumlah kalimat",
    "total kalimat",
    "distribusi kategori",
    "statistik kalimat",
    "jumlah data",
    "berapa banyak",
)


def _fallback_lookup(
    message: str,
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """Fallback deterministik saat LLM gagal memanggil tool (dengan estafet konteks & dedup tanda baca)."""
    normalized = (message or "").lower()
    if any(keyword in normalized for keyword in _STATS_KEYWORDS):
        return get_sentences_stats.invoke({"group_by": "category"})

    relay_only = build_relay_query("", context, prioritize_cjk=False).strip() if context else ""
    has_cjk_in_msg = bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", message or ""))
    primary_query = (
        relay_only
        if (relay_only and not has_cjk_in_msg)
        else (build_relay_query(message, context, prioritize_cjk=False) or message)
    )

    inferred = detect_cjk_script(primary_query)
    prefer_script = "traditional" if inferred == "traditional" else "simplified"

    res = query_sentences(
        query=primary_query,
        prefer_script=prefer_script,
        limit=5,
        relax_filters=False,
    )
    records = res["records"]

    if not records and primary_query != message:
        fallback_q = build_relay_query(message, context, prioritize_cjk=False) or message
        res = query_sentences(
            query=fallback_q,
            prefer_script=prefer_script,
            limit=5,
            relax_filters=False,
        )
        records = res["records"]

    deduped = remove_duplicate_sentences(records)
    return json.dumps(
        {
            "table": TABLE,
            "count": len(deduped),
            "selected_columns": SELECTED_COLUMNS,
            "records": deduped,
        },
        ensure_ascii=False,
    )


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan HanTong AI Sentence Translator Agent berbasis Single Source of Truth `tools.py`."""
    if not message or not message.strip():
        return {
            "agent": AGENT_NAME,
            "content": "Silakan masukkan kalimat atau pertanyaan yang ingin diterjemahkan.",
            "data_references": [],
        }

    clean_msg = message.strip()
    try:
        result = run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=clean_msg,
            tools=[search_sentences, get_sentences_stats],
            fallback_fn=lambda: _fallback_lookup(clean_msg, context),
            history=history,
            context=context,
            temperature=0.2,
        )

        if isinstance(result, dict) and isinstance(result.get("data_references"), list):
            result["data_references"] = remove_duplicate_sentences(result["data_references"])
        return result

    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise

    except Exception as error:
        print(f"[{AGENT_NAME}] Error: {error}")
        return {
            "agent": AGENT_NAME,
            "content": "Maaf, Sentence Translator sedang mengalami kendala. Silakan coba kembali.",
            "data_references": [],
        }
