"""Tool LangChain SQLite untuk Chinese Drama & Movie Recommender Agent."""

import json
from typing import Any, Dict, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: drama_recommender)
# 1. Taruh file CSV Kaggle kamu di folder `data/04_chinese_dramas_movies.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `dramas` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["title", "listed_in", "release_year", "description"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "title_zh",
    "pinyin",
    "title_en",
    "genre",
    "year",
    "rating",
    "difficulty_hsk",
    "synopsis_id",
]


@tool
def search_dramas(
    query: str = "",
    genre: Optional[str] = None,
    min_year: Optional[int] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari rekomendasi drama dan film Tiongkok dari tabel SQLite `dramas` dengan filter genre dan tahun."""
    filters: Dict[str, Any] = {}
    if genre:
        filters["genre"] = genre
    if min_year is not None:
        filters["min_year"] = min_year

    records = search_table_ranked(
        table_name="dramas",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters or None,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "dramas",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_drama_stats(
    genre: Optional[str] = None,
    min_year: Optional[int] = None,
    group_by: str = "type",
) -> str:
    """HANYA dipakai jika pengguna menanyakan total tayangan, rata-rata rating, atau distribusi kategori di tabel `dramas`."""
    filters: Dict[str, Any] = {}
    if genre:
        filters["genre"] = genre
    if min_year is not None:
        filters["min_year"] = min_year

    stats = get_table_aggregate(
        table_name="dramas",
        group_by_col=group_by,
        numeric_col="rating",
        filters=filters or None,
    )
    return json.dumps(
        {
            "table": "dramas",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
