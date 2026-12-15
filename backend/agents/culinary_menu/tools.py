"""Tool LangChain SQLite untuk Chinese Culinary & Menu Agent.

Data: data/05_chinese_culinary_menu.csv (hasil notebooks_visdat/05_eda_culinary_menu.ipynb)
→ otomatis dimuat backend ke tabel SQLite `culinary`.
"""

import json
import re
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

from backend.core.db import get_table_aggregate, search_table_ranked

try:  # pinyin otomatis bila pypinyin terpasang; kalau tidak, LLM yang menuliskan pinyin
    from pypinyin import Style, pinyin as _pinyin

    def _to_pinyin(text: str) -> str:
        return " ".join(p[0] for p in _pinyin(text, style=Style.TONE))
except ImportError:  # pragma: no cover
    def _to_pinyin(text: str) -> str:
        return ""

# ==============================================================================
# Kolom hasil EDA (05_eda_culinary_menu.ipynb). Header CSV sudah snake_case,
# jadi namanya sama persis dengan yang muncul di /api/v1/db/stats.
# ==============================================================================
SELECTED_COLUMNS = [
    "dish_name_zh",       # nama hidangan (汉字)
    "flavor_zh",          # profil rasa, mis. 香辣味
    "cooking_method_zh",  # teknik masak, mis. 炒 / 蒸
    "main_ingredients",   # bahan utama, dipisah "|"
    "prep_time_min",      # waktu persiapan (menit)
    "difficulty_idn",     # tingkat kesulitan (Indonesia)
    "is_spicy",           # pedas? (rasa ATAU bahan cabai/花椒)
    "contains_pork",      # mengandung babi? (penting untuk catatan halal)
    "contains_alcohol",   # memakai arak masak 料酒?
    "price_cny_sim",      # harga SIMULASI (yuan) untuk latihan memesan
]

STATS_GROUP_COLUMNS = ["flavor_zh", "cooking_method_zh", "protein_category", "time_category", "difficulty_idn"]

# Nasi & minuman tidak ada di dataset resep → daftar kecil harga simulasi untuk simulasi memesan
EXTRAS = {
    "米饭": ("nasi putih", 3), "馒头": ("mantou/bakpao polos", 2), "茶": ("teh", 5), "绿茶": ("teh hijau", 6),
    "豆浆": ("susu kedelai", 5), "可乐": ("cola", 6), "矿泉水": ("air mineral", 3), "橙汁": ("jus jeruk", 10),
    "啤酒": ("bir (beralkohol)", 12),
}


def _truthy(value: Any) -> bool:
    """SQLite bisa menyimpan boolean CSV sebagai 'True'/'False', 1/0, atau teks."""
    return str(value).strip().lower() in ("true", "1", "1.0", "yes", "ya")


def _to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _decorate(record: Dict[str, Any]) -> Dict[str, Any]:
    name = str(record.get("dish_name_zh", "") or "")
    out = dict(record)
    out["pinyin"] = _to_pinyin(name) if name else ""
    out["halal_note"] = (
        "MENGANDUNG BABI" if _truthy(record.get("contains_pork"))
        else ("tanpa babi, tapi memakai arak masak 料酒" if _truthy(record.get("contains_alcohol"))
              else "tanpa babi & tanpa arak masak")
    )
    return out


@tool
def search_culinary(
    query: str = "",
    flavor: Optional[str] = None,
    cooking_method: Optional[str] = None,
    max_time_min: Optional[int] = None,
    spicy: Optional[bool] = None,
    no_pork: bool = False,
    no_alcohol: bool = False,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari & merekomendasikan hidangan Tiongkok dari tabel SQLite `culinary` (3.000 resep).

    Args:
        query: kata kunci dalam HURUF MANDARIN (nama hidangan atau bahan), mis. '牛肉', '豆腐', '宫保鸡丁'.
            Terjemahkan dulu kata Indonesia/Inggris ke Mandarin (sapi → 牛肉, tahu → 豆腐).
        flavor: profil rasa Mandarin, mis. '香辣', '酸甜', '麻辣', '家常', '咸鲜', '甜'.
        cooking_method: teknik masak Mandarin, mis. '炒', '蒸', '煮', '炖', '炸', '烤', '拌'.
        max_time_min: batas waktu persiapan dalam menit.
        spicy: True hanya pedas, False hanya tidak pedas, kosong = semua.
        no_pork: True bila pengguna muslim / halal / tidak makan babi.
        no_alcohol: True bila pengguna ingin tanpa arak masak (料酒). Disarankan untuk pengguna muslim.
        limit: jumlah hasil (1-10).
    """
    limit = max(1, min(int(limit or 5), 10))
    # Ambil kandidat lebih banyak, lalu saring di Python (aman apa pun format filter di backend.core)
    candidates = search_table_ranked(
        table_name="culinary",
        query=query,
        selected_columns=SELECTED_COLUMNS,
        limit=max(limit * 20, 100),
    )

    results: List[Dict[str, Any]] = []
    seen_names = set()
    for r in candidates:
        if flavor and flavor.replace("味", "") not in str(r.get("flavor_zh", "")):
            continue
        if cooking_method and cooking_method != str(r.get("cooking_method_zh", "")):
            continue
        t = _to_float(r.get("prep_time_min"))
        if max_time_min and (t is None or t > max_time_min):
            continue
        if spicy is not None and _truthy(r.get("is_spicy")) != spicy:
            continue
        if no_pork and _truthy(r.get("contains_pork")):
            continue
        if no_alcohol and _truthy(r.get("contains_alcohol")):
            continue
        name = r.get("dish_name_zh")
        if name in seen_names:  # satu varian per nama hidangan
            continue
        seen_names.add(name)
        results.append(_decorate(r))
        if len(results) >= limit:
            break

    return json.dumps(
        {
            "table": "culinary",
            "count": len(results),
            "selected_columns": SELECTED_COLUMNS,
            "records": results,
            "note": "price_cny_sim = harga simulasi untuk latihan, bukan harga asli.",
        },
        ensure_ascii=False,
    )


@tool
def get_culinary_stats(group_by: str = "flavor_zh") -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah/distribusi menu — JANGAN dipakai untuk rekomendasi menu.

    Args:
        group_by: salah satu dari 'flavor_zh' (rasa), 'cooking_method_zh' (teknik masak),
            'protein_category' (jenis protein), 'time_category' (kategori waktu), 'difficulty_idn' (kesulitan).
    """
    if group_by not in STATS_GROUP_COLUMNS:
        group_by = "flavor_zh"
    stats = get_table_aggregate(table_name="culinary", group_by_col=group_by, filters=None)
    return json.dumps({"table": "culinary", "group_by": group_by, "aggregate": stats}, ensure_ascii=False)


@tool
def calculate_order(items: str) -> str:
    """Hitung total pesanan pada simulasi restoran (harga simulasi dalam yuan 元).

    Args:
        items: daftar pesanan dipisah koma, format 'nama_mandarin x jumlah',
            mis. '宫保鸡丁 x1, 米饭 x2, 可乐 x1'. Nasi/minuman yang didukung: 米饭 馒头 茶 绿茶 豆浆 可乐 矿泉水 橙汁 啤酒.
    """
    lines, total, not_found = [], 0, []
    for raw in re.split(r"[,，、;\n]+", items or ""):
        raw = raw.strip()
        if not raw:
            continue
        m = re.match(r"^(.*?)\s*[x×*]\s*(\d+)\s*$", raw)
        name, qty = (m.group(1).strip(), int(m.group(2))) if m else (raw, 1)

        if name in EXTRAS:
            price = EXTRAS[name][1]
        else:
            rows = search_table_ranked(table_name="culinary", query=name,
                                       selected_columns=SELECTED_COLUMNS, limit=10)
            exact = [r for r in rows if r.get("dish_name_zh") == name]
            row = (exact or rows or [None])[0]
            price = _to_float(row.get("price_cny_sim")) if row else None
            if row is None or price is None:
                not_found.append(name)
                continue
            name = row.get("dish_name_zh", name)
        subtotal = int(price) * qty
        total += subtotal
        lines.append({"item": name, "pinyin": _to_pinyin(name), "qty": qty,
                      "unit_price_cny": int(price), "subtotal_cny": subtotal})

    return json.dumps(
        {"items": lines, "total_cny": total, "not_found": not_found,
         "note": "Harga simulasi untuk latihan memesan, bukan harga asli."},
        ensure_ascii=False,
    )
