"""Logika utama Chinese Drama & Movie Recommender Agent."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    build_relay_query,
    run_tool_augmented_agent,
)

from .prompts import SYSTEM_PROMPT
from .tools import get_drama_stats, query_dramas, search_dramas

AGENT_NAME = "drama_recommender"

_STATS_INTENT_RE = re.compile(
    r"\b(?:berapa\s+(?:banyak|jumlah|total|rata)|jumlah\s+drama|total\s+drama|"
    r"statistik|distribusi|rata-?rata\s+rating|rekap)\b",
    re.IGNORECASE,
)
_BEST_INTENT_RE = re.compile(
    r"\b(?:terbaik|paling\s+bagus|rating\s+tertinggi|skor\s+tertinggi|top\s+\d+|best)\b",
    re.IGNORECASE,
)
_LATEST_INTENT_RE = re.compile(r"\b(?:terbaru|rilis\s+terbaru|paling\s+baru|latest)\b", re.IGNORECASE)
_MIN_YEAR_RE = re.compile(r"\b(?:sejak|mulai|dari|setelah|>=?|tahun)\s*(20\d{2}|19\d{2})\b", re.IGNORECASE)

_GENRE_FALLBACK_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bromantis|romance\b", re.IGNORECASE), "Romance"),
    (re.compile(r"\bkomedi|comedy\b", re.IGNORECASE), "Comedy"),
    (re.compile(r"\bmisteri|mystery\b", re.IGNORECASE), "Mystery"),
    (re.compile(r"\bfantasi|fantasy|xianxia\b", re.IGNORECASE), "Fantasy"),
    (re.compile(r"\bsejarah|historical|wuxia|kolosal\b", re.IGNORECASE), "Historical"),
    (re.compile(r"\bthriller|tegang\b", re.IGNORECASE), "Thriller"),
    (re.compile(r"\baksi|laga|action\b", re.IGNORECASE), "Action"),
    (re.compile(r"\bhealing|slice\s+of\s+life\b", re.IGNORECASE), "Life"),
    (re.compile(r"\bkeluarga|family\b", re.IGNORECASE), "Family"),
    (re.compile(r"\bkampus|sekolah|youth\b", re.IGNORECASE), "Youth"),
)


def _extract_fallback_params(
    message: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Mengekstrak parameter deterministik untuk fallback query/stats bila LLM tidak memanggil tool."""
    raw_msg = (message or "").strip()
    low = raw_msg.lower()

    genre: Optional[str] = None
    for pattern, canon in _GENRE_FALLBACK_PATTERNS:
        if pattern.search(raw_msg):
            genre = canon
            break

    year_match = _MIN_YEAR_RE.search(raw_msg)
    min_year = int(year_match.group(1)) if year_match else None

    if any(k in low for k in ("film pendek", "c-movie", "movie", "film saja")):
        time_budget = "movie"
    elif any(k in low for k in ("mini-series", "mini series", "seri pendek", "singkat", "pendek")):
        time_budget = "short_series"
    elif any(k in low for k in ("maraton", "marathon", "episode banyak", "panjang")):
        time_budget = "marathon"
    else:
        time_budget = "any"

    is_best = bool(_BEST_INTENT_RE.search(raw_msg))
    is_latest = bool(_LATEST_INTENT_RE.search(raw_msg))

    min_votes = 1000 if is_best else None
    sort_by = "rating" if is_best else ("year" if is_latest else None)
    relay_query = build_relay_query(raw_msg, context, prioritize_cjk=False)

    return {
        "query": relay_query,
        "genre": genre,
        "min_year": min_year,
        "min_votes": min_votes,
        "time_budget": time_budget,
        "sort_by": sort_by,
    }


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Chinese Drama & Movie Recommender Agent berbasis Single Source of Truth `tools.py`."""
    raw_msg = (message or "").strip()
    params = _extract_fallback_params(raw_msg, context=context)

    if not context and _STATS_INTENT_RE.search(raw_msg):
        grp = "genre" if "genre" in raw_msg.lower() else "year"
        stats_args: Dict[str, Any] = {"group_by": grp}
        if params["genre"]:
            stats_args["genre"] = params["genre"]
        if params["min_year"] is not None:
            stats_args["min_year"] = params["min_year"]

        def _fallback_stats() -> str:
            return get_drama_stats.invoke(stats_args)

        fallback_tool = get_drama_stats
        fallback_args: Dict[str, Any] = stats_args
        fallback_fn = _fallback_stats
    else:
        search_args: Dict[str, Any] = {
            "query": params["query"],
            "genre": params["genre"],
            "min_year": params["min_year"],
            "min_votes": params["min_votes"],
            "time_budget": params["time_budget"],
            "sort_by": params["sort_by"],
            "limit": 5,
        }

        def _fallback_lookup() -> List[Dict[str, Any]]:
            has_filters = any(
                [
                    params["genre"] is not None,
                    params["min_year"] is not None,
                    params["min_votes"] is not None,
                    params["time_budget"] != "any",
                ]
            )
            res = query_dramas(
                query=params["query"],
                genre=params["genre"],
                min_year=params["min_year"],
                min_votes=params["min_votes"],
                time_budget=params["time_budget"],
                sort_by=params["sort_by"],
                relax_filters=has_filters,
                limit=5,
            )
            return [{**r, "_agent": AGENT_NAME, "_table": "dramas"} for r in res["records"]]

        fallback_tool = search_dramas
        fallback_args = {k: v for k, v in search_args.items() if v is not None}
        fallback_fn = _fallback_lookup

    try:
        return run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=message,
            tools=[search_dramas, get_drama_stats],
            fallback_tool=fallback_tool,
            fallback_args=fallback_args,
            fallback_fn=fallback_fn,
            history=history,
            context=context,
        )
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
