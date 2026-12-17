"""Tool LangChain SQLite untuk Hanzi Stroke & Character Agent."""

import json
import math
import re
from typing import Any, Dict, List, Optional, Sequence

from langchain_core.tools import tool

from backend.core import db
from backend.core.domain_utils import (
    as_bool,
    parse_float,
    parse_int,
    strip_internal_fields,
    to_pinyin,
)

HANZI_COLUMNS = [
    "character",
    "pinyin",
    "definition",
    "radical",
    "stroke_count",
    "stroke_complexity",
    "decomposition",
    "structure_type",
    "etymology_type",
    "etymology_hint",
    "semantic_component",
    "phonetic_component",
    "stroke_order_summary",
    "turning_stroke_count",
    "total_stroke_length",
    "is_polyphonic",
    "unicode_block",
]

SELECTED_COLUMNS = list(HANZI_COLUMNS)

_STRUCTURE_ALIASES: Dict[str, str] = {
    "left-right": "Kiri-Kanan",
    "left_right": "Kiri-Kanan",
    "left right": "Kiri-Kanan",
    "kiri-kanan": "Kiri-Kanan",
    "kiri kanan": "Kiri-Kanan",
    "top-bottom": "Atas-Bawah",
    "top_bottom": "Atas-Bawah",
    "top bottom": "Atas-Bawah",
    "atas-bawah": "Atas-Bawah",
    "atas bawah": "Atas-Bawah",
    "overlaid": "Tumpuk",
    "tumpuk": "Tumpuk",
    "unbreakable": "Atomik",
    "atomik": "Atomik",
    "dasar": "Atomik",
    "full surround": "Keliling Penuh",
    "full-surround": "Keliling Penuh",
    "keliling penuh": "Keliling Penuh",
    "upper-left": "Keliling Kiri-Atas",
    "lower-left": "Keliling Kiri-Bawah",
    "upper-right": "Keliling Kanan-Atas",
    "surround above": "Keliling Atas",
    "surround left": "Keliling Kiri",
    "surround below": "Keliling Bawah",
}

_CJK_CHAR_RE = re.compile(
    r"[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]"
)

_ETYMOLOGY_ALIASES: Dict[str, str] = {
    "pictophonetic": "pictophonetic",
    "piktofonetik": "pictophonetic",
    "phono-semantic": "pictophonetic",
    "phonosemantic": "pictophonetic",
    "phono semantic": "pictophonetic",
    "bentuk-bunyi": "pictophonetic",
    "bentuk bunyi": "pictophonetic",
    "xingsheng": "pictophonetic",
    "形声": "pictophonetic",
    "ideographic": "ideographic",
    "ideografis": "ideographic",
    "ideogram": "ideographic",
    "huiyi": "ideographic",
    "会意": "ideographic",
    "pictographic": "pictographic",
    "piktografis": "pictographic",
    "piktogram": "pictographic",
    "xiangxing": "pictographic",
    "象形": "pictographic",
    "unknown": "unknown",
    "tidak diketahui": "unknown",
}

_GENERIC_HANZI_WORDS = {
    "radikal", "radical", "bushou", "goresan", "stroke", "strokes", "hanzi",
    "karakter", "aksara", "huruf", "maksimal", "maks", "max", "minimal", "min",
    "kurang", "lebih", "dari", "sampai", "hingga", "bawah", "atas", "paling",
    "banyak", "sedikit", "tidak", "bedah", "cari", "carikan", "tampilkan",
    "berikan", "daftar", "contoh", "yang", "dengan", "untuk", "dan", "atau",
    "di", "ke", "metode", "pembentukan", "etimologi", "etymology", "struktur",
    "geometri", "tingkat", "kesulitan", "pictophonetic", "piktofonetik",
    "ideographic", "ideografis", "pictographic", "piktografis", "piktogram",
    "ideogram", "jumlah", "urutan", "tulis", "penulisan", "mandarin", "tiongkok",
    "china", "tolong", "saya", "dong", "ya", "apa", "saja", "memiliki", "punya",
    "beradikal",
}


def extract_unique_cjk_chars(text: str) -> List[str]:
    """Mengekstrak karakter Hanzi/CJK unik secara berurutan sesuai kemunculan."""
    chars: List[str] = []
    seen: set[str] = set()
    for ch in _CJK_CHAR_RE.findall(text or ""):
        if ch not in seen:
            seen.add(ch)
            chars.append(ch)
    return chars


def _clean_text(value: Any) -> str:
    """Membersihkan nilai teks opsional secara aman terhadap None maupun NaN."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


def normalize_etymology_type(value: Optional[str]) -> Optional[str]:
    """Menormalisasi istilah tipe etimologi (Indonesia/Inggris/Mandarin) ke nilai dataset."""
    if not value:
        return None
    cleaned = re.sub(r"\s+", " ", str(value)).strip().lower()
    if not cleaned:
        return None
    return _ETYMOLOGY_ALIASES.get(cleaned, cleaned)


def normalize_structure_type(value: Optional[str]) -> Optional[str]:
    """Menormalisasi istilah struktur geometri Hanzi (misal `'Left-Right'` -> `'Kiri-Kanan'`)."""
    if not value:
        return None
    cleaned = re.sub(r"\s+", " ", str(value)).strip()
    if not cleaned:
        return None
    return _STRUCTURE_ALIASES.get(cleaned.lower(), cleaned)


def split_stroke_steps(stroke_order_summary: Any) -> List[Dict[str, Any]]:
    """Memecah ringkasan urutan goresan menjadi array langkah bernomor yang rapi."""
    raw = _clean_text(stroke_order_summary)
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r"\s*(?:→|->)\s*", raw) if p.strip()]
    return [{"step": idx, "stroke": part} for idx, part in enumerate(parts, start=1)]


def normalize_hanzi_card(record: Dict[str, Any], show_pinyin: bool = True) -> Dict[str, Any]:
    """Menormalisasi baris `hanzi_strokes` lengkap dengan 6 kolom EDA + kompatibilitas dummy."""
    char = _clean_text(record.get("character"))
    pinyin_raw = _clean_text(record.get("pinyin")) or (to_pinyin(char) if char else "")
    stroke_summary = _clean_text(
        record.get("stroke_order_summary") or record.get("stroke_order")
    )
    definition = _clean_text(record.get("definition") or record.get("meaning_id"))
    decomposition = _clean_text(record.get("decomposition") or record.get("components"))
    etymology_hint = _clean_text(record.get("etymology_hint") or record.get("mnemonic"))
    steps = split_stroke_steps(stroke_summary)
    stroke_count = parse_int(record.get("stroke_count")) or len(steps)
    turning_count = parse_int(record.get("turning_stroke_count"), default=0) or 0
    total_len = parse_float(record.get("total_stroke_length"), default=0.0) or 0.0

    return strip_internal_fields(
        {
            "character": char,
            "pinyin": pinyin_raw if show_pinyin else "",
            "pinyin_raw": pinyin_raw,
            "definition": definition,
            "radical": _clean_text(record.get("radical")),
            "stroke_count": stroke_count,
            "stroke_complexity": _clean_text(record.get("stroke_complexity")),
            "decomposition": decomposition,
            "structure_type": _clean_text(record.get("structure_type")),
            "etymology_type": _clean_text(record.get("etymology_type")),
            "etymology_hint": etymology_hint,
            "stroke_order_summary": stroke_summary,
            "stroke_steps": steps,
            "semantic_component": _clean_text(record.get("semantic_component")),
            "phonetic_component": _clean_text(record.get("phonetic_component")),
            "turning_stroke_count": turning_count,
            "total_stroke_length": round(total_len, 1),
            "is_polyphonic": as_bool(record.get("is_polyphonic"), default=False),
            "unicode_block": _clean_text(record.get("unicode_block")),
        }
    )


def build_comparison_matrix(
    cards: Sequence[Dict[str, Any]],
    *,
    ai_memory_tip: Optional[str] = None,
) -> Dict[str, Any]:
    """Menyusun matriks pembeda deterministik untuk 2-4 karakter Hanzi mirip (lengkap Memory Decoder)."""
    card_list = list(cards)
    radicals = [f"{c['character']}: {c.get('radical') or '-'}" for c in card_list]
    strokes = [f"{c['character']}: {c.get('stroke_count') or 0} goresan" for c in card_list]
    structures = [
        f"{c['character']}: {c.get('decomposition') or '-'} ({c.get('structure_type') or '-'})"
        for c in card_list
    ]
    first_strokes = [
        f"{c['character']}: {c['stroke_steps'][0]['stroke'] if c.get('stroke_steps') else '-'}"
        for c in card_list
    ]

    has_components = any(
        c.get("semantic_component") or c.get("phonetic_component") for c in card_list
    )
    component_diff = (
        [
            f"{c['character']}: makna {c.get('semantic_component') or '-'}, bunyi {c.get('phonetic_component') or '-'}"
            for c in card_list
        ]
        if has_components
        else []
    )

    key_differences: List[str] = []
    if len({c.get("radical") for c in card_list}) > 1:
        key_differences.append("Radikal berbeda: " + "; ".join(radicals))
    if len({c.get("stroke_count") for c in card_list}) > 1:
        key_differences.append("Jumlah goresan berbeda: " + "; ".join(strokes))
    if len({c.get("decomposition") for c in card_list}) > 1:
        key_differences.append("Struktur/komponen IDS berbeda: " + "; ".join(structures))
    if component_diff:
        key_differences.append("Komponen Makna & Bunyi: " + "; ".join(component_diff))
    if not key_differences:
        key_differences.append(
            "Perhatikan posisi titik/komponen serta arti masing-masing karakter."
        )

    fallback_tip = (
        f"Tips anti-tertukar ({''.join(c['character'] for c in card_list)}): "
        + " | ".join(key_differences)
    )
    tip_text = (
        str(ai_memory_tip).strip()
        if ai_memory_tip and str(ai_memory_tip).strip()
        else fallback_tip
    )

    return {
        "characters": [c["character"] for c in card_list],
        "radical_diff": radicals,
        "stroke_count_diff": strokes,
        "structure_ids_diff": structures,
        "first_stroke_diff": first_strokes,
        "component_diff": component_diff,
        "key_differences": key_differences,
        "ai_memory_tip": tip_text,
    }


def _is_generic_hanzi_query(text: str) -> bool:
    """Mengembalikan True jika query hanya berisi kata niat/angka tanpa target karakter."""
    if _CJK_CHAR_RE.search(text or ""):
        return False
    tokens = re.findall(r"[A-Za-z0-9_]+", (text or "").lower())
    if not tokens:
        return True
    return all(tok.isdigit() or tok in _GENERIC_HANZI_WORDS for tok in tokens)


def _build_hanzi_filters(
    radical: Optional[str] = None,
    min_strokes: Optional[int] = None,
    max_strokes: Optional[int] = None,
    etymology_type: Optional[str] = None,
    structure_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Menyusun dictionary filter terstruktur untuk tabel `hanzi_strokes`."""
    filters: Dict[str, Any] = {}
    if radical is not None and str(radical).strip():
        rad_chars = extract_unique_cjk_chars(str(radical))
        filters["radical"] = rad_chars[0] if rad_chars else str(radical).strip()
    if min_strokes is not None:
        filters["min_stroke_count"] = int(min_strokes)
    if max_strokes is not None:
        filters["max_stroke_count"] = int(max_strokes)

    norm_ety = normalize_etymology_type(etymology_type)
    if norm_ety:
        filters["etymology_type"] = norm_ety

    norm_struct = normalize_structure_type(structure_type)
    if norm_struct:
        filters["structure_type"] = norm_struct
    return filters


def _lookup_exact_characters(
    chars: List[str],
    filters: Optional[Dict[str, Any]] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = False,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Mengambil baris karakter Hanzi secara presisi berdasarkan kolom `character`."""
    if not chars:
        return []

    db.ensure_db_initialized()
    safe_limit = max(1, min(int(limit), 20))
    conn = db._connect()
    try:
        actual_columns = db._get_table_columns(conn, "hanzi_strokes")
        if not actual_columns:
            return []

        output_columns = db.resolve_columns(actual_columns, SELECTED_COLUMNS)
        char_col = db._resolve_column_name("character", actual_columns)
        if not output_columns or not char_col:
            return []

        fetch_columns = list(output_columns)
        if char_col not in fetch_columns:
            fetch_columns.append(char_col)

        select_cols_sql = ", ".join(f"t.{db._quote_ident(col)}" for col in fetch_columns)
        placeholders = ", ".join("?" for _ in chars)
        where_clauses = [
            f"TRIM(COALESCE(CAST(t.{db._quote_ident(char_col)} AS TEXT), '')) IN ({placeholders})"
        ]
        filter_clauses, filter_params = db._build_filter_clauses(
            filters=filters,
            actual_columns=actual_columns,
            table_alias="t",
        )
        where_clauses.extend(filter_clauses)

        sort_col = db._resolve_column_name(sort_by or "", actual_columns) if sort_by else None
        sort_dir = "DESC" if sort_desc else "ASC"
        order_sql = (
            f"t.{db._quote_ident(sort_col)} {sort_dir}, t.rowid ASC"
            if sort_col
            else "t.rowid ASC"
        )

        sql = (
            f"SELECT {select_cols_sql} "
            f"FROM {db._quote_ident('hanzi_strokes')} AS t "
            f"WHERE {' AND '.join(where_clauses)} "
            f"ORDER BY {order_sql}"
        )
        rows = conn.execute(sql, [*chars, *filter_params]).fetchall()
        if not rows:
            return []

        if sort_col is None:
            order_index = {ch: idx for idx, ch in enumerate(chars)}
            rows = sorted(
                rows,
                key=lambda r: order_index.get(str(r[char_col] or "").strip(), len(chars)),
            )

        return [db._format_row(row, output_columns) for row in rows[:safe_limit]]
    finally:
        conn.close()


def query_hanzi_records(
    query: str = "",
    radical: Optional[str] = None,
    min_strokes: Optional[int] = None,
    max_strokes: Optional[int] = None,
    etymology_type: Optional[str] = None,
    structure_type: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = False,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Menjalankan pencarian karakter tunggal/majemuk atau filter radikal/goresan/etimologi."""
    raw_query = (query or "").strip()
    filters = _build_hanzi_filters(
        radical=radical,
        min_strokes=min_strokes,
        max_strokes=max_strokes,
        etymology_type=etymology_type,
        structure_type=structure_type,
    )

    cjk_chars = extract_unique_cjk_chars(raw_query)
    effective_query = raw_query

    # Jika CJK di query hanya mengulang karakter radikal filter, jalankan query filter murni.
    if filters.get("radical") and cjk_chars and all(ch == filters["radical"] for ch in cjk_chars):
        cjk_chars = []
        effective_query = _CJK_CHAR_RE.sub(" ", raw_query).strip()

    if cjk_chars:
        return _lookup_exact_characters(
            chars=cjk_chars,
            filters=filters or None,
            sort_by=sort_by,
            sort_desc=sort_desc,
            limit=limit,
        )

    if filters and effective_query and _is_generic_hanzi_query(effective_query):
        effective_query = ""

    effective_sort_by = sort_by
    if (
        not effective_sort_by
        and (min_strokes is not None or max_strokes is not None)
        and not effective_query
    ):
        effective_sort_by = "stroke_count"

    return db.search_table_ranked(
        table_name="hanzi_strokes",
        query=effective_query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters or None,
        sort_by=effective_sort_by,
        sort_desc=sort_desc,
        limit=limit,
        extract_cjk_chars=False,
    )


@tool
def get_hanzi_strokes(
    query: str = "",
    radical: Optional[str] = None,
    min_strokes: Optional[int] = None,
    max_strokes: Optional[int] = None,
    etymology_type: Optional[str] = None,
    structure_type: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = False,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk membedah karakter Hanzi tunggal/majemuk atau memfilter radikal, goresan, dan etimologi dari tabel SQLite `hanzi_strokes`.

    Isi `query` dengan karakter Hanzi target (misal '你', '国', '麻婆豆腐') atau kata kunci definisi;
    kosongkan `query` jika hanya ingin memfilter berdasarkan `radical` (misal '氵', '亻', '口'),
    rentang goresan (`min_strokes`, `max_strokes`), `etymology_type` ('pictophonetic', 'ideographic', 'pictographic'),
    atau `structure_type`.
    """
    records = query_hanzi_records(
        query=query,
        radical=radical,
        min_strokes=min_strokes,
        max_strokes=max_strokes,
        etymology_type=etymology_type,
        structure_type=structure_type,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "hanzi_strokes",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_hanzi_stats(
    radical: Optional[str] = None,
    min_strokes: Optional[int] = None,
    max_strokes: Optional[int] = None,
    etymology_type: Optional[str] = None,
    structure_type: Optional[str] = None,
    group_by: str = "radical",
) -> str:
    """HANYA dipakai jika pengguna menanyakan total karakter, rata-rata/min/max jumlah goresan, radikal terbanyak (`group_by='radical'`), atau distribusi kategori (`etymology_type`, `stroke_complexity`, `structure_type`)."""
    filters = _build_hanzi_filters(
        radical=radical,
        min_strokes=min_strokes,
        max_strokes=max_strokes,
        etymology_type=etymology_type,
        structure_type=structure_type,
    )
    stats = db.get_table_aggregate(
        table_name="hanzi_strokes",
        group_by_col=group_by,
        numeric_col="stroke_count",
        filters=filters or None,
    )
    return json.dumps(
        {
            "table": "hanzi_strokes",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
