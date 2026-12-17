"""Logika utama Mandarin Shopping Assistant Agent (LangGraph).

Alur: understand -> satu node aktivitas -> END.
- Pencarian, rekomendasi, perbandingan, statistik, kosakata: dirender dari SQLite tanpa LLM,
  sehingga angka produk tidak mungkin dikarang model.
- Percakapan, menawar, koreksi: LLM (konfigurasi `backend/core`) menulis materi bahasa,
  lalu angkanya divalidasi terhadap data produk.
"""

import json
import re
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    build_relay_query,
    extract_text_content,
    get_llm,
    invoke_with_retry,
)

from .prompts import BARGAINING_TASK, CONVERSATION_TASK, CORRECTION_TASK, SYSTEM_PROMPT
from .tools import (
    CATEGORY_ALIASES,
    audit_product_trust,
    check_not_in_catalog,
    get_product_stats,
    load_rows,
    match_catalog,
    numbers_are_grounded,
    query_products,
)

AGENT_NAME = "shopping_assistant"

# Aturan simulasi menawar (bukan data dataset): penjual menerima paling rendah 90% harga diskon.
BARGAIN_FLOOR_RATIO = 0.90

ACTIVITIES = {
    "product_search": "search",
    "product_recommendation": "recommend",
    "product_comparison": "compare",
    "shopping_conversation": "conversation",
    "bargaining_practice": "bargaining",
    "vocabulary_learning": "vocabulary",
}

SCOPE_ID = (
    "Maaf, saya hanya bisa membantu produk belanja yang ada di database produk saya "
    "dan belajar bahasa Mandarin seputar belanja."
)
SCOPE_EN = (
    "Sorry, I can only help with shopping-related products available in my product database "
    "and Mandarin learning related to shopping."
)
DISCLAIMER = "_Data berasal dari dataset simulasi proyek, bukan ketersediaan atau harga marketplace nyata._"

BARGAIN_TITLE = "Latihan Menawar"
CONVERSATION_TITLE = "Simulasi Percakapan Belanja"

# Frasa umum belanja (materi tetap, bukan dari dataset).
SHOPPING_PHRASES = (
    ("多少钱？", "duōshao qián?", "Berapa harganya?"),
    ("太贵了。", "tài guì le.", "Terlalu mahal."),
    ("可以便宜一点吗？", "kěyǐ piányi yìdiǎn ma?", "Bisa lebih murah sedikit?"),
    ("有别的颜色吗？", "yǒu bié de yánsè ma?", "Ada warna lain?"),
    ("我要这个。", "wǒ yào zhège.", "Saya mau yang ini."),
)

_CJK = r"[一-鿿]"
_ID_RE = re.compile(r"ALI\s?(\d{4})", re.IGNORECASE)

_PINYIN_OFF = re.compile(r"(?:tanpa|jangan (?:pakai|tampilkan)|hilangkan|matikan|no|without|hide)\s+pinyin|不要拼音|不用拼音", re.I)
_PINYIN_ON = re.compile(r"(?:pakai|dengan|tampilkan|sertakan|nyalakan|with|show)\s+pinyin|要拼音|加拼音", re.I)

_INTENTS = (
    ("correction", r"koreksi|perbaiki|betulkan|benarkan|periksa kalimat|cek kalimat|apakah .*(?:sudah )?benar|correct (?:this|my)|改一下|纠正|对吗"),
    ("bargaining", r"tawar|nawar|bargain|砍价|讲价|还价|便宜一点|便宜点|太贵"),
    ("conversation", r"percakapan|dialog|simulasi|role ?play|conversation|ngobrol|latihan (?:bicara|belanja)|对话"),
    ("compare", r"banding|compare|(?<![a-z])vs(?![a-z])|lebih (?:bagus|baik|murah) mana|比较|对比"),
    ("vocabulary", r"kosakata|vocab|bahasa mandarin|mandarinnya|hanzi|pinyin|artinya|apa arti|怎么说|什么意思"),
    ("stats", r"statistik|berapa (?:banyak|jumlah) (?:produk|barang)|jumlah produk|total produk|kategori apa|apa saja kategori|有哪些类别"),
    ("recommend", r"rekomendasi|sarankan|saran |recommend|terbaik|termurah|terlaris|populer|paling|tertinggi|terbesar|terbanyak|murah|cheap|推荐|便宜|最"),
    ("search", r"cari|search|find|ada|beli|buy|jual|harga|price|lihat|tampilkan|mau|ingin|want|找|买|有没有|多少钱|produk|barang"),
)
_OFF_TOPIC = r"movie|film|bioskop|tiket|drama|lagu|musik|cuaca|weather|politik|presiden|resep|masak|coding|python|saham|crypto|电影|天气"

# Kata umum dalam permintaan belanja. Kata di luar daftar ini dianggap menyebut barang tertentu.
_GENERIC_WORDS = set("""
produk barang yang dengan paling termurah terbaik terlaris tertinggi terbesar terbanyak diskon rating ulasan review
harga rekomendasi rekomendasikan sarankan saran cari carikan tampilkan lihat beri berikan apa mana saja ada di ke
bawah atas minimal maksimal maks max min lebih dari kurang murah populer laris cny yuan dan atau saya aku mau ingin
beli membeli tolong dong ya nya untuk semua kategori daftar hadiah kado bagus dijual jual database katalog sini
the with best cheapest cheap highest biggest discount product products what which is are me show recommend find
search buy want some any under below over above price list for of in
""".split())
_GENERIC_CJK = r"商品|东西|产品|类别|最|便宜|折扣|评分|高|大|多|推荐|的|是|什么|哪个|哪些|有没有|有|吗|元|块|以下|以内|用品|我|要|想|买|找|给|一下|请|看看"


def _has_unknown_item(message: str, category: Optional[str]) -> bool:
    """True bila pesan menyebut barang yang tidak dikenali (mis. 'sepatu termurah')."""
    text = _ID_RE.sub(" ", message.lower())
    if category:
        for alias in sorted(CATEGORY_ALIASES[category], key=len, reverse=True):
            text = text.replace(alias, " ")
    words = [w for w in re.findall(r"[a-z]{2,}", text) if w not in _GENERIC_WORDS]
    return bool(words or re.search(_CJK, re.sub(_GENERIC_CJK, "", text)))


class ShoppingState(TypedDict, total=False):
    message: str
    history: List[Dict[str, Any]]
    context: Optional[Dict[str, Any]]
    rows: List[Dict[str, Any]]
    intent: str
    show_pinyin: bool
    types: List[str]
    category: Optional[str]
    ids: List[str]
    content: str
    data_references: List[Dict[str, Any]]


# --------------------------------------------------------------------------- pemahaman pesan

def _pinyin_preference(message: str, history: List[Dict[str, Any]], prefs: Dict[str, Any]) -> bool:
    """Prioritas: pesan sekarang > context.preferences > permintaan di history > default tampil."""
    def read(text: str) -> Optional[bool]:
        if _PINYIN_OFF.search(text):
            return False
        return True if _PINYIN_ON.search(text) else None

    current = read(message)
    if current is not None:
        return current
    if isinstance(prefs.get("show_pinyin"), bool):
        return prefs["show_pinyin"]
    for item in reversed(history):
        if item.get("role") == "user":
            past = read(str(item.get("content", "")))
            if past is not None:
                return past
    return True


def _last_assistant(history: List[Dict[str, Any]]) -> str:
    for item in reversed(history):
        if item.get("role") == "assistant":
            return str(item.get("content", ""))
    return ""


def _understand(state: ShoppingState) -> Dict[str, Any]:
    message = state["message"].strip()
    history = state.get("history") or []
    context = state.get("context") or {}
    prefs = context.get("preferences") or {}
    show_pinyin = _pinyin_preference(message, history, prefs)

    text = _PINYIN_ON.sub(" ", _PINYIN_OFF.sub(" ", message)).strip(" ,.")
    low = text.lower()
    rows = load_rows()
    ids = [f"ALI{n}" for n in _ID_RE.findall(text)]
    types, category = match_catalog(text, rows)

    # Estafet multi-agent: pakai entitas dari sub-agent sebelumnya bila pesan tidak menyebut produk.
    if not types and not category and (context.get("results") or context.get("data_references")):
        types, category = match_catalog(build_relay_query(text, context), rows)

    intent = next((name for name, pattern in _INTENTS if re.search(pattern, low)), "")
    previous = _last_assistant(history)
    in_session = (
        "bargaining" if BARGAIN_TITLE in previous
        else "conversation" if CONVERSATION_TITLE in previous
        else None
    )
    offer_like = bool(re.fullmatch(r"\s*(?:¥\s*)?\d+(?:\.\d+)?\s*(?:元|块|yuan|cny)?[\s?？!！。]*", low))
    if in_session and intent not in ("correction", "compare", "recommend", "stats", "vocabulary", "conversation"):
        if re.search(_CJK, text) or offer_like or intent == "bargaining":
            intent = in_session
    if not intent:
        intent = ACTIVITIES.get(str(prefs.get("activity", "")), "")
    if not intent and (types or category or ids):
        intent = "search"

    greeting = bool(re.fullmatch(r"(?:halo|hai|hi|hello|help|bantuan|你好)[\s!.。！]*", low))
    about_product = bool(types or category or ids)
    if greeting:
        intent = "help"
    elif intent not in ("correction",) and not about_product and re.search(_OFF_TOPIC, low):
        intent = "out_of_scope"
    elif not intent:
        intent = "help" if not text else "out_of_scope"

    return {"rows": rows, "intent": intent, "show_pinyin": show_pinyin,
            "types": types, "category": category, "ids": ids}


# --------------------------------------------------------------------------- render dari database

def _mandarin(zh: str, pinyin: str, meaning: str, show_pinyin: bool) -> str:
    middle = f" ({pinyin})" if show_pinyin and pinyin else ""
    return f"**{zh}**{middle}: {meaning}"


def _product_block(index: int, r: Dict[str, Any], show_pinyin: bool) -> str:
    stock = "tersedia" if r["stock_status"] == "In Stock" else "stok menipis"
    return "\n".join([
        f"**{index}. {r['product_name']}** (`{r['product_id']}`)",
        f"- {_mandarin(r['product_name_zh'], r['product_name_pinyin'], r['product_name_id'], show_pinyin)}",
        f"- Harga: **{r['discount_price_cny']:.2f} CNY** (asli {r['original_price_cny']:.2f} CNY, diskon {r['discount_percentage']:.2f}%)",
        f"- Rating {r['rating_5']:.1f}/5 dari {r['review_count']:,} ulasan · {stock} (menurut dataset)",
        f"- Warna: {r['available_colors']} · Ukuran: {r['available_sizes']}",
        f"- Spesifikasi: {r['specifications']}",
    ])


def _references(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{**r, "_agent": AGENT_NAME, "_table": "products"} for r in records]


def _reply(text: str, records: Optional[List[Dict[str, Any]]] = None, disclaimer: bool = True) -> Dict[str, Any]:
    if records and disclaimer:
        text = f"{text}\n\n{DISCLAIMER}"
    return {"content": text, "data_references": _references(records or [])}


def _catalog_hint(rows: List[Dict[str, Any]]) -> str:
    return ", ".join(sorted({r["category_id"] for r in rows}))


def _not_found(state: ShoppingState) -> Dict[str, Any]:
    return _reply(
        "Data produk yang Anda minta **tidak tersedia** di database saya.\n\n"
        f"{SCOPE_ID}\n\nKategori yang tersedia: {_catalog_hint(state['rows'])}."
    )


def _parse_filters(message: str) -> Dict[str, Any]:
    low = _ID_RE.sub(" ", message.lower()).replace(",", ".")
    filters: Dict[str, Any] = {}

    def find(*patterns: str) -> Optional[float]:
        for pattern in patterns:
            match = re.search(pattern, low)
            if match:
                return float(match.group(1))
        return None

    rating = find(r"rating\s*(?:minimal|min\.?|di ?atas|>=?|lebih dari|at least)?\s*(\d(?:\.\d)?)", r"评分\s*(\d(?:\.\d)?)")
    discount = find(r"(?:diskon|discount)\s*(?:minimal|min\.?|di ?atas|>=?|lebih dari|at least)?\s*(\d{1,2}(?:\.\d+)?)\s*%?")
    price_text = re.sub(r"(?:rating|diskon|discount|评分)\D{0,15}\d+(?:\.\d+)?\s*%?", " ", low)
    low = price_text
    max_price = find(
        r"(?:di ?bawah|maksimal|maks\.?|max\.?|kurang dari|under|below|budget|<=?)\s*(?:harga\s*)?(?:¥\s*)?(\d+(?:\.\d+)?)",
        r"(\d+(?:\.\d+)?)\s*(?:元|块)?\s*(?:以下|以内)",
    )
    min_price = find(r"(?:harga\s*)?(?:di ?atas|minimal|lebih dari|above|over|>=?)\s*(?:¥\s*)?(\d+(?:\.\d+)?)")
    for key, value in (("min_rating", rating), ("min_discount", discount),
                       ("max_price", max_price), ("min_price", min_price)):
        if value is not None:
            filters[key] = value

    if re.search(r"termurah|paling murah|cheapest|最便宜", message, re.I):
        filters.update(sort_by="price", sort_desc=False)
    elif re.search(r"(?:diskon|discount)\D{0,12}(?:terbesar|tertinggi|paling)|biggest discount|折扣最", message, re.I):
        filters.update(sort_by="discount")
    elif re.search(r"(?:ulasan|review)\D{0,12}(?:terbanyak|paling)|terlaris|populer|paling laris", message, re.I):
        filters.update(sort_by="reviews")
    elif re.search(r"rating\D{0,12}(?:tertinggi|paling)|评分最高", message, re.I):
        filters.update(sort_by="rating")
    elif re.search(r"murah|cheap|便宜", message, re.I):
        filters["cheap"] = True
    return filters


def _search(state: ShoppingState) -> Dict[str, Any]:
    message, rows = state["message"], state["rows"]
    if re.search(r"\brp\b|rupiah|\bidr\b|ribu\b|juta\b|\busd\b|dollar|dolar|\$", message, re.I):
        return _reply("Harga di database hanya dalam **CNY (yuan)** dan saya tidak mengonversi mata uang. "
                      "Mohon sebutkan batas harga dalam CNY, misalnya: *cari tas maksimal 30 CNY*.")

    if state["ids"]:
        result = query_products(product_ids=state["ids"])
    else:
        filters = _parse_filters(message)
        filters_requested = bool(filters)
        if not state["types"]:
            # Tanpa jenis produk yang dikenali (atau barang eksplisit di NOT_IN_CATALOG), jangan menampilkan pengganti.
            if check_not_in_catalog(message) or _has_unknown_item(message, state["category"]):
                return _not_found(state)
            if not state["category"] and not filters_requested:
                return _help(state)
        result = query_products(
            product_types=state["types"] or None, category=state["category"], limit=3 if state["intent"] == "recommend" else 5,
            **filters,
        )

    records = result["records"]
    if not records:
        if state["ids"]:
            return _not_found(state)
        return _reply("Tidak ada produk di database yang memenuhi kriteria tersebut. "
                      "Coba longgarkan batas harga, rating, atau diskon.")

    title = "Rekomendasi Produk" if state["intent"] == "recommend" else "Hasil Pencarian Produk"
    blocks = [_product_block(i, r, state["show_pinyin"]) for i, r in enumerate(records, 1)]
    rules = {
        "price": "harga termurah", "discount": "diskon terbesar",
        "reviews": "ulasan terbanyak", "rating": "rating tertinggi",
    }
    filters = _parse_filters(message)
    basis = rules.get(filters.get("sort_by"), "rating, lalu jumlah ulasan, lalu harga")
    if result.get("cheap_price_limit") is not None:
        basis = (f"harga maksimal {result['cheap_price_limit']:.2f} CNY (median), rating minimal 4.5, "
                 f"minimal 1,000 ulasan, stok tersedia; diurutkan menurut {basis}")
    note = "" if state["ids"] else (
        f"\n\nDasar urutan: {basis}. Menampilkan {len(records)} dari {result['total_matches']} produk yang cocok."
    )
    return _reply(f"### {title}\n\n" + "\n\n".join(blocks) + note, records)


def _compare(state: ShoppingState) -> Dict[str, Any]:
    ids = state["ids"]
    if len(ids) < 2 and not state["types"] and not state["category"]:
        previous = [f"ALI{n}" for n in _ID_RE.findall(_last_assistant(state.get("history") or []))]
        ids = list(dict.fromkeys(ids + previous))[:3]

    if ids:
        result = query_products(product_ids=ids, limit=4)
        missing = [i for i in ids if i not in {r["product_id"] for r in result["records"]}]
        if missing:
            return _reply(f"ID produk {', '.join(missing)} **tidak ditemukan** di database.")
        records = result["records"]
        basis = ""
    elif len(state["types"]) >= 2:
        records = []
        for t in state["types"][:3]:
            matched = query_products(product_types=[t], in_stock_only=True, limit=1).get("records") or []
            if matched:
                records.append(matched[0])
        if not records:
            return _reply(
                "Saat ini belum ada produk dengan stok tersedia (In Stock) untuk dibandingkan pada jenis produk tersebut."
            )
        basis = "Dipilih satu produk berrating tertinggi (stok tersedia) dari tiap jenis."
    elif state["types"] or state["category"]:
        records = query_products(
            product_types=state["types"] or None,
            category=state["category"],
            in_stock_only=True,
            limit=3,
        ).get("records") or []
        if not records:
            return _reply(
                "Saat ini belum ada produk dengan stok tersedia (In Stock) untuk dibandingkan pada kategori tersebut."
            )
        basis = "Dibandingkan tiga produk berrating tertinggi (stok tersedia)."
    else:
        return _reply("Sebutkan minimal dua produk yang ada di database, misalnya: *bandingkan ALI0001 dan ALI0501*.")

    if len(records) < 2:
        return _reply("Perbandingan membutuhkan minimal dua produk yang berbeda.")

    show = state["show_pinyin"]
    table = ["| Aspek | " + " | ".join(f"`{r['product_id']}`" for r in records) + " |",
             "|---|" + "---|" * len(records)]
    fields = [
        ("Nama", lambda r: r["product_name"]),
        ("Mandarin", lambda r: r["product_name_zh"] + (f" ({r['product_name_pinyin']})" if show else "")),
        ("Indonesia", lambda r: r["product_name_id"]),
        ("Harga asli (CNY)", lambda r: f"{r['original_price_cny']:.2f}"),
        ("Harga diskon (CNY)", lambda r: f"{r['discount_price_cny']:.2f}"),
        ("Diskon", lambda r: f"{r['discount_percentage']:.2f}%"),
        ("Rating", lambda r: f"{r['rating_5']:.1f}"),
        ("Ulasan", lambda r: f"{r['review_count']:,}"),
        ("Stok (dataset)", lambda r: r["stock_status"]),
    ]
    table += [f"| {label} | " + " | ".join(get(r) for r in records) + " |" for label, get in fields]

    def winner(column: str, pick) -> str:
        best = pick(r[column] for r in records)
        names = [f"`{r['product_id']}`" for r in records if r[column] == best]
        return "seri" if len(names) == len(records) else ", ".join(names)

    summary = (f"- Harga termurah: {winner('discount_price_cny', min)}\n"
               f"- Diskon terbesar: {winner('discount_percentage', max)}\n"
               f"- Rating tertinggi: {winner('rating_5', max)}\n"
               f"- Ulasan terbanyak: {winner('review_count', max)}")
    return _reply("### Perbandingan Produk\n\n" + "\n".join(table) + f"\n\n{summary}"
                  + (f"\n\n{basis}" if basis else ""), records)


def _stats(state: ShoppingState) -> Dict[str, Any]:
    args = {"category": state["category"]} if state["category"] else {}
    stats = json.loads(get_product_stats.invoke(args))["aggregate"]
    price = stats["numeric_stats"]
    groups = "\n".join(f"- {g['value']}: {g['count']} produk" for g in stats["groups"])
    text = (f"### Ringkasan Database Produk\n\nTotal **{stats['total_count']}** produk. "
            f"Harga diskon {price['min']:.2f} sampai {price['max']:.2f} CNY (rata-rata {price['avg']:.2f}).\n\n{groups}"
            f"\n\n{DISCLAIMER}")
    return {"content": text, "data_references": [{
        "_agent": AGENT_NAME, "_table": "products", "_type": "aggregate",
        "total_count": stats["total_count"], "numeric_stats": price, "groups": stats["groups"][:10],
    }]}


def _vocabulary(state: ShoppingState) -> Dict[str, Any]:
    show, rows = state["show_pinyin"], state["rows"]
    phrases = "\n".join(f"- {_mandarin(z, p, m, show)}" for z, p, m in SHOPPING_PHRASES)

    if state["ids"]:
        records = query_products(product_ids=state["ids"])["records"]
    else:
        types = state["types"]
        if not types and state["category"]:
            types = sorted({r["product_name_zh"] for r in rows if r["category"] == state["category"]})
        if not types:
            if re.search(r"belanja|shopping|menawar|购物", state["message"], re.I):
                return _reply(f"### Kosakata Belanja\n\n{phrases}\n\n_Frasa umum, bukan data produk._")
            return _not_found(state)
        records = []
        for t in types:
            matched = query_products(product_types=[t], limit=1).get("records") or []
            if matched:
                records.append(matched[0])
    if not records:
        return _not_found(state)

    # Kosakata tidak memuat harga: hanya kolom bahasa yang dikirim sebagai referensi.
    columns = ("product_name_zh", "product_name_pinyin", "product_name_id",
               "category_zh", "category_pinyin", "category_id", "shopping_keywords_zh")
    records = [{c: r[c] for c in columns} for r in records]
    lines = [
        f"- {_mandarin(r['product_name_zh'], r['product_name_pinyin'], r['product_name_id'], show)}\n"
        f"  - Kategori: {_mandarin(r['category_zh'], r['category_pinyin'], r['category_id'], show)}\n"
        f"  - Kata kunci terkait: {r['shopping_keywords_zh']}"
        for r in records
    ]
    return _reply("### Kosakata Produk\n\n" + "\n".join(lines)
                  + f"\n\n**Frasa belanja umum**\n{phrases}", records)


# --------------------------------------------------------------------------- aktivitas dengan LLM

def _ask_llm(task: str, state: ShoppingState, data: str) -> Dict[str, Any]:
    """Satu panggilan LLM yang mengembalikan JSON. Error 429/503/konfigurasi diteruskan ke FastAPI."""
    history = (state.get("history") or [])[-6:]
    transcript = "\n".join(f"{h.get('role')}: {str(h.get('content', ''))[:300]}" for h in history)
    prompt = (f"{task}\n\n{data}\n\nRIWAYAT:\n{transcript or '-'}\n\n"
              f"PESAN PENGGUNA:\n{state['message']}")
    try:
        answer = invoke_with_retry(
            get_llm(temperature=0.3),
            [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)],
        )
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
    text = extract_text_content(getattr(answer, "content", ""))
    try:
        parsed = json.loads(text[text.index("{"): text.rindex("}") + 1])
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


_numbers_are_grounded = numbers_are_grounded


def _line(item: Any, show_pinyin: bool) -> Optional[str]:
    if not isinstance(item, dict) or not item.get("zh") or not item.get("id"):
        return None
    speaker = {"卖家": "Penjual", "买家": "Pembeli"}.get(item.get("speaker"), "")
    prefix = f"{speaker}: " if speaker else ""
    return prefix + _mandarin(str(item["zh"]), str(item.get("pinyin", "")), str(item["id"]), show_pinyin)


def _lines(items: Any, show_pinyin: bool) -> List[str]:
    rendered = [_line(i, show_pinyin) for i in items] if isinstance(items, list) else []
    return [f"- {line}" for line in rendered if line]


def _practice_product(state: ShoppingState) -> Optional[Dict[str, Any]]:
    """Produk latihan: dari pesan, lalu dari sesi sebelumnya."""
    ids = state["ids"]
    if not ids and not state["types"]:
        ids = [f"ALI{n}" for n in _ID_RE.findall(_last_assistant(state.get("history") or []))][:1]
    if ids:
        records = query_products(product_ids=ids[:1])["records"]
    elif state["types"] or state["category"]:
        records = query_products(product_types=state["types"] or None, category=state["category"],
                                 in_stock_only=True, limit=1)["records"]
    else:
        records = []
    return records[0] if records else None


def _ask_for_product(state: ShoppingState) -> Dict[str, Any]:
    if state["ids"]:
        return _not_found(state)
    return _reply("Produk mana yang ingin dipakai untuk latihan? Sebutkan produk yang ada di database, "
                  "misalnya: *latihan menawar earbud* atau *simulasi percakapan beli ALI0004*.")


def _data_card(r: Dict[str, Any]) -> str:
    keys = ("product_id", "product_name_zh", "product_name_id", "discount_price_cny", "original_price_cny",
            "available_colors", "available_sizes", "specifications", "stock_status", "shopping_keywords_zh")
    return "DATA PRODUK:\n" + json.dumps({k: r[k] for k in keys}, ensure_ascii=False)


def _price(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _conversation(state: ShoppingState) -> Dict[str, Any]:
    product = _practice_product(state)
    if product is None:
        return _ask_for_product(state)
    show = state["show_pinyin"]
    data = _data_card(product)
    payload = _ask_llm(CONVERSATION_TASK, state, data)
    lines = _lines(payload.get("lines"), show)
    tip = str(payload.get("tip_id", ""))
    if not lines or not _numbers_are_grounded(payload, data + state["message"]):
        zh, py, price = product["product_name_zh"], product["product_name_pinyin"], _price(product["discount_price_cny"])
        lines = _lines([
            {"speaker": "买家", "zh": f"请问，这个{zh}多少钱？", "pinyin": f"qǐngwèn, zhège {py} duōshao qián?",
             "id": f"Permisi, {product['product_name_id']} ini berapa?"},
            {"speaker": "卖家", "zh": f"现在{price}元。", "pinyin": f"xiànzài {price} yuán.", "id": f"Sekarang {price} yuan."},
        ], show)
        tip = "Coba tanyakan warna: 有别的颜色吗？"

    text = (f"### {CONVERSATION_TITLE}\n\n"
            f"Produk (data database): **{product['product_name_zh']}** `{product['product_id']}`, "
            f"{product['discount_price_cny']:.2f} CNY\n\n"
            f"**Dialog simulasi** (contoh latihan, bukan percakapan penjual nyata)\n" + "\n".join(lines)
            + (f"\n\nTips: {tip}" if tip else "") + "\n\nBalas dalam bahasa Mandarin untuk melanjutkan.")
    return _reply(text, [product])


def _parse_offer(message: str) -> Optional[float]:
    low = _ID_RE.sub(" ", message.lower()).replace(",", ".")
    match = (re.search(r"(?:¥\s*)?(\d+(?:\.\d+)?)\s*(?:元|块|yuan|cny)", low)
             or re.search(r"(?:tawar|nawar|offer|¥)\D{0,20}?(\d+(?:\.\d+)?)", low)
             or re.fullmatch(r"\D{0,12}?(\d+(?:\.\d+)?)\D{0,8}", low))
    return float(match.group(1)) if match else None


def _bargaining(state: ShoppingState) -> Dict[str, Any]:
    product = _practice_product(state)
    if product is None:
        return _ask_for_product(state)
    show = state["show_pinyin"]
    price, original = product["discount_price_cny"], product["original_price_cny"]
    floor = round(price * BARGAIN_FLOOR_RATIO, 2)
    offer = _parse_offer(state["message"])

    # Keputusan dan harga ditentukan Python, bukan LLM.
    if offer is None:
        seller = {"zh": f"这个现在{_price(price)}元，原价{_price(original)}元。",
                  "pinyin": f"zhège xiànzài {_price(price)} yuán, yuánjià {_price(original)} yuán.",
                  "id": f"Sekarang {_price(price)} yuan, harga asli {_price(original)} yuan. Silakan tawar."}
    elif offer >= floor:
        deal = min(offer, price)
        seller = {"zh": f"好的，{_price(deal)}元可以成交。", "pinyin": f"hǎo de, {_price(deal)} yuán kěyǐ chéngjiāo.",
                  "id": f"Baik, deal di {_price(deal)} yuan."}
    else:
        counter = round((price + floor) / 2, 2)
        seller = {"zh": f"{_price(offer)}元太低了，{_price(counter)}元可以吗？",
                  "pinyin": f"{_price(offer)} yuán tài dī le, {_price(counter)} yuán kěyǐ ma?",
                  "id": f"{_price(offer)} yuan terlalu rendah, bagaimana kalau {_price(counter)} yuan?"}

    data = _data_card(product) + "\nKEPUTUSAN (ucapan penjual): " + seller["zh"]
    payload = _ask_llm(BARGAINING_TASK, state, data)
    suggestions = _lines(payload.get("suggestions"), show)
    feedback = str(payload.get("feedback_id", ""))
    if not suggestions or not _numbers_are_grounded(payload, data + state["message"]):
        suggestions = _lines([{"zh": z, "pinyin": p, "id": m} for z, p, m in SHOPPING_PHRASES[1:3]], show)
        feedback = ""

    text = (f"### {BARGAIN_TITLE}\n\n"
            f"Produk (data database): **{product['product_name_zh']}** `{product['product_id']}`, "
            f"harga {price:.2f} CNY (asli {original:.2f} CNY)\n\n"
            f"**Penjual (simulasi):** {_line(seller, show)}\n\n"
            + (f"Umpan balik: {feedback}\n\n" if feedback else "")
            + "**Anda bisa membalas:**\n" + "\n".join(suggestions)
            + "\n\n_Aturan latihan: penjual simulasi menerima paling rendah 90% dari harga diskon. "
              "Ini bukan data dataset dan bukan harga yang bisa ditawar di toko nyata. "
              "Balas dengan angka, misalnya \"tawar 20 yuan\"._")
    return _reply(text, [product])


def _correction(state: ShoppingState) -> Dict[str, Any]:
    if not re.search(_CJK, state["message"]):
        return _reply("Kirim kalimat Mandarin yang ingin diperiksa, misalnya: *koreksi: 这个多少钱吗？*")
    payload = _ask_llm(CORRECTION_TASK, state, "DATA PRODUK:\n-")
    if payload.get("in_scope") is False:
        return _reply(f"{SCOPE_ID}\n\nKoreksi hanya untuk kalimat Mandarin seputar belanja.")
    corrected = _line(payload.get("corrected"), state["show_pinyin"])
    if not corrected or not _numbers_are_grounded(payload, state["message"]):
        return _reply("Maaf, koreksi belum bisa dibuat dengan andal. Silakan coba lagi dengan satu kalimat saja.")
    verdict = "Kalimat Anda sudah benar." if payload.get("is_correct") is True else "Ada yang perlu diperbaiki."
    return _reply(f"### Koreksi Kalimat\n\n{verdict}\n\n- {corrected}\n\n{payload.get('explanation_id', '')}")


def _out_of_scope(state: ShoppingState) -> Dict[str, Any]:
    english = bool(re.search(r"\b(i|want|buy|can|you|please|the|what|how)\b", state["message"], re.I))
    return _reply(SCOPE_EN if english else SCOPE_ID)


def _help(state: ShoppingState) -> Dict[str, Any]:
    return _reply(
        "Saya bisa membantu: cari produk, rekomendasi, perbandingan, kosakata Mandarin, "
        "simulasi percakapan, latihan menawar, dan koreksi kalimat.\n\n"
        f"Kategori yang tersedia: {_catalog_hint(state['rows'])}."
    )


_NODES = {
    "search": _search, "recommend": _search, "compare": _compare, "stats": _stats,
    "vocabulary": _vocabulary, "conversation": _conversation, "bargaining": _bargaining,
    "correction": _correction, "out_of_scope": _out_of_scope, "help": _help,
}


def _dataset_missing(_state: ShoppingState) -> Dict[str, Any]:
    return _reply("Dataset produk belum dimuat. Letakkan `06_ecommerce_products.csv` di folder `data/` "
                  "lalu restart backend. Saya tidak akan menampilkan produk tanpa data tersebut.")


def _route(state: ShoppingState) -> str:
    if not state["rows"]:
        return "dataset_missing"
    return state["intent"]


def _build_graph():
    graph = StateGraph(ShoppingState)
    graph.add_node("understand", _understand)
    graph.add_node("dataset_missing", _dataset_missing)
    for name, node in _NODES.items():
        graph.add_node(name, node)
        graph.add_edge(name, END)
    graph.add_edge(START, "understand")
    graph.add_conditional_edges("understand", _route, {n: n for n in [*_NODES, "dataset_missing"]})
    graph.add_edge("dataset_missing", END)
    return graph.compile()


_GRAPH = _build_graph()


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan Mandarin Shopping Assistant Agent."""
    try:
        state = _GRAPH.invoke({"message": message or "", "history": history or [], "context": context})
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
    return {
        "agent": AGENT_NAME,
        "content": state["content"],
        "data_references": state.get("data_references", []),
    }
