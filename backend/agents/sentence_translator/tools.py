"""Tool LangChain SQLite untuk Mandarin Sentence & Translator Agent."""

import json
from typing import Any, Dict, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: sentence_translator)
# 1. Taruh file CSV Kaggle kamu di folder `data/02_mandarin_sentences.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `sentences` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["category", "mandarin", "pinyin", "indonesian"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "category",
    "mandarin",
    "pinyin",
    "indonesian",
    "grammar_note",
]


@tool
def search_sentences(
    keyword: str = "",
    query: str = "",
    category: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari pola kalimat, terjemahan, dan contoh kalimat praktis dari tabel SQLite `sentences`.

    Isi `keyword` dengan kata kunci Bahasa Indonesia atau Mandarin (misal 'memesan', 'pedas', '麻婆豆腐'); `category` bersifat opsional.
    """
    search_text = keyword or query
    filters: Optional[Dict[str, Any]] = {"category": category} if category else None
    records = search_table_ranked(
        table_name="sentences",
        query=search_text,
        selected_columns=SELECTED_COLUMNS,
        filters=filters,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "sentences",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_sentences_stats(
    category: Optional[str] = None,
    group_by: str = "category",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah total atau distribusi kategori kalimat di tabel `sentences`."""
    filters: Optional[Dict[str, Any]] = {"category": category} if category else None
    stats = get_table_aggregate(
        table_name="sentences",
        group_by_col=group_by,
        filters=filters,
    )
    return json.dumps(
        {
            "table": "sentences",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
