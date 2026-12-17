"""Orkestrator Studio Contextual Assistant (Intent-First, Working Memory, Action Handoff & Shared Recipe Memory)."""

from __future__ import annotations

import random
import re
import time
import uuid
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, ValidationError

from backend.agents.hanzi_stroke.tools import (
    extract_unique_cjk_chars,
    query_hanzi_records,
    split_stroke_steps as _split_stroke_steps,
)
from backend.agents.hsk_quiz.tools import normalize_hsk_level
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
    r"bedah\s+(?:huruf|karakter|aksara|hanzi|goresan\w*)|bandingkan\s+(?:karakter|hanzi)|karakter\s+mirip)\b",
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
_RE_ORDERING_INTENT = re.compile(
    r"\b(?:cara\s+(?:pesan|memesan)\w*|kalimat\s+untuk\s+memesan|gimana\s+(?:cara\s+)?pesan\w*)\b",
    re.IGNORECASE,
)
_RE_DRAMA = re.compile(
    r"\b(?:drama|c-?drama|c-?movie|film|movie|serial|tontonan|nonton|sinopsis|xianxia|wuxia|maraton|mini-?series)\b",
    re.IGNORECASE,
)
_RE_CULINARY = re.compile(
    r"\b(?:kuliner|makanan|masakan|hidangan|menu|restoran|makan\s+(?:siang|malam|cepat)|"
    r"pedas|gurih|manis|asam|berkuah|babi|seafood|vegetarian|halal|sichuan|tofu|dimsum|hotpot)\b",
    re.IGNORECASE,
)
_RE_SHOPPING = re.compile(
    r"\b(?:belanja|shopping|produk|barang|taobao|1688|tmall|jd|harga|diskon|budget|anggaran|bundling|paket\s+hemat|termos|elektronik|headset)\b",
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


def _extract_culinary_params(text: str) -> Tuple[str, List[str], str]:
    low = text.lower()
    restrictions: List[str] = []
    if any(k in low for k in ("tanpa babi", "no pork", "no_pork", "halal", "non babi")):
        restrictions.append("no_pork")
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


def _extract_intent_signals(clean_message: str) -> Tuple[List[AllowedModule], List[str], List[str]]:
    """Mengekstrak sinyal modul terurut, intent_tags abstrak, dan slot_keys tanpa bias active_module."""
    low = clean_message.lower()
    has_hsk = bool(_RE_HSK.search(low))
    has_hanzi = bool(_RE_HANZI.search(low))
    has_sentence = bool(_RE_SENTENCE.search(low))
    has_drama = bool(_RE_DRAMA.search(low))
    has_culinary = bool(_RE_CULINARY.search(low))
    has_shopping = bool(_RE_SHOPPING.search(low))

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
            if rec.get("match_score", 0) >= 2 or not detected_pipeline:
                detected_pipeline = rec_pipeline[:3]  # type: ignore[assignment]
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
    return default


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
    level = _extract_hsk_level_from_text(clean_message, default="2")
    q_count = _extract_question_count(clean_message, default=5)
    mode = "ujian" if "ujian" in low else ("kuis" if "kuis" in low else "latihan")
    effective_pinyin = False if ("tanpa pinyin" in low or mode == "ujian") else show_pinyin

    msg_taste, msg_restrictions, _ = _extract_culinary_params(clean_message)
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

    dish_names_all = [item["dish_id"] for item in safe_pool if item.get("dish_id")]
    questions: List[Dict[str, Any]] = []
    used_prompts: set[str] = set()
    used_dish_hanzi: set[str] = set()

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

    # Prioritas 3: Lengkapi dari hidangan kuliner aman yang relevan
    for dish in working_pool:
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
                "part_of_speech": "Kuliner",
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
    seed_chars = extract_unique_cjk_chars(clean_message)

    if "culinary_menu" in pipeline:
        taste, restrictions, situation = _extract_culinary_params(clean_message)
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
            ),
            _current_user={"id": "assistant"},
        )
        primary = culinary_res.get("primary_dish")
        if primary:
            dish_zh = primary.get("dish_zh") or ""
            dish_id = primary.get("dish_id") or ""
            intro_parts.append(
                f"Rekomendasi menu yang cocok: **{dish_id}** ({dish_zh})."
            )
            if not seed_chars and dish_zh:
                seed_chars = extract_unique_cjk_chars(dish_zh)

    if "sentence_translator" in pipeline:
        trans_res = translate_sentence_studio(
            SentenceTranslateRequest(
                text=clean_message,
                direction="auto",
                audience="dosen_atasan" if any(k in clean_message.lower() for k in ("dosen", "atasan", "sopan")) else "umum",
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
    budget_match = re.search(r"(\d{2,5})", clean_message)
    max_budget = float(budget_match.group(1)) if budget_match else 150.0
    if any(k in low for k in ("lebih murah", "turun", "hemat")):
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
    for canon_cat, aliases in _SHOPPING_EXTRACTION_CATEGORIES:
        if any(re.search(rf"\b{re.escape(alias)}\b", low) for alias in aliases):
            category = canon_cat
            break

    keyword: Optional[str] = None
    for kw in _SHOPPING_EXTRACTION_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", low):
            keyword = kw
            break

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
            "text": text_to_translate,
            "audience": audience,
            "result": trans_res,
            "shopping_recommendation": winner,
            "shopping_summary": shop_res.get("ai_tradeoff_summary"),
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
        level = _extract_hsk_level_from_text(clean_message, default="2")
        q_count = max(5, _extract_question_count(clean_message, default=5))
        mode = "ujian" if "ujian" in low else ("kuis" if "kuis" in low else "latihan")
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
        audience = "dosen_atasan" if any(k in low for k in ("dosen", "atasan", "resmi", "sopan")) else (
            "teman" if "teman" in low else "umum"
        )
        text_to_translate = clean_message
        if (
            use_session_context
            and session_ctx
            and _RE_ORDERING_INTENT.search(low)
            and (session_ctx.last_dish_name or session_ctx.last_dish_zh)
        ):
            dish_label = session_ctx.last_dish_name or ""
            dish_zh = session_ctx.last_dish_zh or ""
            text_to_translate = f"Permisi, saya mau pesan {dish_label} ({dish_zh})".strip()

        res = translate_sentence_studio(
            SentenceTranslateRequest(
                text=text_to_translate,
                direction="auto",
                audience=audience,  # type: ignore[arg-type]
                show_pinyin=show_pinyin,
            ),
            _current_user=current_user,
        )
        translated = res.get("translated_text") or ""
        pinyin_part = f" ({res.get('pinyin')})" if show_pinyin and res.get("pinyin") else ""
        reply = f"Hasil terjemahan: **{translated}**{pinyin_part}. {res.get('politeness_note', '')}".strip()
        return reply, AssistantActionHandoff(
            type="open_sentence_studio",
            target_tab="sentence",
            label="Buka di Sentence Translator",
            payload={"text": text_to_translate, "audience": audience, "result": res},
        )

    if module == "drama_recommender":
        time_budget = "movie" if "film" in low else ("short_series" if "mini" in low else ("marathon" if "maraton" in low else "any"))
        rating_match = re.search(r"(\d(?:\.\d)?)", clean_message)
        min_rating = float(rating_match.group(1)) if rating_match and float(rating_match.group(1)) <= 10.0 else None
        res = recommend_dramas(
            DramaRecommendRequest(
                time_budget=time_budget,  # type: ignore[arg-type]
                mood=clean_message,
                min_rating=min_rating,
            ),
            _current_user=current_user,
        )
        titles = ", ".join(item["title"] for item in res.get("items", [])[:3]) or "Belum ada judul yang cocok"
        reply = f"Kurasi tontonan terbaik untuk Anda: {titles}."
        return reply, AssistantActionHandoff(
            type="open_drama_finder",
            target_tab="drama",
            label="Lihat Detail di Drama & Film",
            payload={"mood": clean_message, "time_budget": time_budget, "min_rating": min_rating},
        )

    if module == "culinary_menu":
        taste, restrictions, situation = _extract_culinary_params(clean_message)
        if use_session_context and session_ctx:
            for r in session_ctx.last_restrictions:
                if r not in restrictions:
                    restrictions.append(r)
        res = decide_culinary_menu(
            CulinaryDecideRequest(
                situation=situation,  # type: ignore[arg-type]
                taste=taste,  # type: ignore[arg-type]
                restrictions=restrictions,  # type: ignore[arg-type]
            ),
            _current_user=current_user,
        )
        primary = res.get("primary_dish")
        if primary:
            reply = f"Rekomendasi menu: **{primary['dish_id']}** ({primary.get('dish_zh', '')}). {res.get('safety_note', '')}".strip()
        else:
            reply = res.get("safety_note") or "Belum ada menu yang memenuhi kriteria tersebut."
        return reply, AssistantActionHandoff(
            type="open_culinary_decider",
            target_tab="culinary",
            label="Buka di Kuliner Tiongkok",
            payload={"situation": situation, "taste": taste, "restrictions": restrictions},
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
    reply = res.get("ai_tradeoff_summary") or f"Menyiapkan kurasi belanja dengan batas ¥{int(max_budget)}."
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
        },
    )


def _execute_planned_workflow(
    plan: AssistantPlanSchema,
    clean_message: str,
    show_pinyin: bool,
    current_user: Dict[str, Any],
    session_ctx: Optional[SessionContext] = None,
    use_session_context: bool = False,
) -> Tuple[str, Optional[AssistantActionHandoff]]:
    pipeline = list(plan.pipeline)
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
    )

    cleaned_reply, redactions = sanitize_assistant_output(raw_reply)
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
