"""Tool LangChain SQLite untuk Hanzi Stroke & Character Agent."""

import json
import re
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

from backend.core import db

SELECTED_COLUMNS = [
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
    "stroke_order_summary",
]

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


def normalize_etymology_type(value: Optional[str]) -> Optional[str]:
    """Menormalisasi istilah tipe etimologi (Indonesia/Inggris/Mandarin) ke nilai dataset."""
    if not value:
        return None
    cleaned = re.sub(r"\s+", " ", str(value)).strip().lower()
    if not cleaned:
        return None
    return _ETYMOLOGY_ALIASES.get(cleaned, cleaned)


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

    if structure_type is not None and str(structure_type).strip():
        filters["structure_type"] = str(structure_type).strip()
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
