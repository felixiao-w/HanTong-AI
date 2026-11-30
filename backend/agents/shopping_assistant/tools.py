"""Tool LangChain SQLite untuk Mandarin Shopping Assistant Agent."""

import json
from typing import Any, Dict, Optional, Union

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: shopping_assistant)
# 1. Taruh file CSV Kaggle kamu di folder `data/06_ecommerce_products.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `products` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["product_name", "category", "price_cny", "rating", "specs"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "product_zh",
    "pinyin",
    "product_id",
    "category",
    "price_cny",
    "platform",
    "rating",
    "key_specs_id",
    "buyer_phrase_zh",
]


@tool
def search_products(
    query: str = "",
    category: Optional[str] = None,
    max_price: Optional[Union[float, int]] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = False,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari produk e-commerce berbahasa Mandarin dari tabel SQLite `products` dengan filter harga & pengurutan."""
    filters: Dict[str, Any] = {}
    if category:
        filters["category"] = category
    if max_price is not None:
        filters["max_price"] = max_price

    records = search_table_ranked(
        table_name="products",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters or None,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "products",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_product_stats(
    category: Optional[str] = None,
    max_price: Optional[Union[float, int]] = None,
    group_by: str = "category",
) -> str:
    """HANYA dipakai jika pengguna menanyakan total produk, harga min/max/rata-rata, atau distribusi kategori di tabel `products`."""
    filters: Dict[str, Any] = {}
    if category:
        filters["category"] = category
    if max_price is not None:
        filters["max_price"] = max_price

    stats = get_table_aggregate(
        table_name="products",
        group_by_col=group_by,
        numeric_col="price",
        filters=filters or None,
    )
    return json.dumps(
        {
            "table": "products",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
