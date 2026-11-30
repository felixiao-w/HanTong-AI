"""Tool LangChain SQLite untuk HSK Flashcard & Quiz Agent."""

import json
from typing import Any, Dict, Optional, Union

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

# ==============================================================================
# REMINDER WAJIB UNTUK ANGGOTA TIM (CABANG: hsk_quiz)
# 1. Taruh file CSV Kaggle kamu di folder `data/01_hsk_vocabulary.csv`.
# 2. Jalankan server backend, lalu buka: http://127.0.0.1:8000/api/v1/db/stats
# 3. Lihat daftar `columns` milik tabel `hsk_vocab` di endpoint tersebut.
# 4. GANTI isi `SELECTED_COLUMNS` di bawah ini dengan 4-6 nama kolom TERPENTING
#    dari CSV Kaggle kamu (abaikan kolom URL gambar, link, atau ID acak).
#    Contoh: SELECTED_COLUMNS = ["hsk_level", "hanzi", "pinyin", "meaning_id"]
# 5. Kamu TIDAK PERLU me-rename kolom di file CSV atau Jupyter Notebook!
# ==============================================================================
SELECTED_COLUMNS = [
    "hsk_level",
    "hanzi",
    "pinyin",
    "meaning_id",
    "part_of_speech",
    "example_sentence",
]


@tool
def get_hsk_vocab(
    query: str = "",
    level: Optional[Union[str, int]] = None,
    hsk_level: Optional[Union[str, int]] = None,
    sort_by: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mengambil daftar kosakata, flashcard, latihan, atau kuis HSK dari tabel SQLite `hsk_vocab`.

    Kosongkan `query` jika hanya ingin mengambil daftar kosakata berdasarkan `level` (misal level='HSK 1' atau 1).
    Mendukung format level fleksibel ('1', 1, 'HSK 1', 'hsk1') dan auto-resolve kolom level/hsk pada CSV Kaggle.
    """
    target_level = level if level is not None and str(level).strip() != "" else hsk_level
    filters: Optional[Dict[str, Any]] = {"hsk_level": target_level} if target_level is not None and str(target_level).strip() != "" else None
    records = search_table_ranked(
        table_name="hsk_vocab",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        filters=filters,
        sort_by=sort_by,
        sort_desc=False,
        limit=limit,
    )
    return json.dumps(
        {
            "table": "hsk_vocab",
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_hsk_stats(
    level: Optional[Union[str, int]] = None,
    group_by: str = "hsk_level",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah total, distribusi, atau statistik agregat kosakata HSK — JANGAN dipakai untuk membuat kuis atau daftar kosakata."""
    filters: Optional[Dict[str, Any]] = {"hsk_level": level} if level is not None and str(level).strip() != "" else None
    stats = get_table_aggregate(
        table_name="hsk_vocab",
        group_by_col=group_by,
        filters=filters,
    )
    return json.dumps(
        {
            "table": "hsk_vocab",
            "aggregate": stats,
        },
        ensure_ascii=False,
    )
