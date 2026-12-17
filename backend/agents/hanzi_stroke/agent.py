"""Logika utama Hanzi Stroke & Character Agent."""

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
    extract_unique_cjk_chars,
    get_hanzi_stats,
    get_hanzi_strokes,
    query_hanzi_records,
)

AGENT_NAME = "hanzi_stroke"

_RADICAL_FILTER_RE = re.compile(
    r"(?:radikal|radical|bushou)\s*[:=]?\s*[\"'`]?"
    r"([\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff])[\"'`]?",
    re.IGNORECASE,
)
_RANGE_STROKES_RE = re.compile(
    r"(\d+)\s*(?:sampai|hingga|-|–|to)\s*(\d+)\s*(?:goresan|stroke|strokes)",
    re.IGNORECASE,
)
_MAX_STROKES_RE = re.compile(
    r"(?:maksimal|maks|max|kurang\s+dari|<=|paling\s+banyak|di\s+bawah|tidak\s+lebih\s+dari)\s*"
    r"(\d+)\s*(?:goresan|stroke|strokes)?",
    re.IGNORECASE,
)
_MIN_STROKES_RE = re.compile(
    r"(?:minimal|min|lebih\s+dari|>=|paling\s+sedikit|di\s+atas|setidaknya)\s*"
    r"(\d+)\s*(?:goresan|stroke|strokes)?",
    re.IGNORECASE,
)
_STATS_INTENT_RE = re.compile(
    r"\b("
    r"rata[\s-]?rata|average|mean|"
    r"paling\s+banyak(?!\s*\d)|terbanyak|tertinggi|terendah|"
    r"total\s+karakter|total\s+hanzi|jumlah\s+total|berapa\s+banyak|berapa\s+total|"
    r"statistik|distribusi|rekap|ringkasan\s+dataset"
    r")\b",
    re.IGNORECASE,
)


def _build_fallback_query(message: str, context: Optional[Dict[str, Any]]) -> str:
    """Menggabungkan pesan user dengan karakter Hanzi dari output & referensi sub-agent sebelumnya."""
    return build_relay_query(message, context, prioritize_cjk=True)


def _extract_fallback_filters(message: str) -> Dict[str, Any]:
    """Mengekstrak filter radikal, rentang goresan, dan tipe etimologi dari pesan user."""
    text = (message or "").strip()
    filters: Dict[str, Any] = {}

    rad_match = _RADICAL_FILTER_RE.search(text)
    if rad_match:
        filters["radical"] = rad_match.group(1)

    range_match = _RANGE_STROKES_RE.search(text)
    if range_match:
        low, high = int(range_match.group(1)), int(range_match.group(2))
        filters["min_strokes"] = min(low, high)
        filters["max_strokes"] = max(low, high)

    if "max_strokes" not in filters:
        max_match = _MAX_STROKES_RE.search(text)
        if max_match:
            filters["max_strokes"] = int(max_match.group(1))

    if "min_strokes" not in filters:
        min_match = _MIN_STROKES_RE.search(text)
        if min_match:
            filters["min_strokes"] = int(min_match.group(1))

    low_text = text.lower()
    if re.search(
        r"(?:pictophonetic|piktofonetik|phono[\s-]?semantic|bentuk[\s-]bunyi|xingsheng|形声)",
        low_text,
    ):
        filters["etymology_type"] = "pictophonetic"
    elif re.search(r"(?:ideographic|ideografis|ideogram|huiyi|会意)", low_text):
        filters["etymology_type"] = "ideographic"
    elif re.search(r"(?:pictographic|piktografis|piktogram|xiangxing|象形)", low_text):
        filters["etymology_type"] = "pictographic"

    return filters


def _detect_stats_group_by(
    message: str,
    extracted_filters: Dict[str, Any],
) -> Optional[str]:
    """Mendeteksi pertanyaan statistik agregasi dan memilih kolom `group_by` yang tepat."""
    text = (message or "").strip()
    if not _STATS_INTENT_RE.search(text):
        return None

    msg_cjk = extract_unique_cjk_chars(text)
    radical_char = extracted_filters.get("radical")
    non_radical_cjk = [ch for ch in msg_cjk if ch != radical_char]
    if non_radical_cjk:
        return None

    low_text = text.lower()
    if re.search(
        r"(?:etimologi|etymology|pembentukan|piktofonetik|pictophonetic|ideograf|piktograf)",
        low_text,
    ):
        return "etymology_type"
    if re.search(r"(?:kesulitan|kompleksitas|complexity)", low_text):
        return "stroke_complexity"
    if re.search(r"(?:struktur|geometri|structure)", low_text):
        return "structure_type"
    return "radical"


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Hanzi Stroke & Character Agent dengan tool SQLite `get_hanzi_strokes` & `get_hanzi_stats`."""
    fallback_query = _build_fallback_query(message, context)
    extracted_filters = _extract_fallback_filters(message)
    stats_group_by = None if context else _detect_stats_group_by(message, extracted_filters)

    if stats_group_by:
        stats_args: Dict[str, Any] = {"group_by": stats_group_by, **extracted_filters}

        def _fallback_lookup() -> str:
            return get_hanzi_stats.invoke(stats_args)

        fallback_tool = get_hanzi_stats
        fallback_args: Dict[str, Any] = stats_args
    else:
        stroke_args: Dict[str, Any] = {"query": fallback_query, "limit": 5, **extracted_filters}

        def _fallback_lookup() -> List[Dict[str, Any]]:
            rows = query_hanzi_records(**stroke_args)
            return [{**r, "_agent": AGENT_NAME, "_table": "hanzi_strokes"} for r in rows]

        fallback_tool = get_hanzi_strokes
        fallback_args = stroke_args

    try:
        return run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=message,
            tools=[get_hanzi_strokes, get_hanzi_stats],
            fallback_tool=fallback_tool,
            fallback_args=fallback_args,
            fallback_fn=_fallback_lookup,
            history=history,
            context=context,
        )
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
