"""Tool LangChain SQLite untuk Chinese Culinary & Menu Agent."""

import json
from typing import Any, Dict, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: culinary_menu)
# 1. Taruh file CSV Kaggle kamu di folder `data/05_chinese_culinary_menu.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `culinary` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["dish_zh", "pinyin", "region", "flavor_profile", "main_ingredients"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "dish_zh",
    "pinyin",
    "dish_id",
    "region",
    "flavor_profile",
    "main_ingredients",
    "spicy_level",
    "halal_note",
    "description_id",
]


@tool
def search_culinary(
    query: str = "",
    region: Optional[str] = None,
    flavor: Optional[str] = None,
    ingredient: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari dan merekomendasikan hidangan Tiongkok dari tabel SQLite `culinary`.

    Filter `region`, `flavor`, dan `ingredient` mendukung pencocokan substring fleksibel (misal flavor='pedas', region='Sichuan').
    """
    filters: Dict[str, Any] = {}
    if region:
        filters["region"] = region
    if flavor:
        filters["flavor"] = flavor
    if ingredient:
        filters["ingredient"] = ingredient

    records = search_table_ranked(
        table_name="culinary",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters or None,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "culinary",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_culinary_stats(
    region: Optional[str] = None,
    group_by: str = "region",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah total menu atau distribusi daerah kuliner — JANGAN dipakai untuk rekomendasi menu."""
    filters: Optional[Dict[str, Any]] = {"region": region} if region else None
    stats = get_table_aggregate(
        table_name="culinary",
        group_by_col=group_by,
        filters=filters,
    )
    return json.dumps(
        {
            "table": "culinary",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
