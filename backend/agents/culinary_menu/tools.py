"""Single Source of Truth deterministik untuk Chinese Culinary & Menu Agent (Studio + LangGraph).

Menggabungkan tabel SQLite `culinary` (3.000 resep dari `05_chinese_culinary_menu.csv`) dan
join runtime terhadap `culinary_ingredients` (349 profil bahan, gizi, & kontraindikasi kesehatan
dari `05_chinese_ingredients_info.csv`) di atas fondasi `backend/core/domain_utils.py`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from langchain_core.tools import tool

from backend.core import db
from backend.core.db import get_table_aggregate, search_table_ranked
from backend.core.domain_utils import (
    StudioQueryResult,
    clean_pipe_tokens,
    format_relaxed_notice,
    has_explicit_bool,
    load_table_rows,
    normalize_plain,
    parse_float,
    strip_internal_fields,
    to_pinyin,
)

# Proyeksi kolom eksplisit untuk tabel `culinary` (mencakup 31 kolom CSV & skema dummy fallback)
CULINARY_COLUMNS: Tuple[str, ...] = (
    "id",
    "recipe_id",
    "dish_name_zh",
    "dish_zh",
    "chinese_name",
    "name_zh",
    "hanzi",
    "pinyin",
    "dish_pinyin",
    "dish_name_id",
    "dish_id",
    "dish_name_en",
    "dish_name",
    "name",
    "title",
    "menu_name",
    "region",
    "cuisine",
    "origin",
    "province",
    "flavor_idn",
    "flavor_zh",
    "flavor_profile",
    "flavor",
    "taste",
    "cooking_method_idn",
    "cooking_method_zh",
    "prep_time_raw",
    "prep_time_min",
    "time_category",
    "difficulty_zh",
    "difficulty_level",
    "difficulty_idn",
    "primary_ingredient_zh",
    "primary_ingredient_idn",
    "protein_category",
    "main_ingredients",
    "main_ingredients_detail",
    "aux_ingredients",
    "aux_ingredients_detail",
    "ingredients_idn",
    "ingredients_en",
    "ingredients_zh",
    "ingredients",
    "ingredient",
    "n_main",
    "n_aux",
    "n_ingredients",
    "spicy_level",
    "spiciness",
    "is_spicy",
    "is_vegetarian",
    "contains_pork",
    "contains_alcohol",
    "main_ingredient_benefits",
    "main_ingredient_info_coverage",
    "price_cny_sim",
    "halal_note",
    "dietary_note",
    "note",
    "description_id",
    "description",
    "summary",
)

# Proyeksi kolom eksplisit untuk tabel ke-7 `culinary_ingredients`
INGREDIENT_INFO_COLUMNS: Tuple[str, ...] = (
    "ingredient_zh",
    "ingredient_idn",
    "ingredient_category",
    "kcal",
    "protein_g",
    "fat_g",
    "carbs_g",
    "fiber_g",
    "sodium_mg",
    "calcium_mg",
    "iron_mg",
    "vit_c_mg",
    "cholesterol_mg",
    "benefits",
    "suitable_for",
    "not_suitable_for",
)

# Ekspor untuk kompatibilitas modul luar yang mereferensikan SELECTED_COLUMNS
SELECTED_COLUMNS: List[str] = [
    "recipe_id",
    "dish_name_zh",
    "dish_zh",
    "dish_name_en",
    "dish_id",
    "flavor_idn",
    "flavor_zh",
    "flavor_profile",
    "cooking_method_idn",
    "cooking_method_zh",
    "primary_ingredient_zh",
    "primary_ingredient_idn",
    "protein_category",
    "main_ingredients",
    "aux_ingredients",
    "region",
    "prep_time_min",
    "time_category",
    "difficulty_idn",
    "spicy_level",
    "is_spicy",
    "contains_pork",
    "contains_alcohol",
    "is_vegetarian",
    "price_cny_sim",
    "main_ingredient_benefits",
    "halal_note",
]

STATS_GROUP_COLUMNS = [
    "flavor_zh",
    "flavor_idn",
    "cooking_method_zh",
    "protein_category",
    "time_category",
    "difficulty_idn",
]

# Nasi & minuman tidak ada di dataset resep -> daftar kecil harga simulasi untuk latihan memesan
EXTRAS: Dict[str, Tuple[str, int]] = {
    "米饭": ("nasi putih", 3),
    "馒头": ("mantou/bakpao polos", 2),
    "茶": ("teh", 5),
    "绿茶": ("teh hijau", 6),
    "豆浆": ("susu kedelai", 5),
    "可乐": ("cola", 6),
    "矿泉水": ("air mineral", 3),
    "橙汁": ("jus jeruk", 10),
    "啤酒": ("bir (beralkohol)", 12),
}

_GENERIC_CULINARY_WORDS = frozenset({
    "makanan", "menu", "hidangan", "masakan", "kuliner", "resep", "tiongkok",
    "china", "chinese", "food", "dish", "dishes", "rekomendasi", "rekomendasikan",
    "cari", "carikan", "tolong", "yang", "enak", "dan", "atau", "dengan",
    "berikan", "buatkan", "kasih", "pilihkan", "saran", "saya", "aku", "kamu",
    "mau", "ingin", "bisa", "apa", "coba", "dong", "ya", "ini", "itu", "nya",
    "lalu", "kemudian", "untuk", "dari", "di", "ke", "khas", "bedah", "goresan",
    "hanzi", "karakter", "aksara", "terjemahkan", "kalimat", "memesan", "contoh",
    "kuis", "soal", "hsk",
})

_QUERY_ALIASES: Dict[str, Tuple[str, ...]] = {
    "sapi": ("sapi", "beef", "牛", "牛肉", "牛腩"),
    "ayam": ("ayam", "chicken", "鸡", "鸡肉", "鸡腿", "鸡胸"),
    "tahu": ("tahu", "tofu", "豆腐", "豆干", "千张"),
    "telur": ("telur", "egg", "蛋", "鸡蛋", "鸭蛋", "鹌鹑蛋"),
    "ikan": ("ikan", "fish", "鱼"),
    "udang": ("udang", "shrimp", "prawn", "虾"),
    "sayur": ("sayur", "vegetable", "菜", "白菜", "菠菜", "青菜", "生菜", "油菜", "西兰花"),
    "mi": ("mi", "mie", "noodle", "面", "面条", "拉面", "米粉"),
    "nasi": ("nasi", "beras", "rice", "饭", "米", "大米"),
    "jamur": ("jamur", "mushroom", "菇", "香菇", "金针菇", "木耳", "杏鲍菇"),
    "kambing": ("kambing", "lamb", "羊", "羊肉"),
    "bebek": ("bebek", "duck", "鸭", "鸭肉"),
    "kentang": ("kentang", "potato", "土豆"),
    "terong": ("terong", "eggplant", "茄子"),
    "sichuan": ("sichuan", "szechuan", "chongqing", "川", "麻辣", "麻婆", "宫保", "回锅", "水煮", "鱼香"),
}

_REGION_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "sichuan": ("sichuan", "szechuan", "chongqing", "川", "麻辣", "麻婆", "宫保", "回锅", "水煮", "鱼香", "花椒"),
    "kanton": ("kanton", "canton", "guangdong", "粤", "白切", "叉烧", "清蒸", "煲仔", "烧腊"),
    "canton": ("kanton", "canton", "guangdong", "粤", "白切", "叉烧", "清蒸", "煲仔", "烧腊"),
    "beijing": ("beijing", "peking", "京", "烤鸭", "炸酱"),
    "shanghai": ("shanghai", "jiangnan", "沪", "小笼", "本帮", "红烧"),
    "lanzhou": ("lanzhou", "gansu", "兰州", "清真", "拉面"),
}

# ---------------------------------------------------------------------------
# Detektor Pantangan Keras (Dikalibrasi ke seluruh 3.000 baris CSV + dummy)
# ---------------------------------------------------------------------------

_NEGATED_PORK_RE = re.compile(
    r"\b(?:no\s+pork|bebas\s+babi|tanpa\s+babi|tidak\s+mengandung\s+babi)\b",
    re.IGNORECASE,
)
_NON_PORK_MEAT_PREFIX_RE = re.compile(
    r"(?:牛肉|牛腩|牛排|牛里脊|鸡肉|羊肉|羊排|鸭肉|鹅肉|鱼肉|虾肉|蟹肉|兔肉|"
    r"素肉|果肉|瓜肉|枣肉|桂圆肉|核桃肉|肉桂|肉蔻|肉豆蔻|长肉|比肉还香|烤肉酱|多肉|猪肚菇)"
)
_EXPLICIT_PORK_RE = re.compile(
    r"(?:\b(?:pork|babi|bacon|ham|lard|swine|pig)\b|"
    r"猪|五花肉|培根|火腿|腊肠|香肠|腊肉|咸肉|午餐肉|肉松|叉烧|红烧肉|回锅肉|东坡肉|肉皮|溜肉段)",
    re.IGNORECASE,
)
_AMBIGUOUS_PORK_RE = re.compile(r"(?:排骨|里脊|扣肉|腰花|肉末|肉沫|肉丝|肉片|肉馅|肉丁|肉饼)")

_NEGATED_ALCOHOL_RE = re.compile(
    r"(?:\b(?:no\s+alcohol|tanpa\s+arak|bebas\s+arak|tanpa\s+alkohol|bebas\s+alkohol|"
    r"tidak\s+mengandung\s+arak|tidak\s+mengandung\s+alkohol)\b|下酒菜|下酒)",
    re.IGNORECASE,
)
_ALCOHOL_MARKER_RE = re.compile(
    r"(?:\b(?:alcohol|alkohol|arak|shaoxing|liaojiu|rice\s+wine|cooking\s+wine|wine|beer|sake|mirin)\b|"
    r"料酒|黄酒|啤酒|红酒|白酒|米酒|清酒|花雕|绍兴酒|酒蒸|酒香|酒酿|醪糟|醉鸡|醉虾|醉蟹)",
    re.IGNORECASE,
)

_NEGATED_SEAFOOD_RE = re.compile(
    r"(?:\b(?:no\s+seafood|tanpa\s+seafood|bebas\s+seafood|"
    r"jamur\s+(?:king\s+)?oyster|king\s+oyster(?:\s+mushroom)?|oyster\s+mushroom|"
    r"jamur\s+tiram(?:\s+raja)?)\b|"
    r"海鲜菇|蟹味菇|杏鲍菇|鱼香|鱼腥草|贝果|素鱼|素虾)",
    re.IGNORECASE,
)
_SEAFOOD_MARKER_RE = re.compile(
    r"(?:\b(?:seafood|shrimp|prawn|fish|crab|lobster|squid|clam|oyster|scallop|octopus|mussel|abalone|"
    r"udang|ikan|kepiting|cumi|kerang|tiram)\b|"
    r"海鲜|鱼|虾|蟹|贝|鱿|蚝|鲍|鳗|章鱼|龙虾|蛤蜊|花蛤|花甲|扇贝|海参|带鱼|鲈鱼|鲫鱼|草鱼|三文鱼|"
    r"金枪鱼|鳕鱼|黄花鱼|秋刀鱼|鲅鱼|小龙虾|皮皮虾|干贝|瑶柱|蛏子|螺|墨鱼|八爪鱼|海蛎|生蚝|青口)",
    re.IGNORECASE,
)

_NEGATED_SPICY_RE = re.compile(
    r"\b(?:tidak\s+pedas|tanpa\s+pedas|not\s+spicy|non[\s-]spicy|bukan\s+pedas|"
    r"tanpa\s+cabai|no\s+chili|no\s+chilli|pedas\s+opsional)\b",
    re.IGNORECASE,
)
_SPICY_MARKER_RE = re.compile(
    r"(?:\b(?:pedas|spicy|chili|chilli|cabai|cabe|mala|huajiao|merica\s+sichuan)\b|"
    r"辣|麻辣|麻婆|花椒|辣椒|剁椒|泡椒|藤椒)",
    re.IGNORECASE,
)

_VEG_NOISE_RE = re.compile(
    r"(?:\b(?:telur\s+(?:ayam|bebek|puyuh|asin)|chicken\s+egg|duck\s+egg|kaldu\s+jamur|"
    r"jamur\s+(?:king\s+)?oyster|king\s+oyster(?:\s+mushroom)?|oyster\s+mushroom|"
    r"jamur\s+tiram(?:\s+raja)?|"
    r"versi\s+vegetarian|untuk\s+vegetarian|opsi\s+vegetarian|vegetarian\s+option)\b|"
    r"鸡蛋|鸭蛋|鹅蛋|鹌鹑蛋|咸鸭蛋|松花蛋|皮蛋|蛋黄|蛋白|鸡精|蘑菇鸡精|海鲜菇|蟹味菇|鸡腿菇|杏鲍菇|"
    r"牛油果|牛奶|酸牛奶|纯牛奶|鲜牛奶|椰奶|豆奶|鱼香|鱼腥草|贝果|素肉|素鸡|素鸭|素鱼|素虾|素火腿|"
    r"肉桂|肉蔻|肉豆蔻|果肉|瓜肉|枣肉|桂圆肉|核桃肉|长肉|比肉还香|猴头菇|羊肚菌|牛肝菌|猪肚菇|多肉)",
    re.IGNORECASE,
)
_MEAT_MARKER_RE = re.compile(
    r"(?:\b(?:pork|babi|beef|sapi|chicken|ayam|duck|bebek|lamb|kambing|goose|meat|daging|bacon|ham|lard|liver|"
    r"seafood|shrimp|prawn|fish|crab|lobster|squid|clam|oyster|scallop|octopus|mussel|abalone|"
    r"udang|ikan|kepiting|cumi|kerang|tiram)\b|"
    r"肉|猪|牛|鸡|鸭|鹅|羊|鱼|虾|蟹|贝|鱿|海鲜|蚝|鲍|鳗|蛤|花甲|蛏|螺|火腿|培根|腊肉|腊肠|香肠|"
    r"排骨|里脊|叉烧|扣肉|腰花|肥牛|肥羊|牛腩|牛排|鸡翅|鸡腿|鸡胸|鸡爪|鸡胗|鸭掌|鸭脖|鸭血|鸭肠|"
    r"鹅肝|猪肝|猪肚|猪蹄|猪耳|午餐肉)",
    re.IGNORECASE,
)

_NON_VEG_PROTEIN_CATEGORIES = frozenset(
    {"babi", "sapi", "ayam", "kambing", "bebek", "seafood", "daging lain"}
)
_NON_PORK_ANIMAL_PROTEIN_CATEGORIES = frozenset({"sapi", "kambing", "ayam", "bebek"})

_RESTRICTION_LABELS: Dict[str, str] = {
    "no_pork": "Tanpa Babi",
    "no_alcohol": "Tanpa Alkohol",
    "no_seafood": "Tanpa Seafood",
    "not_spicy": "Tidak Pedas",
    "vegetarian": "Vegetarian",
}

_INGREDIENTS_INDEX_CACHE: Dict[Tuple[str, int, int], Dict[str, Dict[str, Any]]] = {}


def _load_ingredients_index(db_path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Memuat indeks exact-match tabel `culinary_ingredients` dengan cache ringan berbasis stat file."""
    target = Path(db_path) if db_path is not None else Path(db.DB_PATH)
    db.ensure_db_initialized(target)
    try:
        st = target.stat()
        cache_key = (str(target.resolve()), st.st_mtime_ns, st.st_size)
    except OSError:
        cache_key = (str(target), 0, 0)

    cached = _INGREDIENTS_INDEX_CACHE.get(cache_key)
    if cached is not None:
        return cached

    rows, _ = load_table_rows(
        "culinary_ingredients",
        columns=INGREDIENT_INFO_COLUMNS,
        limit=1000,
        db_path=target,
    )
    index: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        key = str(row.get("ingredient_zh") or "").strip()
        if key and key not in index:
            index[key] = row

    if len(_INGREDIENTS_INDEX_CACHE) >= 8:
        _INGREDIENTS_INDEX_CACHE.clear()
    _INGREDIENTS_INDEX_CACHE[cache_key] = index
    return index


def _pick_first(row: Dict[str, Any], candidates: Sequence[str], default: Any = "") -> Any:
    """Mengambil nilai pertama yang terisi dari daftar kandidat nama kolom."""
    lowered = {str(k).lower(): k for k in row.keys()}
    for cand in candidates:
        actual = lowered.get(cand.lower())
        if actual is None:
            continue
        val = row.get(actual)
        if val in (None, ""):
            continue
        if isinstance(val, float) and val != val:
            continue
        return val
    return default


def _fields_text(row: Dict[str, Any], fields: Sequence[str]) -> str:
    parts: List[str] = []
    for f in fields:
        val = row.get(f)
        if val not in (None, ""):
            parts.append(str(val).lower())
    return " ".join(parts)


def _row_blob(row: Dict[str, Any]) -> str:
    return " ".join(
        str(v).lower()
        for k, v in row.items()
        if not str(k).startswith("_") and v not in (None, "")
    )


def _dish_name(row: Dict[str, Any]) -> str:
    return str(
        _pick_first(row, ("dish_name_zh", "dish_zh", "chinese_name", "name_zh", "hanzi"), default="")
    ).strip()


def _protein_category(row: Dict[str, Any]) -> str:
    raw = row.get("_protein_category")
    if raw is None:
        raw = row.get("protein_category")
    return str(raw or "").strip().lower()


def _pork_blob(row: Dict[str, Any]) -> str:
    preset = row.get("_pork_blob")
    if preset:
        return str(preset).lower()
    return _fields_text(
        row,
        (
            "dish_name_zh",
            "dish_zh",
            "dish_name_en",
            "dish_id",
            "primary_ingredient_zh",
            "primary_ingredient_idn",
            "protein_category",
            "main_ingredients",
            "main_ingredients_detail",
            "aux_ingredients",
            "aux_ingredients_detail",
            "ingredients_idn",
            "ingredients_en",
            "ingredients_zh",
            "ingredients",
            "halal_note",
            "dietary_note",
        ),
    ) or _row_blob(row)


def _alcohol_blob(row: Dict[str, Any]) -> str:
    preset = row.get("_alcohol_blob")
    if preset:
        return str(preset).lower()
    return _fields_text(
        row,
        (
            "dish_name_zh",
            "dish_zh",
            "dish_id",
            "main_ingredients",
            "main_ingredients_detail",
            "aux_ingredients",
            "aux_ingredients_detail",
            "cooking_method_zh",
            "cooking_method_idn",
            "halal_note",
            "dietary_note",
        ),
    ) or _row_blob(row)


def _seafood_blob(row: Dict[str, Any]) -> str:
    preset = row.get("_seafood_blob")
    if preset:
        return str(preset).lower()
    return _fields_text(
        row,
        (
            "dish_name_zh",
            "dish_zh",
            "dish_name_en",
            "dish_id",
            "primary_ingredient_zh",
            "primary_ingredient_idn",
            "protein_category",
            "main_ingredients",
            "main_ingredients_detail",
            "aux_ingredients",
            "aux_ingredients_detail",
            "ingredients_idn",
            "ingredients_en",
            "ingredients_zh",
            "ingredients",
        ),
    ) or _row_blob(row)


def _spicy_blob(row: Dict[str, Any]) -> str:
    preset = row.get("_spicy_blob")
    if preset:
        return str(preset).lower()
    return _fields_text(
        row,
        (
            "dish_name_zh",
            "dish_zh",
            "dish_name_en",
            "dish_id",
            "flavor_idn",
            "flavor_zh",
            "flavor_profile",
            "spicy_level",
            "spiciness",
            "main_ingredients",
            "aux_ingredients",
            "ingredients",
        ),
    ) or _row_blob(row)


def _veg_blob(row: Dict[str, Any]) -> str:
    preset = row.get("_veg_blob")
    if preset:
        return str(preset).lower()
    return _fields_text(
        row,
        (
            "dish_name_zh",
            "dish_zh",
            "dish_name_en",
            "dish_id",
            "primary_ingredient_zh",
            "primary_ingredient_idn",
            "protein_category",
            "main_ingredients",
            "main_ingredients_detail",
            "aux_ingredients",
            "aux_ingredients_detail",
            "ingredients_idn",
            "ingredients_en",
            "ingredients_zh",
            "ingredients",
            "halal_note",
            "dietary_note",
        ),
    ) or _row_blob(row)


def is_pork_row(row: Dict[str, Any]) -> bool:
    """Mendeteksi kandungan babi (flag eksplisit, protein_category, nama hidangan, & bahan)."""
    explicit = row.get("_contains_pork")
    if explicit is None:
        explicit = has_explicit_bool(row.get("contains_pork"))
    if explicit is True:
        return True

    prot = _protein_category(row)
    if prot == "babi":
        return True

    cleaned = _NON_PORK_MEAT_PREFIX_RE.sub(" ", _NEGATED_PORK_RE.sub(" ", _pork_blob(row)))
    if _EXPLICIT_PORK_RE.search(cleaned):
        return True
    if _AMBIGUOUS_PORK_RE.search(cleaned):
        # Jaga agar olahan sapi/kambing/ayam/bebek berlabel jelas (mis. CN0367 牛排) tidak salah ditandai babi
        if prot in _NON_PORK_ANIMAL_PROTEIN_CATEGORIES:
            return False
        return True
    return False


def is_alcohol_row(row: Dict[str, Any]) -> bool:
    """Mendeteksi arak masak / alkohol (flag eksplisit maupun nama hidangan & bahan)."""
    explicit = row.get("_contains_alcohol")
    if explicit is None:
        explicit = has_explicit_bool(row.get("contains_alcohol"))
    if explicit is True:
        return True

    cleaned = _NEGATED_ALCOHOL_RE.sub(" ", _alcohol_blob(row))
    return bool(_ALCOHOL_MARKER_RE.search(cleaned))


def is_seafood_row(row: Dict[str, Any]) -> bool:
    """Mendeteksi kandungan seafood dengan proteksi noise (jamur tiram/oyster mushroom, 鱼香)."""
    if _protein_category(row) == "seafood":
        return True
    cleaned = _NEGATED_SEAFOOD_RE.sub(" ", _seafood_blob(row))
    return bool(_SEAFOOD_MARKER_RE.search(cleaned))


def is_spicy_row(row: Dict[str, Any]) -> bool:
    """Mendeteksi tingkat pedas deterministik dari flag eksplisit maupun rasa/judul."""
    explicit = row.get("_is_spicy")
    if explicit is None:
        explicit = has_explicit_bool(row.get("is_spicy"))
    if explicit is True:
        return True

    spicy_lvl = str(row.get("spicy_level") or "").strip().lower()
    if spicy_lvl and not _NEGATED_SPICY_RE.search(spicy_lvl):
        if any(lvl in spicy_lvl for lvl in ("pedas", "spicy", "sedang", "tinggi", "medium", "high", "hot")):
            return True

    cleaned = _NEGATED_SPICY_RE.sub(" ", _spicy_blob(row))
    return bool(_SPICY_MARKER_RE.search(cleaned))


def is_vegetarian_row(row: Dict[str, Any]) -> bool:
    """Memastikan hidangan bebas daging, unggas, babi, jeroan, & seafood."""
    explicit = row.get("_is_vegetarian")
    if explicit is None:
        explicit = has_explicit_bool(row.get("is_vegetarian"))
    if explicit is False:
        return False
    if is_pork_row(row) or is_seafood_row(row):
        return False
    if _protein_category(row) in _NON_VEG_PROTEIN_CATEGORIES:
        return False

    cleaned = _NEGATED_PORK_RE.sub(" ", _VEG_NOISE_RE.sub(" ", _veg_blob(row)))
    if _MEAT_MARKER_RE.search(cleaned):
        return False
    return True if explicit is None else explicit


def normalize_restrictions(restrictions: Optional[Sequence[str]]) -> List[str]:
    """Menormalisasi alias pantangan keras menjadi daftar kode kanonis tanpa duplikat."""
    canonical: List[str] = []
    seen: set[str] = set()
    for raw in restrictions or ():
        tok = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
        if not tok:
            continue
        expanded: Tuple[str, ...]
        if tok == "halal":
            expanded = ("no_pork", "no_alcohol")
        elif tok in {"tanpa_babi", "bebas_babi"}:
            expanded = ("no_pork",)
        elif tok in {"tanpa_alkohol", "bebas_alkohol", "tanpa_arak"}:
            expanded = ("no_alcohol",)
        elif tok in {"tanpa_seafood", "bebas_seafood"}:
            expanded = ("no_seafood",)
        elif tok in {"tidak_pedas", "tanpa_pedas", "non_spicy"}:
            expanded = ("not_spicy",)
        elif tok in {"veg", "vegan"}:
            expanded = ("vegetarian",)
        else:
            expanded = (tok,)
        for item in expanded:
            if item not in seen:
                seen.add(item)
                canonical.append(item)
    return canonical


def passes_hard_restrictions(row: Dict[str, Any], restrictions: Optional[Sequence[str]]) -> bool:
    """Pantangan keras yang TIDAK PERNAH dilonggarkan (berfungsi pada row mentah maupun ternormalisasi)."""
    active = normalize_restrictions(restrictions)
    if not active:
        return True
    if "no_pork" in active and is_pork_row(row):
        return False
    if "no_alcohol" in active and is_alcohol_row(row):
        return False
    if "no_seafood" in active and is_seafood_row(row):
        return False
    if "not_spicy" in active and is_spicy_row(row):
        return False
    if "vegetarian" in active and not is_vegetarian_row(row):
        return False
    return True


def _extract_ingredient_zh_tokens(dish: Dict[str, Any], raw_row: Optional[Dict[str, Any]] = None) -> List[str]:
    """Mengekstrak token bahan Mandarin unik (`main_ingredients` diutamakan + `primary_ingredient_zh`)."""
    tokens: List[str] = []
    seen: set[str] = set()

    def _add_from(raw_val: Any, *, sep: str = "|") -> None:
        if raw_val in (None, ""):
            return
        candidates = clean_pipe_tokens(raw_val, sep=sep) if sep in str(raw_val) else re.split(
            r"[|,;、，\s]+", str(raw_val)
        )
        for cand in candidates:
            cleaned = cand.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                tokens.append(cleaned)

    source = raw_row if raw_row is not None else dish
    _add_from(source.get("main_ingredients"), sep="|")
    _add_from(source.get("primary_ingredient_zh"), sep="|")
    _add_from(dish.get("_raw_main_ingredients"), sep="|")
    _add_from(dish.get("_primary_ingredient_zh"), sep="|")

    if raw_row is None and not tokens and dish.get("main_ingredients"):
        _add_from(dish.get("main_ingredients"), sep="|")

    return tokens


def attach_ingredient_health_info(
    dish: Dict[str, Any],
    raw_row: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menyambungkan info gizi, kecocokan, & kontraindikasi dari `culinary_ingredients` secara lazy."""
    dish.setdefault("not_suitable_for", "")
    dish.setdefault("suitable_for", "")
    dish.setdefault("nutrition_highlights", "")
    dish.setdefault("matched_ingredients_info", [])

    tokens = _extract_ingredient_zh_tokens(dish, raw_row=raw_row)
    if not tokens:
        return dish

    index = _load_ingredients_index(db_path)
    if not index:
        return dish

    not_suitable_parts: List[str] = []
    suitable_parts: List[str] = []
    nutrition_parts: List[str] = []
    matched_info: List[Dict[str, Any]] = []

    for tok in tokens:
        info = index.get(tok)
        if not info:
            continue

        ing_idn = str(info.get("ingredient_idn") or "").strip()
        label = f"{tok} ({ing_idn})" if ing_idn else tok
        suitable = str(info.get("suitable_for") or "").strip()
        not_suitable = str(info.get("not_suitable_for") or "").strip()
        benefits = ", ".join(clean_pipe_tokens(info.get("benefits"), sep="|"))

        if not_suitable:
            not_suitable_parts.append(f"{label}: {not_suitable}")
        if suitable:
            suitable_parts.append(f"{label}: {suitable}")

        nut_bits: List[str] = []
        kcal = parse_float(info.get("kcal"))
        protein = parse_float(info.get("protein_g"))
        carbs = parse_float(info.get("carbs_g"))
        fiber = parse_float(info.get("fiber_g"))
        if kcal is not None and kcal > 0:
            nut_bits.append(f"{int(round(kcal))} kkal")
        if protein is not None and protein > 0:
            nut_bits.append(f"protein {round(protein, 1):g}g")
        if carbs is not None and carbs > 0:
            nut_bits.append(f"karbo {round(carbs, 1):g}g")
        if fiber is not None and fiber > 0:
            nut_bits.append(f"serat {round(fiber, 1):g}g")
        if nut_bits:
            nutrition_parts.append(f"{tok}: {', '.join(nut_bits)}")

        matched_info.append(
            {
                "ingredient_zh": tok,
                "ingredient_idn": ing_idn,
                "ingredient_category": str(info.get("ingredient_category") or "").strip(),
                "benefits": benefits,
                "suitable_for": suitable,
                "not_suitable_for": not_suitable,
            }
        )
        if len(matched_info) >= 3:
            break

    dish["not_suitable_for"] = " | ".join(not_suitable_parts)
    dish["suitable_for"] = " | ".join(suitable_parts)
    dish["nutrition_highlights"] = " | ".join(nutrition_parts)
    dish["matched_ingredients_info"] = matched_info
    return dish


def _clean_pipe_joined(value: Any) -> str:
    return ", ".join(clean_pipe_tokens(value, sep="|"))


def normalize_culinary_row(
    row: Dict[str, Any],
    actual_cols: Optional[Sequence[str]] = None,
    *,
    compute_pinyin: bool = False,
    attach_health: bool = False,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Menormalisasi baris `culinary` secara deterministik (CSV 3.000 baris maupun dummy fallback)."""
    _ = actual_cols  # Disimpan untuk kompatibilitas tanda tangan `_normalize_culinary_row(r, actual_cols, ...)`

    dish_zh = _dish_name(row)
    pinyin = str(_pick_first(row, ("pinyin", "dish_pinyin"), default="") or "").strip()
    if compute_pinyin and not pinyin and dish_zh:
        pinyin = to_pinyin(dish_zh)

    method_idn = str(row.get("cooking_method_idn") or "").strip()
    method_zh = str(row.get("cooking_method_zh") or "").strip()
    flavor_idn = str(row.get("flavor_idn") or "").strip()
    flavor_zh = str(row.get("flavor_zh") or "").strip()
    flavor_profile = str(
        _pick_first(row, ("flavor_idn", "flavor_profile", "flavor_zh", "flavor", "taste"), default="")
    ).strip()

    primary_ing_idn = str(row.get("primary_ingredient_idn") or "").strip()
    primary_ing_zh = str(row.get("primary_ingredient_zh") or "").strip()
    protein_cat = _protein_category(row)

    explicit_dish_id = str(
        _pick_first(
            row,
            ("dish_name_id", "dish_id", "dish_name_en", "dish_name", "name", "title", "menu_name"),
            default="",
        )
    ).strip()
    if explicit_dish_id:
        dish_id = explicit_dish_id
    else:
        ing_label = primary_ing_idn
        if not ing_label:
            if protein_cat and protein_cat not in {"sayur/lainnya", "lainnya"}:
                ing_label = f"olahan {protein_cat}"
            elif primary_ing_zh:
                ing_label = primary_ing_zh
        method_label = method_idn.capitalize() if method_idn else "Menu"
        if ing_label:
            base_label = f"{method_label} {ing_label}".strip()
        else:
            fallback_py = pinyin or to_pinyin(dish_zh)
            base_label = fallback_py.title() if fallback_py else dish_zh
        if flavor_idn and flavor_idn.lower() not in {"lainnya", base_label.lower()}:
            dish_id = f"{base_label} ({flavor_idn})"
        else:
            dish_id = base_label or dish_zh

    time_category = str(row.get("time_category") or "").strip()
    prep_time_min = parse_float(row.get("prep_time_min"))
    region = str(_pick_first(row, ("region", "cuisine", "origin", "province"), default="") or "").strip()
    if not region:
        region = time_category or (method_idn.capitalize() if method_idn else "Tiongkok")

    raw_main_ing = str(row.get("main_ingredients") or "").strip()
    main_ing_parts: List[str] = []
    if primary_ing_idn:
        main_ing_parts.append(primary_ing_idn)
    for col_name in (
        "main_ingredients",
        "ingredients_idn",
        "ingredients_en",
        "ingredients_zh",
        "ingredients",
        "ingredient",
    ):
        cleaned_val = _clean_pipe_joined(row.get(col_name))
        if cleaned_val and cleaned_val not in main_ing_parts:
            main_ing_parts.append(cleaned_val)
    if not main_ing_parts and primary_ing_zh:
        main_ing_parts.append(primary_ing_zh)
    main_ingredients = "; ".join(main_ing_parts)

    explicit_spicy = has_explicit_bool(row.get("is_spicy"))
    explicit_veg = has_explicit_bool(row.get("is_vegetarian"))
    explicit_pork = has_explicit_bool(row.get("contains_pork"))
    explicit_alcohol = has_explicit_bool(row.get("contains_alcohol"))

    effective_pork = is_pork_row(row)
    effective_alcohol = is_alcohol_row(row)

    spicy_level = str(_pick_first(row, ("spicy_level", "spiciness"), default="") or "").strip()
    if not spicy_level and explicit_spicy is not None:
        spicy_level = "Pedas" if explicit_spicy else "Tidak Pedas"

    if explicit_pork is not None or explicit_alcohol is not None:
        if effective_pork:
            halal_note = "Mengandung babi (Non-Halal)"
        elif effective_alcohol:
            halal_note = "Bebas babi, namun mengandung alkohol/arak masak (料酒)"
        else:
            halal_note = "Bebas babi & tanpa alkohol/arak masak"
    else:
        halal_note = str(_pick_first(row, ("halal_note", "dietary_note", "note"), default="") or "").strip()
        if not halal_note:
            if effective_pork:
                halal_note = "Mengandung babi (Non-Halal)"
            elif effective_alcohol:
                halal_note = "Bebas babi, namun mengandung alkohol/arak masak (料酒)"
            else:
                halal_note = "Bebas babi & tanpa alkohol/arak masak"

    description_id = str(_pick_first(row, ("description_id", "description", "summary"), default="") or "").strip()
    if not description_id:
        desc_parts: List[str] = []
        ing_desc = primary_ing_idn or primary_ing_zh or protein_cat
        tech_text = method_idn or method_zh or "masakan Tiongkok"
        if ing_desc:
            desc_parts.append(f"Olahan {tech_text} berbahan utama {ing_desc}")
        else:
            desc_parts.append(f"Olahan {tech_text}")
        if flavor_idn or flavor_zh:
            desc_parts[-1] += f" dengan profil rasa {flavor_idn or flavor_zh}"
        if prep_time_min is not None and prep_time_min > 0:
            desc_parts[-1] += f" (±{int(round(prep_time_min))} menit)"
        desc_parts[-1] += "."
        benefits = _clean_pipe_joined(row.get("main_ingredient_benefits"))
        if benefits:
            desc_parts.append(f"Manfaat bahan: {benefits}.")
        price_sim = parse_float(row.get("price_cny_sim"))
        if price_sim is not None and price_sim > 0:
            desc_parts.append(f"Estimasi porsi simulasi: ¥{int(round(price_sim))}.")
        description_id = " ".join(desc_parts)

    pork_blob_val = _pork_blob(row)
    alcohol_blob_val = _alcohol_blob(row)
    seafood_blob_val = _seafood_blob(row)
    spicy_blob_val = _spicy_blob(row)
    veg_blob_val = _veg_blob(row)

    price_cny_sim = parse_float(row.get("price_cny_sim"))
    cooking_method = method_idn or method_zh

    normalized: Dict[str, Any] = {
        "dish_zh": dish_zh,
        "pinyin": pinyin,
        "dish_id": dish_id,
        "region": region,
        "flavor_profile": flavor_profile,
        "main_ingredients": main_ingredients,
        "spicy_level": spicy_level,
        "halal_note": halal_note,
        "description_id": description_id,
        "prep_time_min": int(round(prep_time_min)) if prep_time_min is not None else None,
        "cooking_method": cooking_method,
        "contains_pork": effective_pork,
        "contains_alcohol": effective_alcohol,
        "not_suitable_for": "",
        "suitable_for": "",
        "nutrition_highlights": "",
        "matched_ingredients_info": [],
        "_recipe_id": str(row.get("recipe_id") or "").strip(),
        "_contains_pork": True if effective_pork else explicit_pork,
        "_contains_alcohol": True if effective_alcohol else explicit_alcohol,
        "_is_spicy": explicit_spicy,
        "_is_vegetarian": explicit_veg,
        "_protein_category": protein_cat,
        "_prep_time_min": prep_time_min,
        "_time_category": time_category.lower(),
        "_cooking_method_zh": method_zh.lower(),
        "_cooking_method_idn": method_idn.lower(),
        "_flavor_zh": flavor_zh.lower(),
        "_flavor_idn": flavor_idn.lower(),
        "_difficulty_idn": str(row.get("difficulty_idn") or "").strip(),
        "_price_cny_sim": int(round(price_cny_sim)) if price_cny_sim is not None else None,
        "_main_ingredient_benefits": _clean_pipe_joined(row.get("main_ingredient_benefits")),
        "_raw_main_ingredients": raw_main_ing,
        "_primary_ingredient_zh": primary_ing_zh,
        "_pork_blob": pork_blob_val,
        "_alcohol_blob": alcohol_blob_val,
        "_seafood_blob": seafood_blob_val,
        "_spicy_blob": spicy_blob_val,
        "_veg_blob": veg_blob_val,
        "_blob": _row_blob(row),
    }

    if attach_health:
        attach_ingredient_health_info(normalized, raw_row=row, db_path=db_path)

    return normalized


def _matches_flavor(item: Dict[str, Any], flavor: Optional[str]) -> bool:
    norm = str(flavor or "").strip().lower()
    if not norm or norm == "any":
        return True

    flavor_blob = " ".join(
        part
        for part in (
            str(item.get("_flavor_idn") or ""),
            str(item.get("_flavor_zh") or ""),
            str(item.get("flavor_profile") or "").lower(),
            str(item.get("spicy_level") or "").lower(),
            str(item.get("dish_zh") or "").lower(),
            str(item.get("dish_id") or "").lower(),
            str(item.get("region") or "").lower(),
            str(item.get("_blob") or ""),
        )
        if part
    )
    stripped = norm.replace("味", "")

    if norm == "berkuah" or norm in {"kuah", "sup", "soup", "汤"}:
        return any(
            k in flavor_blob
            for k in ("kuah", "kaldu", "sup", "hotpot", "mi", "soup", "汤", "羹", "炖", "煮", "rebus", "tim/godok")
        )
    if any(k in norm for k in ("pedas", "spicy", "mala", "辣", "麻辣", "香辣")):
        if norm in {"pedas", "spicy"}:
            return is_spicy_row(item)
        return stripped in flavor_blob or (norm == "mala" and "麻辣" in flavor_blob)
    if norm in {"manis", "sweet", "甜"}:
        return any(k in flavor_blob for k in ("manis", "sweet", "甜", "糖醋", "蜜"))
    if norm in {"asam", "sour", "酸"}:
        return any(k in flavor_blob for k in ("asam", "sour", "酸", "糖醋", "醋"))
    if norm in {"gurih", "asin", "savory", "salty", "咸", "鲜", "家常"}:
        return any(k in flavor_blob for k in ("gurih", "asin", "savory", "salty", "咸", "鲜", "家常", "咸鲜", "酱香", "五香"))

    return norm in flavor_blob or (bool(stripped) and stripped in flavor_blob)


def _matches_ingredient(item: Dict[str, Any], ingredient: Optional[str]) -> bool:
    raw = str(ingredient or "").strip()
    if not raw:
        return True
    norm = normalize_plain(raw)
    blob = str(item.get("_blob") or "").lower()
    terms: List[str] = [raw.lower()]
    if norm and norm not in terms:
        terms.append(norm)
    for alias_key, alias_vals in _QUERY_ALIASES.items():
        if norm == alias_key or raw.lower() in alias_vals or any(tok == alias_key for tok in norm.split()):
            terms.extend(alias_vals)
    unique_terms = list(dict.fromkeys(terms))
    return any(term in blob for term in unique_terms)


def _matches_cooking_method(item: Dict[str, Any], cooking_method: Optional[str]) -> bool:
    norm = str(cooking_method or "").strip().lower()
    if not norm:
        return True
    method_blob = " ".join(
        p
        for p in (
            str(item.get("_cooking_method_zh") or ""),
            str(item.get("_cooking_method_idn") or ""),
            str(item.get("cooking_method") or "").lower(),
            str(item.get("dish_zh") or "").lower(),
        )
        if p
    )
    return norm in method_blob


def _matches_region(item: Dict[str, Any], region: Optional[str]) -> bool:
    norm = str(region or "").strip().lower()
    if not norm:
        return True
    item_region = str(item.get("region") or "").strip().lower()
    full_blob = str(item.get("_blob") or "").lower()
    if item_region and norm in item_region:
        return True
    for key, keywords in _REGION_KEYWORDS.items():
        if key in norm or norm in key:
            if any(kw in full_blob for kw in keywords):
                return True
    return norm in full_blob


def _term_in_text(term: str, text: str) -> bool:
    if not term:
        return False
    if term.isascii():
        return bool(re.search(rf"\b{re.escape(term)}\b", text))
    return term in text


def _query_relevance_score(item: Dict[str, Any], query: Optional[str]) -> int:
    q = str(query or "").strip().lower()
    if not q:
        return 1

    tokens = [
        tok
        for tok in re.findall(r"[a-z0-9\u4e00-\u9fff]+", q)
        if tok not in _GENERIC_CULINARY_WORDS and len(tok) >= 1
    ]
    if not tokens:
        return 1

    name_text = f"{item.get('dish_zh', '')} {item.get('dish_id', '')}".lower()
    all_text = str(item.get("_blob") or "").lower()

    score = 0
    for tok in tokens:
        variants = list(_QUERY_ALIASES.get(tok, ()))
        if tok not in variants:
            variants.insert(0, tok)
        if any(_term_in_text(v, name_text) for v in variants):
            score += 4
        elif any(_term_in_text(v, all_text) for v in variants):
            score += 1
    return score


def _situation_score(item: Dict[str, Any], situation: str) -> int:
    blob = str(item.get("_blob") or "")
    prep_min = item.get("_prep_time_min")
    time_cat = str(item.get("_time_category") or "")
    score = 0
    if situation == "makan_cepat":
        if prep_min is not None:
            if prep_min <= 15:
                score += 4
            elif prep_min <= 20:
                score += 3
            elif prep_min <= 30:
                score += 1
            elif prep_min > 45:
                score -= 2
        if "kilat" in time_cat:
            score += 2
        if any(k in blob for k in ("cepat", "mi", "tumis", "rumahan", "pangsit")):
            score += 1
        if "hotpot" in blob:
            score -= 2
    elif situation == "rombongan":
        if prep_min is not None and prep_min >= 25:
            score += 1
        if any(k in blob for k in ("bersama", "hotpot", "peking", "panggang", "porsi", "rebus", "semur", "tim")):
            score += 2
    else:
        if item.get("dish_zh"):
            score += 1
        if not is_alcohol_row(item):
            score += 1
    return score


def _apply_soft_filters(
    pool: Sequence[Dict[str, Any]],
    *,
    query: Optional[str] = None,
    flavor: Optional[str] = None,
    ingredient: Optional[str] = None,
    cooking_method: Optional[str] = None,
    max_time_min: Optional[int] = None,
    region: Optional[str] = None,
    spicy: Optional[bool] = None,
) -> List[Tuple[int, int, Dict[str, Any]]]:
    matched: List[Tuple[int, int, Dict[str, Any]]] = []
    for idx, item in enumerate(pool):
        if spicy is not None and is_spicy_row(item) != spicy:
            continue
        if ingredient and not _matches_ingredient(item, ingredient):
            continue
        if flavor and not _matches_flavor(item, flavor):
            continue
        if cooking_method and not _matches_cooking_method(item, cooking_method):
            continue
        if region and not _matches_region(item, region):
            continue
        if max_time_min is not None:
            prep_min = item.get("_prep_time_min")
            if prep_min is None or prep_min > max_time_min:
                continue
        rel = _query_relevance_score(item, query)
        if rel <= 0:
            continue
        matched.append((rel, idx, item))
    return matched


def query_culinary_menus(
    *,
    query: Optional[str] = None,
    taste: Optional[str] = None,
    flavor: Optional[str] = None,
    ingredient: Optional[str] = None,
    cooking_method: Optional[str] = None,
    max_time_min: Optional[int] = None,
    region: Optional[str] = None,
    spicy: Optional[bool] = None,
    restrictions: Optional[Sequence[str]] = None,
    situation: Optional[str] = None,
    relax_soft_filters: bool = True,
    limit: int = 5,
    compute_pinyin: bool = True,
    attach_health: bool = True,
    db_path: Optional[Path] = None,
) -> StudioQueryResult:
    """Mesin keputusan & pencarian kuliner Single Source of Truth (Studio + LangGraph).

    Menjamin pantangan keras (`no_pork`, `no_alcohol`, `no_seafood`, `not_spicy`, `vegetarian`)
    terkunci 100% tanpa pernah dilonggarkan; hanya filter lunak yang dilonggarkan bertahap bila kosong.
    """
    safe_limit = max(1, min(int(limit or 5), 20))
    active_restrictions = normalize_restrictions(restrictions)

    raw_rows, available_cols = load_table_rows(
        "culinary",
        columns=CULINARY_COLUMNS,
        limit=5000,
        db_path=db_path,
    )
    actual_cols = sorted(available_cols)
    normalized = [
        normalize_culinary_row(r, actual_cols, compute_pinyin=False, attach_health=False, db_path=db_path)
        for r in raw_rows
    ]
    safe_pool = [item for item in normalized if passes_hard_restrictions(item, active_restrictions)]

    active_flavor = (flavor if flavor not in (None, "") else taste) or None
    if active_flavor and str(active_flavor).strip().lower() == "any":
        active_flavor = None
    active_ing = ingredient.strip() if ingredient and ingredient.strip() else None
    active_method = cooking_method.strip() if cooking_method and cooking_method.strip() else None
    active_region = region.strip() if region and region.strip() else None
    active_query = query.strip() if query and query.strip() else None
    active_max_time = max_time_min

    if not safe_pool:
        return {
            "records": [],
            "total_matches": 0,
            "relaxed_steps": [],
            "relaxed_notice": None,
            "meta": {
                "table": "culinary",
                "restrictions": active_restrictions,
                "situation": situation or "search",
                "total_scanned": len(normalized),
                "safe_pool_count": 0,
            },
        }

    candidates = _apply_soft_filters(
        safe_pool,
        query=active_query,
        flavor=active_flavor,
        ingredient=active_ing,
        cooking_method=active_method,
        max_time_min=active_max_time,
        region=active_region,
        spicy=spicy,
    )

    relaxed_steps: List[str] = []
    if not candidates and relax_soft_filters:
        if active_ing is not None:
            relaxed_steps.append(f"bahan utama ('{active_ing}')")
            active_ing = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )
        if not candidates and active_flavor is not None:
            relaxed_steps.append(f"selera/rasa ('{active_flavor}')")
            active_flavor = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )
        if not candidates and active_method is not None:
            relaxed_steps.append(f"teknik masak ('{active_method}')")
            active_method = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )
        if not candidates and active_max_time is not None:
            relaxed_steps.append(f"batas waktu (≤{active_max_time} mnt)")
            active_max_time = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )
        if not candidates and active_region is not None:
            relaxed_steps.append(f"wilayah/gaya ('{active_region}')")
            active_region = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )
        if not candidates and active_query is not None:
            relaxed_steps.append(f"kata kunci ('{active_query}')")
            active_query = None
            candidates = _apply_soft_filters(
                safe_pool,
                query=active_query,
                flavor=active_flavor,
                ingredient=active_ing,
                cooking_method=active_method,
                max_time_min=active_max_time,
                region=active_region,
                spicy=spicy,
            )

    if situation in {"bingung_pilihkan", "makan_cepat", "rombongan"}:
        candidates.sort(
            key=lambda entry: (
                _situation_score(entry[2], situation),
                entry[0],
                str(entry[2].get("dish_id") or ""),
            ),
            reverse=True,
        )
    else:
        candidates.sort(key=lambda entry: (-entry[0], entry[1]))

    selected_records: List[Dict[str, Any]] = []
    seen_dishes: set[str] = set()
    for _rel, _idx, item in candidates:
        key = str(item.get("dish_zh") or item.get("dish_id") or "").strip()
        if key and key in seen_dishes:
            continue
        if key:
            seen_dishes.add(key)

        chosen = dict(item)
        if compute_pinyin and not chosen.get("pinyin") and chosen.get("dish_zh"):
            chosen["pinyin"] = to_pinyin(str(chosen["dish_zh"]))
        if attach_health:
            attach_ingredient_health_info(chosen, db_path=db_path)

        # Simpan metrik opsional sebelum _ keys dihapus bila tersedia dari DB
        opt_extras = {
            "price_cny_sim": chosen.get("_price_cny_sim"),
            "difficulty_idn": chosen.get("_difficulty_idn"),
            "main_ingredient_benefits": chosen.get("_main_ingredient_benefits"),
        }
        cleaned = strip_internal_fields(chosen)
        for k, v in opt_extras.items():
            if v not in (None, ""):
                cleaned[k] = v
        selected_records.append(cleaned)
        if len(selected_records) >= safe_limit:
            break

    hard_labels = [_RESTRICTION_LABELS.get(r, r) for r in active_restrictions]
    relaxed_notice = format_relaxed_notice(relaxed_steps, hard_constraints_kept=hard_labels)

    return {
        "records": selected_records,
        "total_matches": len(candidates),
        "relaxed_steps": relaxed_steps,
        "relaxed_notice": relaxed_notice,
        "meta": {
            "table": "culinary",
            "restrictions": active_restrictions,
            "situation": situation or "search",
            "total_scanned": len(normalized),
            "safe_pool_count": len(safe_pool),
        },
    }


@tool
def search_culinary(
    query: str = "",
    flavor: Optional[str] = None,
    cooking_method: Optional[str] = None,
    max_time_min: Optional[int] = None,
    spicy: Optional[bool] = None,
    no_pork: bool = False,
    no_alcohol: bool = False,
    no_seafood: bool = False,
    vegetarian: bool = False,
    region: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari & merekomendasikan hidangan Tiongkok dari tabel SQLite `culinary` (3.000 resep).

    Memindai seluruh 3.000 baris secara deterministik, menegakkan pantangan babi/alkohol/seafood/vegetarian
    (termasuk deteksi nama hidangan & bahan), serta menyertakan info gizi & kontraindikasi (`not_suitable_for`)
    hasil join tabel `culinary_ingredients`.
    """
    restrictions: List[str] = []
    if no_pork:
        restrictions.append("no_pork")
    if no_alcohol:
        restrictions.append("no_alcohol")
    if no_seafood:
        restrictions.append("no_seafood")
    if vegetarian:
        restrictions.append("vegetarian")
    if spicy is False:
        restrictions.append("not_spicy")

    res = query_culinary_menus(
        query=query,
        flavor=flavor,
        cooking_method=cooking_method,
        max_time_min=max_time_min,
        region=region,
        spicy=spicy,
        restrictions=restrictions,
        situation=None,
        relax_soft_filters=False,
        limit=max(1, min(int(limit or 5), 10)),
        compute_pinyin=True,
        attach_health=True,
    )

    records: List[Dict[str, Any]] = []
    for rec in res["records"]:
        enriched = dict(rec)
        if enriched.get("dish_zh") and "dish_name_zh" not in enriched:
            enriched["dish_name_zh"] = enriched["dish_zh"]
        records.append(enriched)

    return json.dumps(
        {
            "table": "culinary",
            "count": len(records),
            "total_matches": res["total_matches"],
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
            "note": (
                "price_cny_sim = harga simulasi untuk latihan, bukan harga asli. "
                "Kolom `not_suitable_for` & `suitable_for` berasal dari join `culinary_ingredients`."
            ),
        },
        ensure_ascii=False,
    )


@tool
def get_culinary_stats(group_by: str = "flavor_zh") -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah/distribusi menu -- JANGAN dipakai untuk rekomendasi menu."""
    if group_by not in STATS_GROUP_COLUMNS:
        group_by = "flavor_zh"
    stats = get_table_aggregate(table_name="culinary", group_by_col=group_by, filters=None)
    return json.dumps({"table": "culinary", "group_by": group_by, "aggregate": stats}, ensure_ascii=False)


@tool
def calculate_order(items: str) -> str:
    """Hitung total pesanan pada simulasi restoran (harga simulasi dalam yuan 元)."""
    lines, total, not_found = [], 0, []
    for raw in re.split(r"[,，、;\n]+", items or ""):
        raw = raw.strip()
        if not raw:
            continue
        m = re.match(r"^(.*?)\s*[x×*]\s*(\d+)\s*$", raw)
        name, qty = (m.group(1).strip(), int(m.group(2))) if m else (raw, 1)

        if name in EXTRAS:
            price: Optional[float] = float(EXTRAS[name][1])
        else:
            rows = search_table_ranked(
                table_name="culinary",
                query=name,
                selected_columns=list(CULINARY_COLUMNS),
                limit=10,
            )
            exact = [r for r in rows if _dish_name(r) == name]
            row = (exact or rows or [None])[0]
            price = parse_float(row.get("price_cny_sim")) if row else None
            if row is None or price is None:
                not_found.append(name)
                continue
            name = _dish_name(row) or name

        subtotal = int(round(price)) * qty
        total += subtotal
        lines.append(
            {
                "item": name,
                "pinyin": to_pinyin(name),
                "qty": qty,
                "unit_price_cny": int(round(price)),
                "subtotal_cny": subtotal,
            }
        )

    return json.dumps(
        {
            "items": lines,
            "total_cny": total,
            "not_found": not_found,
            "note": "Harga simulasi untuk latihan memesan, bukan harga asli.",
        },
        ensure_ascii=False,
    )
