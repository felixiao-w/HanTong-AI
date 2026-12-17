"""Logika utama Chinese Culinary & Menu Agent."""

from __future__ import annotations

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
    _GENERIC_CULINARY_WORDS,
    calculate_order,
    get_culinary_stats,
    query_culinary_menus,
    search_culinary,
)

AGENT_NAME = "culinary_menu"

_STATS_INTENT_RE = re.compile(
    r"\b(?:berapa\s+(?:banyak|jumlah|total)|jumlah\s+(?:menu|resep|masakan)|"
    r"total\s+(?:menu|resep)|statistik|distribusi|rekap)\b",
    re.IGNORECASE,
)
_MAX_TIME_RE = re.compile(r"(?:<=?|kurang\s+dari|maksimal|max|di\s+bawah)\s*(\d{1,3})\s*(?:menit|mnt|min)", re.IGNORECASE)
_CAPTURED_FILTER_STOPWORDS = frozenset({
    "pedas", "spicy", "manis", "sweet", "asam", "sour", "gurih", "asin",
    "kuah", "berkuah", "sup", "soup", "halal", "muslim", "tanpa", "bebas",
    "tidak", "babi", "alkohol", "arak", "seafood", "vegetarian", "vegan",
    "cepat", "kilat", "praktis", "menit", "mnt", "min", "no", "not", "pork",
    "alcohol", "alergi", "jangan",
})


def _extract_fallback_params(
    message: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Mengekstrak parameter kuliner deterministik untuk fallback query bila LLM gagal memanggil tool."""
    raw_msg = (message or "").strip()
    low = raw_msg.lower()

    restrictions: List[str] = []
    if any(k in low for k in ("halal", "muslim")):
        restrictions.extend(["no_pork", "no_alcohol"])
    else:
        if any(k in low for k in ("tanpa babi", "bebas babi", "no pork", "no_pork")):
            restrictions.append("no_pork")
        if any(k in low for k in ("tanpa alkohol", "bebas alkohol", "no alcohol", "no_alcohol", "tanpa arak", "bebas arak")):
            restrictions.append("no_alcohol")
    if any(k in low for k in ("tanpa seafood", "bebas seafood", "no seafood", "no_seafood", "alergi seafood", "alergi udang")):
        restrictions.append("no_seafood")
    if any(k in low for k in ("tidak pedas", "tanpa pedas", "not spicy", "not_spicy", "non spicy", "jangan pedas")):
        restrictions.append("not_spicy")
    if any(k in low for k in ("vegetarian", "vegan")):
        restrictions.append("vegetarian")
    restrictions = list(dict.fromkeys(restrictions))

    flavor: Optional[str] = None
    if "not_spicy" not in restrictions:
        if any(k in low for k in ("pedas", "spicy", "mala", "麻辣", "香辣")):
            flavor = "麻辣" if "mala" in low or "麻辣" in low else "pedas"
    if flavor is None:
        if "manis" in low or "sweet" in low:
            flavor = "manis"
        elif "asam" in low or "sour" in low:
            flavor = "asam"
        elif "gurih" in low or "asin" in low:
            flavor = "gurih"
        elif any(k in low for k in ("kuah", "berkuah", "sup", "soup", "汤")):
            flavor = "berkuah"

    region: Optional[str] = None
    for cand in ("sichuan", "kanton", "canton", "beijing", "shanghai", "lanzhou"):
        if cand in low:
            region = cand
            break

    max_time_min: Optional[int] = None
    time_match = _MAX_TIME_RE.search(raw_msg)
    if time_match:
        max_time_min = int(time_match.group(1))
    elif any(k in low for k in ("makan cepat", "kilat", "praktis")):
        max_time_min = 20

    relay_query = build_relay_query(raw_msg, context, prioritize_cjk=False)
    if not context and (flavor or region or max_time_min is not None or restrictions):
        ignored = set(_GENERIC_CULINARY_WORDS) | set(_CAPTURED_FILTER_STOPWORDS)
        if region:
            ignored.add(region.lower())
        residual = [
            tok
            for tok in re.findall(r"[a-z0-9\u4e00-\u9fff]+", relay_query.lower())
            if tok not in ignored and not tok.isdigit()
        ]
        relay_query = " ".join(residual)

    return {
        "query": relay_query,
        "flavor": flavor,
        "region": region,
        "max_time_min": max_time_min,
        "restrictions": restrictions,
    }


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Chinese Culinary & Menu Agent berbasis Single Source of Truth `tools.py`."""
    raw_msg = (message or "").strip()
    params = _extract_fallback_params(raw_msg, context=context)

    if not context and _STATS_INTENT_RE.search(raw_msg):
        grp = "cooking_method_zh" if "teknik" in raw_msg.lower() or "masak" in raw_msg.lower() else "flavor_zh"

        def _fallback_stats() -> str:
            return get_culinary_stats.invoke({"group_by": grp})

        fallback_tool = get_culinary_stats
        fallback_args: Dict[str, Any] = {"group_by": grp}
        fallback_fn = _fallback_stats
    else:
        search_args: Dict[str, Any] = {
            "query": params["query"],
            "flavor": params["flavor"],
            "region": params["region"],
            "max_time_min": params["max_time_min"],
            "no_pork": "no_pork" in params["restrictions"],
            "no_alcohol": "no_alcohol" in params["restrictions"],
            "no_seafood": "no_seafood" in params["restrictions"],
            "spicy": False if "not_spicy" in params["restrictions"] else None,
            "vegetarian": "vegetarian" in params["restrictions"],
            "limit": 5,
        }

        def _fallback_lookup() -> List[Dict[str, Any]]:
            has_soft = any(
                [
                    params["flavor"] is not None,
                    params["region"] is not None,
                    params["max_time_min"] is not None,
                    bool(params["query"]),
                ]
            )
            res = query_culinary_menus(
                query=params["query"],
                flavor=params["flavor"],
                region=params["region"],
                max_time_min=params["max_time_min"],
                spicy=False if "not_spicy" in params["restrictions"] else None,
                restrictions=params["restrictions"],
                situation=None,
                relax_soft_filters=has_soft,
                limit=5,
                compute_pinyin=True,
                attach_health=True,
            )
            tagged: List[Dict[str, Any]] = []
            for rec in res["records"]:
                row = dict(rec)
                if row.get("dish_zh") and "dish_name_zh" not in row:
                    row["dish_name_zh"] = row["dish_zh"]
                row["_agent"] = AGENT_NAME
                row["_table"] = "culinary"
                tagged.append(row)
            return tagged

        fallback_tool = search_culinary
        fallback_args = {k: v for k, v in search_args.items() if v not in (None, False)}
        fallback_args["limit"] = 5
        fallback_fn = _fallback_lookup

    try:
        return run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=message,
            tools=[search_culinary, get_culinary_stats, calculate_order],
            fallback_tool=fallback_tool,
            fallback_args=fallback_args,
            fallback_fn=fallback_fn,
            history=history,
            context=context,
        )
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
