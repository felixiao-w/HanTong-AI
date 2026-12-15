"""Tool LangChain SQLite untuk Mandarin Shopping Assistant Agent.

Query SQL ditulis di sini (bukan lewat `search_table_ranked`) karena pencarian generik
melonggarkan kata kunci saat ada filter, sehingga produk yang tidak diminta bisa ikut tampil.
"""

import json
import re
import statistics
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import tool

from backend.core import db

TABLE = "products"

# Nama kolom aktual hasil normalisasi backend. `store_rating_5` sengaja tidak dipakai:
# hasil EDA menunjukkan nilainya tidak konsisten untuk toko yang sama.
SELECTED_COLUMNS = [
    "product_id",
    "product_name",
    "product_name_zh",
    "product_name_pinyin",
    "product_name_id",
    "category_zh",
    "category_pinyin",
    "category_id",
    "original_price_cny",
    "discount_price_cny",
    "discount_percentage",
    "rating_5",
    "review_count",
    "stock_status",
    "available_colors",
    "available_sizes",
    "specifications",
    "shopping_keywords_zh",
]

# Ambang "murah" mengikuti simulasi rekomendasi di notebook EDA.
CHEAP_MIN_RATING = 4.5
CHEAP_MIN_REVIEWS = 1000

# Sinonim -> product_name_zh. Hanya menunjuk ke jenis produk yang ada di dataset.
PRODUCT_ALIASES: Dict[str, Tuple[str, ...]] = {
    "帆布包": ("tas kanvas", "canvas bag", "tote bag", "totebag"),
    "迷你单肩包": ("tas selempang", "shoulder bag", "sling bag", "单肩包"),
    "棒球帽": ("topi", "cap", "baseball cap", "帽子"),
    "基础T恤": ("kaos", "kaus", "t-shirt", "tshirt", "t shirt", "T恤"),
    "简约钱包": ("dompet", "wallet", "钱包"),
    "USB-C充电线": ("kabel", "kabel usb", "kabel data", "kabel charger", "kabel type c", "charging cable", "充电线", "数据线"),
    "无线鼠标": ("mouse", "鼠标"),
    "蓝牙耳机": ("earbud", "earbuds", "earphone", "tws", "headset bluetooth", "耳机"),
    "手机壳": ("casing", "case hp", "phone case", "casing hp"),
    "便携手机支架": ("penyangga ponsel", "dudukan hp", "stand hp", "phone stand"),
    "化妆刷套装": ("kuas makeup", "kuas make up", "makeup brush", "化妆刷"),
    "化妆包": ("tas kosmetik", "pouch", "pouch kosmetik", "cosmetic pouch"),
    "抓夹": ("jepit rambut", "hair clip", "claw clip", "发夹"),
    "硅胶洁面刷": ("sikat wajah", "face brush", "洁面刷"),
    "陶瓷杯": ("cangkir", "mug", "gelas keramik", "杯子"),
    "收纳盒": ("kotak penyimpanan", "storage box", "box penyimpanan"),
    "LED串灯": ("lampu", "lampu hias", "lampu led", "string light", "string lights", "串灯"),
    "可重复使用水瓶": ("botol minum", "water bottle", "水瓶"),
    "中性笔套装": ("pulpen", "pena", "bolpoin", "gel pen", "中性笔"),
    "笔记本": ("buku catatan", "buku tulis", "notebook"),
    "瑜伽垫": ("matras yoga", "yoga mat", "matras"),
    "保温运动水壶": ("botol olahraga", "termos", "thermos", "sports bottle", "水壶"),
    "积木套装": ("balok susun", "mainan balok", "building blocks", "积木"),
    "宠物项圈": ("kalung hewan", "kalung kucing", "kalung anjing", "pet collar", "项圈"),
    "车载手机支架": ("holder hp mobil", "holder ponsel mobil", "holder mobil", "car phone holder"),
}

GROUP_ALIASES: Dict[Tuple[str, ...], Tuple[str, ...]] = {
    ("tas", "bag", "bags", "包包"): ("帆布包", "迷你单肩包", "化妆包"),
    ("botol", "bottle"): ("可重复使用水瓶", "保温运动水壶"),
    ("holder hp", "holder ponsel", "手机支架"): ("便携手机支架", "车载手机支架"),
}

CATEGORY_ALIASES: Dict[str, Tuple[str, ...]] = {
    "Fashion": ("fashion", "时尚"),
    "Electronics": ("elektronik", "electronics", "电子"),
    "Beauty": ("kecantikan", "beauty", "美容"),
    "Home": ("rumah tangga", "peralatan rumah", "home", "家居"),
    "Stationery": ("alat tulis", "stationery", "文具"),
    "Sports": ("olahraga", "sports", "运动"),
    "Toys": ("mainan", "toys", "玩具"),
    "Pet Supplies": ("hewan peliharaan", "pet supplies", "kucing", "anjing", "宠物"),
    "Automotive": ("otomotif", "automotive", "aksesori mobil", "汽车"),
}

# Frasa yang mirip alias tetapi merupakan barang lain (tidak ada di dataset).
NOT_IN_CATALOG = (
    r"tas (?:ransel|laptop|sekolah|gunung|koper)", r"backpack", r"背包", r"书包",
    r"kaos kaki", r"袜子",
    r"kabel (?:hdmi|lan|listrik|roll)", r"mouse ?pad", r"鼠标垫",
    r"lampu (?:belajar|tidur|meja|motor|mobil)", r"台灯",
    r"cas(?:e|ing) (?:laptop|tablet)", r"笔记本电脑", r"gaming notebook", r"notebook (?:asus|lenovo|acer|hp)",
)


def normalize_text(text: str) -> str:
    """Huruf kecil tanpa tanda nada, agar 'lányá ěrjī' cocok dengan 'lanya erji'."""
    decomposed = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def load_rows() -> List[Dict[str, Any]]:
    """Seluruh baris `products`. List kosong jika CSV asli belum dimuat (masih dummy_fallback)."""
    db.ensure_db_initialized()
    conn = db._connect()
    try:
        actual = {r["name"] for r in conn.execute(f"PRAGMA table_info({TABLE})").fetchall()}
        if not set(SELECTED_COLUMNS) <= actual:
            return []
        columns = ", ".join(f'"{c}"' for c in SELECTED_COLUMNS + ["category"])
        return [dict(r) for r in conn.execute(f"SELECT {columns} FROM {TABLE}").fetchall()]
    finally:
        conn.close()


def _alias_pattern(alias: str) -> str:
    escaped = re.escape(alias)
    if re.search(r"[一-鿿]", alias):
        return escaped
    return rf"(?<![a-z0-9]){escaped}(?:nya|s)?(?![a-z0-9])"


def match_catalog(text: str, rows: Optional[List[Dict[str, Any]]] = None) -> Tuple[List[str], Optional[str]]:
    """Mencocokkan teks ke (daftar product_name_zh, category) yang benar-benar ada di database."""
    rows = load_rows() if rows is None else rows
    haystack = normalize_text(text)
    for pattern in NOT_IN_CATALOG:
        haystack = re.sub(normalize_text(pattern), " # ", haystack)

    available = {r["product_name_zh"] for r in rows}
    aliases: List[Tuple[str, Tuple[str, ...]]] = []
    for r in {r["product_name_zh"]: r for r in rows}.values():
        zh = r["product_name_zh"]
        english = r["product_name"].split(" ", 1)[-1].replace("Premium-look ", "")
        for name in (zh, r["product_name_id"], r["product_name_pinyin"], english, r["product_name"]):
            aliases.append((normalize_text(name), (zh,)))
    for zh, names in PRODUCT_ALIASES.items():
        aliases.extend((normalize_text(n), (zh,)) for n in names)
    for names, targets in GROUP_ALIASES.items():
        aliases.extend((normalize_text(n), targets) for n in names)

    found: List[str] = []
    # Alias terpanjang dulu, lalu "dikonsumsi" agar 车载手机支架 tidak ikut cocok sebagai 手机支架.
    for alias, targets in sorted(aliases, key=lambda a: len(a[0]), reverse=True):
        pattern = _alias_pattern(alias)
        if re.search(pattern, haystack):
            haystack = re.sub(pattern, " # ", haystack)
            found.extend(t for t in targets if t in available and t not in found)
    if found:
        return found, None

    for category, names in CATEGORY_ALIASES.items():
        if any(re.search(_alias_pattern(normalize_text(n)), haystack) for n in names):
            return [], category
    return [], None


def query_products(
    query: str = "",
    product_types: Optional[List[str]] = None,
    product_ids: Optional[List[str]] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    min_discount: Optional[float] = None,
    min_reviews: Optional[int] = None,
    in_stock_only: bool = False,
    cheap: bool = False,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
) -> Dict[str, Any]:
    """Filter dan urutkan produk secara deterministik. Kata kunci tak dikenal menghasilkan 0 baris."""
    rows = load_rows()
    matches = rows

    if product_ids:
        wanted = [p.upper() for p in product_ids]
        by_id = {r["product_id"]: r for r in rows}
        matches = [by_id[p] for p in wanted if p in by_id]
    if query and not product_types:
        product_types, query_category = match_catalog(query, rows)
        category = category or query_category
        if not product_types and not query_category:
            matches = []
    if product_types:
        matches = [r for r in matches if r["product_name_zh"] in product_types]
    if category:
        _, resolved = match_catalog(category, rows)
        key = normalize_text(resolved or category)
        matches = [
            r for r in matches
            if key in {normalize_text(r[c]) for c in ("category", "category_id", "category_zh")}
        ]

    cheap_limit = None
    if cheap and matches:
        cheap_limit = round(statistics.median(r["discount_price_cny"] for r in matches), 2)
        max_price = cheap_limit if max_price is None else min(max_price, cheap_limit)
        min_rating = CHEAP_MIN_RATING if min_rating is None else min_rating
        min_reviews = CHEAP_MIN_REVIEWS if min_reviews is None else min_reviews
        in_stock_only = True

    checks = (
        ("discount_price_cny", min_price, 1),
        ("discount_price_cny", max_price, -1),
        ("rating_5", min_rating, 1),
        ("discount_percentage", min_discount, 1),
        ("review_count", min_reviews, 1),
    )
    for column, bound, direction in checks:
        if bound is not None:
            matches = [r for r in matches if (r[column] - float(bound)) * direction >= 0]
    if in_stock_only:
        matches = [r for r in matches if r["stock_status"] == "In Stock"]

    sort_column = {
        "price": "discount_price_cny",
        "discount": "discount_percentage",
        "rating": "rating_5",
        "reviews": "review_count",
    }.get(sort_by or "", sort_by)

    # Pemecah seri sama dengan EDA: rating, review, harga termurah, lalu ID.
    if not product_ids:
        matches = sorted(
            matches,
            key=lambda r: (-r["rating_5"], -r["review_count"], r["discount_price_cny"], r["product_id"]),
        )
        if sort_column in SELECTED_COLUMNS:
            matches = sorted(matches, key=lambda r: r[sort_column], reverse=sort_desc)

    records = [{c: r[c] for c in SELECTED_COLUMNS} for r in matches[: max(1, min(int(limit), 20))]]
    return {
        "table": TABLE,
        "dataset_loaded": bool(rows),
        "count": len(records),
        "total_matches": len(matches),
        "cheap_price_limit": cheap_limit,
        "records": records,
    }


@tool
def search_products(
    query: str = "",
    category: Optional[str] = None,
    max_price: Optional[float] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = False,
    limit: int = 5,
    min_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    min_discount: Optional[float] = None,
    in_stock_only: bool = False,
) -> str:
    """Cari produk di tabel SQLite `products` (nama Indonesia/Mandarin/Pinyin/Inggris atau kategori).

    Harga dalam CNY. sort_by: price | discount | rating | reviews. Hasil kosong berarti data tidak tersedia.
    """
    result = query_products(
        query=query, category=category, max_price=max_price, min_price=min_price,
        min_rating=min_rating, min_discount=min_discount, in_stock_only=in_stock_only,
        sort_by=sort_by, sort_desc=sort_desc, limit=limit,
    )
    return json.dumps(result, ensure_ascii=False)


@tool
def get_product_stats(
    category: Optional[str] = None,
    max_price: Optional[float] = None,
    group_by: str = "category",
) -> str:
    """Total produk, harga diskon min/max/rata-rata (CNY), dan jumlah per kategori dari tabel `products`."""
    filters: Dict[str, Any] = {}
    if category:
        _, resolved = match_catalog(category)
        filters["category"] = resolved or category
    if max_price is not None:
        filters["max_discount_price_cny"] = max_price
    stats = db.get_table_aggregate(
        table_name=TABLE,
        group_by_col=group_by,
        numeric_col="discount_price_cny",
        filters=filters or None,
    )
    return json.dumps({"table": TABLE, "aggregate": stats}, ensure_ascii=False)
