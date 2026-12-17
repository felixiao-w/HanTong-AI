"""Single Source of Truth deterministik untuk Mandarin Shopping Assistant (Studio + LangGraph).

Menggabungkan query tabel SQLite `products` (`06_ecommerce_products.csv`), guard `NOT_IN_CATALOG`,
Anti-Trap Deal Auditor, Budget Bundler, Filter Relaxation, dan validasi angka `numbers_are_grounded`
di atas fondasi `backend/core/domain_utils.py`.

`store_rating_5` diblokir total dari proyeksi kolom, memori, `_blob`, audit skor, dan prompt LLM.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from langchain_core.tools import tool

from backend.core import db
from backend.core.domain_utils import (
    StudioQueryResult,
    format_relaxed_notice,
    load_table_rows,
    normalize_plain,
    parse_float,
    parse_int,
    strip_internal_fields,
    to_pinyin,
)

TABLE = "products"

# Proyeksi kolom eksplisit untuk tabel `products` (CSV 1.000 baris + fallback dummy + Kaggle).
# `store_rating_5` DILARANG keras masuk karena terbukti inkonsisten untuk toko yang sama pada EDA Fase A.
SHOPPING_COLUMNS: Tuple[str, ...] = (
    "id",
    "product_id",
    "product_name",
    "product_name_en",
    "product_name_zh",
    "product_zh",
    "name_zh",
    "product_name_pinyin",
    "pinyin",
    "product_name_id",
    "name",
    "title",
    "item_name",
    "product_title",
    "category",
    "category_zh",
    "category_pinyin",
    "category_id",
    "main_category",
    "categories",
    "type",
    "subcategory",
    "sub_category",
    "product_type",
    "store_name",
    "platform",
    "store",
    "marketplace",
    "seller",
    "original_price_cny",
    "actual_price",
    "original_price",
    "mrp",
    "list_price",
    "discount_price_cny",
    "discounted_price",
    "price_cny",
    "price",
    "price_usd",
    "price_idr",
    "cost",
    "amount",
    "discount_percentage",
    "discount_percent",
    "discount",
    "rating_5",
    "rating",
    "rating_score",
    "score",
    "review_count",
    "rating_count",
    "sales_volume",
    "reviews_count",
    "num_reviews",
    "total_reviews",
    "reviews",
    "stock_status",
    "availability",
    "available_colors",
    "available_sizes",
    "specifications",
    "specs",
    "features",
    "key_specs_id",
    "product_description",
    "about_product",
    "long_description",
    "description",
    "shopping_keywords_zh",
    "buyer_phrase_zh",
)

# Kolom prioritas untuk jalur LangGraph (18 kolom CSV inti, tanpa `store_rating_5`).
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

_EXCLUDED_SHOPPING_COLUMNS = ("store_rating_5",)

# Ambang "murah" mengikuti simulasi rekomendasi di notebook EDA.
CHEAP_MIN_RATING = 4.5
CHEAP_MIN_REVIEWS = 1000

# Sinonim -> product_name_zh. Hanya menunjuk ke jenis produk yang ada di dataset 25 produk.
PRODUCT_ALIASES: Dict[str, Tuple[str, ...]] = {
    "帆布包": ("tas kanvas", "canvas bag", "tote bag", "totebag"),
    "迷你单肩包": ("tas selempang", "shoulder bag", "sling bag", "单肩包"),
    "棒球帽": ("topi", "cap", "baseball cap", "帽子"),
    "基础T恤": ("kaos", "kaus", "t-shirt", "tshirt", "t shirt", "T恤"),
    "简约钱包": ("dompet", "wallet", "钱包"),
    "USB-C充电线": (
        "kabel", "kabel usb", "kabel data", "kabel charger", "kabel type c",
        "charging cable", "充电线", "数据线",
    ),
    "无线鼠标": ("mouse", "鼠标"),
    "蓝牙耳机": ("earbud", "earbuds", "earphone", "tws", "headset", "headset bluetooth", "headphone", "headphones", "耳机"),
    "手机壳": ("casing", "case hp", "phone case", "casing hp", "sarung hp"),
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
    "Fashion": ("fashion", "fesyen", "pakaian", "时尚", "baju", "tas", "topi", "dompet"),
    "Electronics": ("elektronik", "electronics", "电子", "gadget", "komputer", "computers", "audio"),
    "Beauty": ("kecantikan", "beauty", "美容", "skincare", "kosmetik", "makeup"),
    "Home": ("rumah tangga", "peralatan rumah", "home", "家居", "dapur"),
    "Stationery": ("alat tulis", "stationery", "edukasi", "buku", "文具"),
    "Sports": ("olahraga", "sports", "运动", "fitness", "yoga"),
    "Toys": ("mainan", "toys", "hobi", "玩具"),
    "Pet Supplies": ("hewan peliharaan", "pet supplies", "kucing", "anjing", "宠物"),
    "Automotive": ("otomotif", "automotive", "aksesori mobil", "mobil", "汽车"),
    "Aksesori": ("aksesori", "aksesoris", "accessories"),
}

# Pemetaan sinonim kata kunci ramah UI Studio -> istilah aktual di katalog 25 produk.
STUDIO_KEYWORD_ALIASES: Dict[Tuple[str, ...], Tuple[str, ...]] = {
    ("headset", "headphone", "headphones", "earphone", "earbud", "earbuds", "tws", "耳机"): ("蓝牙耳机", "earbud", "bluetooth"),
    ("powerbank", "power bank", "charger", "cas", "kabel", "charging", "usb"): ("usb-c充电线", "充电线", "charging"),
    ("casing", "case", "casing hp", "case hp", "sarung hp", "手机壳"): ("手机壳", "phone case", "casing"),
    ("laptop", "komputer", "mouse", "keyboard", "鼠标"): ("无线鼠标", "mouse", "keyboard", "laptop"),
    ("skincare", "wajah", "sikat wajah", "pembersih wajah", "facial"): ("硅胶洁面刷", "face brush"),
    ("tas", "bag", "totebag", "tote bag", "selempang"): ("帆布包", "迷你单肩包", "化妆包", "bag"),
    ("topi", "cap", "hat"): ("棒球帽", "baseball cap"),
    ("kaos", "kaus", "baju", "t-shirt", "tshirt"): ("基础t恤", "t-shirt"),
    ("dompet", "wallet"): ("简约钱包", "wallet"),
    ("stand", "holder", "penyangga", "dudukan"): ("便携手机支架", "车载手机支架", "stand"),
    ("kuas", "makeup", "brush", "kosmetik"): ("化妆刷套装", "化妆包", "makeup"),
    ("jepit", "rambut", "clip"): ("抓夹", "hair clip"),
    ("gelas", "cangkir", "mug"): ("陶瓷杯", "mug"),
    ("kotak", "box", "penyimpanan", "organizer"): ("收纳盒", "storage box"),
    ("lampu", "led", "string light"): ("led串灯", "string light"),
    ("botol", "tumbler", "termos", "thermos", "minum"): ("可重复使用水瓶", "保温运动水壶", "water bottle", "thermos"),
    ("pulpen", "pena", "bolpoin", "spidol"): ("中性笔套装", "gel pen"),
    ("buku", "catatan", "notebook"): ("笔记本", "notebook"),
    ("matras", "yoga", "mat"): ("瑜伽垫", "yoga mat"),
    ("mainan", "balok", "lego", "blocks"): ("积木套装", "building blocks"),
    ("kalung", "hewan", "kucing", "anjing", "pet"): ("宠物项圈", "pet collar"),
}

# Frasa yang mirip alias tetapi merupakan barang lain (tidak ada di dataset 25 produk).
NOT_IN_CATALOG: Tuple[str, ...] = (
    r"tas (?:ransel|laptop|sekolah|gunung|koper)", r"ransel", r"backpack", r"背包", r"书包",
    r"kaos kaki", r"袜子",
    r"kabel (?:hdmi|lan|listrik|roll)", r"mouse ?pad", r"鼠标垫",
    r"lampu (?:belajar|tidur|meja|motor|mobil)", r"台灯",
    r"cas(?:e|ing) (?:laptop|tablet)", r"笔记本电脑", r"gaming notebook", r"notebook (?:asus|lenovo|acer|hp)",
    r"kulkas", r"冰箱",
)

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_FORBIDDEN_GROUNDING_RE = re.compile(
    r"[一二三四五六七八九十百千两零]+\s*(?:元|块|折)|\brp\b|rupiah|\$|\busd\b|dollar|dolar|免费|包邮|保修",
    re.IGNORECASE,
)


def normalize_text(text: Any) -> str:
    """Huruf kecil tanpa tanda nada, agar 'lányá ěrjī' cocok dengan 'lanya erji'."""
    return normalize_plain(text)


def load_product_rows(db_path: Optional[Path] = None) -> Tuple[List[Dict[str, Any]], set[str]]:
    """Memuat baris tabel `products` lewat proyeksi eksplisit dengan pemblokiran keras `store_rating_5`."""
    return load_table_rows(
        TABLE,
        columns=SHOPPING_COLUMNS,
        exclude_columns=_EXCLUDED_SHOPPING_COLUMNS,
        limit=5000,
        db_path=db_path,
    )


def load_rows(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Seluruh baris `products` untuk LangGraph (list kosong jika kolom CSV 18 kolom inti belum lengkap)."""
    rows, available_cols = load_product_rows(db_path=db_path)
    actual_lower = {str(c).lower() for c in available_cols}
    if not {c.lower() for c in SELECTED_COLUMNS}.issubset(actual_lower):
        return []
    return rows


def _alias_pattern(alias: str) -> str:
    escaped = re.escape(alias)
    if re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", alias):
        return escaped
    return rf"(?<![a-z0-9]){escaped}(?:nya|s)?(?![a-z0-9])"


def _not_in_catalog_pattern(raw_pattern: str) -> str:
    if re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", raw_pattern):
        return normalize_text(raw_pattern)
    return rf"(?<![a-z0-9])(?:{normalize_text(raw_pattern)})(?![a-z0-9])"


def check_not_in_catalog(keyword: Optional[str]) -> Optional[str]:
    """Mendeteksi apakah kata kunci meminta barang di luar katalog 25 jenis produk (`NOT_IN_CATALOG`)."""
    norm = normalize_text(keyword)
    if not norm:
        return None
    for raw_pattern in NOT_IN_CATALOG:
        match = re.search(_not_in_catalog_pattern(raw_pattern), norm)
        if match:
            return match.group(0).strip()
    return None


def match_catalog(
    text: str,
    rows: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[str], Optional[str]]:
    """Mencocokkan teks ke (daftar product_name_zh, category) yang benar-benar ada di database."""
    rows = load_rows() if rows is None else rows
    haystack = normalize_text(text)
    for pattern in NOT_IN_CATALOG:
        haystack = re.sub(_not_in_catalog_pattern(pattern), " # ", haystack)

    available = {str(r.get("product_name_zh") or "") for r in rows if r.get("product_name_zh")}
    aliases: List[Tuple[str, Tuple[str, ...]]] = []
    seen_types: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        zh = str(r.get("product_name_zh") or "").strip()
        if zh and zh not in seen_types:
            seen_types[zh] = r

    for zh, r in seen_types.items():
        pname = str(r.get("product_name") or "")
        english = pname.split(" ", 1)[-1].replace("Premium-look ", "")
        for name in (
            zh,
            str(r.get("product_name_id") or ""),
            str(r.get("product_name_pinyin") or ""),
            english,
            pname,
        ):
            norm_name = normalize_text(name)
            if norm_name:
                aliases.append((norm_name, (zh,)))

    for zh, names in PRODUCT_ALIASES.items():
        aliases.extend((normalize_text(n), (zh,)) for n in names if normalize_text(n))
    for names, targets in GROUP_ALIASES.items():
        aliases.extend((normalize_text(n), targets) for n in names if normalize_text(n))

    found: List[str] = []
    # Alias terpanjang dulu, lalu dikonsumsi agar 车载手机支架 tidak ikut cocok sebagai 手机支架.
    for alias, targets in sorted(aliases, key=lambda a: len(a[0]), reverse=True):
        pattern = _alias_pattern(alias)
        if re.search(pattern, haystack):
            haystack = re.sub(pattern, " # ", haystack)
            found.extend(t for t in targets if t in available and t not in found)
    if found:
        return found, None

    for category, names in CATEGORY_ALIASES.items():
        if any(re.search(_alias_pattern(normalize_text(n)), haystack) for n in names):
            if category == "Aksesori":
                continue
            return [], category
    return [], None


def expand_shopping_category_terms(category: str) -> List[str]:
    """Mengekspansikan kategori belanja lintas bahasa Indonesia/Inggris/Mandarin."""
    norm_cat = normalize_text(category).strip()
    if not norm_cat:
        return []
    terms = [norm_cat]
    for canon, aliases in CATEGORY_ALIASES.items():
        canon_low = canon.lower()
        if norm_cat == canon_low or norm_cat in aliases or any(tok in aliases for tok in norm_cat.split()):
            terms.append(canon_low)
            terms.extend(aliases)
    return list(dict.fromkeys(t for t in terms if t))


def expand_shopping_keyword_terms(keyword: str) -> List[str]:
    """Mengekspansikan kata kunci produk Studio (tanpa mengekspansi istilah `NOT_IN_CATALOG`)."""
    norm_kw = normalize_text(keyword).strip()
    if not norm_kw:
        return []
    terms = [norm_kw]
    tokens = re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm_kw)
    for alias_keys, target_vals in STUDIO_KEYWORD_ALIASES.items():
        matched = False
        for ak in alias_keys:
            if ak == norm_kw or ak in tokens:
                matched = True
                break
            if re.search(r"[\u4e00-\u9fff]", ak) and ak in norm_kw:
                matched = True
                break
            if re.search(rf"(?<![a-z0-9]){re.escape(ak)}(?![a-z0-9])", norm_kw):
                matched = True
                break
        if matched:
            terms.extend(target_vals)
    for tok in tokens:
        if len(tok) >= 3 and tok not in terms:
            terms.append(tok)
    return list(dict.fromkeys(t for t in terms if t))


def _pick_val(row: Dict[str, Any], candidates: Sequence[str], default: Any = None) -> Any:
    lookup = {str(k).lower(): k for k in row.keys()}
    for cand in candidates:
        col = lookup.get(cand.lower())
        if col is None or col.lower() == "store_rating_5":
            continue
        val = row.get(col)
        if val in (None, ""):
            continue
        if isinstance(val, float) and val != val:
            continue
        return val
    return default


def audit_product_trust(item: Dict[str, Any]) -> Dict[str, Any]:
    """Anti-Trap Deal Auditor deterministik murni dari rating produk, ulasan, kewajaran diskon, & stok."""
    rating = parse_float(item.get("rating") if item.get("rating") is not None else item.get("rating_5"))
    review_count = parse_int(item.get("review_count"))
    discount = parse_float(
        item.get("discount_percent")
        if item.get("discount_percent") is not None
        else item.get("discount_percentage")
    )
    price = parse_float(item.get("price") if item.get("price") is not None else item.get("discount_price_cny"))
    orig_price = parse_float(
        item.get("original_price")
        if item.get("original_price") is not None
        else item.get("original_price_cny")
    )
    specs = str(item.get("specs") or "").strip()
    platform = str(item.get("platform") or item.get("store_name") or "").strip()
    stock_low = str(item.get("stock_status") or "").strip().lower()

    score = 60.0
    reasons: List[str] = []

    if rating is not None:
        if rating >= 4.7:
            score += 20
            reasons.append(f"rating tinggi ({rating:.1f}/5)")
        elif rating >= 4.3:
            score += 12
            reasons.append(f"rating baik ({rating:.1f}/5)")
        elif rating >= 3.8:
            score += 2
            reasons.append(f"rating cukup ({rating:.1f}/5)")
        else:
            score -= 25
            reasons.append(f"rating rendah ({rating:.1f}/5)")
    else:
        reasons.append("rating tidak tercantum")

    if review_count is not None:
        if review_count >= 500:
            score += 15
            reasons.append(f"ulasan melimpah ({review_count})")
        elif review_count >= 50:
            score += 8
            reasons.append(f"ulasan cukup ({review_count})")
        elif review_count >= 20:
            score += 2
            reasons.append(f"ulasan terbatas ({review_count})")
        else:
            score -= 20
            reasons.append(f"ulasan sangat minim ({review_count})")

    trap_discount = False
    if discount is not None:
        if discount >= 80:
            score -= 25
            trap_discount = True
            reasons.append(f"diskon ekstrem {discount:.0f}% (waspada jebakan harga)")
        elif discount >= 60:
            score -= 8
            reasons.append(f"diskon agresif {discount:.0f}% (perlu verifikasi)")
        elif discount >= 10:
            score += 5
            reasons.append(f"diskon wajar {discount:.0f}%")

    if orig_price and price and orig_price > price and discount is not None:
        computed_disc = ((orig_price - price) / orig_price) * 100.0
        if abs(computed_disc - discount) > 5.0:
            score -= 10
            reasons.append(f"selisih klaim diskon vs harga asli ({computed_disc:.1f}%)")

    if "out of stock" in stock_low or stock_low in {"habis", "sold out", "unavailable"}:
        score -= 25
        reasons.append("stok habis")
    elif "low" in stock_low:
        score -= 3
        reasons.append("stok menipis")

    if specs:
        score += 5
    if platform:
        score += 3

    trust_score = int(max(0, min(100, round(score))))

    if (
        trust_score >= 75
        and not trap_discount
        and (review_count is None or review_count >= 20)
        and (rating is None or rating >= 4.3)
    ):
        badge = "Teruji & Aman"
    elif trust_score >= 55 and not trap_discount:
        badge = "Layak Pertimbang"
    else:
        badge = "Waspada: Cek Kualitas / Ulasan Minim"

    enriched = dict(item)
    enriched["trust_score"] = trust_score
    enriched["audit_badge"] = badge
    enriched["audit_reason"] = "; ".join(reasons).capitalize() + "."
    return enriched


def normalize_product_row(
    row: Dict[str, Any],
    actual_cols: Optional[Sequence[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Menormalisasi baris tabel `products` tanpa pernah menyentuh `store_rating_5`."""
    _ = actual_cols
    price = parse_float(
        _pick_val(
            row,
            (
                "discount_price_cny",
                "discounted_price",
                "price_cny",
                "original_price_cny",
                "price",
                "price_usd",
                "price_idr",
                "cost",
                "amount",
                "actual_price",
            ),
        )
    )
    if price is None or price <= 0:
        return None

    name = str(
        _pick_val(
            row,
            (
                "product_name_id",
                "product_name_en",
                "product_name",
                "name",
                "title",
                "item_name",
                "product_title",
                "product_id",
                "product_name_zh",
                "product_zh",
            ),
            default="Produk",
        )
    ).strip()
    product_zh = str(_pick_val(row, ("product_name_zh", "product_zh", "name_zh"), default="") or "").strip()
    pinyin = str(_pick_val(row, ("product_name_pinyin", "pinyin"), default="") or "").strip()
    if not pinyin and product_zh:
        pinyin = to_pinyin(product_zh)

    product_id = str(_pick_val(row, ("product_id", "id"), default="") or "").strip()
    category = str(
        _pick_val(row, ("category", "category_id", "main_category", "categories", "type"), default="") or ""
    ).strip()
    sub_category = str(_pick_val(row, ("subcategory", "sub_category", "product_type"), default="") or "").strip()
    platform = str(_pick_val(row, ("platform", "store_name", "store", "marketplace", "seller"), default="") or "").strip()

    original_price = parse_float(
        _pick_val(row, ("original_price_cny", "actual_price", "original_price", "mrp", "list_price"))
    )
    discount_pct = parse_float(
        _pick_val(row, ("discount_percentage", "discount_percent", "discount"))
    )
    if discount_pct is None and original_price and original_price > price:
        discount_pct = round(((original_price - price) / original_price) * 100.0, 1)

    rating = parse_float(_pick_val(row, ("rating_5", "rating", "rating_score", "score")))
    review_count = parse_int(
        _pick_val(
            row,
            ("review_count", "rating_count", "sales_volume", "reviews_count", "num_reviews", "total_reviews", "reviews"),
        )
    )

    specs = str(_pick_val(row, ("key_specs_id", "about_product", "long_description"), default="") or "").strip()
    if not specs:
        spec_val = str(_pick_val(row, ("specifications", "specs", "features"), default="") or "").strip()
        desc_val = str(_pick_val(row, ("product_description", "description"), default="") or "").strip()
        if spec_val and desc_val and desc_val.lower() not in spec_val.lower():
            specs = f"{spec_val} · {desc_val}"
        else:
            specs = spec_val or desc_val

    stock_status = str(_pick_val(row, ("stock_status", "availability"), default="In Stock") or "In Stock").strip()
    stock_low = stock_status.lower()
    is_out_of_stock = "out of stock" in stock_low or stock_low in {"habis", "sold out", "unavailable"}
    stock_rank = 2 if is_out_of_stock else (1 if "low" in stock_low else 0)

    rounded_price = round(price, 2)
    rounded_orig = round(original_price, 2) if original_price else None
    rounded_disc = round(discount_pct, 1) if discount_pct is not None else None

    safe_blob_text = " ".join(
        str(v)
        for k, v in row.items()
        if str(k).lower() != "store_rating_5" and not str(k).startswith("_") and v not in (None, "")
    )

    base: Dict[str, Any] = {
        "name": name,
        "product_zh": product_zh,
        "category": category,
        "platform": platform,
        "price": rounded_price,
        "price_cny": rounded_price,
        "original_price": rounded_orig,
        "original_price_cny": rounded_orig,
        "discount_percent": rounded_disc,
        "rating": rating,
        "review_count": review_count,
        "specs": specs,
        "stock_status": stock_status,
        # Field aditif yang konsisten dengan kolom aktual CSV 1.000 baris (0 `store_rating_5`)
        "product_id": product_id,
        "product_name": str(row.get("product_name") or name).strip(),
        "product_name_zh": product_zh,
        "product_name_id": str(row.get("product_name_id") or name).strip(),
        "pinyin": pinyin,
        "store_name": str(row.get("store_name") or platform).strip(),
        "discount_price_cny": rounded_price,
        "discount_pct": rounded_disc,
        "rating_5": rating,
        "_sub_category": sub_category,
        "_is_out_of_stock": is_out_of_stock,
        "_stock_rank": stock_rank,
        "_blob": normalize_plain(safe_blob_text),
    }
    return audit_product_trust(base)


def select_budget_bundle(
    items: List[Dict[str, Any]],
    max_budget: float,
    priority: str = "safe_trusted",
) -> List[Dict[str, Any]]:
    """Merakit paket optimal 2–3 produk berbeda dengan total harga <= max_budget dan prioritas `In Stock`."""
    if not items:
        return []

    in_stock_first = [p for p in items if str(p.get("stock_status") or "").strip().lower() == "in stock"]
    ordered_source = in_stock_first + [p for p in items if p not in in_stock_first]

    diverse_pool: List[Dict[str, Any]] = []
    seen_types: Counter[str] = Counter()
    for item in ordered_source:
        type_key = str(item.get("product_zh") or item.get("name") or "").lower()
        if seen_types[type_key] < 2:
            diverse_pool.append(item)
            seen_types[type_key] += 1
        if len(diverse_pool) >= 25:
            break
    if len(diverse_pool) < 12:
        for item in ordered_source:
            if item not in diverse_pool:
                diverse_pool.append(item)
            if len(diverse_pool) >= 25:
                break

    norm_prio = "max_savings" if str(priority).strip().lower() == "max_savings" else "safe_trusted"
    best_combo: Optional[List[Dict[str, Any]]] = None
    best_score: Tuple[int, int, int, float, float] = (-1, -1, -1, -1.0, -1.0)

    for size in (3, 2):
        if len(diverse_pool) < size:
            continue
        for combo in combinations(diverse_pool, size):
            total_price = sum(float(item["price"]) for item in combo)
            if total_price > max_budget + 1e-9:
                continue
            distinct_names = len({str(item.get("product_zh") or item["name"]).lower() for item in combo})
            distinct_cats = len({str(item.get("category") or "").lower() for item in combo if item.get("category")})
            in_stock_cnt = sum(
                1 for item in combo if str(item.get("stock_status") or "").strip().lower() == "in stock"
            )
            if norm_prio == "safe_trusted":
                avg_trust = sum(float(item.get("trust_score") or 0) for item in combo) / size
                score = (distinct_names, in_stock_cnt, distinct_cats, avg_trust, total_price)
            else:
                avg_savings = sum(float(item.get("discount_percent") or 0.0) for item in combo) / size
                avg_trust = sum(float(item.get("trust_score") or 0) for item in combo) / size
                score = (distinct_names, in_stock_cnt, distinct_cats, avg_savings + avg_trust * 0.25, total_price)
            if score > best_score:
                best_score = score
                best_combo = list(combo)

    if best_combo:
        return best_combo
    return ordered_source[:1]


def _soft_filter_products(
    pool: Sequence[Dict[str, Any]],
    category: Optional[str],
    keyword: Optional[str],
) -> List[Dict[str, Any]]:
    cat_terms = expand_shopping_category_terms(category) if category else []
    kw_terms = expand_shopping_keyword_terms(keyword) if keyword else []
    out: List[Dict[str, Any]] = []
    for p in pool:
        cat_hay = normalize_plain(
            f"{p.get('category', '')} {p.get('name', '')} {p.get('_sub_category', '')} {p.get('_blob', '')}"
        )
        if cat_terms and not any(term in cat_hay for term in cat_terms):
            continue
        if kw_terms:
            hay = normalize_plain(
                f"{p.get('name', '')} {p.get('product_zh', '')} {p.get('category', '')} "
                f"{p.get('_sub_category', '')} {p.get('specs', '')} {p.get('_blob', '')}"
            )
            if not any(term in hay for term in kw_terms):
                continue
        out.append(p)
    return out


def _rank_products(candidates: Sequence[Dict[str, Any]], priority: str) -> List[Dict[str, Any]]:
    if priority == "max_savings":
        return sorted(
            candidates,
            key=lambda p: (
                -(p.get("discount_percent") or 0.0),
                p.get("price", 0.0),
                -(p.get("trust_score") or 0),
                p.get("_stock_rank", 0),
            ),
        )
    return sorted(
        candidates,
        key=lambda p: (
            p.get("_stock_rank", 0),
            -(p.get("trust_score") or 0),
            -(p.get("rating") or 0.0),
            p.get("price", 0.0),
        ),
    )


def advise_products(
    *,
    max_budget: float,
    category: Optional[str] = None,
    keyword: Optional[str] = None,
    mode: str = "single_best",
    priority: str = "safe_trusted",
    relax_soft_filters: bool = True,
    limit: int = 5,
    db_path: Optional[Path] = None,
) -> StudioQueryResult:
    """Mesin keputusan & Budget Bundler Single Source of Truth (mengunci `max_budget` & anti `store_rating_5`)."""
    safe_budget = float(max_budget)
    norm_mode = "budget_bundle" if str(mode or "").strip().lower() in {"budget_bundle", "bundle"} else "single_best"
    norm_priority = "max_savings" if str(priority or "").strip().lower() == "max_savings" else "safe_trusted"
    safe_limit = max(1, min(int(limit or 5), 20))

    raw_rows, _ = load_product_rows(db_path=db_path)
    within_budget: List[Dict[str, Any]] = []
    for r in raw_rows:
        prod = normalize_product_row(r)
        if prod is not None and prod["price"] <= safe_budget + 1e-9:
            within_budget.append(prod)

    if not within_budget:
        return {
            "records": [],
            "total_matches": 0,
            "relaxed_steps": [],
            "relaxed_notice": None,
            "meta": {
                "table": TABLE,
                "mode": norm_mode,
                "priority": norm_priority,
                "max_budget": safe_budget,
                "bundle_total": 0.0,
                "remaining_budget": round(safe_budget, 2),
                "not_in_catalog_term": check_not_in_catalog(keyword),
                "total_scanned": len(raw_rows),
                "in_budget_count": 0,
            },
        }

    # Tolak 'Out of Stock'; utamakan 'In Stock' lalu 'Low Stock' sebagai cadangan jika diperlukan
    non_oos_pool = [p for p in within_budget if not p.get("_is_out_of_stock")] or within_budget
    working_pool = [p for p in non_oos_pool if p.get("_stock_rank", 0) == 0] or non_oos_pool

    active_cat = category.strip() if category and category.strip() else None
    active_kw = keyword.strip() if keyword and keyword.strip() else None
    not_in_catalog_term = check_not_in_catalog(active_kw)

    relaxed_steps: List[str] = []
    if not_in_catalog_term is not None:
        candidates: List[Dict[str, Any]] = []
        if relax_soft_filters and active_kw is not None:
            relaxed_steps.append(
                f"kata kunci '{active_kw}' (produk '{not_in_catalog_term}' belum tersedia di katalog 25 jenis produk)"
            )
            active_kw = None
            candidates = _soft_filter_products(working_pool, active_cat, None)
            if not candidates:
                candidates = _soft_filter_products(non_oos_pool, active_cat, None)
    else:
        candidates = _soft_filter_products(working_pool, active_cat, active_kw)
        if not candidates and non_oos_pool is not working_pool:
            candidates = _soft_filter_products(non_oos_pool, active_cat, active_kw)

        if not candidates and relax_soft_filters and active_kw is not None:
            relaxed_steps.append(f"keyword='{active_kw}'")
            active_kw = None
            candidates = _soft_filter_products(working_pool, active_cat, active_kw)
            if not candidates and non_oos_pool is not working_pool:
                candidates = _soft_filter_products(non_oos_pool, active_cat, active_kw)

    if not candidates and relax_soft_filters and active_cat is not None:
        relaxed_steps.append(f"category='{active_cat}'")
        active_cat = None
        candidates = _soft_filter_products(working_pool, active_cat, active_kw)
        if not candidates and non_oos_pool is not working_pool:
            candidates = _soft_filter_products(non_oos_pool, active_cat, active_kw)

    ranked = _rank_products(candidates, norm_priority)
    if norm_mode == "budget_bundle":
        selected_raw = select_budget_bundle(ranked, safe_budget, norm_priority)
        clean_records = [strip_internal_fields(item) for item in selected_raw]
        bundle_total = round(sum(float(item["price"]) for item in clean_records), 2)
    else:
        clean_records = [strip_internal_fields(item) for item in ranked[: min(safe_limit, 3)]]
        bundle_total = round(float(clean_records[0]["price"]), 2) if clean_records else 0.0

    remaining_budget = round(safe_budget - bundle_total, 2)
    relaxed_notice = format_relaxed_notice(
        relaxed_steps,
        hard_constraints_kept=[f"Budget maks ¥{safe_budget:g}"],
    )

    return {
        "records": clean_records,
        "total_matches": len(candidates),
        "relaxed_steps": relaxed_steps,
        "relaxed_notice": relaxed_notice,
        "meta": {
            "table": TABLE,
            "mode": norm_mode,
            "priority": norm_priority,
            "max_budget": safe_budget,
            "bundle_total": bundle_total,
            "remaining_budget": remaining_budget,
            "not_in_catalog_term": not_in_catalog_term,
            "total_scanned": len(raw_rows),
            "in_budget_count": len(within_budget),
        },
    }


def _extract_allowed_numbers_from_value(value: Any, allowed: set[float]) -> None:
    if value is None:
        return
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        num = float(value)
        allowed.add(num)
        allowed.add(round(num, 1))
        allowed.add(round(num, 2))
        allowed.add(float(int(round(num))))
        return
    if isinstance(value, dict):
        for k, v in value.items():
            if not str(k).startswith("_"):
                _extract_allowed_numbers_from_value(v, allowed)
        return
    if isinstance(value, (list, tuple, set)):
        for elem in value:
            _extract_allowed_numbers_from_value(elem, allowed)
        return

    for tok in _NUMBER_RE.findall(str(value)):
        cleaned = tok.replace(",", "")
        try:
            num = float(cleaned)
        except ValueError:
            continue
        allowed.add(num)
        allowed.add(round(num, 1))
        allowed.add(round(num, 2))
        allowed.add(float(int(round(num))))


def _parse_numeric_candidates(token: str) -> List[float]:
    candidates: List[float] = []
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", token):
        candidates.append(float(token.replace(",", "")))
        return candidates
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        candidates.append(float(token.replace(".", "")))
    if "," in token and "." not in token:
        # Format desimal lokal mis. "4,7" -> 4.7
        try:
            candidates.append(float(token.replace(",", ".")))
        except ValueError:
            pass
    else:
        try:
            candidates.append(float(token.replace(",", "")))
        except ValueError:
            pass
    return candidates


def numbers_are_grounded(
    text: Any,
    records: Union[Sequence[Dict[str, Any]], str] = (),
    extra_allowed_numbers: Sequence[float] = (),
) -> bool:
    """Memastikan keluaran LLM tidak mengarang angka harga, rating, diskon, atau jumlah ulasan.

    Mendukung mode string (`records: str` untuk payload agent.py) dan mode records Studio (`Sequence[dict]`).
    """
    output = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    if not output.strip():
        return False

    if _FORBIDDEN_GROUNDING_RE.search(output):
        return False

    if isinstance(records, str):
        allowed = {float(n.replace(",", ".")) if "," in n and "." not in n else float(n) for n in _NUMBER_RE.findall(records)}
        for extra in extra_allowed_numbers:
            allowed.add(float(extra))
        for tok in _NUMBER_RE.findall(output):
            vals = _parse_numeric_candidates(tok)
            if not vals:
                continue
            is_structural_int = ("." not in tok and "," not in tok) and vals[0] <= 5
            if not any(v in allowed for v in vals) and not is_structural_int:
                return False
        return True

    allowed_floats: set[float] = set()
    _extract_allowed_numbers_from_value(list(records), allowed_floats)
    for extra in extra_allowed_numbers:
        _extract_allowed_numbers_from_value(float(extra), allowed_floats)

    structural_ints = {0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 100.0}

    for tok in _NUMBER_RE.findall(output):
        vals = _parse_numeric_candidates(tok)
        if not vals:
            continue
        is_whole_structural = ("." not in tok and "," not in tok) and (vals[0] in structural_ints)
        if is_whole_structural:
            continue
        matched = False
        for v in vals:
            if v in allowed_floats or round(v, 1) in allowed_floats or round(v, 2) in allowed_floats:
                matched = True
                break
        if not matched:
            return False

    return True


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
    """Filter dan urutkan produk secara deterministik untuk jalur LangGraph (kata kunci asing -> 0 baris)."""
    rows = load_rows()
    matches = rows

    if product_ids:
        wanted = [p.upper() for p in product_ids]
        by_id = {str(r.get("product_id") or ""): r for r in rows}
        matches = [by_id[p] for p in wanted if p in by_id]
    if query and not product_types:
        product_types, query_category = match_catalog(query, rows)
        category = category or query_category
        if not product_types and not query_category:
            matches = []
    if product_types:
        matches = [r for r in matches if r.get("product_name_zh") in product_types]
    if category:
        _, resolved = match_catalog(category, rows)
        key = normalize_text(resolved or category)
        matches = [
            r
            for r in matches
            if key in {normalize_text(r.get(c)) for c in ("category", "category_id", "category_zh")}
        ]

    cheap_limit = None
    if cheap and matches:
        cheap_limit = round(statistics.median(float(r["discount_price_cny"]) for r in matches), 2)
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
            matches = [r for r in matches if (float(r[column]) - float(bound)) * direction >= 0]
    if in_stock_only:
        matches = [r for r in matches if r.get("stock_status") == "In Stock"]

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
            key=lambda r: (
                -float(r.get("rating_5") or 0.0),
                -int(r.get("review_count") or 0),
                float(r.get("discount_price_cny") or 0.0),
                str(r.get("product_id") or ""),
            ),
        )
        if sort_column in SELECTED_COLUMNS:
            matches = sorted(matches, key=lambda r: r[sort_column], reverse=sort_desc)

    records = [{c: r[c] for c in SELECTED_COLUMNS if c in r} for r in matches[: max(1, min(int(limit), 20))]]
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

    Harga dalam CNY. `store_rating_5` tidak digunakan. Hasil kosong berarti barang tidak tersedia di katalog.
    """
    result = query_products(
        query=query,
        category=category,
        max_price=max_price,
        min_price=min_price,
        min_rating=min_rating,
        min_discount=min_discount,
        in_stock_only=in_stock_only,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
    )
    return json.dumps(result, ensure_ascii=False)


@tool
def get_product_stats(
    category: Optional[str] = None,
    max_price: Optional[float] = None,
    group_by: str = "category",
) -> str:
    """Total produk, harga diskon min/max/rata-rata (CNY), dan jumlah per kategori dari tabel `products`."""
    safe_group_by = group_by if group_by != "store_rating_5" else "category"
    filters: Dict[str, Any] = {}
    if category:
        _, resolved = match_catalog(category)
        filters["category"] = resolved or category
    if max_price is not None:
        filters["max_discount_price_cny"] = max_price
    stats = db.get_table_aggregate(
        table_name=TABLE,
        group_by_col=safe_group_by,
        numeric_col="discount_price_cny",
        filters=filters or None,
    )
    return json.dumps({"table": TABLE, "aggregate": stats}, ensure_ascii=False)
