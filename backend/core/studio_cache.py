"""Mesin normalisasi kunci, sidik jari knowledge DB, filter Anti-PII, TTL, dan judul riwayat /studio."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.core import config

CACHEABLE_MODULES = frozenset({"hanzi", "translator", "drama", "culinary", "shopping"})

MODULE_TTL_DAYS: Dict[str, int] = {
    "hanzi": 30,
    "translator": 14,
    "drama": 14,
    "culinary": 14,
    "shopping": 7,
}

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_SPAN_RE = re.compile(r"(?:\+?\d[\d\s\-().]{6,}\d)")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HANDLE_RE = re.compile(r"(?:^|[\s,(])@[a-zA-Z0-9_]{2,}")
_ADDRESS_ID_SECRET_RE = re.compile(
    r"(?:\b(?:jl\.?|nik|ktp|password|pin|rekening|otp)\b|"
    r"\bjalan\s+(?!jalan\b)|\brt\.?\s*\d+|\brw\.?\s*\d+|\brt\b|\brw\b)",
    re.IGNORECASE,
)

_RESTRICTION_LABELS: Dict[str, str] = {
    "no_pork": "Tanpa Babi",
    "no_seafood": "Tanpa Seafood",
    "not_spicy": "Tidak Pedas",
    "vegetarian": "Vegetarian",
}

_TASTE_LABELS: Dict[str, str] = {
    "pedas": "Pedas",
    "gurih": "Gurih",
    "manis": "Manis",
    "asam": "Asam",
    "berkuah": "Berkuah",
}

_SITUATION_LABELS: Dict[str, str] = {
    "bingung_pilihkan": "Pilihkan Menu",
    "makan_cepat": "Makan Cepat",
    "rombongan": "Rombongan",
}


def get_knowledge_db_fingerprint(db_path: Optional[Union[str, Path]] = None) -> str:
    """Mengembalikan sidik jari cepat `mandarin.db` (size + mtime_ns + WAL bila ada)."""
    target = Path(db_path) if db_path is not None else Path(config.DB_PATH)
    try:
        st = os.stat(target)
    except OSError:
        return "missing"

    fp = f"{st.st_size}:{st.st_mtime_ns}"
    wal_path = Path(f"{target}-wal")
    try:
        wal_st = os.stat(wal_path)
        if wal_st.st_size > 0:
            fp = f"{fp}|wal:{wal_st.st_size}:{wal_st.st_mtime_ns}"
    except OSError:
        pass
    return fp


def get_module_expires_at(module: str) -> str:
    """Menghitung timestamp UTC kedaluwarsa cache per modul sesuai TTL kontrak."""
    days = MODULE_TTL_DAYS.get(str(module or "").strip().lower(), 7)
    exp_dt = datetime.now(timezone.utc) + timedelta(days=days)
    return exp_dt.isoformat(timespec="microseconds")


def normalize_payload_for_key(value: Any) -> Any:
    """Menormalisasi nilai payload JSON secara deterministik agar kunci cache stabil."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return round(value, 4)
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip().lower()
    if isinstance(value, (list, tuple, set)):
        normalized_items: List[Any] = []
        for item in value:
            norm_item = normalize_payload_for_key(item)
            if norm_item is None or norm_item == "":
                continue
            normalized_items.append(norm_item)

        if all(isinstance(item, str) for item in normalized_items):
            return sorted(set(normalized_items))
        return sorted(
            normalized_items,
            key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True),
        )
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for raw_k in sorted(value.keys(), key=lambda k: str(k)):
            norm_val = normalize_payload_for_key(value[raw_k])
            if norm_val is None or norm_val == "" or norm_val == []:
                continue
            out[str(raw_k)] = norm_val
        return out
    return re.sub(r"\s+", " ", str(value)).strip().lower()


def _canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_request_fingerprint(module: str, payload: Dict[str, Any]) -> str:
    """Membuat SHA-256 fingerprint deterministik untuk deduplikasi riwayat privat user."""
    canonical = _canonical_json(
        {
            "module": str(module or "").strip().lower(),
            "payload": normalize_payload_for_key(payload),
        }
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_shared_cache_key(
    module: str,
    payload: Dict[str, Any],
    db_fingerprint: str,
) -> str:
    """Membuat kunci shared cache dengan sidik jari versi schema & `mandarin.db`."""
    canonical = _canonical_json(
        {
            "v": 1,
            "module": str(module or "").strip().lower(),
            "db_fingerprint": str(db_fingerprint or "missing"),
            "payload": normalize_payload_for_key(payload),
        }
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _collect_string_values(value: Any, prefix: str = "") -> List[Tuple[str, str]]:
    """Mengumpulkan seluruh field string non-kosong untuk pemeriksaan PII & panjang."""
    out: List[Tuple[str, str]] = []
    if isinstance(value, str):
        cleaned = re.sub(r"\s+", " ", value).strip()
        if cleaned:
            out.append((prefix, cleaned))
    elif isinstance(value, dict):
        for k, v in value.items():
            out.extend(_collect_string_values(v, str(k)))
    elif isinstance(value, (list, tuple, set)):
        for idx, item in enumerate(value):
            out.extend(_collect_string_values(item, f"{prefix}[{idx}]"))
    return out


def is_safe_for_shared_cache(module: str, payload: Dict[str, Any]) -> bool:
    """Memastikan input bebas PII & batasan panjang sebelum layak masuk `studio_shared_cache`."""
    norm_module = str(module or "").strip().lower()
    if norm_module not in CACHEABLE_MODULES:
        return False

    if norm_module == "translator":
        translator_text = re.sub(r"\s+", " ", str(payload.get("text") or "")).strip()
        if len(translator_text) > 180:
            return False

    string_fields = _collect_string_values(payload)
    for field_name, text_val in string_fields:
        max_allowed = 180 if (norm_module == "translator" and field_name == "text") else 220
        if len(text_val) > max_allowed:
            return False
        if _EMAIL_RE.search(text_val):
            return False
        if _URL_RE.search(text_val):
            return False
        if _HANDLE_RE.search(text_val):
            return False
        for phone_match in _PHONE_SPAN_RE.finditer(text_val):
            if sum(1 for ch in phone_match.group(0) if ch.isdigit()) >= 8:
                return False
        if _ADDRESS_ID_SECRET_RE.search(text_val):
            return False

    return True


def _truncate_title(title: str, max_len: int = 60) -> str:
    cleaned = re.sub(r"\s+", " ", (title or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max(1, max_len - 3)].rstrip(" ·,.;:!?") + "..."


def build_history_title(module: str, payload: Dict[str, Any]) -> str:
    """Menyusun judul riwayat ringkas Bahasa Indonesia tanpa panggilan LLM."""
    norm_module = str(module or "").strip().lower()

    if norm_module == "hanzi":
        mode = str(payload.get("mode") or "inspect").strip().lower()
        chars = re.sub(r"\s+", "", str(payload.get("characters") or "")).strip()
        if mode == "compare":
            return _truncate_title(f"Bandingkan · {chars or 'Karakter'}")
        if mode == "filter":
            parts = ["Filter"]
            rad = str(payload.get("radical") or "").strip()
            min_s = payload.get("min_strokes")
            max_s = payload.get("max_strokes")
            ety = str(payload.get("etymology_type") or "").strip()
            if rad:
                parts.append(f"Radikal {rad}")
            if min_s is not None and max_s is not None:
                parts.append(f"{min_s}–{max_s} goresan")
            elif max_s is not None:
                parts.append(f"≤ {max_s} goresan")
            elif min_s is not None:
                parts.append(f"≥ {min_s} goresan")
            if ety:
                parts.append(ety)
            return _truncate_title(" · ".join(parts))
        return _truncate_title(f"Bedah · {chars or 'Karakter'}")

    if norm_module == "translator":
        direction = str(payload.get("direction") or "auto").strip().lower()
        dir_label = (
            "ID → ZH"
            if direction == "id_to_zh"
            else ("ZH → ID" if direction == "zh_to_id" else "Auto")
        )
        snippet = re.sub(r"\s+", " ", str(payload.get("text") or "")).strip()
        return _truncate_title(f"{dir_label} · {snippet or 'Terjemahan'}")

    if norm_module == "drama":
        parts: List[str] = []
        mood = re.sub(r"\s+", " ", str(payload.get("mood") or "")).strip()
        genre = str(payload.get("genre") or "").strip()
        region = str(payload.get("region") or "").strip()
        min_rating = payload.get("min_rating")
        if mood:
            parts.append(mood)
        if genre:
            parts.append(genre)
        elif region:
            parts.append(region)
        if min_rating is not None:
            parts.append(f"Rating ≥ {min_rating}")
        if not parts:
            parts.append("Rekomendasi Tontonan")
        return _truncate_title(" · ".join(parts))

    if norm_module == "culinary":
        parts = []
        taste = str(payload.get("taste") or "any").strip().lower()
        if taste != "any":
            parts.append(_TASTE_LABELS.get(taste, taste.title()))
        raw_restr = payload.get("restrictions") or []
        if isinstance(raw_restr, list) and raw_restr:
            labels = [_RESTRICTION_LABELS.get(str(r), str(r)) for r in raw_restr[:2]]
            parts.extend(labels)
        ing = re.sub(r"\s+", " ", str(payload.get("main_ingredient") or "")).strip()
        if ing:
            parts.append(ing)
        if not parts:
            sit = str(payload.get("situation") or "bingung_pilihkan")
            parts.append(_SITUATION_LABELS.get(sit, "Pilihkan Menu"))
        return _truncate_title(" · ".join(parts))

    if norm_module == "shopping":
        mode = str(payload.get("mode") or "single_best").strip().lower()
        mode_label = "Paket Budget" if mode == "budget_bundle" else "1 Terbaik"
        parts = [mode_label]
        budget = payload.get("max_budget")
        if budget is not None:
            try:
                num_b = float(budget)
                b_str = str(int(num_b)) if num_b.is_integer() else f"{num_b:.0f}"
            except (TypeError, ValueError):
                b_str = str(budget)
            parts.append(f"≤ {b_str}")
        cat = str(payload.get("category") or "").strip()
        kw = re.sub(r"\s+", " ", str(payload.get("keyword") or "")).strip()
        if cat:
            parts.append(cat)
        elif kw:
            parts.append(kw)
        return _truncate_title(" · ".join(parts))

    return _truncate_title(norm_module.title() or "Riwayat Studio")
