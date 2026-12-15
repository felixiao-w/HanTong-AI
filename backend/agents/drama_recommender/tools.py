"""Tool LangChain SQLite untuk Chinese Drama & Movie Recommender Agent."""

import json
from typing import Any, Dict, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# Kolom yang dikirim ke LLM (nama persis seperti header CSV).
# Pencarian tetap memakai SEMUA kolom CSV; ini hanya kolom yang ditampilkan.
SELECTED_COLUMNS = [
    "title_en",      # judul Inggris
    "title_native",  # judul Mandarin (Hanzi)
    "genres",        # genre, dipisah "|"
    "year",          # tahun rilis
    "rating_mdl",    # rating MyDramaList (skala 0-10)
    "synopsis",      # sinopsis (bahasa Inggris)
]


def _build_filters(
    genre: Optional[str],
    min_year: Optional[int],
    min_rating: Optional[float] = None,
    min_votes: Optional[int] = None,
) -> Dict[str, Any]:
    # Hanya judul berstatus released (judul airing belum punya rating final).
    # Jika kolom `status` tidak ada di CSV, filter ini diabaikan otomatis.
    filters: Dict[str, Any] = {"status": "released"}
    if genre:
        filters["genre"] = genre
    if min_year is not None:
        filters["min_year"] = min_year
    if min_rating is not None:
        filters["min_rating_mdl"] = min_rating
    if min_votes is not None:
        filters["min_mdl_votes"] = min_votes
    return filters


@tool
def search_dramas(
    query: str = "",
    genre: Optional[str] = None,
    min_year: Optional[int] = None,
    min_rating: Optional[float] = None,
    min_votes: Optional[int] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari dan merekomendasikan drama Tiongkok dari tabel SQLite `dramas`.

    Parameter:
    - query: judul (Inggris atau Hanzi) atau kata kunci. Kosongkan jika hanya memakai filter.
    - genre: satu genre dalam bahasa Inggris, mis. "Romance", "Historical", "Fantasy", "Comedy".
    - min_year: tahun rilis minimum.
    - min_rating: rating MyDramaList minimum (skala 0-10).
    - min_votes: jumlah votes minimum. Gunakan sekitar 1000 untuk rekomendasi "terbaik"
      agar rating berasal dari banyak penilai.
    - sort_by: salah satu "rating_mdl", "mdl_votes", atau "year". Kosongkan untuk urutan relevansi.
    - sort_desc: True = nilai terbesar dulu.
    - limit: jumlah hasil (maks 20).
    """
    records = search_table_ranked(
        table_name="dramas",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=_build_filters(genre, min_year, min_rating, min_votes),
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
    group_by: str = "year",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah drama, rata-rata rating MyDramaList,
    atau distribusi per tahun di tabel `dramas`. group_by yang aman: "year".
    Genre tidak bisa dipakai sebagai group_by karena satu judul punya beberapa genre.
    """
    stats = get_table_aggregate(
        table_name="dramas",
        group_by_col=group_by,
        numeric_col="rating_mdl",
        filters=_build_filters(genre, min_year),
    )
    return json.dumps(
        {
            "table": "dramas",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )