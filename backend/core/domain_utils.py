"""Fondasi utilitas domain bersama (Single Source of Truth) untuk 6 modul Studio & Sub-Agent."""

from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional, Sequence, TypedDict

from backend.core import db

_CJK_PRESENT_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_EXTRA_STRIP_PUNCT_CHARS = frozenset("~`|^*+=<>")

_EXPLICIT_TRUE_VALUES = frozenset({"true", "1", "1.0", "yes", "ya", "y", "t"})
_EXPLICIT_FALSE_VALUES = frozenset({"false", "0", "0.0", "no", "tidak", "n", "f"})

try:
    from pypinyin import Style as _PinyinStyle, pinyin as _pypinyin

    @lru_cache(maxsize=8192)
    def to_pinyin(text: str) -> str:
        """Mengonversi teks CJK menjadi Pinyin bernada secara aman dan ter-cache."""
        raw = str(text or "").strip()
        if not raw or not _CJK_PRESENT_RE.search(raw):
            return ""
        joined = " ".join(
            part[0] for part in _pypinyin(raw, style=_PinyinStyle.TONE) if part and part[0]
        )
        return re.sub(r"\s+", " ", joined).strip()
except ImportError:  # pragma: no cover
    @lru_cache(maxsize=8192)
    def to_pinyin(text: str) -> str:
        """Fallback aman saat pypinyin tidak terpasang."""
        _ = text
        return ""


def _is_missing(value: Any) -> bool:
    """Mengembalikan True untuk None atau float NaN."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def normalize_plain(text: Any) -> str:
    """Menormalisasi teks ke lowercase tanpa diakritik nada dengan spasi tunggal."""
    if _is_missing(text):
        return ""
    decomposed = unicodedata.normalize("NFD", str(text))
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def normalize_punctuation_stripped(text: Any) -> str:
    """Menghapus seluruh spasi dan tanda baca ASCII/CJK serta me-lowercase teks untuk deduplikasi."""
    if _is_missing(text):
        return ""
    chars: list[str] = []
    for ch in str(text):
        if ch.isspace() or ch in _EXTRA_STRIP_PUNCT_CHARS:
            continue
        if unicodedata.category(ch).startswith("P"):
            continue
        chars.append(ch.lower())
    return "".join(chars)


def clean_pipe_tokens(value: Any, sep: str = "|") -> list[str]:
    """Memecah kolom multi-nilai (mis. `|` atau `;`) menjadi list unik berurutan tanpa elemen kosong."""
    if _is_missing(value):
        return []
    raw_items: Sequence[Any]
    if isinstance(value, (list, tuple)):
        raw_items = value
    else:
        raw_items = [value]

    tokens: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if _is_missing(item):
            continue
        for part in str(item).split(sep):
            cleaned = part.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                tokens.append(cleaned)
    return tokens


def strip_internal_fields(record: dict[str, Any]) -> dict[str, Any]:
    """Menghapus seluruh key internal berawalan '_' sebelum serialisasi respons API."""
    return {k: v for k, v in record.items() if not str(k).startswith("_")}


def parse_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    """Mengurai float secara aman dari nilai numerik maupun teks mata uang/persentase."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else default

    text = str(value).strip()
    if not text:
        return default

    try:
        direct = float(text.replace(",", ""))
        if math.isfinite(direct):
            return direct
    except ValueError:
        pass

    cleaned = re.sub(r"[,¥$€£₹%a-zA-Z\s]+", "", text)
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return default
    try:
        parsed = float(match.group(0))
        return parsed if math.isfinite(parsed) else default
    except ValueError:
        return default


def parse_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    """Mengurai integer secara aman (termasuk string float seperti '30.0' atau '1,234 reviews')."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value)) if math.isfinite(value) else default

    text = str(value).strip()
    if not text:
        return default

    no_commas = text.replace(",", "")
    try:
        direct = float(no_commas)
        if math.isfinite(direct):
            return int(round(direct))
    except ValueError:
        pass

    match = re.search(r"-?\d+(?:\.\d+)?", no_commas)
    if not match:
        return default
    try:
        parsed = float(match.group(0))
        return int(round(parsed)) if math.isfinite(parsed) else default
    except ValueError:
        return default


def has_explicit_bool(value: Any) -> Optional[bool]:
    """Mengembalikan True/False bila nilai boolean eksplisit, atau None jika kosong/tidak diketahui."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if math.isnan(value):
            return None
        if value == 1:
            return True
        if value == 0:
            return False
        return None

    text = str(value).strip().lower()
    if text in _EXPLICIT_TRUE_VALUES:
        return True
    if text in _EXPLICIT_FALSE_VALUES:
        return False
    return None


def as_bool(value: Any, default: bool = False) -> bool:
    """Mengonversi nilai boolean eksplisit ke bool dengan nilai default jika tidak diketahui."""
    parsed = has_explicit_bool(value)
    return default if parsed is None else parsed


def load_table_rows(
    table_name: str,
    *,
    columns: Optional[Sequence[str]] = None,
    exclude_columns: Optional[Sequence[str]] = None,
    limit: int = 5000,
    db_path: Optional[Path] = None,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Memuat baris tabel SQLite dengan proyeksi kolom eksplisit (anti-`SELECT *` & anti-injeksi)."""
    if not isinstance(table_name, str) or table_name not in db.TABLE_CSV_MAP:
        raise ValueError(f"Nama tabel tidak valid atau tidak terdaftar: {table_name!r}")

    safe_limit = max(1, int(limit))
    db.ensure_db_initialized(db_path)
    conn = db._connect(db_path)
    try:
        actual_columns = db._get_table_columns(conn, table_name)
        if not actual_columns:
            return [], set()

        available_columns = set(actual_columns)
        actual_lookup = {col.lower(): col for col in actual_columns}

        if columns is not None:
            selected_cols: list[str] = []
            seen: set[str] = set()
            for req_col in columns:
                matched = actual_lookup.get(str(req_col).strip().lower())
                if matched and matched not in seen:
                    seen.add(matched)
                    selected_cols.append(matched)
        else:
            selected_cols = list(actual_columns)

        if exclude_columns:
            excluded_set = {str(col).strip().lower() for col in exclude_columns if str(col).strip()}
            selected_cols = [col for col in selected_cols if col.lower() not in excluded_set]

        if not selected_cols:
            return [], available_columns

        select_sql = ", ".join(db._quote_ident(col) for col in selected_cols)
        rows = conn.execute(
            f"SELECT {select_sql} FROM {db._quote_ident(table_name)} LIMIT ?",
            (safe_limit,),
        ).fetchall()
        return [db._format_row(row, selected_cols) for row in rows], available_columns
    finally:
        conn.close()


class StudioQueryResult(TypedDict):
    """Kontrak hasil query terstruktur untuk seluruh modul Studio & Sub-Agent."""

    records: list[dict[str, Any]]
    total_matches: int
    relaxed_steps: list[str]
    relaxed_notice: Optional[str]
    meta: dict[str, Any]


_CONSTRAINT_EXACT_LABELS: dict[str, str] = {
    "no_pork": "tanpa babi (no_pork)",
    "no_alcohol": "tanpa alkohol (no_alcohol)",
    "no_seafood": "tanpa seafood",
    "not_spicy": "tidak pedas",
    "vegetarian": "vegetarian",
}

_TIME_BUDGET_LABELS: dict[str, str] = {
    "movie": "durasi film",
    "short_series": "serial singkat",
    "marathon": "serial maraton",
}


def _humanize_constraint_label(raw: str) -> str:
    """Mengubah token filter teknis menjadi label Bahasa Indonesia ramah pengguna."""
    text = str(raw or "").strip()
    if not text:
        return ""
    low = text.lower()
    if low in _CONSTRAINT_EXACT_LABELS:
        return _CONSTRAINT_EXACT_LABELS[low]

    m = re.match(r"^min_rating\s*>=\s*([0-9]+(?:\.[0-9]+)?)$", text, re.IGNORECASE)
    if m:
        return f"rating minimal {m.group(1)}"

    m = re.match(r"^min_votes\s*>=\s*(\d+)$", text, re.IGNORECASE)
    if m:
        votes_fmt = f"{int(m.group(1)):,}".replace(",", ".")
        return f"minimal {votes_fmt} voter"

    m = re.match(r"^min_year\s*>=\s*(\d{4})$", text, re.IGNORECASE)
    if m:
        return f"tahun rilis minimal {m.group(1)}"

    m = re.match(r"^max_budget\s*<=\s*([0-9]+(?:\.[0-9]+)?)$", text, re.IGNORECASE)
    if m:
        return f"anggaran maksimal ¥{m.group(1)}"

    m = re.match(r"^avoid_genres\s*=\s*(.+)$", text, re.IGNORECASE)
    if m:
        val = m.group(1).strip().strip("'\"")
        return f"hindari genre {val}"

    m = re.match(r"^time_budget\s*=\s*['\"]?([a-z_]+)['\"]?$", text, re.IGNORECASE)
    if m:
        val = m.group(1).lower()
        return _TIME_BUDGET_LABELS.get(val, f"durasi {val}")

    m = re.match(r"^status\s*=\s*['\"]?([^'\"]+)['\"]?$", text, re.IGNORECASE)
    if m:
        val = m.group(1).strip()
        return "status masih tayang" if val.lower() == "airing" else f"status {val}"

    m = re.match(r"^region\s*=\s*['\"]?([^'\"]+)['\"]?$", text, re.IGNORECASE)
    if m:
        return f"wilayah {m.group(1).strip()}"

    m = re.match(r"^category\s*=\s*['\"]?([^'\"]+)['\"]?$", text, re.IGNORECASE)
    if m:
        return f"kategori '{m.group(1).strip()}'"

    m = re.match(r"^keyword\s*=\s*['\"]?([^'\"]+)['\"]?$", text, re.IGNORECASE)
    if m:
        return f"kata kunci '{m.group(1).strip()}'"

    m = re.match(r"^main_ingredient\s*=\s*['\"]?([^'\"]+)['\"]?$", text, re.IGNORECASE)
    if m:
        return f"bahan utama '{m.group(1).strip()}'"

    return text


def format_relaxed_notice(
    relaxed_steps: Sequence[str],
    *,
    hard_constraints_kept: Sequence[str] = (),
) -> Optional[str]:
    """Menyusun catatan transparan saat filter lunak dilonggarkan sambil menjaga syarat keras."""
    cleaned_steps: list[str] = []
    seen_steps: set[str] = set()
    for step in relaxed_steps:
        text = _humanize_constraint_label(step)
        if text and text not in seen_steps:
            seen_steps.add(text)
            cleaned_steps.append(text)

    if not cleaned_steps:
        return None

    cleaned_hard: list[str] = []
    seen_hard: set[str] = set()
    for item in hard_constraints_kept:
        text = _humanize_constraint_label(item)
        if text and text not in seen_hard:
            seen_hard.add(text)
            cleaned_hard.append(text)

    if cleaned_hard:
        return (
            f"Filter {', '.join(cleaned_steps)} dilonggarkan otomatis karena 0 hasil cocok persis, "
            f"sementara syarat keras ({', '.join(cleaned_hard)}) tetap terkunci."
        )
    return f"Filter {', '.join(cleaned_steps)} dilonggarkan otomatis karena 0 hasil cocok persis."
