"""Logika utama HSK Vocabulary & Quiz Agent (HSK 3.0 + CC-CEDICT)."""

import re
from typing import Any, Dict, List, Optional, Tuple

from backend.core.llm_gateway import (
    LLMConfigurationError,
    LLMRateLimitError,
    LLMServiceUnavailableError,
    build_relay_query,
    run_tool_augmented_agent,
)

from .prompts import SYSTEM_PROMPT
from .tools import (
    get_hsk_stats,
    get_hsk_vocab,
    normalize_hsk_level,
    query_hsk_records,
)

AGENT_NAME = "hsk_quiz"

_CJK_SEQ_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_LEVEL_RANGE_RE = re.compile(
    r"\b(?:hsk|level|tingkat)?\s*7\s*(?:-|–|—|sampai|hingga|s/d|sd)\s*9\b",
    re.IGNORECASE,
)
_LEVEL_NUM_RE = re.compile(
    r"\b(?:hsk|level|tingkat)\s*([1-9])\b",
    re.IGNORECASE,
)
_LEVEL_ADV_RE = re.compile(
    r"\b(?:hsk\s*)?(?:lanjutan|advanced|mahir)\b",
    re.IGNORECASE,
)
_CHAR_LEN_RE = re.compile(
    r"\b([1-4])\s*(?:huruf|karakter|hanzi|aksara|char|characters?)\b",
    re.IGNORECASE,
)
_QUIZ_INTENT_RE = re.compile(
    r"\b(?:kuis|quiz|soal|latihan|tes|test|ujian|acak|random|tebak|flashcard|uji)\b",
    re.IGNORECASE,
)
_STATS_INTENT_RE = re.compile(
    r"\b("
    r"berapa\s+banyak|berapa\s+total|berapa\s+jumlah|"
    r"jumlah\s+total|jumlah\s+kosakata|jumlah\s+kata|"
    r"total\s+kosakata|total\s+kata|total\s+hsk|"
    r"statistik|distribusi|sebaran|komposisi|rekap|"
    r"ringkasan\s+kurikulum|ringkasan\s+dataset|"
    r"paling\s+banyak|terbanyak"
    r")\b",
    re.IGNORECASE,
)

# Cek frasa multi-kata terlebih dahulu sebelum kata tunggal agar tidak salah cocok
_POS_EXTRACTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bkata\s+kerja\b|\bverba\b|\bverbs?\b", re.IGNORECASE), "动"),
    (re.compile(r"\bkata\s+benda\b|\bnomina\b|\bnouns?\b", re.IGNORECASE), "名"),
    (re.compile(r"\bkata\s+sifat\b|\badjektiva\b|\badjectives?\b", re.IGNORECASE), "形"),
    (re.compile(r"\bkata\s+keterangan\b|\badverbia\b|\badverbs?\b", re.IGNORECASE), "副"),
    (
        re.compile(
            r"\b(?:kata\s+satuan|kata\s+bantu\s+bilangan|penggolong|measure\s+words?|classifiers?)\b",
            re.IGNORECASE,
        ),
        "量",
    ),
    (re.compile(r"\bkata\s+ganti\b|\bpronomina\b|\bpronouns?\b", re.IGNORECASE), "代"),
    (
        re.compile(
            r"\b(?:kata\s+hubung|kata\s+sambung|konjungsi|conjunctions?)\b",
            re.IGNORECASE,
        ),
        "连",
    ),
    (re.compile(r"\b(?:preposisi|kata\s+depan|prepositions?)\b", re.IGNORECASE), "介"),
    (re.compile(r"\b(?:partikel|particles?)\b", re.IGNORECASE), "助"),
    (re.compile(r"\b(?:kata\s+bilangan|bilangan|numerals?)\b", re.IGNORECASE), "数"),
    (re.compile(r"\b(?:kata\s+seru|interjeksi|interjections?)\b", re.IGNORECASE), "叹"),
    (
        re.compile(
            r"\b(?:idiom|idioms|chengyu|chéngyǔ|frasa|frase|phrases?|ungkapan|peribahasa)\b|成语|短语",
            re.IGNORECASE,
        ),
        "idiom",
    ),
)

_GENERIC_QUIZ_WORDS = {
    "buat", "buatkan", "kasih", "beri", "berikan", "tampilkan", "tunjukkan", "sebutkan",
    "coba", "ajari", "kuis", "quiz", "flashcard", "soal", "latihan", "ujian", "materi",
    "belajar", "kosakata", "vocab", "vocabulary", "hafalan", "hafal", "dihafal",
    "menghafal", "mudah", "pemula", "beserta", "dasar", "kata", "katanya", "mandarin",
    "lengkap", "dengan", "pinyin", "dan", "artinya", "arti", "hsk", "level", "tingkat",
    "untuk", "tolong", "saya", "dong", "ya", "yang", "acak", "random", "lanjutan",
    "advanced", "mahir", "tes", "test", "tebak", "daftar", "list", "contoh", "bedah",
    "cari", "carikan", "apa", "bagaimana", "berapa", "jumlah", "total", "statistik",
    "distribusi", "kelas", "kerja", "benda", "sifat", "keterangan", "satuan", "ganti",
    "hubung", "sambung", "seru", "bilangan", "preposisi", "partikel", "frasa", "frase",
    "idiom", "chengyu", "ungkapan", "peribahasa", "verb", "verbs", "noun", "nouns",
    "adjective", "adjectives", "adverb", "adverbs", "classifier", "classifiers",
    "measure", "word", "words", "pronoun", "pronouns", "conjunction", "preposition",
    "particle", "interjection", "numeral", "huruf", "karakter", "hanzi", "aksara",
    "sampai", "hingga", "dari", "di", "ke", "atau", "nya", "ini", "itu", "tentang",
    "tema", "topik", "terkait", "seputar", "mengenai", "jelaskan", "maksud", "makna",
}


def _extract_hsk_level(message: str) -> Optional[str]:
    """Mengekstrak level HSK (1-6 atau 7/8/9/lanjutan -> '7-9') dari pesan pengguna."""
    text = (message or "").strip()
    if not text:
        return None
    if _LEVEL_RANGE_RE.search(text) or _LEVEL_ADV_RE.search(text):
        return "7-9"
    match = _LEVEL_NUM_RE.search(text)
    if match:
        return normalize_hsk_level(match.group(1))
    return None


def _extract_pos_filter(message: str) -> Optional[str]:
    """Mengekstrak filter kelas kata atau idiom/frasa dari pesan pengguna."""
    text = (message or "").strip()
    if not text:
        return None
    for pattern, normalized in _POS_EXTRACTION_PATTERNS:
        if pattern.search(text):
            return normalized
    return None


def _extract_char_length(message: str) -> Optional[int]:
    """Mengekstrak filter panjang karakter Hanzi (1-4 huruf) bila disebutkan."""
    match = _CHAR_LEN_RE.search(message or "")
    if match:
        return int(match.group(1))
    return None


def _is_quiz_mode(message: str) -> bool:
    """Mendeteksi apakah pengguna meminta kuis, latihan soal, atau sampling acak."""
    return bool(_QUIZ_INTENT_RE.search(message or ""))


def _detect_stats_group_by(message: str) -> Optional[str]:
    """Mendeteksi pertanyaan statistik kurikulum HSK dan menentukan kolom `group_by`."""
    text = (message or "").strip()
    if not text or _CJK_SEQ_RE.search(text):
        return None
    if not _STATS_INTENT_RE.search(text):
        return None

    low = text.lower()
    if re.search(r"\b(?:panjang|huruf|karakter|aksara|char_length)\b", low):
        return "char_length"
    if re.search(r"\b(?:kelas\s+kata|part_of_speech|jenis\s+kata)\b", low) and not re.search(
        r"\bper\s+level\b|\btiap\s+level\b|\bsetiap\s+level\b", low
    ):
        return "part_of_speech"
    return "level"


def _build_hsk_fallback_query(
    message: str,
    context: Optional[Dict[str, Any]],
    hsk_level: Optional[str],
    pos_filter: Optional[str],
    char_length: Optional[int],
) -> str:
    """Menyusun query fallback deterministik (prioritas exact Hanzi -> relay -> kata kunci)."""
    raw_msg = (message or "").strip()
    msg_cjk: List[str] = []
    seen_cjk: set[str] = set()
    for seq in _CJK_SEQ_RE.findall(raw_msg):
        if seq not in seen_cjk:
            seen_cjk.add(seq)
            msg_cjk.append(seq)

    if msg_cjk:
        return " ".join(msg_cjk)

    relay_query = build_relay_query(raw_msg, context, prioritize_cjk=False)
    if context:
        return relay_query
    if _CJK_SEQ_RE.search(relay_query):
        return relay_query

    if not (hsk_level or pos_filter or char_length):
        tokens = [
            tok
            for tok in re.findall(r"[A-Za-z0-9_]+", relay_query.lower())
            if tok not in _GENERIC_QUIZ_WORDS and not re.fullmatch(r"[1-9]", tok)
        ]
        return " ".join(tokens) if tokens else relay_query

    tokens = [
        tok
        for tok in re.findall(r"[A-Za-z0-9_]+", relay_query.lower())
        if tok not in _GENERIC_QUIZ_WORDS and not re.fullmatch(r"[1-9]", tok)
    ]
    return " ".join(tokens)


def run(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan HSK Vocabulary & Quiz Agent dengan tool SQLite `get_hsk_vocab` & `get_hsk_stats`."""
    hsk_level = _extract_hsk_level(message)
    pos_filter = _extract_pos_filter(message)
    char_length = _extract_char_length(message)
    stats_group_by = None if context else _detect_stats_group_by(message)

    if stats_group_by:
        stats_args: Dict[str, Any] = {"group_by": stats_group_by}
        if hsk_level:
            stats_args["level"] = hsk_level
        if pos_filter:
            stats_args["pos"] = pos_filter
        if char_length is not None:
            stats_args["char_length"] = char_length

        def _fallback_lookup() -> str:
            return get_hsk_stats.invoke(stats_args)

        fallback_tool = get_hsk_stats
        fallback_args: Dict[str, Any] = stats_args
    else:
        is_quiz = _is_quiz_mode(message)
        fallback_query = _build_hsk_fallback_query(
            message=message,
            context=context,
            hsk_level=hsk_level,
            pos_filter=pos_filter,
            char_length=char_length,
        )
        vocab_args: Dict[str, Any] = {
            "query": fallback_query,
            "limit": 5,
            "randomize": is_quiz,
        }
        if hsk_level:
            vocab_args["level"] = hsk_level
        if pos_filter:
            vocab_args["pos"] = pos_filter
        if char_length is not None:
            vocab_args["char_length"] = char_length

        def _fallback_lookup() -> List[Dict[str, Any]]:
            rows = query_hsk_records(**vocab_args)
            return [{**r, "_agent": AGENT_NAME, "_table": "hsk_vocab"} for r in rows]

        fallback_tool = get_hsk_vocab
        fallback_args = vocab_args

    try:
        return run_tool_augmented_agent(
            agent_name=AGENT_NAME,
            system_prompt=SYSTEM_PROMPT,
            user_message=message,
            tools=[get_hsk_vocab, get_hsk_stats],
            fallback_tool=fallback_tool,
            fallback_args=fallback_args,
            fallback_fn=_fallback_lookup,
            history=history,
            context=context,
        )
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
