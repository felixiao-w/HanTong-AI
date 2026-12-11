"""Logika utama Mandarin Sentence & Translator Agent."""

from typing import Optional, Dict, Any, List

from .prompts import SYSTEM_PROMPT
from .tools import (
    search_sentences,
    get_sentences_stats,
)

from backend.core.llm_gateway import run_tool_augmented_agent


AGENT_NAME = "sentence_translator"

# ==========================================
# REMOVE DUPLICATE SENTENCES
# ==========================================

def remove_duplicate_sentences(results):
    unique_results = []
    seen_sentences = set()

    for item in results:
        mandarin = item.get("mandarin", "").strip()

        if not mandarin:
            unique_results.append(item)
            continue

        if mandarin not in seen_sentences:
            seen_sentences.add(mandarin)
            unique_results.append(item)

    return unique_results


# ==========================================
# FALLBACK DATABASE LOOKUP
# ==========================================

def _fallback_lookup(message: str) -> str:
    """
    Deterministic fallback when LLM does not call a tool.
    Uses statistics tool for statistics questions,
    otherwise searches sentence references.
    """

    stats_keywords = [
        "berapa jumlah",
        "jumlah kalimat",
        "total kalimat",
        "distribusi kategori",
        "statistik kalimat",
        "jumlah data",
        "berapa banyak",
    ]

    normalized = message.lower()

    if any(keyword in normalized for keyword in stats_keywords):
        return get_sentences_stats.invoke({
            "group_by": "category",
        })

    return search_sentences.invoke({
        "keyword": message,
        "query": message,
        "limit": 5,
    })


# ==========================================
# MAIN AGENT
# ==========================================

def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Execute HanTong AI Sentence Translator Agent.

    Responsibilities:
    - Retrieve Mandarin-Indonesian sentence references.
    - Provide contextual Mandarin examples.
    - Explain translations and grammar.
    - Retrieve sentence statistics when requested.
    """

    if not message or not message.strip():
        return {
            "agent": AGENT_NAME,
            "content": (
                "Silakan masukkan kalimat atau pertanyaan "
                "yang ingin diterjemahkan."
            ),
            "data_references": [],
        }

    try:
        result = run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=message.strip(),

            # Existing SQLite tools from template
            tools=[
                search_sentences,
                get_sentences_stats,
            ],

            # Deterministic fallback
            fallback_fn=lambda: _fallback_lookup(message.strip()),

            history=history,
            context=context,
            temperature=0.2,
        )

        return result

    except Exception as error:
        print(f"[{AGENT_NAME}] Error: {error}")

        return {
            "agent": AGENT_NAME,
            "content": (
                "Maaf, Sentence Translator sedang mengalami "
                "kendala. Silakan coba kembali."
            ),
            "data_references": [],
        }
