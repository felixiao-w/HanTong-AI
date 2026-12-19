"""Orkestrator Studio Contextual Assistant (Intent-First, Working Memory, Action Handoff & Shared Recipe Memory)."""

from __future__ import annotations

import json
import random
import re
import time
import uuid
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field, ValidationError

from backend.agents.drama_recommender.tools import query_dramas
from backend.agents.hanzi_stroke.tools import (
    extract_unique_cjk_chars,
    normalize_etymology_type,
    normalize_structure_type,
    query_hanzi_records,
    split_stroke_steps as _split_stroke_steps,
)
from backend.agents.hsk_quiz.tools import normalize_hsk_level
from backend.agents.sentence_translator.tools import (
    detect_translation_direction,
    normalize_translation_input,
)
from backend.agents.shopping_assistant.tools import (
    STUDIO_KEYWORD_ALIASES,
    check_not_in_catalog,
    load_product_rows,
    normalize_product_row,
)
from backend.core import user_db
from backend.core.domain_utils import load_table_rows, to_pinyin
from backend.core.agent_security import (
    ALLOWED_MODULES,
    AllowedModule,
    AssistantPlanSchema,
    SlidingWindowRateLimiter,
    detect_prompt_injection,
    sanitize_assistant_output,
    sanitize_user_message,
    validate_assistant_input,
    wrap_user_input_as_data,
)

STUDIO_ASSISTANT_LIMITER = SlidingWindowRateLimiter(max_requests=15, window_seconds=60)
_ALLOWED_SET = frozenset(ALLOWED_MODULES)

_CJK_PHRASE_RE = re.compile(
    r"[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+"
)
_DISH_REPLY_RE = re.compile(
    r"Rekomendasi\s+menu(?:\s+yang\s+cocok)?:\s*\*\*([^*]+)\*\*\s*\(([\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+)\)",
    re.IGNORECASE,
)
_RADICAL_MENTION_RE = re.compile(r"radikal\s+[^\s,;.)]+", re.IGNORECASE)


class AssistantRateLimitError(Exception):
    """Dilempar saat user melewati batas laju permintaan Studio Assistant."""

    def __init__(self, retry_after: int, detail: str) -> None:
        super().__init__(detail)
        self.retry_after = max(1, int(retry_after))
        self.detail = detail


class AssistantStarterItem(BaseModel):
    """Satu item starter prompt untuk Studio Assistant."""

    label: str
    prompt: str
    kind: Literal["module", "cross_module"]


class AssistantActionHandoff(BaseModel):
    """Payload aksi terstruktur agar UI Studio dapat langsung membuka/mengisi modul target."""

    type: Literal[
        "launch_hsk_quiz",
        "open_hanzi_lab",
        "open_sentence_studio",
        "open_drama_finder",
        "open_culinary_decider",
        "open_shopping_advisor",
    ]
    target_tab: Literal["hsk", "hanzi", "sentence", "drama", "culinary", "shopping"]
    label: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class StudioAssistantChatRequest(BaseModel):
    """Payload permintaan chat Studio Contextual Assistant."""

    message: str
    active_module: Optional[str] = None
    session_id: Optional[str] = None
    show_pinyin: bool = True
    history: List[Dict[str, str]] = Field(default_factory=list)


class StudioAssistantChatResponse(BaseModel):
    """Respons terstruktur Studio Contextual Assistant."""

    session_id: str
    status: Literal["ok", "blocked"]
    reply: str
    modules_used: List[AllowedModule] = Field(default_factory=list)
    action_handoff: Optional[AssistantActionHandoff] = None
    recipe_matched: bool = False
    latency_ms: int = 0


class AssistantSessionSummary(BaseModel):
    """Ringkasan satu sesi percakapan Studio Assistant milik satu user."""

    session_id: str
    title: str
    turn_count: int
    last_active_module: Optional[str] = None
    created_at: str
    updated_at: str


class AssistantSessionTurn(BaseModel):
    """Satu giliran percakapan (user + assistant) yang tersimpan di riwayat."""

    id: int
    user_message: str
    assistant_reply: str
    status: Literal["ok", "blocked"] = "ok"
    modules_used: List[str] = Field(default_factory=list)
    action_handoff: Optional[AssistantActionHandoff] = None
    created_at: str


class AssistantSessionListResponse(BaseModel):
    """Daftar riwayat sesi Studio Assistant milik user."""

    sessions: List[AssistantSessionSummary] = Field(default_factory=list)


class AssistantSessionMessagesResponse(BaseModel):
    """Daftar lengkap giliran pesan pada satu sesi Studio Assistant."""

    session_id: str
    turns: List[AssistantSessionTurn] = Field(default_factory=list)


def parse_stored_action_handoff(raw: Any) -> Optional[AssistantActionHandoff]:
    """Memvalidasi payload action_handoff tersimpan secara aman (None jika korup/kosong)."""
    if not isinstance(raw, dict):
        return None
    try:
        return AssistantActionHandoff(**raw)
    except (TypeError, ValueError, ValidationError):
        return None


class SessionContext(BaseModel):
    """Working memory privat jangka pendek dari histori percakapan sesi aktif."""

    last_cjk_phrases: List[str] = Field(default_factory=list)
    last_cjk_chars: List[str] = Field(default_factory=list)
    last_dish_name: Optional[str] = None
    last_dish_zh: Optional[str] = None
    last_taste: Optional[str] = None
    last_restrictions: List[str] = Field(default_factory=list)
    last_domain: Optional[AllowedModule] = None

    def has_culinary_or_cjk(self) -> bool:
        return bool(
            self.last_dish_name
            or self.last_dish_zh
            or self.last_cjk_phrases
            or self.last_cjk_chars
            or self.last_domain == "culinary_menu"
        )


# ---------------------------------------------------------------------------
# Quick Starter Prompts (0 jargon teknis)
# ---------------------------------------------------------------------------

_MODULE_STARTERS: Dict[str, List[AssistantStarterItem]] = {
    "hsk_quiz": [
        AssistantStarterItem(
            label="Kuis HSK 2 (5 Soal)",
            prompt="Buatkan kuis HSK 2 berisi 5 soal kata kerja dengan Pinyin aktif",
            kind="module",
        ),
        AssistantStarterItem(
            label="Ujian HSK 3 Tanpa Pinyin",
            prompt="Siapkan mode ujian HSK 3 berisi 5 soal tanpa Pinyin",
            kind="module",
        ),
        AssistantStarterItem(
            label="Kuis dari Menu Pedas",
            prompt="Buatkan kuis HSK 2 dari menu makanan pedas tanpa babi",
            kind="cross_module",
        ),
    ],
    "hanzi_stroke": [
        AssistantStarterItem(
            label="Bedah 麻婆豆腐",
            prompt="Bedah radikal dan urutan goresan karakter 麻婆豆腐",
            kind="module",
        ),
        AssistantStarterItem(
            label="Bandingkan 大太犬",
            prompt="Bandingkan perbedaan karakter mirip 大太犬 agar tidak tertukar",
            kind="module",
        ),
        AssistantStarterItem(
            label="Kuliner lalu Bedah Hanzi",
            prompt="Cari makanan gurih khas Tiongkok lalu bedah goresan Hanzi-nya",
            kind="cross_module",
        ),
    ],
    "sentence_translator": [
        AssistantStarterItem(
            label="Izin Sopan ke Dosen",
            prompt="Terjemahkan ke Mandarin untuk dosen: Maaf, saya terlambat datang ke kelas",
            kind="module",
        ),
        AssistantStarterItem(
            label="Tanya Stok ke Penjual",
            prompt="Terjemahkan kalimat kasual untuk penjual: Permisi, apakah produk ini masih ada stok?",
            kind="module",
        ),
        AssistantStarterItem(
            label="Terjemahkan lalu Bedah",
            prompt="Terjemahkan kalimat sopan untuk dosen lalu bedah karakter kuncinya",
            kind="cross_module",
        ),
    ],
    "drama_recommender": [
        AssistantStarterItem(
            label="Tontonan Ringan Anti-Stres",
            prompt="Rekomendasikan drama atau film Tiongkok yang ringan anti-stres dengan rating di atas 8.5",
            kind="module",
        ),
        AssistantStarterItem(
            label="Mini-Series Misteri",
            prompt="Carikan mini-series misteri Tiongkok yang tegang dan tidak terlalu panjang",
            kind="module",
        ),
        AssistantStarterItem(
            label="Kuis dari Kuliner",
            prompt="Buatkan kuis HSK 2 dari menu makanan pedas tanpa babi",
            kind="cross_module",
        ),
    ],
    "culinary_menu": [
        AssistantStarterItem(
            label="Menu Gurih Tanpa Babi",
            prompt="Pilihkan menu makan siang yang gurih dan aman tanpa babi",
            kind="module",
        ),
        AssistantStarterItem(
            label="Menu Rombongan Vegetarian",
            prompt="Rekomendasikan hidangan untuk rombongan yang vegetarian dan tidak pedas",
            kind="module",
        ),
        AssistantStarterItem(
            label="Kuliner lalu Bedah Hanzi",
            prompt="Rekomendasikan makanan gurih lalu bedah urutan goresan Hanzi-nya",
            kind="cross_module",
        ),
    ],
    "shopping_assistant": [
        AssistantStarterItem(
            label="Paket Belanja Budget 150",
            prompt="Carikan paket belanja elektronik yang teruji aman dengan budget maksimal 150",
            kind="module",
        ),
        AssistantStarterItem(
            label="1 Produk Terbaik Hemat",
            prompt="Pilih 1 produk rumah tangga terbaik dengan harga paling hemat di bawah 100",
            kind="module",
        ),
        AssistantStarterItem(
            label="Belanja lalu Tanya Mandarin",
            prompt="Carikan produk termos di bawah 150 lalu siapkan kalimat Mandarin untuk menanyakan stok ke penjual",
            kind="cross_module",
        ),
    ],
}


def get_assistant_starters(active_module: Optional[str] = None) -> List[AssistantStarterItem]:
    """Mengembalikan tepat 3 starter prompt Bahasa Indonesia yang natural sesuai modul aktif."""
    key = active_module if active_module in _MODULE_STARTERS else "hsk_quiz"
    return list(_MODULE_STARTERS[key])


# ---------------------------------------------------------------------------
# Intent Signals & Session Working Memory
# ---------------------------------------------------------------------------

_RE_HSK = re.compile(
    r"\b(?:hsk|kuis\w*|quiz\w*|ujian|soal|latihan|kosakata|hafalan|vocab|flashcard)\b",
    re.IGNORECASE,
)
_RE_HANZI = re.compile(
    r"\b(?:hanzi\w*|goresan\w*|stroke|strokes|radikal\w*|radical|etimologi|urutan\s+gores\w*|"
    r"bedah\s+(?:huruf|karakter|aksara|hanzi|goresan\w*)|bandingkan\s+(?:karakter|hanzi)|karakter\s+mirip|"
    r"huruf\s+(?:beradikal|radikal|dengan\s+goresan|mandarin))\b",
    re.IGNORECASE,
)
_RE_SENTENCE = re.compile(
    r"\b(?:terjemah\w*|translate|artikan|kalimat|tata\s+bahasa|grammar|"
    r"pesan\s+sopan|kalimat\s+sopan|dosen|atasan|lawan\s+bicara|"
    r"cara\s+(?:pesan|memesan|tawar|menawar|menanyakan|tanya|bilang|mengatakan)\w*|"
    r"kalimat\s+untuk\s+memesan|gimana\s+(?:cara\s+)?pesan\w*|"
    r"frasa\s+mandarin|bahasa\s+mandarinnya)\b",
    re.IGNORECASE,
)
_RE_SITUATIONAL_PHRASE = re.compile(
    r"(?:"
    r"\b(?:saya|aku|kami|kita)\s+(?:(?:sedang|lagi)\s+)?(?:ingin|mau|pengen|perlu|hendak|butuh)\s+"
    r"(?:menanyakan|bertanya|tanya|nanya|bilang|mengatakan|ngomong|mengucapkan|"
    r"menyampaikan|minta|meminta|mengajak|menawar|nawar|menyapa|izin)\b"
    r"|\b(?:gimana|bagaimana)(?:\s+sih|\s+ya)?\s+(?:cara(?:nya)?\s+|kalau\s+(?:mau\s+)?)?"
    r"(?:bilang|ngomong|mengatakan|mengucapkan|menanyakan|bertanya|tanya|nanya|"
    r"minta|meminta|menawar|nawar|menyapa|izin|pesan|memesan)\b"
    r"|\b(?:tolong\s+)?(?:buatkan|buatin|siapkan|kasih\s+tahu|kasih)\s+(?:saya\s+|aku\s+|kami\s+)?"
    r"(?:kalimat|frasa|ungkapan|ucapan)\b[^.?!]{0,40}\b(?:untuk|buat|kepada|ke|sama)\b"
    r"|\b(?:kalau|kalo|jika)\s+(?:saya\s+|aku\s+|kita\s+)?(?:mau|ingin)\s+"
    r"(?:menanyakan|bertanya|tanya|nanya|bilang|mengatakan|ngomong|minta|meminta|menawar|pesan|memesan)\b"
    r")",
    re.IGNORECASE,
)
_RE_ORDERING_INTENT = re.compile(
    r"\b(?:cara\s+(?:pesan|memesan)\w*|kalimat\s+untuk\s+memesan|gimana\s+(?:cara\s+)?pesan\w*)\b",
    re.IGNORECASE,
)
_RE_DRAMA = re.compile(
    r"\b(?:drama|c-?drama|c-?movie|film|movie|serial|tontonan|nonton|sinopsis|xianxia|wuxia|maraton|mini-?series|"
    r"romantis|romance|thriller|komedi|comedy|aksi|melodrama)\b",
    re.IGNORECASE,
)
_RE_DRAMA_EXPLICIT_CUE = re.compile(
    r"\b(?:drama|c-?drama|c-?movie|film|movie|serial|tontonan|nonton|sinopsis|rekomendasi\w*|carikan|sarankan)\b",
    re.IGNORECASE,
)
_RE_CULINARY = re.compile(
    r"\b(?:kuliner|makanan|masakan|hidangan|menu|restoran|makan\s+(?:siang|malam|cepat)|"
    r"pedas|gurih|manis|asam|berkuah|babi|seafood|vegetarian|halal|sichuan|tofu|dimsum|hotpot|"
    r"cemilan|camilan|snack|jajanan|kudapan|street\s+food|gorengan|kue|manisan|sarapan|pangsit|bakpao|sup|mie|bakmi)\b",
    re.IGNORECASE,
)
_RE_CULINARY_DECISION_CUE = re.compile(
    r"\b(?:rekomendasi\w*|pilihkan|carikan|kuliner|menu(?:\s+makan)?|makan\s+(?:siang|malam|cepat)|rombongan|tanpa\s+babi|vegetarian|halal)\b",
    re.IGNORECASE,
)
_RE_SHOPPING = re.compile(
    r"\b(?:belanja|shopping|produk|barang|taobao|1688|tmall|jd|harga|diskon|budget|anggaran|bundling|paket\s+hemat|"
    r"termos|elektronik|headset|yuan|cny|rmb|beli|belikan|backpack|ransel|koper|kulkas|"
    r"gadget|tas|sepatu|dompet|topi|earbud\w*|mouse|casing|pulpen|botol)\b|¥\s*\d+",
    re.IGNORECASE,
)
_RE_SHOPPING_DECISION_CUE = re.compile(
    r"\b(?:carikan|pilihkan|rekomendasi\w*|belanja|shopping|taobao|1688|tmall|jd|"
    r"budget|anggaran|bundling|paket(?:\s+hemat)?|di\s+bawah\s+\d+|termurah|terbaik)\b",
    re.IGNORECASE,
)

_RE_GENERAL_QUIZ_RESET = re.compile(
    r"\b(?:umum|acak|random|topik\s+baru|bebas|kosakata\s+umum|ganti\s+topik)\b",
    re.IGNORECASE,
)
_RE_EXPLICIT_POS_FILTER = re.compile(
    r"\b(?:kata\s+kerja|kata\s+benda|kata\s+sifat|idiom|frasa|verb|noun|adj)\b",
    re.IGNORECASE,
)


_CULINARY_TOPIC_SPECS: Tuple[Tuple[str, str, str, Optional[str]], ...] = (
    ("snack", "cemilan/kudapan", r"\b(?:cemilan|camilan|snack\w*|jajanan|kudapan|street\s+food|gorengan|dimsum|dim\s+sum|kue|manisan|dessert|pencuci\s+mulut)\b", None),
    ("sarapan", "sarapan", r"\b(?:sarapan|breakfast|makan\s+pagi)\b", None),
    ("sup", "sup/berkuah", r"\b(?:sup|soup|kuah|berkuah|soto)\b", None),
    ("mie", "mie/bakmi", r"\b(?:mie|mi|bakmi|noodle\w*|lamian)\b", None),
    ("nasi", "nasi", r"\b(?:nasi|rice|bubur)\b", None),
    ("minuman", "minuman/teh", r"\b(?:minuman|teh|drink\w*|tea|jus|kopi)\b", None),
    ("ayam", "ayam", r"\b(?:ayam|chicken)\b", "ayam"),
    ("sapi", "daging sapi", r"\b(?:sapi|beef)\b", "sapi"),
    ("ikan", "ikan", r"\b(?:ikan|fish)\b", "ikan"),
    ("udang", "udang", r"\b(?:udang|shrimp|prawn)\b", "udang"),
    ("tahu", "tahu", r"\b(?:tahu|tofu)\b", "tahu"),
    ("telur", "telur", r"\b(?:telur|egg\w*)\b", "telur"),
    ("sayur", "sayuran", r"\b(?:sayur\w*|vegetable\w*)\b", "sayur"),
)

_SNACK_DISH_POS_RE = re.compile(
    r"(?:煎饼|鸡蛋灌饼|手抓饼|葱油饼|卷饼|土豆饼|玉米饼|米饼|鸡蛋饼|馅饼|烧饼|月饼|烙饼|薄饼|菜饼|果饼|糕|"
    r"包子|小笼包|生煎包|肉包|菜包|豆沙包|奶黄包|馒头|花卷|面包|吐司|蛋糕|曲奇|饼干|泡芙|蛋挞|甜甜圈|麻球|麻花|油条|"
    r"饺子|水饺|煎饺|蒸饺|锅贴|馄饨|抄手|春卷|蛋卷|烧麦|汤圆|元宵|粽子|糍粑|年糕|团子|糯米糍|麻薯|"
    r"布丁|果冻|双皮奶|姜撞奶|糖水|甜品|甜点|冰粉|凉粉|凉皮|拔丝|糖葫芦|烤红薯|红薯干|薯条|薯片|锅巴|脆片|爆米花|"
    r"臭豆腐|炸蘑菇|鸡米花|鸡块|烤肉串|羊肉串|烤串|肉夹馍|三明治|汉堡|披萨|酥饼|蛋黄酥|凤梨酥|桃酥|核桃酥|小酥肉)"
)
_SNACK_DISH_NEG_RE = re.compile(
    r"(?:清炖|汤|羹|炖|炒饭|盖浇饭|拌饭|焖饭|稀饭|面条|拉面|炒面|拌面|汤面|炸酱面|肉骨茶|焖锅|砂锅|火锅|干锅|"
    r"红烧|排骨|鱼头|大盘鸡|水煮|酸菜鱼|麻辣烫|烤鸭|肘子|猪蹄|羊排|牛腩|牛排|白切鸡|口水鸡|宫保|鱼香|回锅|"
    r"炒鸡蛋|炒肉|炒菜|包菜|宝宝辅食|饮品|吃法|鸡翅|鸡腿)"
)
_SNACK_METHODS = frozenset({"karamel (basi)", "jeli/dingin"})

_SARAPAN_POS_RE = re.compile(
    r"(?:粥|豆浆|油条|包子|馒头|煎饼|鸡蛋饼|鸡蛋灌饼|手抓饼|三明治|吐司|面包|鸡蛋|饺子|馄饨|锅贴|卷饼|米饼|玉米饼)"
)
_SARAPAN_NEG_RE = re.compile(r"(?:清炖|火锅|干锅|烤鸭|红烧|排骨|酸菜鱼|麻辣烫)")

_TOPIC_INGREDIENT_TERMS: Dict[str, Tuple[str, ...]] = {
    "ayam": ("ayam", "chicken", "鸡"),
    "sapi": ("sapi", "beef", "牛"),
    "ikan": ("ikan", "fish", "鱼"),
    "udang": ("udang", "shrimp", "prawn", "虾"),
    "tahu": ("tahu", "tofu", "豆腐", "豆干"),
    "telur": ("telur", "egg", "蛋"),
    "sayur": ("sayur", "vegetable", "菜", "青菜", "白菜", "菠菜", "西兰花"),
}


def _extract_culinary_params(text: str) -> Tuple[str, List[str], str]:
    low = text.lower()
    restrictions: List[str] = []
    if any(k in low for k in ("tanpa babi", "no pork", "no_pork", "halal", "non babi")):
        restrictions.append("no_pork")
    if any(k in low for k in ("tanpa alkohol", "tanpa arak", "no alcohol", "no_alcohol", "bebas alkohol", "bebas arak", "tanpa liaojiu")):
        restrictions.append("no_alcohol")
    if any(k in low for k in ("tanpa seafood", "no seafood", "no_seafood", "alergi udang", "alergi ikan")):
        restrictions.append("no_seafood")
    if any(k in low for k in ("tidak pedas", "nggak pedas", "gak pedas", "no spicy", "not spicy", "not_spicy")):
        restrictions.append("not_spicy")
    if "vegetarian" in low or "vegan" in low:
        restrictions.append("vegetarian")

    taste = "any"
    if "not_spicy" not in restrictions and "pedas" in low:
        taste = "pedas"
    elif "gurih" in low:
        taste = "gurih"
    elif "manis" in low:
        taste = "manis"
    elif "asam" in low:
        taste = "asam"
    elif "berkuah" in low or "kuah" in low or "sup" in low:
        taste = "berkuah"

    situation = "bingung_pilihkan"
    if "rombongan" in low or "rame" in low or "keluarga" in low:
        situation = "rombongan"
    elif "cepat" in low or "praktis" in low:
        situation = "makan_cepat"

    return taste, restrictions, situation


def _extract_culinary_slots(text: str) -> Dict[str, Any]:
    taste, restrictions, situation = _extract_culinary_params(text)
    low = text.lower()
    dish_topic: Optional[str] = None
    topic_label: Optional[str] = None
    main_ingredient: Optional[str] = None
    for code, label, pattern, ing_hint in _CULINARY_TOPIC_SPECS:
        if re.search(pattern, low, re.IGNORECASE):
            dish_topic = code
            topic_label = label
            main_ingredient = ing_hint
            break
    return {
        "taste": taste,
        "restrictions": restrictions,
        "situation": situation,
        "dish_topic": dish_topic,
        "topic_label": topic_label,
        "main_ingredient": main_ingredient,
    }


def _filter_culinary_by_topic(pool: Sequence[Dict[str, Any]], dish_topic: Optional[str]) -> List[Dict[str, Any]]:
    if not dish_topic:
        return list(pool)
    out: List[Dict[str, Any]] = []
    for item in pool:
        zh = str(item.get("dish_zh") or "").strip()
        method = str(item.get("cooking_method") or item.get("cooking_method_idn") or "").strip().lower()
        blob = str(item.get("_blob") or "").lower()
        if dish_topic == "snack":
            if _SNACK_DISH_NEG_RE.search(zh):
                continue
            if _SNACK_DISH_POS_RE.search(zh) or method in _SNACK_METHODS:
                out.append(item)
        elif dish_topic == "sarapan":
            if _SARAPAN_NEG_RE.search(zh):
                continue
            if _SARAPAN_POS_RE.search(zh):
                out.append(item)
        elif dish_topic == "sup":
            if re.search(r"[汤羹炖煲]", zh) or "tim/godok" in method:
                out.append(item)
        elif dish_topic == "mie":
            if re.search(r"(?:面|粉|米线|河粉|拉面|乌冬|意面)", zh) and not re.search(r"(?:面包|面粉|面饼)", zh):
                out.append(item)
        elif dish_topic == "nasi":
            if re.search(r"(?:饭|粥|糯米|大米)", zh) and not re.search(r"(?:米饼|米花)", zh):
                out.append(item)
        elif dish_topic == "minuman":
            if re.search(r"[饮茶汁奶]|豆浆|糖水|酸梅|咖啡|拿铁|奶昔", zh) and not re.search(r"(?:肉骨茶|茶树菇|茶叶蛋|奶茶蛋糕)", zh):
                out.append(item)
        elif dish_topic in _TOPIC_INGREDIENT_TERMS:
            terms = _TOPIC_INGREDIENT_TERMS[dish_topic]
            if any(t in zh or t in blob for t in terms):
                out.append(item)
        else:
            out.append(item)
    return out


def _extract_intent_signals(clean_message: str) -> Tuple[List[AllowedModule], List[str], List[str]]:
    """Mengekstrak sinyal modul terurut, intent_tags abstrak, dan slot_keys tanpa bias active_module."""
    low = clean_message.lower()
    has_hsk = bool(_RE_HSK.search(low))
    has_hanzi = bool(_RE_HANZI.search(low))
    has_situational = bool(_RE_SITUATIONAL_PHRASE.search(low))
    has_sentence = bool(_RE_SENTENCE.search(low)) or has_situational
    has_drama = bool(_RE_DRAMA.search(low))
    has_culinary = bool(_RE_CULINARY.search(low))
    has_shopping = bool(_RE_SHOPPING.search(low))

    # Hindari salah tangkap modul shopping/kuliner untuk permintaan ucapan situasional atau terjemahan murni
    is_direct_translate_cue = bool(
        _DIRECT_COLON_RE.match(clean_message) or _DIRECT_MANDARIN_PREFIX_RE.match(clean_message)
    )
    if has_sentence and not has_hsk and not has_hanzi:
        if has_shopping and not _RE_SHOPPING_DECISION_CUE.search(low):
            has_shopping = False
        if (has_situational or is_direct_translate_cue) and has_culinary and not _RE_CULINARY_DECISION_CUE.search(low):
            has_culinary = False
        if (has_situational or is_direct_translate_cue) and has_drama and not _RE_DRAMA_EXPLICIT_CUE.search(low):
            has_drama = False

    # Jika ada karakter CJK dan menyebut bedah/bandingkan, pastikan has_hanzi aktif
    if extract_unique_cjk_chars(clean_message) and any(
        w in low for w in ("bedah", "goresan", "radikal", "banding", "mirip", "stroke")
    ):
        has_hanzi = True

    pipeline: List[AllowedModule] = []
    if has_culinary and has_hanzi and has_sentence:
        pipeline = ["culinary_menu", "hanzi_stroke", "sentence_translator"]
    elif has_culinary and has_hsk:
        pipeline = ["culinary_menu", "hsk_quiz"]
    elif has_drama and has_hsk:
        pipeline = ["drama_recommender", "hsk_quiz"]
    elif has_shopping and has_hsk:
        pipeline = ["shopping_assistant", "hsk_quiz"]
    elif has_culinary and has_sentence:
        pipeline = ["culinary_menu", "sentence_translator"]
    elif has_culinary and has_hanzi:
        pipeline = ["culinary_menu", "hanzi_stroke"]
    elif has_sentence and has_hanzi:
        pipeline = ["sentence_translator", "hanzi_stroke"]
    elif has_hsk and has_hanzi:
        pipeline = ["hsk_quiz", "hanzi_stroke"]
    elif has_shopping and has_sentence:
        pipeline = ["shopping_assistant", "sentence_translator"]
    else:
        ordered_flags: List[Tuple[bool, AllowedModule]] = [
            (has_culinary, "culinary_menu"),
            (has_hsk, "hsk_quiz"),
            (has_hanzi, "hanzi_stroke"),
            (has_sentence, "sentence_translator"),
            (has_drama, "drama_recommender"),
            (has_shopping, "shopping_assistant"),
        ]
        for flag, mod in ordered_flags:
            if flag and mod not in pipeline:
                pipeline.append(mod)
            if len(pipeline) >= 3:
                break

    intent_tags: List[str] = []
    slot_keys: List[str] = []

    if has_culinary:
        intent_tags.append("tema_kuliner")
        slot_keys.extend(["taste", "restrictions"])
    if has_hsk:
        intent_tags.append("kuis_hsk")
        slot_keys.extend(["hsk_level", "question_count"])
    if has_hanzi:
        intent_tags.append("bedah_hanzi")
        slot_keys.append("characters")
    if has_sentence:
        intent_tags.append("terjemahan_kalimat")
        slot_keys.append("audience")
    if has_drama:
        intent_tags.append("rekomendasi_drama")
        slot_keys.extend(["time_budget", "mood"])
    if has_shopping:
        intent_tags.append("belanja_budget")
        slot_keys.extend(["max_budget", "priority"])

    if "pedas" in low:
        intent_tags.append("rasa_pedas")
    elif "gurih" in low:
        intent_tags.append("rasa_gurih")

    if has_culinary:
        cul_slots = _extract_culinary_slots(clean_message)
        if cul_slots.get("dish_topic"):
            topic_tag = f"topik_{cul_slots['dish_topic']}"
            if topic_tag not in intent_tags:
                intent_tags.append(topic_tag)

    if any(k in low for k in ("tanpa babi", "no pork", "halal")):
        intent_tags.append("pantangan_no_pork")
    if "vegetarian" in low:
        intent_tags.append("pantangan_vegetarian")

    return pipeline, intent_tags[:6], list(dict.fromkeys(slot_keys))


def _lookup_dish_by_cjk(cjk_phrases: List[str]) -> Optional[Tuple[str, str]]:
    """Mencocokkan frasa CJK dari history ke tabel culinary untuk menemukan nama hidangan."""
    if not cjk_phrases:
        return None
    try:
        from backend.api.studio import _normalize_culinary_row

        raw_rows, available_cols = load_table_rows("culinary", limit=5000)
        actual_cols = sorted(available_cols)
        phrase_set = {p.strip() for p in cjk_phrases if p and p.strip()}
        zh_keys = [
            col
            for col in actual_cols
            if col.lower() in {"dish_name_zh", "dish_zh", "chinese_name", "name_zh", "hanzi"}
        ]
        for r in raw_rows:
            if zh_keys and not any(str(r.get(k) or "").strip() in phrase_set for k in zh_keys):
                continue
            norm = _normalize_culinary_row(r, actual_cols, compute_pinyin=False)
            dish_zh = str(norm.get("dish_zh") or "").strip()
            dish_id = str(norm.get("dish_id") or "").strip()
            if dish_zh and dish_id and dish_zh in phrase_set:
                return dish_id, dish_zh
    except Exception:
        return None
    return None


def extract_session_context(history: List[Dict[str, str]]) -> SessionContext:
    """Mengekstrak working memory aman dari maksimal 6 pesan terakhir sesi aktif."""
    if not history:
        return SessionContext()

    recent = list(history)[-6:]
    last_dish_name: Optional[str] = None
    last_dish_zh: Optional[str] = None
    last_taste: Optional[str] = None
    restrictions_acc: List[str] = []
    last_domain: Optional[AllowedModule] = None
    multi_phrases: List[str] = []
    single_chars: List[str] = []

    for item in reversed(recent):
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "user").strip().lower()
        raw_content = item.get("content")
        if not isinstance(raw_content, str):
            continue

        max_len = 2000 if role == "assistant" else 500
        ok, cleaned, _ = sanitize_user_message(raw_content, max_length=max_len)
        if not ok:
            continue
        is_inj, _ = detect_prompt_injection(cleaned)
        if is_inj:
            continue

        dish_match = _DISH_REPLY_RE.search(cleaned)
        if dish_match and last_dish_name is None:
            last_dish_name = dish_match.group(1).strip()
            last_dish_zh = dish_match.group(2).strip()
            if last_dish_zh not in multi_phrases:
                multi_phrases.append(last_dish_zh)

        cjk_scan_source = _RADICAL_MENTION_RE.sub("", cleaned)
        for phrase in _CJK_PHRASE_RE.findall(cjk_scan_source):
            if len(phrase) >= 2:
                if phrase not in multi_phrases:
                    multi_phrases.append(phrase)
            elif phrase not in single_chars:
                single_chars.append(phrase)

        taste, msg_restr, _ = _extract_culinary_params(cleaned)
        if last_taste is None and taste != "any":
            last_taste = taste
        for r in msg_restr:
            if r not in restrictions_acc:
                restrictions_acc.append(r)

        if last_domain is None:
            hist_pipeline, _, _ = _extract_intent_signals(cleaned)
            if hist_pipeline:
                last_domain = hist_pipeline[0]

    ordered_phrases = multi_phrases if multi_phrases else single_chars
    ordered_chars: List[str] = []
    char_source = "".join([last_dish_zh] if last_dish_zh else []) + "".join(ordered_phrases)
    for ch in extract_unique_cjk_chars(char_source):
        if ch not in ordered_chars:
            ordered_chars.append(ch)

    if last_dish_name is None and multi_phrases:
        found = _lookup_dish_by_cjk(multi_phrases)
        if found:
            last_dish_name, last_dish_zh = found

    return SessionContext(
        last_cjk_phrases=ordered_phrases[:6],
        last_cjk_chars=ordered_chars[:12],
        last_dish_name=last_dish_name,
        last_dish_zh=last_dish_zh,
        last_taste=last_taste,
        last_restrictions=restrictions_acc,
        last_domain=last_domain,
    )


_CANONICAL_PAIR_ORDERS: Tuple[Tuple[frozenset[str], List[AllowedModule]], ...] = (
    (frozenset({"drama_recommender", "hsk_quiz"}), ["drama_recommender", "hsk_quiz"]),
    (frozenset({"shopping_assistant", "hsk_quiz"}), ["shopping_assistant", "hsk_quiz"]),
    (frozenset({"culinary_menu", "hsk_quiz"}), ["culinary_menu", "hsk_quiz"]),
    (frozenset({"hanzi_stroke", "hsk_quiz"}), ["hanzi_stroke", "hsk_quiz"]),
    (frozenset({"shopping_assistant", "sentence_translator"}), ["shopping_assistant", "sentence_translator"]),
    (frozenset({"culinary_menu", "sentence_translator"}), ["culinary_menu", "sentence_translator"]),
)


def _canonicalize_pipeline_order(pipeline: Sequence[AllowedModule]) -> List[AllowedModule]:
    """Menjaga urutan kanonik untuk pasangan modul rantai agar resep lama yang terbalik tidak menimpa rute baru."""
    deduped: List[AllowedModule] = []
    for mod in pipeline:
        if mod in _ALLOWED_SET and mod not in deduped:
            deduped.append(mod)
    if len(deduped) == 2:
        pair_set = frozenset(deduped)
        for known_pair, canonical_order in _CANONICAL_PAIR_ORDERS:
            if pair_set == known_pair:
                return list(canonical_order)
    return deduped[:3]


def plan_assistant_workflow(
    clean_message: str,
    active_module: Optional[str] = None,
    session_ctx: Optional[SessionContext] = None,
) -> Tuple[AssistantPlanSchema, bool, bool]:
    """Merencanakan alur modul secara Intent-First dengan pewarisan konteks sesi otomatis."""
    low = clean_message.lower()
    detected_pipeline, intent_tags, slot_keys = _extract_intent_signals(clean_message)
    has_reset_quiz = bool(_RE_GENERAL_QUIZ_RESET.search(low))
    has_explicit_pos = bool(_RE_EXPLICIT_POS_FILTER.search(low))
    recipe_matched = False
    use_session_context = False

    # 1. Jalur keluar eksplisit: kuis umum/acak atau filter POS spesifik tidak mewarisi topik kuliner lama
    if has_reset_quiz and "hsk_quiz" in detected_pipeline:
        detected_pipeline = ["hsk_quiz"]
        intent_tags = ["kuis_hsk"]
        use_session_context = False
    elif session_ctx is not None:
        # 2. Explicit Topic Override: jika pesan terbaru jelas beralih ke drama/shopping/pos filter khusus
        explicit_other_domain = any(
            m in detected_pipeline for m in ("drama_recommender", "shopping_assistant")
        ) or (detected_pipeline == ["hsk_quiz"] and has_explicit_pos)

        if not explicit_other_domain:
            if detected_pipeline == ["hsk_quiz"] and not has_explicit_pos:
                if (
                    session_ctx.last_dish_name
                    or session_ctx.last_dish_zh
                    or session_ctx.last_domain == "culinary_menu"
                ):
                    detected_pipeline = ["culinary_menu", "hsk_quiz"]
                    use_session_context = True
                    for tag in ("tema_kuliner", "kuis_hsk"):
                        if tag not in intent_tags:
                            intent_tags.insert(0, tag)
                    intent_tags = intent_tags[:6]
                elif session_ctx.last_cjk_chars or session_ctx.last_cjk_phrases:
                    detected_pipeline = ["hanzi_stroke", "hsk_quiz"]
                    use_session_context = True
                    for tag in ("bedah_hanzi", "kuis_hsk"):
                        if tag not in intent_tags:
                            intent_tags.insert(0, tag)
                    intent_tags = intent_tags[:6]
            elif (
                detected_pipeline == ["culinary_menu", "hsk_quiz"]
                or detected_pipeline == ["hanzi_stroke", "hsk_quiz"]
            ):
                use_session_context = session_ctx.has_culinary_or_cjk()
            elif (
                detected_pipeline == ["hanzi_stroke"]
                and not extract_unique_cjk_chars(clean_message)
                and not _extract_hanzi_slots(clean_message)["has_filters"]
                and (session_ctx.last_cjk_chars or session_ctx.last_cjk_phrases)
            ):
                use_session_context = True
            elif (
                "sentence_translator" in detected_pipeline
                and _RE_ORDERING_INTENT.search(low)
                and (session_ctx.last_dish_name or session_ctx.last_dish_zh)
            ):
                use_session_context = True

    if intent_tags and not has_reset_quiz and not (detected_pipeline == ["hsk_quiz"] and has_explicit_pos):
        recipes = user_db.find_matching_workflow_recipes(intent_tags=intent_tags, limit=3)
        for rec in recipes:
            rec_pipeline = [m for m in rec.get("pipeline", []) if m in _ALLOWED_SET]
            if not rec_pipeline:
                continue
            canonical_rec = _canonicalize_pipeline_order(rec_pipeline)
            if rec_pipeline != canonical_rec:
                # Abaikan resep lama dengan urutan terbalik (mis. ['hsk_quiz', 'drama_recommender'])
                continue
            if detected_pipeline and set(canonical_rec) != set(detected_pipeline):
                continue
            if rec.get("match_score", 0) >= 2 or not detected_pipeline:
                detected_pipeline = canonical_rec[:3]  # type: ignore[assignment]
                recipe_matched = True
                break

    if not detected_pipeline:
        if active_module and active_module in _ALLOWED_SET:
            detected_pipeline = [active_module]  # type: ignore[list-item]
            intent_tags = [f"konteks_{active_module}"]
        else:
            detected_pipeline = ["hsk_quiz"]
            intent_tags = ["kuis_hsk"]
        if not slot_keys:
            slot_keys = ["query"]

    detected_pipeline = _canonicalize_pipeline_order(detected_pipeline)

    plan = AssistantPlanSchema(
        pipeline=detected_pipeline,
        intent_tags=intent_tags[:6],
        slot_keys=slot_keys,
        reasoning_brief=f"Alur terencana untuk modul: {', '.join(detected_pipeline)}",
    )
    return plan, recipe_matched, use_session_context


# ---------------------------------------------------------------------------
# Ekstraksi Parameter Deterministik per Modul
# ---------------------------------------------------------------------------

def _extract_hsk_level_from_text(text: str, default: str = "2") -> str:
    match = re.search(r"\bhsk\s*[-:]?\s*([1-9](?:\s*-\s*9)?)\b", text, re.IGNORECASE)
    if match:
        norm = normalize_hsk_level(match.group(1))
        if norm in {"1", "2", "3", "4", "5", "6", "7-9"}:
            return norm
    if any(w in text.lower() for w in ("lebih susah", "lebih sulit", "naik level", "tinggi")):
        return "4"
    if any(w in text.lower() for w in ("mudah", "pemula", "dasar")):
        return "1"
    return default


def _extract_question_count(text: str, default: int = 5) -> int:
    match = re.search(r"\b(\d{1,2})\s*(?:soal|pertanyaan|nomor|butir)\b", text, re.IGNORECASE)
    if match:
        return max(3, min(10, int(match.group(1))))
    match_topic = re.search(
        r"\b(\d{1,2})\s*(?:top|judul|film|drama|tontonan|produk|barang|item|menu|hidangan)\b"
        r"|\btop\s*(\d{1,2})\b",
        text,
        re.IGNORECASE,
    )
    if match_topic:
        raw_num = match_topic.group(1) or match_topic.group(2)
        if raw_num:
            return max(3, min(10, int(raw_num)))
    return default


def _extract_hsk_slots(
    clean_message: str,
    *,
    show_pinyin: bool = True,
    default_level: str = "2",
    min_count: int = 5,
    max_count: int = 20,
) -> Dict[str, Any]:
    low = clean_message.lower()
    level = _extract_hsk_level_from_text(clean_message, default=default_level)
    raw_count = _extract_question_count(clean_message, default=5)
    question_count = max(min_count, min(max_count, raw_count))
    mode = "ujian" if "ujian" in low else ("kuis" if ("kuis" in low or "quiz" in low) else "latihan")
    effective_pinyin = False if ("tanpa pinyin" in low or mode == "ujian") else show_pinyin
    pos_filter: Literal["all", "verb", "noun", "adj", "idiom"] = "all"
    if "kata kerja" in low or "verb" in low:
        pos_filter = "verb"
    elif "kata benda" in low or "noun" in low:
        pos_filter = "noun"
    elif "kata sifat" in low or "adj" in low:
        pos_filter = "adj"
    elif "idiom" in low or "frasa" in low:
        pos_filter = "idiom"
    return {
        "level": level,
        "mode": mode,
        "question_count": question_count,
        "pos_filter": pos_filter,
        "show_pinyin": effective_pinyin,
    }


_DRAMA_CANON_GENRES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Horror", ("horor", "horror", "hantu")),
    ("Romance", ("romantis", "romance", "romantic", "percintaan", "cinta")),
    ("Thriller", ("thriller", "kriminal", "crime", "tegang")),
    ("Fantasy", ("fantasi", "fantasy", "xianxia", "xuanhuan", "sihir")),
    ("Historical", ("sejarah", "historical", "history", "kolosal", "kerajaan")),
    ("Comedy", ("komedi", "comedy", "lucu", "humor", "humour")),
    ("Action", ("aksi", "laga", "action")),
    ("Melodrama", ("melodrama", "sedih")),
    ("Mystery", ("misteri", "mystery", "detektif", "detective")),
    ("Sci-Fi", ("sci-fi", "scifi", "science fiction", "fiksi ilmiah")),
    ("Wuxia", ("wuxia", "silat", "persilatan", "martial arts")),
)

_DRAMA_AVOID_CLAUSE_RE = re.compile(
    r"\b(?:tanpa|jangan|hindari|bukan|anti|no)\s+(?:genre\s+)?([a-zA-Z\-]+(?:\s*(?:,|dan|atau)\s*[a-zA-Z\-]+)*)",
    re.IGNORECASE,
)
_DRAMA_FILLER_RE = re.compile(
    r"\b(?:carikan|cari|rekomendasikan|rekomendasi|sarankan|saran|tampilkan|tolong|saya|aku|"
    r"drama|c-?drama|c-?movie|film|movie|serial|tontonan|nonton|tiongkok|china|mandarin|"
    r"rating\s+(?:tinggi|bagus|tertinggi)|terbaik|bagus|populer|teruji|kredibel|yang|dengan|untuk|dan|atau|genre)\b",
    re.IGNORECASE,
)


def _match_drama_canon_genre(token: str) -> Optional[str]:
    norm = (token or "").strip().lower()
    if not norm:
        return None
    for canon, aliases in _DRAMA_CANON_GENRES:
        if norm in aliases:
            return canon
    return None


_MONTH_NAME_MAP: Dict[str, Tuple[int, str]] = {
    "januari": (1, "Januari"),
    "january": (1, "Januari"),
    "februari": (2, "Februari"),
    "february": (2, "Februari"),
    "maret": (3, "Maret"),
    "march": (3, "Maret"),
    "april": (4, "April"),
    "mei": (5, "Mei"),
    "may": (5, "Mei"),
    "juni": (6, "Juni"),
    "june": (6, "Juni"),
    "juli": (7, "Juli"),
    "july": (7, "Juli"),
    "agustus": (8, "Agustus"),
    "august": (8, "Agustus"),
    "september": (9, "September"),
    "oktober": (10, "Oktober"),
    "october": (10, "Oktober"),
    "november": (11, "November"),
    "desember": (12, "Desember"),
    "december": (12, "Desember"),
}
_REALTIME_TEMPORAL_RE = re.compile(
    r"\b(?:di\s+pasaran\s+sekarang|pasaran\s+sekarang|"
    r"tayang\s+(?:bulan\s+ini|sekarang|saat\s+ini)|"
    r"rilis\s+(?:sekarang|bulan\s+ini|terbaru\s+sekarang)|"
    r"terbaru\s+sekarang|sedang\s+tayang(?:\s+sekarang)?|"
    r"bulan\s+ini|saat\s+ini)\b",
    re.IGNORECASE,
)


def _extract_drama_slots(clean_message: str) -> Dict[str, Any]:
    low = clean_message.lower()
    avoid_genres: List[str] = []
    positive_text = clean_message

    for m in _DRAMA_AVOID_CLAUSE_RE.finditer(clean_message):
        clause_body = m.group(1)
        matched_any = False
        for part in re.split(r"[,/]|\b(?:dan|atau)\b", clause_body, flags=re.IGNORECASE):
            for word in re.findall(r"[a-zA-Z\-]+", part):
                canon = _match_drama_canon_genre(word)
                if canon:
                    matched_any = True
                    if canon not in avoid_genres:
                        avoid_genres.append(canon)
        if matched_any:
            positive_text = positive_text.replace(m.group(0), " ")

    pos_low = positive_text.lower()
    genres: List[str] = []
    for canon, aliases in _DRAMA_CANON_GENRES:
        if canon in avoid_genres:
            continue
        if any(re.search(rf"\b{re.escape(a)}\b", pos_low) for a in aliases):
            if canon not in genres:
                genres.append(canon)
    genre: Optional[str] = genres[0] if genres else None

    min_votes: Optional[int] = None
    if re.search(r"\b(?:terbaik|rating\s+tinggi|tertinggi|teruji|top\s*rated|kredibel)\b", low):
        min_votes = 1000
    elif re.search(r"\b(?:top|populer|ramai|hits)\b", low):
        min_votes = 500

    min_rating: Optional[float] = None
    explicit_rating = re.search(
        r"(?:rating|skor|minimal|di\s+atas|>=?)\s*(\d(?:\.\d)?)",
        low,
    )
    if explicit_rating:
        val = float(explicit_rating.group(1))
        if 0.0 < val <= 10.0:
            min_rating = val
    else:
        dec_rating = re.search(r"\b([6-9]\.\d)\b", low)
        if dec_rating:
            min_rating = float(dec_rating.group(1))

    min_year_match = re.search(r"\b(20[1-3]\d)\b", low)
    min_year: Optional[int] = int(min_year_match.group(1)) if min_year_match else None

    requested_month: Optional[int] = None
    requested_month_label: Optional[str] = None
    for m_key, (m_num, m_label) in _MONTH_NAME_MAP.items():
        if re.search(rf"\b{re.escape(m_key)}\b", low):
            requested_month = m_num
            requested_month_label = m_label
            break

    has_realtime_phrase = bool(_REALTIME_TEMPORAL_RE.search(low))
    is_realtime_request = bool(
        has_realtime_phrase
        or (requested_month is not None and min_year is not None)
        or (min_year is not None and min_year >= 2026)
    )
    if requested_month_label and min_year is not None:
        temporal_period_label: Optional[str] = f"{requested_month_label} {min_year}"
    elif min_year is not None and min_year >= 2026:
        temporal_period_label = f"tahun {min_year}"
    elif has_realtime_phrase:
        temporal_period_label = "rilis terbaru di pasaran saat ini"
    else:
        temporal_period_label = None

    sort_by: Literal["rating", "relevance"] = (
        "rating"
        if (
            min_votes is not None
            or min_rating is not None
            or re.search(r"\b(?:top|terbaik|populer|rating)\b", low)
        )
        else "relevance"
    )

    time_budget: Literal["movie", "short_series", "marathon", "any"] = (
        "movie"
        if re.search(r"\b(?:film|movie)\b", low)
        else ("short_series" if "mini" in low else ("marathon" if "maraton" in low else "any"))
    )

    region: Optional[str] = None
    if "hong kong" in low:
        region = "Hong Kong"
    elif "taiwan" in low:
        region = "Taiwan"

    mood = _DRAMA_FILLER_RE.sub(" ", positive_text)
    mood = re.sub(r"[^\w\s\-\u4e00-\u9fff]+", " ", mood)
    mood = re.sub(r"\s+", " ", mood).strip()
    if not mood and genre:
        mood = genre

    return {
        "time_budget": time_budget,
        "mood": mood,
        "genre": genre,
        "genres": genres,
        "region": region,
        "min_rating": min_rating,
        "avoid_genres": avoid_genres,
        "min_votes": min_votes,
        "min_year": min_year,
        "sort_by": sort_by,
        "requested_month": requested_month,
        "is_realtime_request": is_realtime_request,
        "temporal_period_label": temporal_period_label,
    }


_HANZI_RADICAL_NAME_MAP: Dict[str, str] = {
    "air": "氵",
    "orang": "亻",
    "manusia": "亻",
    "api": "火",
    "kayu": "木",
    "pohon": "木",
    "hati": "心",
    "perasaan": "心",
    "mulut": "口",
    "perempuan": "女",
    "wanita": "女",
    "tangan": "扌",
    "matahari": "日",
    "hari": "日",
    "bulan": "月",
    "tanah": "土",
    "bumi": "土",
    "logam": "钅",
    "emas": "钅",
    "besi": "钅",
    "bicara": "讠",
    "kata": "讠",
    "bahasa": "讠",
    "makanan": "饣",
    "makan": "饣",
    "rumput": "艹",
    "tumbuhan": "艹",
    "tanaman": "艹",
    "sutra": "纟",
    "benang": "纟",
}


def _extract_hanzi_slots(clean_message: str) -> Dict[str, Any]:
    low = clean_message.lower()
    radical: Optional[str] = None
    rad_cjk_char: Optional[str] = None

    m_rad_cjk = re.search(
        r"(?:beradikal|radikal|bagian\s+kunci)\s*[:=]?\s*([\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff])",
        clean_message,
        re.IGNORECASE,
    )
    if m_rad_cjk:
        radical = m_rad_cjk.group(1)
        rad_cjk_char = radical
    else:
        m_rad_name = re.search(r"(?:beradikal|radikal|bagian\s+kunci)\s+([a-zA-Z]+)", low)
        if m_rad_name:
            mapped = _HANZI_RADICAL_NAME_MAP.get(m_rad_name.group(1).lower())
            if mapped:
                radical = mapped

    # Ekstrak karakter target (kecualikan karakter yang hanya muncul tepat setelah kata "radikal")
    char_source = _RADICAL_MENTION_RE.sub(" ", clean_message) if rad_cjk_char else clean_message
    characters = extract_unique_cjk_chars(char_source)

    min_strokes: Optional[int] = None
    max_strokes: Optional[int] = None
    m_range = re.search(r"\b(\d{1,2})\s*(?:-|sampai|hingga|s/d)\s*(\d{1,2})\s*(?:goresan|stroke\w*)\b", low)
    if m_range:
        a, b = int(m_range.group(1)), int(m_range.group(2))
        min_strokes, max_strokes = max(1, min(a, b)), min(64, max(a, b))
    else:
        m_max = re.search(
            r"(?:goresan|stroke\w*)\s*(?:di\s+bawah|kurang\s+dari|maks(?:imal)?|<=?)\s*(\d{1,2})"
            r"|(?:di\s+bawah|kurang\s+dari|maks(?:imal)?|<=?)\s*(\d{1,2})\s*(?:goresan|stroke\w*)",
            low,
        )
        m_min = re.search(
            r"(?:goresan|stroke\w*)\s*(?:di\s+atas|lebih\s+dari|min(?:imal)?|>=?)\s*(\d{1,2})"
            r"|(?:di\s+atas|lebih\s+dari|min(?:imal)?|>=?)\s*(\d{1,2})\s*(?:goresan|stroke\w*)",
            low,
        )
        if m_max:
            val = int(m_max.group(1) or m_max.group(2))
            max_strokes = max(1, min(64, val))
        if m_min:
            val = int(m_min.group(1) or m_min.group(2))
            min_strokes = max(1, min(64, val))
        if min_strokes is None and max_strokes is None:
            m_exact = re.search(r"\b(\d{1,2})\s*(?:goresan|stroke\w*)\b", low)
            if m_exact:
                val = max(1, min(64, int(m_exact.group(1))))
                min_strokes = max_strokes = val

    etymology_type: Optional[str] = None
    for kw in ("pictophonetic", "piktofonetik", "ideographic", "ideografis", "pictographic", "piktografis", "piktogram", "ideogram"):
        if re.search(rf"\b{kw}\b", low):
            etymology_type = normalize_etymology_type(kw)
            break

    structure_type: Optional[str] = None
    for kw in ("kiri-kanan", "left-right", "atas-bawah", "top-bottom", "keliling penuh", "keliling", "atomik", "tumpuk"):
        if kw in low:
            structure_type = normalize_structure_type(kw)
            break

    has_filters = bool(
        radical
        or min_strokes is not None
        or max_strokes is not None
        or etymology_type
        or structure_type
    )
    return {
        "characters": characters,
        "radical": radical,
        "min_strokes": min_strokes,
        "max_strokes": max_strokes,
        "etymology_type": etymology_type,
        "structure_type": structure_type,
        "has_filters": has_filters,
    }


# ---------------------------------------------------------------------------
# Pre-Execution Intent & Utterance Analyzer untuk Sentence Translator
# ---------------------------------------------------------------------------

_FORMAL_AUDIENCE_RE = re.compile(
    r"\b(?:dosen|atasan|bos|guru|profesor|klien|orang\s+tua|ortu|senior|manajer|direktur|pimpinan)\b",
    re.IGNORECASE,
)
_CASUAL_AUDIENCE_RE = re.compile(
    r"\b(?:teman|temen|sahabat|sobat|kawan|adik|adek|sepupu|pacar)\b",
    re.IGNORECASE,
)
_PUBLIC_AUDIENCE_RE = re.compile(
    r"\b(?:penjual|pedagang|kasir|pelayan|waiter|pramusaji|sopir|driver|orang\s+lokal)\b",
    re.IGNORECASE,
)

_DIRECT_COLON_RE = re.compile(
    r"^(?:tolong\s+)?(?:terjemah\w*|translate|artikan)(?:\s+[^:\n]{0,80})?\s*:\s*(.+)$",
    re.IGNORECASE,
)
_DIRECT_MANDARIN_PREFIX_RE = re.compile(
    r"^(?:tolong\s+)?(?:(?:apa\s+)?bahasa\s+mandarin(?:nya)?(?:\s+(?:dari|untuk))?|terjemah\w*|translate|artikan)\s+(.+)$",
    re.IGNORECASE,
)

_RECIPIENT_NP = (
    r"(?:teman|temen|sahabat|sobat|kawan|adik|adek|kakak|sepupu|pacar|"
    r"dosen|atasan|bos|guru|profesor|klien|orang\s+tua|ortu|senior|manajer|direktur|pimpinan|"
    r"penjual|pedagang|kasir|pelayan|waiter|pramusaji|sopir|driver|orang\s+lokal|orang\s+tiongkok|orang\s+china|mereka|dia)"
    r"(?:\s+(?:saya|aku|kami|kita|ku|baru|itu|ini))?"
)
_LEADING_RECIPIENT_RE = re.compile(
    rf"^(?:ke|kepada|sama|pada|untuk|buat)\s+{_RECIPIENT_NP}\b[,:\s-]*",
    re.IGNORECASE,
)
_TRAILING_RECIPIENT_RE = re.compile(
    rf"[,:\s-]*(?:ke|kepada|sama|pada|untuk|buat)\s+{_RECIPIENT_NP}(?:\s+(?:dong|ya|nih|sih))?\s*([?!.]*)$",
    re.IGNORECASE,
)
_TRAILING_LANG_META_RE = re.compile(
    r"[,:\s-]*(?:dalam|ke)\s+(?:bahasa\s+)?mandarin\s*([?!.]*)$",
    re.IGNORECASE,
)
_TRAILING_GIMANA_META_RE = re.compile(
    r"[,:\s-]*(?:itu\s+)?(?:gimana|bagaimana)(?:\s+(?:ya|caranya|cara\s+bilangnya|cara\s+ngomongnya|cara\s+nanyanya))?\s*([?!.]*)$",
    re.IGNORECASE,
)
_LEADING_CLAUSE_LINKER_RE = re.compile(
    r"^(?:kalau|kalo|bahwa|tentang|soal|mengenai)\s+",
    re.IGNORECASE,
)

_SITUATIONAL_WRAPPERS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^(?:(?:permisi|maaf|halo|tolong)[,\s]+)*(?:saya|aku|kami|kita)\s+(?:(?:sedang|lagi)\s+)?"
        r"(?:ingin|mau|pengen|perlu|hendak|butuh)\s+"
        r"(?P<verb>menanyakan|bertanya|tanya|nanya|bilang|mengatakan|ngomong|mengucapkan|"
        r"menyampaikan|minta|meminta|mengajak|menawar|nawar|menyapa|izin|memesan|pesan)\b\s*(?P<rest>.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:tolong[,\s]+)?(?:gimana|bagaimana)(?:\s+sih|\s+ya)?\s+"
        r"(?:cara(?:nya)?\s+|kalau\s+(?:mau\s+|saya\s+(?:mau|ingin)\s+)?|untuk\s+)?"
        r"(?P<verb>bilang|ngomong|mengatakan|mengucapkan|menanyakan|bertanya|tanya|nanya|"
        r"minta|meminta|menawar|nawar|menyapa|izin|memesan|pesan)\b\s*(?P<rest>.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:tolong\s+)?(?:buatkan|buatin|siapkan|kasih\s+tahu|kasih)\s+(?:saya\s+|aku\s+|kami\s+)?"
        r"(?:kalimat|frasa|ungkapan|ucapan)(?:\s+(?:mandarin|bahasa\s+mandarin|sopan|kasual|formal))?\s+"
        r"(?:untuk|buat)\s+"
        r"(?P<verb>menanyakan|bertanya|tanya|nanya|bilang|mengatakan|ngomong|mengucapkan|"
        r"menyampaikan|minta|meminta|mengajak|menawar|nawar|menyapa|izin|memesan|pesan)\b\s*(?P<rest>.*)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?:kalau|kalo|jika)\s+(?:saya\s+|aku\s+|kita\s+)?(?:mau|ingin)\s+"
        r"(?P<verb>menanyakan|bertanya|tanya|nanya|bilang|mengatakan|ngomong|mengucapkan|"
        r"menyampaikan|minta|meminta|mengajak|menawar|nawar|menyapa|izin|memesan|pesan)\b\s*(?P<rest>.*)$",
        re.IGNORECASE,
    ),
)

_ASK_VERBS = frozenset({"menanyakan", "bertanya", "tanya", "nanya"})
_REQUEST_VERBS = frozenset({"minta", "meminta", "mengajak", "menawar", "nawar", "izin", "memesan", "pesan"})
_INTERROGATIVE_ID_RE = re.compile(
    r"\b(?:apa|apakah|siapa|mana|dimana|di\s+mana|kapan|berapa|kenapa|mengapa|bagaimana|gimana|bolehkah|bisakah)\b",
    re.IGNORECASE,
)


def _detect_audience_from_text(clean_message: str) -> Literal["teman", "dosen_atasan", "umum"]:
    if _FORMAL_AUDIENCE_RE.search(clean_message):
        return "dosen_atasan"
    if _CASUAL_AUDIENCE_RE.search(clean_message):
        return "teman"
    if _PUBLIC_AUDIENCE_RE.search(clean_message):
        return "umum"
    low = clean_message.lower()
    if any(k in low for k in ("formal", "resmi", "sopan")):
        return "dosen_atasan"
    if any(k in low for k in ("kasual", "santai", "akrab")):
        return "teman"
    return "umum"


def _strip_outer_quotes(text: str) -> str:
    s = (text or "").strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s


def _capitalize_first(text: str) -> str:
    s = (text or "").strip()
    if not s:
        return ""
    return s[0].upper() + s[1:]


def _lower_sentence_start(text: str) -> str:
    s = (text or "").strip()
    if not s:
        return ""
    if s.isupper():
        return s
    return s[0].lower() + s[1:]


def _reformulate_direct_utterance(body: str, *, speech_act: str, verb: str) -> str:
    clean = _strip_outer_quotes(re.sub(r"\s+", " ", body or "").strip())
    if not clean:
        return ""

    raw_no_punct = clean.rstrip("?!. ").strip()
    low_verb = (verb or "").strip().lower()

    if speech_act == "ask":
        # Pola "minuman apa itu" / "makanan apa ini" -> "Itu minuman apa?"
        m_what = re.match(r"^(.+?)\s+apa\s+(itu|ini)\s*$", raw_no_punct, re.IGNORECASE)
        if m_what:
            subj = _lower_sentence_start(m_what.group(1).strip())
            demo = m_what.group(2).capitalize()
            return f"{demo} {subj} apa?"

        m_price_demo = re.match(r"^harga\s+(ini|itu)\s*$", raw_no_punct, re.IGNORECASE)
        if m_price_demo:
            return f"{m_price_demo.group(1).capitalize()} harganya berapa?"

        m_price = re.match(r"^harga\s+(.+?)\s*$", raw_no_punct, re.IGNORECASE)
        if m_price:
            return f"Berapa harga {m_price.group(1).strip()}?"

        m_stock = re.match(r"^stok\s+(.+?)\s*$", raw_no_punct, re.IGNORECASE)
        if m_stock:
            return f"Apakah {m_stock.group(1).strip()} masih ada stok?"

        m_way = re.match(r"^jalan\s+(?:menuju\s+|ke\s+)(.+?)\s*$", raw_no_punct, re.IGNORECASE)
        if m_way:
            return f"Permisi, bagaimana jalan ke {m_way.group(1).strip()}?"

        m_loc = re.match(r"^(?:letak|lokasi|alamat)\s+(.+?)\s*$", raw_no_punct, re.IGNORECASE)
        if m_loc:
            return f"Di mana lokasi {m_loc.group(1).strip()}?"

        m_open = re.match(r"^jam\s+(buka|tutup)(?:\s+(.+))?$", raw_no_punct, re.IGNORECASE)
        if m_open:
            suffix = f" {m_open.group(2).strip()}" if m_open.group(2) else ""
            return f"Jam berapa {m_open.group(1).lower()}{suffix}?"

        phrased = _capitalize_first(raw_no_punct)
        if not phrased.endswith("?"):
            phrased += "?"
        return phrased

    if speech_act == "request":
        if low_verb in ("menawar", "nawar"):
            if not raw_no_punct or raw_no_punct.lower() in ("harga", "harganya"):
                return "Apakah harganya bisa lebih murah sedikit?"
            return f"Apakah harga {raw_no_punct} bisa lebih murah sedikit?"
        if low_verb in ("pesan", "memesan"):
            if raw_no_punct.lower().startswith(("permisi", "saya mau", "mau pesan")):
                phrased = _capitalize_first(raw_no_punct)
                return phrased if phrased.endswith((".", "!", "?")) else f"{phrased}."
            return f"Permisi, saya mau pesan {raw_no_punct}."
        if low_verb == "izin":
            if re.search(r"\b(?:saya|aku|kami)\b", raw_no_punct, re.IGNORECASE):
                phrased = _capitalize_first(raw_no_punct)
            else:
                phrased = f"Maaf, saya izin {_lower_sentence_start(raw_no_punct)}"
            return phrased if phrased.endswith((".", "!", "?")) else f"{phrased}."
        if low_verb in ("minta", "meminta"):
            if raw_no_punct.lower().startswith(("maaf", "maafkan")):
                phrased = _capitalize_first(raw_no_punct)
                return phrased if phrased.endswith((".", "!", "?")) else f"{phrased}."
            if raw_no_punct.lower().startswith(("tolong", "boleh")):
                phrased = _capitalize_first(raw_no_punct)
                return phrased if phrased.endswith((".", "!", "?")) else f"{phrased}?"
            return f"Permisi, boleh minta {_lower_sentence_start(raw_no_punct)}?"
        if low_verb == "mengajak":
            return f"Mau {_lower_sentence_start(raw_no_punct)} bersama?"

    # speech_act == "say" (atau fallback ucapan)
    if _INTERROGATIVE_ID_RE.search(raw_no_punct) and clean.endswith("?"):
        return f"{_capitalize_first(raw_no_punct)}?"
    phrased = _capitalize_first(raw_no_punct)
    return phrased if phrased.endswith((".", "!")) else f"{phrased}."


def _try_llm_refine_utterance(clean_message: str) -> Optional[str]:
    """Opsional pemurnian LLM ringan bila aturan deterministik belum dapat mengekstrak ucapan."""
    try:
        from backend.core import llm_gateway

        llm = llm_gateway.get_llm(temperature=0.0)
        wrapped = wrap_user_input_as_data(clean_message)
        ai_msg = llm_gateway.invoke_with_retry(
            llm,
            [
                (
                    "system",
                    "Ekstrak maksud kalimat pengguna menjadi ucapan langsung (direct speech) yang akan diucapkan "
                    "kepada lawan bicara dalam Bahasa Indonesia ringkas. Kembalikan HANYA JSON: {\"target_utterance\": \"...\"}.",
                ),
                ("human", wrapped),
            ],
            max_retries=0,
        )
        raw = llm_gateway.extract_text_content(getattr(ai_msg, "content", ""))
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.DOTALL)
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        cand = normalize_translation_input(parsed.get("target_utterance") or "", max_length=300)
        if not cand or detect_prompt_injection(cand)[0]:
            return None
        return cand
    except Exception:
        return None


def analyze_translation_intent(
    clean_message: str,
    *,
    history: Sequence[Dict[str, str]] = (),
) -> Dict[str, Any]:
    """Tahap analisis niat & ekstraksi kalimat langsung SEBELUM memanggil sentence_translator."""
    _ = history
    msg = normalize_translation_input(clean_message, max_length=800)
    audience = _detect_audience_from_text(msg)

    # 1. Jalur Situational Phrase (kalimat meta keinginan/pertanyaan cara berbicara)
    for wrapper_re in _SITUATIONAL_WRAPPERS:
        m = wrapper_re.match(msg)
        if not m:
            continue
        verb = (m.group("verb") or "").strip().lower()
        rest = (m.group("rest") or "").strip()

        # Kupas suffix meta bahasa & frasa penerima di awal maupun di akhir secara berulang
        for _ in range(3):
            rest_prev = rest
            rest = _LEADING_RECIPIENT_RE.sub("", rest).strip()
            rest = _TRAILING_GIMANA_META_RE.sub(r"\1", rest).strip()
            rest = _TRAILING_LANG_META_RE.sub(r"\1", rest).strip()
            rest = _TRAILING_RECIPIENT_RE.sub(r"\1", rest).strip()
            if rest == rest_prev:
                break

        rest = _LEADING_CLAUSE_LINKER_RE.sub("", rest).strip()
        rest = _strip_outer_quotes(rest)

        if verb in _ASK_VERBS:
            speech_act = "ask"
        elif verb in _REQUEST_VERBS:
            speech_act = "request"
        else:
            speech_act = "say"

        target_utterance = _reformulate_direct_utterance(rest, speech_act=speech_act, verb=verb)
        was_rewritten = bool(target_utterance and target_utterance.lower() != msg.lower())

        if not was_rewritten:
            refined = _try_llm_refine_utterance(msg)
            if refined:
                target_utterance = refined
                was_rewritten = True
            elif not target_utterance:
                target_utterance = msg

        direction = detect_translation_direction(target_utterance, "auto")
        return {
            "intent_kind": "situational_phrase",
            "target_utterance": target_utterance,
            "audience": audience,
            "direction": direction,
            "was_rewritten": was_rewritten,
        }

    # 2. Jalur Direct Translate (kupas prefix perintah eksplisit seperti "Terjemahkan: ...")
    colon_match = _DIRECT_COLON_RE.match(msg)
    if colon_match:
        extracted = _strip_outer_quotes(colon_match.group(1).strip())
        if extracted:
            direction = detect_translation_direction(extracted, "auto")
            return {
                "intent_kind": "direct_translate",
                "target_utterance": extracted,
                "audience": audience,
                "direction": direction,
                "was_rewritten": extracted != msg,
            }

    prefix_match = _DIRECT_MANDARIN_PREFIX_RE.match(msg)
    if prefix_match:
        extracted = prefix_match.group(1).strip()
        extracted = _TRAILING_LANG_META_RE.sub(r"\1", extracted).strip()
        extracted = re.sub(r"\s+(?:itu\s+)?artinya\s+apa\s*[?]*$", "", extracted, flags=re.IGNORECASE).strip()
        if re.match(r"^(?:apa\s+)?bahasa\s+mandarin", msg, re.IGNORECASE) and extracted.endswith("?"):
            inner_no_q = extracted[:-1].strip()
            if inner_no_q and not _INTERROGATIVE_ID_RE.search(inner_no_q):
                extracted = inner_no_q
        extracted = _strip_outer_quotes(extracted)
        if extracted:
            direction = detect_translation_direction(extracted, "auto")
            return {
                "intent_kind": "direct_translate",
                "target_utterance": extracted,
                "audience": audience,
                "direction": direction,
                "was_rewritten": extracted != msg,
            }

    artinya_match = re.match(r"^(.+?)\s+(?:itu\s+)?artinya\s+apa\s*[?]*$", msg, re.IGNORECASE)
    if artinya_match:
        extracted = _strip_outer_quotes(artinya_match.group(1).strip())
        if extracted:
            direction = detect_translation_direction(extracted, "auto")
            return {
                "intent_kind": "direct_translate",
                "target_utterance": extracted,
                "audience": audience,
                "direction": direction,
                "was_rewritten": extracted != msg,
            }

    # Fallback bila _RE_SITUATIONAL_PHRASE cocok namun wrapper spesifik di atas belum mengekstrak
    if _RE_SITUATIONAL_PHRASE.search(msg):
        refined = _try_llm_refine_utterance(msg)
        if refined:
            return {
                "intent_kind": "situational_phrase",
                "target_utterance": refined,
                "audience": audience,
                "direction": detect_translation_direction(refined, "auto"),
                "was_rewritten": True,
            }
        return {
            "intent_kind": "situational_phrase",
            "target_utterance": msg,
            "audience": audience,
            "direction": detect_translation_direction(msg, "auto"),
            "was_rewritten": False,
        }

    return {
        "intent_kind": "direct_translate",
        "target_utterance": msg,
        "audience": audience,
        "direction": detect_translation_direction(msg, "auto"),
        "was_rewritten": False,
    }


# ---------------------------------------------------------------------------
# Eksekusi Chaining & Pembuat Soal Kuis Kontekstual
# ---------------------------------------------------------------------------

def _find_focused_dish(
    safe_pool: List[Dict[str, Any]],
    dish_zh: Optional[str],
    dish_name: Optional[str],
) -> Optional[Dict[str, Any]]:
    if dish_zh:
        for item in safe_pool:
            if str(item.get("dish_zh") or "").strip() == dish_zh.strip():
                return item
    if dish_name:
        low_name = dish_name.strip().lower()
        for item in safe_pool:
            if str(item.get("dish_id") or "").strip().lower() == low_name:
                return item
        for item in safe_pool:
            cand = str(item.get("dish_id") or "").strip().lower()
            if cand and (low_name in cand or cand in low_name):
                return item
    return None


def _build_unique_four_options(correct_ans: str, candidates: List[str], fallback_prefix: str) -> List[str]:
    clean_correct = str(correct_ans).strip()
    distractors: List[str] = []
    for cand in candidates:
        c = str(cand or "").strip()
        if c and c != clean_correct and c not in distractors:
            distractors.append(c)
        if len(distractors) >= 6:
            break
    random.shuffle(distractors)
    options = [clean_correct, *distractors[:3]]
    idx = 1
    while len(options) < 4:
        filler = f"{fallback_prefix} {idx}"
        if filler != clean_correct and filler not in options:
            options.append(filler)
        idx += 1
    random.shuffle(options)
    return options[:4]


def _make_char_question(
    q_id: int,
    ch: str,
    record: Optional[Dict[str, Any]],
    hanzi_pool: List[Dict[str, Any]],
    level: str,
    show_pinyin: bool,
    angle: int,
) -> Optional[Dict[str, Any]]:
    """Membuat 1 soal pilihan ganda 4 opsi tentang karakter CJK dari hanzi_strokes."""
    from backend.api.studio import _parse_int, _short_definition

    pinyin_val = str((record or {}).get("pinyin") or "").strip()
    raw_def = (record or {}).get("definition") or (record or {}).get("meaning_id") or ""
    short_def = _short_definition(raw_def, max_len=75)
    radical = str((record or {}).get("radical") or "").strip()
    stroke_count = _parse_int((record or {}).get("stroke_count"))
    if not stroke_count and record:
        stroke_summary = str(record.get("stroke_order_summary") or record.get("stroke_order") or "")
        if stroke_summary:
            stroke_count = len(_split_stroke_steps(stroke_summary))

    char_label = f"{ch} ({pinyin_val})" if show_pinyin and pinyin_val else ch

    # Susun urutan sudut pertanyaan yang tersedia untuk karakter ini
    available_angles: List[str] = []
    if short_def:
        available_angles.append("meaning")
    if stroke_count and stroke_count > 0:
        available_angles.append("strokes")
    if radical:
        available_angles.append("radical")

    if not available_angles:
        return None

    chosen = available_angles[angle % len(available_angles)]

    if chosen == "meaning":
        pool_defs = [
            _short_definition(r.get("definition") or r.get("meaning_id") or "", max_len=75)
            for r in hanzi_pool
            if str(r.get("character") or "").strip() != ch
        ]
        options = _build_unique_four_options(short_def, pool_defs, "Makna karakter")
        return {
            "id": q_id,
            "question_type": "hanzi_to_def",
            "prompt": f"Apa arti atau makna karakter {char_label}?",
            "hanzi": ch,
            "pinyin": pinyin_val,
            "level": level,
            "part_of_speech": "Karakter Hanzi",
            "definition": short_def,
            "options": options,
            "correct_answer": short_def,
            "hint": f"Radikal: {radical or '-'} · {stroke_count or '-'} goresan",
        }

    if chosen == "strokes":
        assert stroke_count is not None
        correct_str = f"{stroke_count} goresan"
        deltas = [-3, -2, -1, 1, 2, 3, 4]
        stroke_cands = [
            f"{stroke_count + d} goresan"
            for d in deltas
            if stroke_count + d >= 1
        ]
        options = _build_unique_four_options(correct_str, stroke_cands, "Jumlah goresan")
        return {
            "id": q_id,
            "question_type": "hanzi_to_def",
            "prompt": f"Berapa jumlah goresan karakter {char_label}?",
            "hanzi": ch,
            "pinyin": pinyin_val,
            "level": level,
            "part_of_speech": "Goresan Hanzi",
            "definition": short_def or correct_str,
            "options": options,
            "correct_answer": correct_str,
            "hint": f"Radikal utama: {radical or '-'}",
        }

    # chosen == "radical"
    pool_rads = [
        str(r.get("radical") or "").strip()
        for r in hanzi_pool
        if str(r.get("character") or "").strip() != ch
    ]
    options = _build_unique_four_options(radical, pool_rads, "Radikal")
    return {
        "id": q_id,
        "question_type": "hanzi_to_def",
        "prompt": f"Apa radikal utama dari karakter {char_label}?",
        "hanzi": ch,
        "pinyin": pinyin_val,
        "level": level,
        "part_of_speech": "Radikal Hanzi",
        "definition": short_def or f"Radikal {radical}",
        "options": options,
        "correct_answer": radical,
        "hint": f"Total goresan: {stroke_count or '-'}",
    }


def _run_contextual_hsk_chain(
    clean_message: str,
    show_pinyin: bool,
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai kuis HSK bertema kuliner dan/atau karakter CJK sesi aktif."""
    from backend.api.studio import (
        _fetch_hsk_pool,
        _load_table_with_schema,
        _normalize_culinary_row,
        _passes_hard_culinary_restrictions,
        _short_definition,
    )

    low = clean_message.lower()
    hsk_slots = _extract_hsk_slots(clean_message, show_pinyin=show_pinyin, default_level="2", min_count=3, max_count=10)
    level = hsk_slots["level"]
    q_count = hsk_slots["question_count"]
    mode = hsk_slots["mode"]
    effective_pinyin = hsk_slots["show_pinyin"]

    cul_slots = _extract_culinary_slots(clean_message)
    msg_taste = cul_slots["taste"]
    msg_restrictions = cul_slots["restrictions"]
    dish_topic = cul_slots["dish_topic"]
    topic_label = cul_slots["topic_label"]
    restrictions = list(msg_restrictions)
    if use_session_context and session_ctx:
        for r in session_ctx.last_restrictions:
            if r not in restrictions:
                restrictions.append(r)

    taste = msg_taste
    if taste == "any" and use_session_context and session_ctx and session_ctx.last_taste:
        if "not_spicy" not in restrictions or session_ctx.last_taste != "pedas":
            taste = session_ctx.last_taste

    raw_rows, available_cols = load_table_rows("culinary", limit=5000)
    actual_cols = sorted(available_cols)
    normalized = [_normalize_culinary_row(r, actual_cols, compute_pinyin=False) for r in raw_rows]
    safe_pool = [item for item in normalized if _passes_hard_culinary_restrictions(item, restrictions)]

    if taste != "any":
        taste_matches = [item for item in safe_pool if taste in item["_blob"]]
        working_pool = taste_matches if taste_matches else safe_pool
    else:
        working_pool = safe_pool

    topic_pool: List[Dict[str, Any]] = []
    if dish_topic:
        topic_pool = _filter_culinary_by_topic(working_pool, dish_topic)
        if not topic_pool and taste != "any":
            topic_pool = _filter_culinary_by_topic(safe_pool, dish_topic)
        if topic_pool:
            # Urutkan ringan: utamakan hidangan cepat bila sama-sama cocok topik
            working_pool = topic_pool

    focused_dish: Optional[Dict[str, Any]] = None
    target_cjk_chars: List[str] = extract_unique_cjk_chars(clean_message)
    if use_session_context and session_ctx:
        focused_dish = _find_focused_dish(
            safe_pool=safe_pool,
            dish_zh=session_ctx.last_dish_zh,
            dish_name=session_ctx.last_dish_name,
        )
        if focused_dish and focused_dish.get("dish_zh"):
            target_cjk_chars = extract_unique_cjk_chars(str(focused_dish["dish_zh"]))
        elif not target_cjk_chars and session_ctx.last_cjk_chars:
            target_cjk_chars = list(session_ctx.last_cjk_chars)

    dish_names_all = [item["dish_id"] for item in (topic_pool if topic_pool else safe_pool) if item.get("dish_id")]
    if len(dish_names_all) < 6:
        dish_names_all = list(dict.fromkeys([*dish_names_all, *(item["dish_id"] for item in safe_pool if item.get("dish_id"))]))
    questions: List[Dict[str, Any]] = []
    used_prompts: set[str] = set()
    used_dish_hanzi: set[str] = set()
    topic_question_count = 0
    supplemented_count = 0

    # Prioritas 1 & 2: Jika ada hidangan fokus dan/atau karakter CJK dari konteks sesi
    if focused_dish or target_cjk_chars:
        if focused_dish:
            hz = str(focused_dish.get("dish_zh") or "").strip()
            name_id = str(focused_dish.get("dish_id") or "").strip()
            pinyin_val = str(focused_dish.get("pinyin") or "").strip() or to_pinyin(hz)
            if hz and name_id:
                used_dish_hanzi.add(hz)
                prompt = (
                    f"Apa arti dari hidangan {hz} ({pinyin_val})?"
                    if effective_pinyin and pinyin_val
                    else f"Apa arti dari hidangan {hz}?"
                )
                used_prompts.add(prompt)
                questions.append(
                    {
                        "id": len(questions) + 1,
                        "question_type": "hanzi_to_def",
                        "prompt": prompt,
                        "hanzi": hz,
                        "pinyin": pinyin_val,
                        "level": level,
                        "part_of_speech": "Kuliner",
                        "definition": name_id,
                        "options": _build_unique_four_options(
                            name_id,
                            [d for d in dish_names_all if d != name_id],
                            "Menu Tiongkok",
                        ),
                        "correct_answer": name_id,
                        "hint": f"Profil rasa: {focused_dish.get('flavor_profile') or '-'}",
                    }
                )

        if target_cjk_chars and len(questions) < q_count:
            char_records = query_hanzi_records(
                query="".join(target_cjk_chars[:8]),
                limit=max(len(target_cjk_chars), 8),
            )
            record_map = {
                str(r.get("character") or "").strip(): r
                for r in char_records
                if str(r.get("character") or "").strip()
            }
            _, hanzi_pool, _ = _load_table_with_schema("hanzi_strokes", limit=120)

            for angle in range(3):
                if len(questions) >= q_count:
                    break
                for ch in target_cjk_chars:
                    if len(questions) >= q_count:
                        break
                    q_item = _make_char_question(
                        q_id=len(questions) + 1,
                        ch=ch,
                        record=record_map.get(ch),
                        hanzi_pool=hanzi_pool,
                        level=level,
                        show_pinyin=effective_pinyin,
                        angle=angle,
                    )
                    if q_item and q_item["prompt"] not in used_prompts:
                        used_prompts.add(q_item["prompt"])
                        questions.append(q_item)

    # Prioritas 3: Lengkapi dari hidangan kuliner yang cocok topik terlebih dahulu
    def _append_dish_questions(source_pool: Sequence[Dict[str, Any]], *, is_topic: bool) -> None:
        nonlocal topic_question_count, supplemented_count
        for dish in source_pool:
            if len(questions) >= q_count:
                break
            hz = str(dish.get("dish_zh") or "").strip()
            name_id = str(dish.get("dish_id") or "").strip()
            if not hz or not name_id or hz in used_dish_hanzi:
                continue
            used_dish_hanzi.add(hz)
            pinyin_val = str(dish.get("pinyin") or "").strip() or to_pinyin(hz)
            prompt = (
                f"Apa nama hidangan untuk {hz} ({pinyin_val})?"
                if effective_pinyin and pinyin_val
                else f"Apa nama hidangan untuk karakter {hz}?"
            )
            if prompt in used_prompts:
                continue
            used_prompts.add(prompt)
            questions.append(
                {
                    "id": len(questions) + 1,
                    "question_type": "hanzi_to_def",
                    "prompt": prompt,
                    "hanzi": hz,
                    "pinyin": pinyin_val,
                    "level": level,
                    "part_of_speech": f"Kuliner ({topic_label})" if (is_topic and topic_label) else "Kuliner",
                    "definition": name_id,
                    "options": _build_unique_four_options(
                        name_id,
                        [d for d in dish_names_all if d != name_id],
                        "Menu Tiongkok",
                    ),
                    "correct_answer": name_id,
                    "hint": f"Profil rasa: {dish.get('flavor_profile') or '-'}",
                }
            )
            if is_topic:
                topic_question_count += 1
            else:
                supplemented_count += 1

    if dish_topic and topic_pool:
        _append_dish_questions(topic_pool, is_topic=True)
        if len(questions) < q_count:
            light_fallback = [
                d for d in safe_pool
                if str(d.get("time_category") or "") in {"kilat (≤15 mnt)", "cepat (≤30 mnt)"}
            ]
            other_fallback = [d for d in safe_pool if d not in light_fallback]
            _append_dish_questions([*light_fallback, *other_fallback], is_topic=False)
    elif dish_topic and not topic_pool:
        light_fallback = [
            d for d in safe_pool
            if str(d.get("time_category") or "") in {"kilat (≤15 mnt)", "cepat (≤30 mnt)"}
        ]
        other_fallback = [d for d in safe_pool if d not in light_fallback]
        _append_dish_questions([*light_fallback, *other_fallback], is_topic=False)
    else:
        _append_dish_questions(working_pool, is_topic=False)

    # Fallback akhir ke hsk_vocab hanya bila seluruh sumber kontekstual belum mencukupi q_count
    if len(questions) < q_count:
        vocab_pool, _ = _fetch_hsk_pool(
            norm_level=level,
            pos_arg=None,
            limit=max(20, q_count * 3),
        )
        for v in vocab_pool:
            if len(questions) >= q_count:
                break
            hz = v["hanzi"]
            short_def = _short_definition(v["definition"])
            if not hz or not short_def or hz in used_dish_hanzi:
                continue
            used_dish_hanzi.add(hz)
            prompt = (
                f"Apa arti dari {hz} ({v['pinyin']})?"
                if effective_pinyin and v["pinyin"]
                else f"Apa arti dari karakter {hz}?"
            )
            if prompt in used_prompts:
                continue
            used_prompts.add(prompt)
            distractors = [
                _short_definition(d["definition"])
                for d in vocab_pool
                if d["hanzi"] != hz and _short_definition(d["definition"]) != short_def
            ]
            questions.append(
                {
                    "id": len(questions) + 1,
                    "question_type": "hanzi_to_def",
                    "prompt": prompt,
                    "hanzi": hz,
                    "pinyin": v["pinyin"],
                    "level": v["level"],
                    "part_of_speech": v["part_of_speech"],
                    "definition": short_def,
                    "options": _build_unique_four_options(
                        short_def,
                        distractors,
                        f"Kosakata HSK {level}",
                    ),
                    "correct_answer": short_def,
                    "hint": f"Kelas kata: {v['part_of_speech'] or '-'}",
                }
            )

    session_payload = {
        "session_meta": {
            "level": level,
            "mode": mode,
            "show_pinyin": effective_pinyin,
            "time_limit_seconds": q_count * 30 if mode == "ujian" else None,
            "source_row_count": len(working_pool),
        },
        "questions": questions,
    }

    restr_text = f" (pantangan terkunci: {', '.join(restrictions)})" if restrictions else ""
    if focused_dish:
        reply = (
            f"Sesi kuis {len(questions)} soal tentang **{focused_dish['dish_id']}** "
            f"({focused_dish['dish_zh']}) dan karakter penyusunnya sudah siap{restr_text}. "
            "Klik tombol di bawah untuk langsung memulai."
        )
    elif target_cjk_chars and not any(k in low for k in ("kuliner", "makanan", "menu")):
        chars_joined = "".join(target_cjk_chars[:6])
        reply = (
            f"Sesi kuis {len(questions)} soal tentang karakter **{chars_joined}** sudah siap. "
            "Klik tombol di bawah untuk langsung memulai."
        )
    else:
        sample_dishes = ", ".join(
            f"{q['hanzi']} ({q['definition']})" for q in questions[:3]
        )
        if dish_topic and topic_label:
            if topic_pool and supplemented_count == 0:
                reply = (
                    f"Saya sudah menyiapkan {len(questions)} soal kuis HSK {level} bertema kuliner **{topic_label}**"
                    f"{' ' + taste if taste != 'any' else ''}{restr_text}. "
                    f"Contoh kosakata di dalamnya: {sample_dishes}. "
                    "Klik tombol di bawah untuk langsung memainkannya di HSK Quiz & Ujian."
                )
            elif topic_pool and supplemented_count > 0:
                reply = (
                    f"Saya menyiapkan {len(questions)} soal kuis HSK {level} dengan prioritas **{topic_label}**"
                    f"{restr_text} ({topic_question_count} soal {topic_label}, dan {supplemented_count} soal dilengkapi dari hidangan ringan/terkait karena variasi yang lolos filter terbatas). "
                    f"Contoh kosakata: {sample_dishes}. Klik tombol di bawah untuk langsung memainkannya di HSK Quiz & Ujian."
                )
            else:
                reply = (
                    f"Variasi hidangan **{topic_label}** yang lolos seluruh filter saat ini belum ditemukan di dataset{restr_text}, "
                    f"sehingga {len(questions)} soal kuis HSK {level} ini dilengkapi dari hidangan ringan/terkait. "
                    f"Contoh kosakata: {sample_dishes}. Klik tombol di bawah untuk langsung memainkannya di HSK Quiz & Ujian."
                )
        else:
            reply = (
                f"Saya sudah menyiapkan {len(questions)} soal kuis HSK {level} bertema kuliner"
                f"{' ' + taste if taste != 'any' else ''}{restr_text}. "
                f"Contoh kosakata di dalamnya: {sample_dishes}. "
                "Klik tombol di bawah untuk langsung memainkannya di HSK Quiz & Ujian."
            )

    handoff = AssistantActionHandoff(
        type="launch_hsk_quiz",
        target_tab="hsk",
        label="Mulai Kuis Ini di HSK Arena",
        payload=session_payload,
    )
    return reply, handoff


_DRAMA_GENRE_ID_LABELS: Dict[str, str] = {
    "Romance": "romantis",
    "Comedy": "komedi",
    "Action": "aksi",
    "Horror": "horor",
    "Fantasy": "fantasi",
    "Historical": "sejarah",
    "Mystery": "misteri",
    "Thriller": "thriller",
    "Sci-Fi": "sci-fi",
    "Wuxia": "wuxia",
    "Melodrama": "melodrama",
}


def _run_drama_hsk_quiz_chain(
    clean_message: str,
    show_pinyin: bool,
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai drama_recommender -> hsk_quiz secara deterministik dari tabel `dramas`."""
    hsk_slots = _extract_hsk_slots(
        clean_message,
        show_pinyin=show_pinyin,
        default_level="2",
        min_count=3,
        max_count=10,
    )
    level = hsk_slots["level"]
    mode = hsk_slots["mode"]
    q_count = hsk_slots["question_count"]
    effective_pinyin = hsk_slots["show_pinyin"]

    drama_slots = _extract_drama_slots(clean_message)
    selected_genres: List[str] = list(drama_slots["genres"])
    is_realtime = bool(drama_slots["is_realtime_request"])
    requested_month = drama_slots["requested_month"]
    min_year = drama_slots["min_year"]

    # Hindari filter keras time_budget="movie" (hanya 1 film Romance di katalog) dan query teks Indonesia.
    year_filter = min_year if (min_year is not None and not is_realtime and requested_month is None) else None
    query_res = query_dramas(
        query="",
        genres=selected_genres or None,
        avoid_genres=drama_slots["avoid_genres"],
        region=drama_slots["region"],
        min_year=year_filter,
        min_rating=drama_slots["min_rating"],
        min_votes=drama_slots["min_votes"] or 500,
        time_budget="any",
        sort_by="rating",
        limit=max(20, q_count * 4),
        relax_filters=True,
    )
    distractor_res = query_dramas(
        query="",
        sort_by="rating",
        limit=40,
        relax_filters=True,
    )

    candidate_records = list(query_res.get("records") or [])
    distractor_records = list(distractor_res.get("records") or [])
    all_titles: List[str] = []
    seen_titles: set[str] = set()
    for row in [*candidate_records, *distractor_records]:
        t_en = str(row.get("title_en") or row.get("title") or "").strip()
        if t_en and t_en not in seen_titles:
            seen_titles.add(t_en)
            all_titles.append(t_en)

    questions: List[Dict[str, Any]] = []
    used_zh: set[str] = set()
    used_en: set[str] = set()
    years_by_hanzi: Dict[str, str] = {}

    for item in [*candidate_records, *distractor_records]:
        if len(questions) >= q_count:
            break
        title_zh = str(item.get("title_zh") or item.get("title_native") or "").strip()
        title_en = str(item.get("title_en") or item.get("title") or "").strip()
        if not title_zh or not title_en or not _CJK_PHRASE_RE.search(title_zh):
            continue
        if title_zh in used_zh or title_en in used_en:
            continue
        used_zh.add(title_zh)
        used_en.add(title_en)

        pinyin_val = to_pinyin(title_zh)
        year_str = str(item.get("year") or "-")
        rating_str = str(item.get("rating") or "-")
        genre_str = str(item.get("genre") or "-")
        primary_genre = genre_str.split(",")[0].strip() if genre_str != "-" else ""
        years_by_hanzi[title_zh] = year_str

        prompt = (
            f"Apa judul internasional dari tontonan {title_zh} ({pinyin_val})?"
            if (effective_pinyin and pinyin_val)
            else f"Apa judul internasional dari tontonan Mandarin {title_zh}?"
        )
        questions.append(
            {
                "id": len(questions) + 1,
                "question_type": "hanzi_to_def",
                "prompt": prompt,
                "hanzi": title_zh,
                "pinyin": pinyin_val,
                "level": level,
                "part_of_speech": f"Tontonan ({primary_genre})" if primary_genre else "Tontonan",
                "definition": title_en,
                "options": _build_unique_four_options(
                    title_en,
                    [t for t in all_titles if t != title_en],
                    "Judul Tontonan",
                ),
                "correct_answer": title_en,
                "hint": f"Tahun {year_str} • Rating {rating_str} • Genre: {genre_str}",
            }
        )

    session_payload = {
        "session_meta": {
            "level": level,
            "mode": mode,
            "show_pinyin": effective_pinyin,
            "time_limit_seconds": q_count * 30 if mode == "ujian" else None,
            "source_row_count": len(candidate_records),
        },
        "questions": questions,
    }

    genre_desc = (
        " & ".join(_DRAMA_GENRE_ID_LABELS.get(g, g.lower()) for g in selected_genres)
        if selected_genres
        else "Tiongkok"
    )
    sample_titles = ", ".join(
        f"{q['definition']} ({q['hanzi']}, {years_by_hanzi.get(q['hanzi'], '-')})"
        for q in questions[:3]
    )
    relaxed_steps_joined = " ".join(query_res.get("relaxed_steps") or []).lower()

    if is_realtime:
        period_label = drama_slots["temporal_period_label"] or "saat ini di pasaran"
        reply = (
            f"Katalog lokal HanTong AI tidak mencakup rilis real-time {period_label}, "
            f"sehingga saya menyusun {len(questions)} soal kuis dari tontonan {genre_desc} "
            f"rating tertinggi yang tersedia di katalog: {sample_titles}. "
            "Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )
    elif min_year is not None and "min_year" in relaxed_steps_joined:
        reply = (
            f"Jumlah tontonan {genre_desc} sejak tahun {min_year} belum mencukupi di katalog lokal, "
            f"sehingga saya menyusun {len(questions)} soal kuis dari tontonan {genre_desc} "
            f"rating tertinggi yang tersedia: {sample_titles}. "
            "Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )
    else:
        reply = (
            f"Saya sudah menyiapkan {len(questions)} soal kuis HSK {level} bertema tontonan {genre_desc}. "
            f"Contoh judul di dalamnya: {sample_titles}. "
            "Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )

    handoff = AssistantActionHandoff(
        type="launch_hsk_quiz",
        target_tab="hsk",
        label="Mulai Kuis Ini di HSK Arena",
        payload=session_payload,
    )
    return reply, handoff


def _run_shopping_hsk_quiz_chain(
    clean_message: str,
    show_pinyin: bool,
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai shopping_assistant -> hsk_quiz secara deterministik dari tabel `products`."""
    hsk_slots = _extract_hsk_slots(
        clean_message,
        show_pinyin=show_pinyin,
        default_level="2",
        min_count=3,
        max_count=10,
    )
    level = hsk_slots["level"]
    mode = hsk_slots["mode"]
    q_count = hsk_slots["question_count"]
    effective_pinyin = hsk_slots["show_pinyin"]

    _, max_budget, _, category, keyword = _extract_shopping_params(
        clean_message,
        default_mode="budget_bundle",
    )
    has_explicit_budget = bool(
        re.search(
            r"(?:¥|cny|rmb|yuan|budget|anggaran|di\s+bawah|kurang\s+dari|maks(?:imal)?|<=?)",
            clean_message,
            re.IGNORECASE,
        )
    )
    not_in_catalog_term = check_not_in_catalog(keyword)

    raw_rows, available_cols = load_product_rows()
    actual_cols = sorted(available_cols)
    dedup_products: List[Dict[str, Any]] = []
    seen_zh: set[str] = set()
    for raw in raw_rows:
        norm = normalize_product_row(raw, actual_cols)
        if not norm:
            continue
        prod_zh = str(norm.get("product_zh") or norm.get("product_name_zh") or "").strip()
        prod_id = str(norm.get("product_name_id") or norm.get("name") or "").strip()
        if not prod_zh or not prod_id or not _CJK_PHRASE_RE.search(prod_zh):
            continue
        if prod_zh in seen_zh:
            continue
        seen_zh.add(prod_zh)
        dedup_products.append(norm)

    def _matches_kw(item: Dict[str, Any], kw: str) -> bool:
        kw_low = kw.strip().lower()
        if not kw_low:
            return True
        hay = " ".join(
            str(item.get(k) or "").lower()
            for k in ("product_zh", "product_name_id", "name", "category")
        )
        if kw_low in hay:
            return True
        for triggers, targets in STUDIO_KEYWORD_ALIASES.items():
            if kw_low in triggers and any(t.lower() in hay for t in targets):
                return True
        return False

    filtered: List[Dict[str, Any]] = list(dedup_products)
    if category:
        cat_low = category.strip().lower()
        cat_matches = [p for p in filtered if str(p.get("category") or "").strip().lower() == cat_low]
        if cat_matches:
            filtered = cat_matches
    if keyword and not not_in_catalog_term:
        kw_matches = [p for p in filtered if _matches_kw(p, keyword)]
        if kw_matches:
            filtered = kw_matches
    if has_explicit_budget:
        budget_matches = [p for p in filtered if (p.get("price") or 0.0) <= max_budget]
        if budget_matches:
            filtered = budget_matches

    all_product_names: List[str] = []
    seen_names: set[str] = set()
    for p in dedup_products:
        pname = str(p.get("product_name_id") or p.get("name") or "").strip()
        if pname and pname not in seen_names:
            seen_names.add(pname)
            all_product_names.append(pname)

    supplemented_count = 0
    filtered_zh_set = {str(p.get("product_zh") or "").strip() for p in filtered}
    ordered_pool = [
        *filtered,
        *[p for p in dedup_products if str(p.get("product_zh") or "").strip() not in filtered_zh_set],
    ]

    questions: List[Dict[str, Any]] = []
    used_zh: set[str] = set()
    for item in ordered_pool:
        if len(questions) >= q_count:
            break
        prod_zh = str(item.get("product_zh") or item.get("product_name_zh") or "").strip()
        prod_id = str(item.get("product_name_id") or item.get("name") or "").strip()
        if not prod_zh or not prod_id or prod_zh in used_zh:
            continue
        used_zh.add(prod_zh)
        if prod_zh not in filtered_zh_set:
            supplemented_count += 1

        pinyin_val = str(item.get("pinyin") or "").strip() or to_pinyin(prod_zh)
        cat_label = str(item.get("category") or "Belanja").strip()
        price_val = item.get("price")
        prompt = (
            f"Apa arti nama produk {prod_zh} ({pinyin_val})?"
            if (effective_pinyin and pinyin_val)
            else f"Apa arti nama produk Mandarin {prod_zh}?"
        )
        questions.append(
            {
                "id": len(questions) + 1,
                "question_type": "hanzi_to_def",
                "prompt": prompt,
                "hanzi": prod_zh,
                "pinyin": pinyin_val,
                "level": level,
                "part_of_speech": f"Belanja ({cat_label})",
                "definition": prod_id,
                "options": _build_unique_four_options(
                    prod_id,
                    [n for n in all_product_names if n != prod_id],
                    "Produk Belanja",
                ),
                "correct_answer": prod_id,
                "hint": f"Kategori: {cat_label} • Kisaran harga ¥{price_val if price_val is not None else '-'}",
            }
        )

    session_payload = {
        "session_meta": {
            "level": level,
            "mode": mode,
            "show_pinyin": effective_pinyin,
            "time_limit_seconds": q_count * 30 if mode == "ujian" else None,
            "source_row_count": len(dedup_products),
        },
        "questions": questions,
    }

    topic_label = f"kategori **{category}**" if category else "katalog **belanja**"
    sample_prods = ", ".join(f"{q['hanzi']} ({q['definition']})" for q in questions[:3])
    if not_in_catalog_term:
        reply = (
            f"Produk '{not_in_catalog_term}' belum tersedia di katalog lokal, sehingga saya menyusun "
            f"{len(questions)} soal kuis kosakata dari produk yang ada ({sample_prods}). "
            "Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )
    elif supplemented_count > 0:
        reply = (
            f"Saya menyiapkan {len(questions)} soal kuis kosakata produk {topic_label} "
            f"({supplemented_count} soal dilengkapi dari kategori katalog lain agar jumlah soal terpenuhi). "
            f"Contoh kosakata: {sample_prods}. Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )
    else:
        reply = (
            f"Saya sudah menyiapkan {len(questions)} soal kuis kosakata produk {topic_label}. "
            f"Contoh kosakata di dalamnya: {sample_prods}. "
            "Klik tombol di bawah untuk langsung memainkannya di HSK Arena."
        )

    handoff = AssistantActionHandoff(
        type="launch_hsk_quiz",
        target_tab="hsk",
        label="Mulai Kuis Ini di HSK Arena",
        payload=session_payload,
    )
    return reply, handoff


def _run_hanzi_chain(
    clean_message: str,
    pipeline: List[AllowedModule],
    show_pinyin: bool,
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai menuju hanzi_stroke (termasuk dari culinary_menu, sentence_translator, atau session_ctx)."""
    from backend.api.studio import (
        CulinaryDecideRequest,
        SentenceTranslateRequest,
        decide_culinary_menu,
        translate_sentence_studio,
    )

    intro_parts: List[str] = []
    hanzi_slots = _extract_hanzi_slots(clean_message)
    seed_chars = list(hanzi_slots["characters"])
    dish_zh_ctx = ""

    # Jalur filter Hanzi berbasis bahasa Indonesia (mis. "cari huruf radikal air goresan di bawah 6")
    if pipeline == ["hanzi_stroke"] and hanzi_slots["has_filters"] and not seed_chars:
        filtered_records = query_hanzi_records(
            query="",
            radical=hanzi_slots["radical"],
            min_strokes=hanzi_slots["min_strokes"],
            max_strokes=hanzi_slots["max_strokes"],
            etymology_type=hanzi_slots["etymology_type"],
            structure_type=hanzi_slots["structure_type"],
            limit=6,
        )
        matched_chars = "".join(
            str(r.get("character") or "").strip()
            for r in filtered_records
            if str(r.get("character") or "").strip()
        )
        filter_desc_parts: List[str] = []
        if hanzi_slots["radical"]:
            filter_desc_parts.append(f"radikal {hanzi_slots['radical']}")
        if hanzi_slots["min_strokes"] is not None and hanzi_slots["max_strokes"] is not None:
            if hanzi_slots["min_strokes"] == hanzi_slots["max_strokes"]:
                filter_desc_parts.append(f"{hanzi_slots['min_strokes']} goresan")
            else:
                filter_desc_parts.append(f"{hanzi_slots['min_strokes']}-{hanzi_slots['max_strokes']} goresan")
        elif hanzi_slots["max_strokes"] is not None:
            filter_desc_parts.append(f"<= {hanzi_slots['max_strokes']} goresan")
        elif hanzi_slots["min_strokes"] is not None:
            filter_desc_parts.append(f">= {hanzi_slots['min_strokes']} goresan")
        if hanzi_slots["etymology_type"]:
            filter_desc_parts.append(f"tipe {hanzi_slots['etymology_type']}")
        if hanzi_slots["structure_type"]:
            filter_desc_parts.append(f"struktur {hanzi_slots['structure_type']}")
        filter_desc = ", ".join(filter_desc_parts)

        if filtered_records:
            detail_lines = [
                f"{r.get('character')}: radikal {r.get('radical') or '-'}, {r.get('stroke_count') or '-'} goresan"
                for r in filtered_records[:6]
            ]
            reply = f"Karakter Hanzi dengan filter ({filter_desc}): " + "; ".join(detail_lines) + "."
        else:
            reply = f"Belum ditemukan karakter Hanzi yang cocok dengan filter ({filter_desc})."
        handoff = AssistantActionHandoff(
            type="open_hanzi_lab",
            target_tab="hanzi",
            label="Lihat di Hanzi Stroke",
            payload={
                "characters": matched_chars,
                "mode": "inspect",
                "radical": hanzi_slots["radical"],
                "min_strokes": hanzi_slots["min_strokes"],
                "max_strokes": hanzi_slots["max_strokes"],
                "etymology_type": hanzi_slots["etymology_type"],
                "structure_type": hanzi_slots["structure_type"],
                "filter_applied": True,
            },
        )
        return reply, handoff

    if "culinary_menu" in pipeline:
        cul_slots = _extract_culinary_slots(clean_message)
        taste = cul_slots["taste"]
        restrictions = list(cul_slots["restrictions"])
        situation = cul_slots["situation"]
        if use_session_context and session_ctx:
            for r in session_ctx.last_restrictions:
                if r not in restrictions:
                    restrictions.append(r)
            if taste == "any" and session_ctx.last_taste:
                taste = session_ctx.last_taste
        culinary_res = decide_culinary_menu(
            CulinaryDecideRequest(
                situation=situation,  # type: ignore[arg-type]
                taste=taste,  # type: ignore[arg-type]
                restrictions=restrictions,  # type: ignore[arg-type]
                main_ingredient=cul_slots["main_ingredient"],
            ),
            _current_user={"id": "assistant"},
        )
        primary = culinary_res.get("primary_dish")
        if cul_slots["dish_topic"] and not cul_slots["main_ingredient"]:
            from backend.api.studio import _normalize_culinary_row, _passes_hard_culinary_restrictions

            raw_rows, available_cols = load_table_rows("culinary", limit=5000)
            actual_cols = sorted(available_cols)
            norm_pool = [
                _normalize_culinary_row(r, actual_cols, compute_pinyin=True)
                for r in raw_rows
            ]
            safe_pool = [item for item in norm_pool if _passes_hard_culinary_restrictions(item, restrictions)]
            topic_matches = _filter_culinary_by_topic(safe_pool, cul_slots["dish_topic"])
            if topic_matches:
                primary = topic_matches[0]
        if primary:
            dish_zh = primary.get("dish_zh") or ""
            dish_id = primary.get("dish_id") or ""
            dish_zh_ctx = str(dish_zh)
            intro_parts.append(
                f"Rekomendasi menu yang cocok: **{dish_id}** ({dish_zh})."
            )
            if not seed_chars and dish_zh:
                seed_chars = extract_unique_cjk_chars(dish_zh)

    if "sentence_translator" in pipeline:
        analyzed = analyze_translation_intent(clean_message)
        text_for_translator = str(analyzed.get("target_utterance") or clean_message).strip()
        audience_val = str(analyzed.get("audience") or "umum")
        direction_val = str(analyzed.get("direction") or "auto")
        if seed_chars and not extract_unique_cjk_chars(text_for_translator) and dish_zh_ctx:
            text_for_translator = f"{text_for_translator} ({dish_zh_ctx})".strip()
        trans_res = translate_sentence_studio(
            SentenceTranslateRequest(
                text=text_for_translator,
                direction=direction_val,  # type: ignore[arg-type]
                audience=audience_val,  # type: ignore[arg-type]
                show_pinyin=show_pinyin,
            ),
            _current_user={"id": "assistant"},
        )
        translated = trans_res.get("translated_text") or ""
        if translated:
            intro_parts.append(f"Terjemahan: **{translated}**.")
            if not seed_chars:
                seed_chars = extract_unique_cjk_chars(translated)

    if not seed_chars and use_session_context and session_ctx:
        if session_ctx.last_dish_zh:
            seed_chars = extract_unique_cjk_chars(session_ctx.last_dish_zh)
        elif session_ctx.last_cjk_chars:
            seed_chars = list(session_ctx.last_cjk_chars)

    if not seed_chars:
        seed_chars = ["麻", "婆", "豆", "腐"]

    target_chars = "".join(seed_chars[:6])
    records = query_hanzi_records(query=target_chars, limit=len(seed_chars[:6]))
    if records:
        detail_lines = [
            f"{r.get('character')}: radikal {r.get('radical') or '-'}, {r.get('stroke_count') or '-'} goresan"
            for r in records[:4]
        ]
        hanzi_summary = "Ringkasan bedah karakter: " + "; ".join(detail_lines) + "."
    else:
        hanzi_summary = f"Karakter **{target_chars}** siap dibedah di Hanzi Stroke."

    is_compare = any(k in clean_message.lower() for k in ("banding", "mirip", "bedakan")) and len(target_chars) >= 2
    reply = " ".join([*intro_parts, hanzi_summary]).strip()
    handoff = AssistantActionHandoff(
        type="open_hanzi_lab",
        target_tab="hanzi",
        label="Bedah di Hanzi Stroke",
        payload={
            "characters": target_chars,
            "mode": "compare" if is_compare else "inspect",
        },
    )
    return reply, handoff


_SHOPPING_EXTRACTION_CATEGORIES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Electronics", ("elektronik", "electronics", "gadget", "komputer", "audio")),
    ("Fashion", ("fashion", "fesyen", "pakaian")),
    ("Home", ("rumah tangga", "peralatan rumah", "dapur")),
    ("Beauty", ("kecantikan", "beauty", "skincare", "kosmetik", "makeup")),
    ("Sports", ("olahraga", "sports", "fitness")),
    ("Stationery", ("alat tulis", "stationery")),
    ("Toys", ("mainan", "toys", "hobi")),
    ("Pet Supplies", ("hewan peliharaan", "pet supplies", "kucing", "anjing")),
    ("Automotive", ("otomotif", "automotive", "aksesori mobil", "mobil")),
)

_SHOPPING_EXTRACTION_KEYWORDS: Tuple[str, ...] = (
    "termos", "thermos", "earbud", "earbuds", "headset", "headphone",
    "powerbank", "power bank", "charger", "kabel", "casing", "mouse",
    "keyboard", "skincare", "tas", "topi", "kaos", "kaus", "dompet",
    "stand", "holder", "kuas", "jepit", "gelas", "cangkir", "mug",
    "kotak", "lampu", "botol", "tumbler", "pulpen", "pena", "buku",
    "notebook", "matras", "yoga", "mainan", "balok", "kalung",
)


_SHOPPING_COMMAND_STOPWORDS = frozenset({
    "carikan", "cari", "rekomendasikan", "rekomendasi", "pilihkan", "pilih",
    "tolong", "beli", "belikan", "mau", "ingin", "butuh", "saya", "aku", "kami",
    "buatkan", "buatin", "kuis", "quiz", "soal", "ujian", "latihan", "kosakata",
    "vocab", "hsk", "belanja", "shopping", "tentang", "mengenai", "berdasarkan", "top",
    "produk", "barang", "item", "paket", "bundling", "bundle", "kombinasi",
    "hemat", "terbaik", "teruji", "aman", "bagus", "murah", "termurah", "diskon",
    "dengan", "yang", "untuk", "di", "ke", "dari", "dan", "atau", "bawah", "atas",
    "kurang", "lebih", "maksimal", "maks", "budget", "anggaran", "harga",
    "yuan", "cny", "rmb", "kuai", "rp", "rupiah", "paling", "satu", "buat",
    "siapkan", "tanya", "menanyakan", "stok", "stock", "ready", "ke", "penjual",
    "lalu", "kemudian", "kalimat", "mandarin", "sekitar", "kira",
})


def _extract_shopping_params(
    clean_message: str,
    *,
    default_mode: Literal["single_best", "budget_bundle"] = "budget_bundle",
) -> Tuple[
    Literal["single_best", "budget_bundle"],
    float,
    Literal["safe_trusted", "max_savings"],
    Optional[str],
    Optional[str],
]:
    """Mengekstrak parameter belanja (mode, max_budget, priority, category, keyword) dari pesan user."""
    low = clean_message.lower()
    budget_match = re.search(
        r"(?:¥|cny|rmb|budget|anggaran|di\s+bawah|kurang\s+dari|maks(?:imal)?|<=?)\s*(\d{2,5})"
        r"|(\d{2,5})\s*(?:yuan|cny|rmb|kuai)",
        clean_message,
        re.IGNORECASE,
    )
    if budget_match:
        max_budget = float(budget_match.group(1) or budget_match.group(2))
    else:
        fallback_num = re.search(r"(\d{2,5})", clean_message)
        max_budget = float(fallback_num.group(1)) if fallback_num else 150.0
    if any(k in low for k in ("lebih murah", "turun", "hemat")) and not budget_match:
        max_budget = min(max_budget, 100.0)

    if any(k in low for k in ("paket", "bundling", "bundle", "kombinasi")):
        mode: Literal["single_best", "budget_bundle"] = "budget_bundle"
    elif any(k in low for k in ("1 ", "satu", "terbaik")) or default_mode == "single_best":
        mode = "single_best"
    else:
        mode = "budget_bundle"

    priority: Literal["safe_trusted", "max_savings"] = (
        "max_savings"
        if any(k in low for k in ("hemat", "murah", "diskon"))
        else "safe_trusted"
    )

    category: Optional[str] = None
    matched_cat_aliases: Tuple[str, ...] = ()
    for canon_cat, aliases in _SHOPPING_EXTRACTION_CATEGORIES:
        if any(re.search(rf"\b{re.escape(alias)}\b", low) for alias in aliases):
            category = canon_cat
            matched_cat_aliases = aliases
            break

    # 1) Cek NOT_IN_CATALOG terlebih dahulu agar "tas ransel"/"backpack" tidak terpotong menjadi "tas"
    keyword: Optional[str] = check_not_in_catalog(clean_message)

    # 2) Cek daftar kata kunci produk yang dikenal (terpanjang dulu)
    if not keyword:
        for kw in sorted(_SHOPPING_EXTRACTION_KEYWORDS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(kw)}\b", low):
                keyword = kw
                break

    # 3) Fallback kupas kata perintah/budget/kategori agar produk baru tetap terbaca jujur oleh backend
    if not keyword:
        stripped = re.split(r"\b(?:lalu|kemudian|sambil)\b", clean_message, maxsplit=1, flags=re.IGNORECASE)[0]
        stripped_low = stripped.lower()
        for alias in matched_cat_aliases:
            stripped_low = re.sub(rf"\b{re.escape(alias)}\b", " ", stripped_low)
        stripped_low = re.sub(r"[¥$€]?\s*\d+(?:[.,]\d+)?", " ", stripped_low)
        core_tokens = [
            tok
            for tok in re.findall(r"[a-zA-Z0-9\-\u4e00-\u9fff]+", stripped_low)
            if tok not in _SHOPPING_COMMAND_STOPWORDS
            and (len(tok) >= 3 or bool(re.search(r"[\u4e00-\u9fff]", tok)))
        ]
        if 1 <= len(core_tokens) <= 3:
            keyword = " ".join(core_tokens)

    return mode, max_budget, priority, category, keyword


def _run_shopping_translator_chain(
    clean_message: str,
    show_pinyin: bool,
    current_user: Dict[str, Any],
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai shopping_assistant -> sentence_translator untuk rekomendasi produk & frasa Mandarinnya."""
    from backend.api.studio import (
        SentenceTranslateRequest,
        ShoppingAdviseRequest,
        advise_shopping,
        translate_sentence_studio,
    )

    low = clean_message.lower()
    mode, max_budget, priority, category, keyword = _extract_shopping_params(
        clean_message,
        default_mode="single_best",
    )

    shop_res = advise_shopping(
        ShoppingAdviseRequest(
            mode=mode,
            category=category,
            keyword=keyword,
            max_budget=max_budget,
            priority=priority,
        ),
        _current_user=current_user,
    )
    items = shop_res.get("items") or []
    winner = shop_res.get("winner") or (items[0] if items else None)

    audience: Literal["teman", "dosen_atasan", "umum"] = (
        "dosen_atasan"
        if any(k in low for k in ("dosen", "atasan", "resmi", "sopan"))
        else ("teman" if "teman" in low else "umum")
    )

    if winner:
        prod_name = str(winner.get("name") or "").strip()
        prod_zh = str(winner.get("product_zh") or "").strip()
        prod_label = f"{prod_name} ({prod_zh})" if prod_name and prod_zh else (prod_zh or prod_name)
        if any(k in low for k in ("tawar", "nawar", "lebih murah", "diskon", "nego")):
            text_to_translate = f"Permisi, apakah harga {prod_label} bisa lebih murah sedikit?"
        elif any(k in low for k in ("stok", "stock", "ready", "tersedia")):
            text_to_translate = f"Permisi, apakah produk {prod_label} ini masih ada stok?"
        elif any(k in low for k in ("harga", "berapa")):
            text_to_translate = f"Permisi, berapa harga produk {prod_label} ini?"
        else:
            text_to_translate = f"Permisi, apakah {prod_label} ini masih ada stok dan berapa harganya?"
    else:
        text_to_translate = clean_message

    trans_res = translate_sentence_studio(
        SentenceTranslateRequest(
            text=text_to_translate,
            direction="id_to_zh",
            audience=audience,
            show_pinyin=show_pinyin,
        ),
        _current_user=current_user,
    )

    translated = str(trans_res.get("translated_text") or "").strip()
    pinyin_val = str(trans_res.get("pinyin") or "").strip()
    pinyin_part = f" ({pinyin_val})" if show_pinyin and pinyin_val else ""
    politeness_note = str(trans_res.get("politeness_note") or "").strip()

    if winner:
        price_val = winner.get("price_cny") if winner.get("price_cny") is not None else winner.get("price")
        price_str = f"¥{price_val}" if price_val is not None else "-"
        badge = str(winner.get("audit_badge") or "").strip()
        prod_zh = str(winner.get("product_zh") or "").strip()
        zh_suffix = f" ({prod_zh})" if prod_zh else ""
        badge_suffix = f", {badge}" if badge else ""
        shop_part = (
            f"Rekomendasi produk (<= ¥{int(max_budget)}): **{winner.get('name', 'Produk')}**"
            f"{zh_suffix} — {price_str}{badge_suffix}."
        )
    else:
        shop_part = str(
            shop_res.get("ai_tradeoff_summary")
            or f"Belum ditemukan produk dengan batas harga <= ¥{int(max_budget)}."
        )

    trans_part = (
        f"Kalimat Mandarin ke penjual: **{translated}**{pinyin_part}."
        if translated
        else ""
    )
    reply = " ".join(part for part in (shop_part, trans_part, politeness_note) if part).strip()

    handoff = AssistantActionHandoff(
        type="open_sentence_studio",
        target_tab="sentence",
        label="Buka Kalimat Belanja di Sentence Translator",
        payload={
            "source_text": trans_res.get("source_text") or text_to_translate,
            "text": text_to_translate,
            "direction": trans_res.get("direction") or "id_to_zh",
            "audience": trans_res.get("audience") or audience,
            "category": "Shopping",
            "result": trans_res,
            "shopping_recommendation": winner,
            "shopping_summary": shop_res.get("ai_tradeoff_summary"),
        },
    )
    return reply, handoff


def _run_culinary_translator_chain(
    clean_message: str,
    show_pinyin: bool,
    current_user: Dict[str, Any],
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan rantai culinary_menu -> sentence_translator dan menyusun full handoff payload."""
    from backend.api.studio import (
        CulinaryDecideRequest,
        SentenceTranslateRequest,
        decide_culinary_menu,
        translate_sentence_studio,
    )

    cul_slots = _extract_culinary_slots(clean_message)
    taste = cul_slots["taste"]
    restrictions = list(cul_slots["restrictions"])
    situation = cul_slots["situation"]
    if use_session_context and session_ctx:
        for r in session_ctx.last_restrictions:
            if r not in restrictions:
                restrictions.append(r)
        if taste == "any" and session_ctx.last_taste:
            taste = session_ctx.last_taste

    culinary_res = decide_culinary_menu(
        CulinaryDecideRequest(
            situation=situation,  # type: ignore[arg-type]
            taste=taste,  # type: ignore[arg-type]
            restrictions=restrictions,  # type: ignore[arg-type]
            main_ingredient=cul_slots["main_ingredient"],
        ),
        _current_user=current_user,
    )
    primary = culinary_res.get("primary_dish")
    if cul_slots["dish_topic"] and not cul_slots["main_ingredient"]:
        from backend.api.studio import _normalize_culinary_row, _passes_hard_culinary_restrictions

        raw_rows, available_cols = load_table_rows("culinary", limit=5000)
        actual_cols = sorted(available_cols)
        norm_pool = [_normalize_culinary_row(r, actual_cols, compute_pinyin=True) for r in raw_rows]
        safe_pool = [item for item in norm_pool if _passes_hard_culinary_restrictions(item, restrictions)]
        topic_matches = _filter_culinary_by_topic(safe_pool, cul_slots["dish_topic"])
        if topic_matches:
            primary = topic_matches[0]
    analyzed = analyze_translation_intent(clean_message)
    audience: Literal["teman", "dosen_atasan", "umum"] = analyzed["audience"]

    if primary:
        dish_name = str(primary.get("dish_id") or "").strip()
        dish_zh = str(primary.get("dish_zh") or "").strip()
        dish_label = f"{dish_name} ({dish_zh})" if dish_name and dish_zh else (dish_zh or dish_name)
        text_to_translate = f"Permisi, saya mau pesan {dish_label}".strip()
        menu_part = f"Rekomendasi menu yang cocok: **{dish_name}** ({dish_zh})."
    else:
        text_to_translate = analyzed["target_utterance"] or clean_message
        menu_part = str(
            culinary_res.get("safety_note")
            or "Belum ditemukan menu yang sesuai kriteria pantangan tersebut."
        )

    trans_res = translate_sentence_studio(
        SentenceTranslateRequest(
            text=text_to_translate,
            direction="id_to_zh",
            audience=audience,
            show_pinyin=show_pinyin,
            category="Food and Drinks",
        ),
        _current_user=current_user,
    )
    translated = str(trans_res.get("translated_text") or "").strip()
    pinyin_val = str(trans_res.get("pinyin") or "").strip()
    pinyin_part = f" ({pinyin_val})" if show_pinyin and pinyin_val else ""
    politeness_note = str(trans_res.get("politeness_note") or "").strip()
    trans_part = f"Kalimat Mandarin untuk memesan: **{translated}**{pinyin_part}." if translated else ""
    reply = " ".join(part for part in (menu_part, trans_part, politeness_note) if part).strip()

    handoff = AssistantActionHandoff(
        type="open_sentence_studio",
        target_tab="sentence",
        label="Buka di Sentence Translator",
        payload={
            "source_text": trans_res.get("source_text") or text_to_translate,
            "text": text_to_translate,
            "direction": trans_res.get("direction") or "id_to_zh",
            "audience": trans_res.get("audience") or audience,
            "category": "Food and Drinks",
            "result": trans_res,
            "culinary_recommendation": primary,
        },
    )
    return reply, handoff


def _run_single_module(
    module: AllowedModule,
    clean_message: str,
    show_pinyin: bool,
    current_user: Dict[str, Any],
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
    history: Sequence[Dict[str, str]] = (),
) -> Tuple[str, AssistantActionHandoff]:
    """Menjalankan satu modul resmi dan menyiapkan structured action handoff."""
    from backend.api.studio import (
        CulinaryDecideRequest,
        DramaRecommendRequest,
        HskSessionRequest,
        SentenceTranslateRequest,
        ShoppingAdviseRequest,
        advise_shopping,
        create_hsk_session,
        decide_culinary_menu,
        recommend_dramas,
        translate_sentence_studio,
    )

    low = clean_message.lower()

    if module == "hsk_quiz":
        hsk_slots = _extract_hsk_slots(
            clean_message,
            show_pinyin=show_pinyin,
            default_level="2",
            min_count=5,
            max_count=20,
        )
        level = hsk_slots["level"]
        q_count = hsk_slots["question_count"]
        mode = hsk_slots["mode"]
        effective_pinyin = hsk_slots["show_pinyin"]
        pos_filter = hsk_slots["pos_filter"]

        session_payload = create_hsk_session(
            HskSessionRequest(
                level=level,
                mode=mode,  # type: ignore[arg-type]
                pos_filter=pos_filter,
                question_count=q_count,
                show_pinyin=effective_pinyin,
            ),
            current_user=current_user,
        )
        reply = (
            f"Sesi {mode} HSK {level} dengan {len(session_payload['questions'])} soal sudah siap. "
            "Klik tombol di bawah untuk langsung memulai."
        )
        return reply, AssistantActionHandoff(
            type="launch_hsk_quiz",
            target_tab="hsk",
            label="Mulai Kuis Ini di HSK Arena",
            payload=session_payload,
        )

    if module == "sentence_translator":
        analyzed = analyze_translation_intent(clean_message, history=history)
        audience: Literal["teman", "dosen_atasan", "umum"] = analyzed["audience"]
        direction: Literal["auto", "id_to_zh", "zh_to_id"] = analyzed["direction"]
        text_to_translate = analyzed["target_utterance"] or clean_message
        is_context_reorder = False

        if (
            use_session_context
            and session_ctx
            and _RE_ORDERING_INTENT.search(low)
            and (session_ctx.last_dish_name or session_ctx.last_dish_zh)
        ):
            dish_label = session_ctx.last_dish_name or ""
            dish_zh = session_ctx.last_dish_zh or ""
            text_to_translate = f"Permisi, saya mau pesan {dish_label} ({dish_zh})".strip()
            direction = "id_to_zh"
            is_context_reorder = True

        res = translate_sentence_studio(
            SentenceTranslateRequest(
                text=text_to_translate,
                direction=direction,
                audience=audience,
                show_pinyin=show_pinyin,
            ),
            _current_user=current_user,
        )
        translated = res.get("translated_text") or ""
        pinyin_part = f" ({res.get('pinyin')})" if show_pinyin and res.get("pinyin") else ""
        politeness_note = str(res.get("politeness_note") or "").strip()

        if analyzed["intent_kind"] == "situational_phrase" and not is_context_reorder:
            audience_phrase = {
                "teman": "ke teman",
                "dosen_atasan": "ke dosen/atasan",
            }.get(audience, "dalam situasi tersebut")
            reply = (
                f'Untuk mengungkapkan hal itu {audience_phrase} ("{text_to_translate}"), '
                f"kamu bisa mengucapkan: **{translated}**{pinyin_part}. {politeness_note}"
            ).strip()
        else:
            reply = f"Hasil terjemahan: **{translated}**{pinyin_part}. {politeness_note}".strip()

        resolved_source = str(res.get("source_text") or text_to_translate)
        resolved_direction = str(res.get("direction") or direction)
        resolved_audience = str(res.get("audience") or audience)
        return reply, AssistantActionHandoff(
            type="open_sentence_studio",
            target_tab="sentence",
            label="Buka di Sentence Translator",
            payload={
                "source_text": resolved_source,
                "text": resolved_source,
                "direction": resolved_direction,
                "audience": resolved_audience,
                "category": None,
                "result": res,
            },
        )

    if module == "drama_recommender":
        drama_slots = _extract_drama_slots(clean_message)
        res = recommend_dramas(
            DramaRecommendRequest(
                time_budget=drama_slots["time_budget"],
                mood=drama_slots["mood"],
                genre=drama_slots["genre"],
                genres=drama_slots["genres"] or None,
                region=drama_slots["region"],
                min_rating=drama_slots["min_rating"],
                avoid_genres=drama_slots["avoid_genres"],
                min_votes=drama_slots["min_votes"],
            ),
            _current_user=current_user,
        )
        titles = ", ".join(item["title"] for item in res.get("items", [])[:3]) or "Belum ada judul yang cocok"
        reply = f"Kurasi tontonan terbaik untuk Anda: {titles}."
        if drama_slots["avoid_genres"]:
            reply += f" (Menghindari genre: {', '.join(drama_slots['avoid_genres'])}.)"
        return reply, AssistantActionHandoff(
            type="open_drama_finder",
            target_tab="drama",
            label="Lihat Detail di Drama & Film",
            payload={
                "mood": drama_slots["mood"],
                "genre": drama_slots["genre"],
                "genres": drama_slots["genres"],
                "region": drama_slots["region"],
                "time_budget": drama_slots["time_budget"],
                "min_rating": drama_slots["min_rating"],
                "avoid_genres": drama_slots["avoid_genres"],
                "min_votes": drama_slots["min_votes"],
            },
        )

    if module == "culinary_menu":
        cul_slots = _extract_culinary_slots(clean_message)
        taste = cul_slots["taste"]
        restrictions = list(cul_slots["restrictions"])
        situation = cul_slots["situation"]
        if use_session_context and session_ctx:
            for r in session_ctx.last_restrictions:
                if r not in restrictions:
                    restrictions.append(r)
        res = decide_culinary_menu(
            CulinaryDecideRequest(
                situation=situation,  # type: ignore[arg-type]
                taste=taste,  # type: ignore[arg-type]
                restrictions=restrictions,  # type: ignore[arg-type]
                main_ingredient=cul_slots["main_ingredient"],
            ),
            _current_user=current_user,
        )
        primary = res.get("primary_dish")
        if cul_slots["dish_topic"] and not cul_slots["main_ingredient"]:
            from backend.api.studio import _normalize_culinary_row, _passes_hard_culinary_restrictions

            raw_rows, available_cols = load_table_rows("culinary", limit=5000)
            actual_cols = sorted(available_cols)
            norm_pool = [_normalize_culinary_row(r, actual_cols, compute_pinyin=True) for r in raw_rows]
            safe_pool = [item for item in norm_pool if _passes_hard_culinary_restrictions(item, restrictions)]
            topic_matches = _filter_culinary_by_topic(safe_pool, cul_slots["dish_topic"])
            if topic_matches:
                primary = topic_matches[0]
        if primary:
            reply = f"Rekomendasi menu: **{primary['dish_id']}** ({primary.get('dish_zh', '')}). {res.get('safety_note', '')}".strip()
        else:
            reply = res.get("safety_note") or "Belum ada menu yang memenuhi kriteria tersebut."
        return reply, AssistantActionHandoff(
            type="open_culinary_decider",
            target_tab="culinary",
            label="Buka di Kuliner Tiongkok",
            payload={
                "situation": situation,
                "taste": taste,
                "restrictions": restrictions,
                "main_ingredient": cul_slots["main_ingredient"],
                "dish_topic": cul_slots["dish_topic"],
            },
        )

    # shopping_assistant
    mode, max_budget, priority, category, keyword = _extract_shopping_params(
        clean_message,
        default_mode="budget_bundle",
    )
    res = advise_shopping(
        ShoppingAdviseRequest(
            mode=mode,
            category=category,
            keyword=keyword,
            max_budget=max_budget,
            priority=priority,
        ),
        _current_user=current_user,
    )
    relaxed_notice = str(res.get("relaxed_notice") or "").strip()
    tradeoff_summary = str(
        res.get("ai_tradeoff_summary") or f"Menyiapkan kurasi belanja dengan batas ¥{int(max_budget)}."
    ).strip()
    reply = f"{relaxed_notice} {tradeoff_summary}".strip() if relaxed_notice else tradeoff_summary
    not_in_catalog = check_not_in_catalog(keyword)
    return reply, AssistantActionHandoff(
        type="open_shopping_advisor",
        target_tab="shopping",
        label="Lihat Audit di Shopping Advisor",
        payload={
            "mode": mode,
            "max_budget": max_budget,
            "priority": priority,
            "category": category,
            "keyword": keyword,
            "not_in_catalog": bool(not_in_catalog),
        },
    )


def _execute_planned_workflow(
    plan: AssistantPlanSchema,
    clean_message: str,
    show_pinyin: bool,
    current_user: Dict[str, Any],
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
    history: Sequence[Dict[str, str]] = (),
) -> Tuple[str, Optional[AssistantActionHandoff]]:
    pipeline = _canonicalize_pipeline_order(list(plan.pipeline))
    if "drama_recommender" in pipeline and "hsk_quiz" in pipeline:
        return _run_drama_hsk_quiz_chain(
            clean_message=clean_message,
            show_pinyin=show_pinyin,
        )
    if "shopping_assistant" in pipeline and "hsk_quiz" in pipeline:
        return _run_shopping_hsk_quiz_chain(
            clean_message=clean_message,
            show_pinyin=show_pinyin,
        )
    if pipeline == ["culinary_menu", "hsk_quiz"] or pipeline == ["hanzi_stroke", "hsk_quiz"]:
        return _run_contextual_hsk_chain(
            clean_message=clean_message,
            show_pinyin=show_pinyin,
            session_ctx=session_ctx,
            use_session_context=use_session_context,
        )
    if "shopping_assistant" in pipeline and "sentence_translator" in pipeline:
        return _run_shopping_translator_chain(
            clean_message=clean_message,
            show_pinyin=show_pinyin,
            current_user=current_user,
        )
    if "culinary_menu" in pipeline and "sentence_translator" in pipeline and "hanzi_stroke" not in pipeline:
        return _run_culinary_translator_chain(
            clean_message=clean_message,
            show_pinyin=show_pinyin,
            current_user=current_user,
            session_ctx=session_ctx,
            use_session_context=use_session_context,
        )
    if "hanzi_stroke" in pipeline and (len(pipeline) > 1 or pipeline == ["hanzi_stroke"]):
        return _run_hanzi_chain(
            clean_message=clean_message,
            pipeline=pipeline,
            show_pinyin=show_pinyin,
            session_ctx=session_ctx,
            use_session_context=use_session_context,
        )
    return _run_single_module(
        module=pipeline[0],
        clean_message=clean_message,
        show_pinyin=show_pinyin,
        current_user=current_user,
        session_ctx=session_ctx,
        use_session_context=use_session_context,
        history=history,
    )


# ---------------------------------------------------------------------------
# Entrypoint Utama dengan Siklus Keamanan 6 Lapis
# ---------------------------------------------------------------------------

def run_studio_assistant(
    request: StudioAssistantChatRequest,
    current_user: Dict[str, Any],
) -> StudioAssistantChatResponse:
    """Menjalankan Studio Contextual Assistant dengan 6 lapis keamanan & memori terisolasi."""
    start = time.perf_counter()
    user_id = current_user["id"]
    session_id = (request.session_id or "").strip() or str(uuid.uuid4())

    validation = validate_assistant_input(
        user_id=user_id,
        raw_message=request.message,
        active_module=request.active_module,
        limiter=STUDIO_ASSISTANT_LIMITER,
    )

    if not validation.allowed:
        latency_ms = max(0, int((time.perf_counter() - start) * 1000))
        user_db.log_security_event(
            user_id=user_id,
            violation_type=validation.violation_type,
            rule_triggered=validation.rule_triggered,
            snippet=request.message,
            active_module=request.active_module,
        )
        user_db.log_agent_chat(
            user_id=user_id,
            session_id=session_id,
            active_module=request.active_module,
            user_message=request.message,
            assistant_reply=validation.blocked_reason,
            pipeline=[],
            status="blocked",
            latency_ms=latency_ms,
        )
        if validation.violation_type == "rate_limit":
            raise AssistantRateLimitError(
                retry_after=validation.retry_after_seconds,
                detail=validation.blocked_reason,
            )
        return StudioAssistantChatResponse(
            session_id=session_id,
            status="blocked",
            reply=validation.blocked_reason,
            modules_used=[],
            action_handoff=None,
            recipe_matched=False,
            latency_ms=latency_ms,
        )

    session_ctx = extract_session_context(request.history)

    plan, recipe_matched, use_session_context = plan_assistant_workflow(
        clean_message=validation.cleaned_message,
        active_module=request.active_module,
        session_ctx=session_ctx,
    )

    raw_reply, action_handoff = _execute_planned_workflow(
        plan=plan,
        clean_message=validation.cleaned_message,
        show_pinyin=request.show_pinyin,
        current_user=current_user,
        session_ctx=session_ctx,
        use_session_context=use_session_context,
        history=request.history,
    )

    from backend.api.studio import normalize_brand_typos

    cleaned_reply, redactions = sanitize_assistant_output(raw_reply)
    cleaned_reply = normalize_brand_typos(cleaned_reply)
    if redactions:
        user_db.log_security_event(
            user_id=user_id,
            violation_type="output_redacted",
            rule_triggered=",".join(redactions),
            snippet=raw_reply[:160],
            active_module=request.active_module,
        )

    if plan.pipeline and plan.intent_tags:
        user_db.upsert_shared_workflow_recipe(
            intent_tags=plan.intent_tags,
            pipeline=list(plan.pipeline),
            slot_keys=plan.slot_keys,
        )

    latency_ms = max(0, int((time.perf_counter() - start) * 1000))
    handoff_json = (
        action_handoff.model_dump_json() if action_handoff is not None else None
    )
    user_db.log_agent_chat(
        user_id=user_id,
        session_id=session_id,
        active_module=request.active_module,
        user_message=validation.cleaned_message,
        assistant_reply=cleaned_reply,
        pipeline=list(plan.pipeline),
        status="ok",
        latency_ms=latency_ms,
        action_handoff_json=handoff_json,
    )

    return StudioAssistantChatResponse(
        session_id=session_id,
        status="ok",
        reply=cleaned_reply,
        modules_used=list(plan.pipeline),
        action_handoff=action_handoff,
        recipe_matched=recipe_matched,
        latency_ms=latency_ms,
    )
