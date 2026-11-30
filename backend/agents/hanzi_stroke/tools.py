"""Tool LangChain SQLite untuk Hanzi Stroke & Character Agent."""

import json
from typing import Any, Dict, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: hanzi_stroke)
# 1. Taruh file CSV Kaggle kamu di folder `data/03_hanzi_radicals_strokes.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `hanzi_strokes` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["character", "pinyin", "radical", "stroke_count", "stroke_order"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "character",
    "pinyin",
    "meaning_id",
    "radical",
    "stroke_count",
    "stroke_order",
    "components",
    "mnemonic",
]


@tool
def get_hanzi_strokes(
    query: str = "",
    radical: Optional[str] = None,
    max_strokes: Optional[int] = None,
    sort_by: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk membedah karakter Hanzi, radikal, jumlah goresan, dan urutan tulis dari tabel SQLite `hanzi_strokes`.

    Isi `query` dengan karakter Hanzi target (misal '麻婆豆腐') atau kata kunci; tiap karakter Hanzi diekstrak otomatis.
    """
    filters: Dict[str, Any] = {}
    if radical:
        filters["radical"] = radical
    if max_strokes is not None:
        filters["max_stroke_count"] = max_strokes

    records = search_table_ranked(
        table_name="hanzi_strokes",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters or None,
        sort_by=sort_by,
        sort_desc=False,
        limit=limit,
        extract_cjk_chars=True,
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
    max_strokes: Optional[int] = None,
    group_by: str = "radical",
) -> str:
    """HANYA dipakai jika pengguna menanyakan total karakter, rata-rata goresan, atau distribusi radikal — JANGAN dipakai untuk membedah karakter tertentu."""
    filters: Dict[str, Any] = {}
    if radical:
        filters["radical"] = radical
    if max_strokes is not None:
        filters["max_stroke_count"] = max_strokes

    stats = get_table_aggregate(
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
