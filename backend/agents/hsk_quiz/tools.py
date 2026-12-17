"""Tool LangChain SQLite untuk HSK Vocabulary & Quiz Agent (HSK 3.0 + CC-CEDICT)."""

import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from langchain_core.tools import tool

from backend.core import db
from backend.core.domain_utils import parse_int, strip_internal_fields

HSK_FULL_COLUMNS = [
    "level",
    "hanzi",
    "pinyin",
    "part_of_speech",
    "entry",
    "homograph",
    "level_label",
    "source_pdf_page",
    "definition",
]

SELECTED_COLUMNS = list(HSK_FULL_COLUMNS)

POS_LABEL_MAP: Dict[str, str] = {
    "动": "Kata Kerja (动词)",
    "名": "Kata Benda (名词)",
    "形": "Kata Sifat (形容词)",
    "副": "Kata Keterangan (副词)",
    "量": "Kata Satuan (量词)",
    "代": "Kata Ganti (代词)",
    "连": "Kata Hubung (连词)",
    "介": "Preposisi (介词)",
    "助": "Partikel (助词)",
    "数": "Kata Bilangan (数词)",
    "叹": "Kata Seru (叹词)",
    "前缀": "Awalan (前缀)",
    "后缀": "Akhiran (后缀)",
    "拟声": "Onomatope (拟声)",
    "kata kerja": "Kata Kerja (动词)",
    "kata benda": "Kata Benda (名词)",
    "kata sifat": "Kata Sifat (形容词)",
    "salam": "Salam / Ungkapan",
    "ungkapan": "Ungkapan",
}

ALL_POS_LABELS: List[str] = [
    "Kata Kerja (动词)",
    "Kata Benda (名词)",
    "Kata Sifat (形容词)",
    "Kata Keterangan (副词)",
    "Kata Satuan (量词)",
    "Kata Ganti (代词)",
    "Kata Hubung (连词)",
    "Preposisi (介词)",
    "Partikel (助词)",
    "Kata Bilangan (数词)",
]

POS_IDIOM_PHRASE = "__IDIOM_PHRASE__"

_CJK_SEQ_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_LEVEL_TOKEN_RE = re.compile(
    r"^(?:hsk[\s_\-]*(?:level|tingkat)?[\s_\-]*|level[\s_\-]*|tingkat[\s_\-]*|band[\s_\-]*)?"
    r"([1-9])(?:\.0+)?$",
    re.IGNORECASE,
)

_LEVEL_SORT_ORDER: Dict[str, int] = {
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7-9": 7,
}

_ADVANCED_LEVEL_ALIASES = {
    "7-9",
    "7 - 9",
    "7_9",
    "hsk 7-9",
    "hsk7-9",
    "hsk 7 9",
    "hsk7 9",
    "level 7-9",
    "tingkat 7-9",
    "7 sampai 9",
    "7 hingga 9",
    "7 s/d 9",
    "7 sd 9",
    "hsk 7 sampai 9",
    "hsk 7 hingga 9",
    "lanjutan",
    "hsk lanjutan",
    "tingkat lanjutan",
    "level lanjutan",
    "advanced",
    "mahir",
}

_POS_ALIASES: Dict[str, str] = {
    # Kata kerja / Verb
    "kata kerja": "动",
    "verba": "动",
    "verb": "动",
    "verbs": "动",
    "v": "动",
    "v.": "动",
    "动": "动",
    "动词": "动",
    # Kata benda / Noun
    "kata benda": "名",
    "nomina": "名",
    "noun": "名",
    "nouns": "名",
    "n": "名",
    "n.": "名",
    "名": "名",
    "名词": "名",
    # Kata sifat / Adjective
    "kata sifat": "形",
    "adjektiva": "形",
    "adjective": "形",
    "adjectives": "形",
    "adj": "形",
    "adj.": "形",
    "形": "形",
    "形容词": "形",
    # Kata keterangan / Adverb
    "kata keterangan": "副",
    "adverbia": "副",
    "adverb": "副",
    "adverbs": "副",
    "adv": "副",
    "adv.": "副",
    "副": "副",
    "副词": "副",
    # Kata satuan / Measure word / Classifier
    "kata satuan": "量",
    "kata bantu bilangan": "量",
    "penggolong": "量",
    "measure word": "量",
    "measure words": "量",
    "measure": "量",
    "classifier": "量",
    "classifiers": "量",
    "mw": "量",
    "cl": "量",
    "量": "量",
    "量词": "量",
    # Kata ganti / Pronoun
    "kata ganti": "代",
    "pronomina": "代",
    "pronoun": "代",
    "pronouns": "代",
    "pron": "代",
    "代": "代",
    "代词": "代",
    # Kata hubung / Conjunction
    "kata hubung": "连",
    "kata sambung": "连",
    "konjungsi": "连",
    "conjunction": "连",
    "conjunctions": "连",
    "conj": "连",
    "连": "连",
    "连词": "连",
    # Preposisi / Preposition
    "preposisi": "介",
    "kata depan": "介",
    "preposition": "介",
    "prepositions": "介",
    "prep": "介",
    "介": "介",
    "介词": "介",
    # Partikel / Particle
    "partikel": "助",
    "particle": "助",
    "particles": "助",
    "助": "助",
    "助词": "助",
    # Bilangan / Number
    "bilangan": "数",
    "kata bilangan": "数",
    "angka": "数",
    "numeral": "数",
    "numerals": "数",
    "number": "数",
    "numbers": "数",
    "num": "数",
    "数": "数",
    "数词": "数",
    # Kata seru / Interjection
    "kata seru": "叹",
    "seruan": "叹",
    "interjeksi": "叹",
    "interjection": "叹",
    "interjections": "叹",
    "intj": "叹",
    "叹": "叹",
    "叹词": "叹",
    # Awalan / Akhiran / Onomatope
    "awalan": "前缀",
    "prefiks": "前缀",
    "prefix": "前缀",
    "前缀": "前缀",
    "akhiran": "后缀",
    "sufiks": "后缀",
    "suffix": "后缀",
    "后缀": "后缀",
    "onomatope": "拟声",
    "onomatopoeia": "拟声",
    "tiruan bunyi": "拟声",
    "拟声": "拟声",
    # Frasa / Idiom / Chengyu
    "frasa": POS_IDIOM_PHRASE,
    "frase": POS_IDIOM_PHRASE,
    "phrase": POS_IDIOM_PHRASE,
    "phrases": POS_IDIOM_PHRASE,
    "ungkapan": POS_IDIOM_PHRASE,
    "ekspresi": POS_IDIOM_PHRASE,
    "expression": POS_IDIOM_PHRASE,
    "idiom": POS_IDIOM_PHRASE,
    "idioms": POS_IDIOM_PHRASE,
    "peribahasa": POS_IDIOM_PHRASE,
    "chengyu": POS_IDIOM_PHRASE,
    "chéngyǔ": POS_IDIOM_PHRASE,
    "成语": POS_IDIOM_PHRASE,
    "短语": POS_IDIOM_PHRASE,
    "idiom/frasa": POS_IDIOM_PHRASE,
    "frasa/idiom": POS_IDIOM_PHRASE,
    "idiom frasa": POS_IDIOM_PHRASE,
    "frasa idiom": POS_IDIOM_PHRASE,
    "idiom_phrase": POS_IDIOM_PHRASE,
}

_DUMMY_POS_TEXT_ALIASES: Dict[str, str] = {
    "动": "kata kerja",
    "名": "kata benda",
    "形": "kata sifat",
}

_MANDARIN_POS_TAGS: Tuple[str, ...] = (
    "前缀",
    "后缀",
    "拟声",
    "动",
    "名",
    "形",
    "副",
    "量",
    "代",
    "连",
    "介",
    "助",
    "数",
    "叹",
)

_GENERIC_HSK_WORDS = {
    "buat", "buatkan", "kasih", "beri", "berikan", "tampilkan", "tunjukkan", "sebutkan",
    "coba", "ajari", "kuis", "quiz", "flashcard", "soal", "latihan", "ujian", "materi",
    "belajar", "kosakata", "vocab", "vocabulary", "hafalan", "hafal", "dihafal",
    "menghafal", "mudah", "pemula", "beserta", "dasar", "kata", "katanya", "mandarin",
    "lengkap", "dengan", "pinyin", "dan", "artinya", "arti", "hsk", "level", "tingkat",
    "untuk", "tolong", "saya", "dong", "ya", "yang", "acak", "random", "lanjutan",
    "tes", "test", "tebak", "daftar", "list", "contoh", "bedah", "cari", "carikan",
    "apa", "bagaimana", "berapa", "jumlah", "total", "statistik", "distribusi",
    "kurikulum", "kelas", "frasa", "idiom", "chengyu", "huruf", "karakter", "hanzi",
    "aksara", "sampai", "hingga", "dari", "di", "ke", "atau", "nya", "ini", "itu",
    "tentang", "tema", "topik", "terkait", "seputar", "mengenai",
}

_ID_TO_EN_SEARCH_HINTS: Dict[str, str] = {
    "makan": "eat",
    "makanan": "food eat",
    "minum": "drink",
    "minuman": "drink beverage",
    "teh": "tea",
    "kopi": "coffee",
    "air": "water",
    "keluarga": "family",
    "rumah": "home house",
    "sekolah": "school",
    "belajar": "study learn",
    "guru": "teacher",
    "murid": "student",
    "teman": "friend",
    "kerja": "work job",
    "pekerjaan": "job work occupation",
    "uang": "money",
    "cinta": "love",
    "warna": "color",
    "buah": "fruit",
    "sayur": "vegetable",
    "sayuran": "vegetable",
    "waktu": "time",
    "cuaca": "weather",
    "hewan": "animal",
    "binatang": "animal",
    "tubuh": "body",
    "badan": "body",
    "sakit": "sick illness",
    "perjalanan": "travel trip",
    "wisata": "travel tour",
    "maaf": "sorry apologize",
    "terima": "thank",
    "selamat": "congratulations hello",
    "belanja": "shop buy",
    "beli": "buy",
    "harga": "price",
    "buku": "book",
    "musik": "music",
    "olahraga": "sport",
    "kota": "city",
    "negara": "country",
}


def _format_homograph_value(value: Any) -> str:
    """Menormalisasi nilai indeks homograf (`1.0` -> `'1'`, kosong/NaN -> `''`)."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float):
        if value != value:
            return ""
        if abs(value - round(value)) < 1e-6:
            return str(int(round(value)))
        return str(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return ""
    if re.fullmatch(r"\d+\.0+", text):
        return text.split(".", 1)[0]
    return text


def _format_hsk_row(row: sqlite3.Row, output_columns: List[str]) -> Dict[str, Any]:
    """Memformat baris HSK SQLite serta membersihkan angka float homograf/halaman."""
    formatted = db._format_row(row, output_columns)
    if "homograph" in formatted:
        formatted["homograph"] = _format_homograph_value(formatted.get("homograph"))
    if "source_pdf_page" in formatted and formatted.get("source_pdf_page") not in (None, ""):
        parsed_page = parse_int(formatted.get("source_pdf_page"))
        if parsed_page is not None:
            formatted["source_pdf_page"] = parsed_page
    return formatted


def short_definition(raw_def: Any, max_len: int = 95) -> str:
    """Memadatkan definisi kamus menjadi ringkas agar opsi pilihan ganda bersih."""
    text = re.sub(r"\s+", " ", str(raw_def or "")).strip()
    if not text:
        return ""
    clauses = [c.strip() for c in text.split(";") if c.strip()]
    concise = "; ".join(clauses[:2]) if clauses else text
    if len(concise) <= max_len:
        return concise
    return concise[: max_len - 3].rstrip(" ;,") + "..."


def pos_to_label(raw_pos: Any) -> Optional[str]:
    """Memetakan tag `part_of_speech` SQLite ke label kelas kata Bahasa Indonesia."""
    text = str(raw_pos or "").strip()
    if not text:
        return None
    low = text.lower()
    if low in POS_LABEL_MAP:
        return POS_LABEL_MAP[low]

    best_idx: Optional[int] = None
    best_label: Optional[str] = None
    for tag in _MANDARIN_POS_TAGS:
        pos_idx = text.find(tag)
        if pos_idx != -1 and tag in POS_LABEL_MAP:
            if best_idx is None or pos_idx < best_idx:
                best_idx = pos_idx
                best_label = POS_LABEL_MAP[tag]
    return best_label


def all_pos_labels_for_word(raw_pos: Any) -> set[str]:
    """Mengembalikan semua label POS yang cocok untuk kata agar distraktor POS tidak ambigu."""
    text = str(raw_pos or "").strip()
    if not text:
        return set()
    labels: set[str] = set()
    low = text.lower()
    if low in POS_LABEL_MAP:
        labels.add(POS_LABEL_MAP[low])
    remaining = text
    for tag in _MANDARIN_POS_TAGS:
        if tag in remaining and tag in POS_LABEL_MAP:
            labels.add(POS_LABEL_MAP[tag])
            remaining = remaining.replace(tag, "")
    return labels


def parse_pinyin_variants(pinyin: Any) -> List[str]:
    """Memecah variasi pelafalan Pinyin bergaris miring (misal `shéi/shuí` -> ['shéi', 'shuí'])."""
    raw = str(pinyin or "").strip()
    if not raw:
        return []
    variants: List[str] = []
    seen: set[str] = set()
    for part in re.split(r"\s*[/|｜]\s*", raw):
        cleaned = part.strip()
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            variants.append(cleaned)
    return variants


def is_multi_pos_tag(pos: Any) -> bool:
    """Mengembalikan True jika entri memiliki lebih dari satu kelas kata (misal `动、名`, `数、（副）`)."""
    raw = str(pos or "").strip()
    if not raw:
        return False
    if re.search(r"[、/,·；;]", raw):
        return True
    stripped = re.sub(r"[（）()\[\]\s]+", "", raw)
    matched = 0
    cursor = stripped
    for tag in _MANDARIN_POS_TAGS:
        if tag in cursor:
            matched += 1
            cursor = cursor.replace(tag, "")
    return matched > 1


def _resolve_hsk_output_columns(actual_columns: List[str]) -> List[str]:
    """Memilih kolom output HSK 3.0 dan menjaga kompatibilitas skema dummy unit test."""
    if not actual_columns:
        return []
    actual_lookup = {col.lower(): col for col in actual_columns}

    resolved: List[str] = []
    seen: set[str] = set()
    alias_fallbacks: Dict[str, Tuple[str, ...]] = {
        "level": ("level", "hsk_level"),
        "definition": ("definition", "meaning_id"),
    }

    for col in SELECTED_COLUMNS:
        candidates = alias_fallbacks.get(col, (col,))
        matched = next((actual_lookup[c] for c in candidates if c in actual_lookup), None)
        if matched and matched not in seen:
            seen.add(matched)
            resolved.append(matched)

    if "definition" not in actual_lookup and "example_sentence" in actual_lookup:
        ex_col = actual_lookup["example_sentence"]
        if ex_col not in seen:
            resolved.append(ex_col)

    return resolved or db.resolve_columns(actual_columns, SELECTED_COLUMNS)


def normalize_hsk_level(value: Optional[Union[str, int]]) -> Optional[str]:
    """Menormalisasi input level HSK ('1'-'6', 'HSK 3', '7'/'8'/'9'/'lanjutan' -> '7-9')."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None

    cleaned = raw.lower()
    cleaned = re.sub(r"[–—~〜]+", "-", cleaned)
    cleaned = re.sub(r"\s*-\s*", "-", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if cleaned in _ADVANCED_LEVEL_ALIASES:
        return "7-9"

    match = _LEVEL_TOKEN_RE.match(cleaned)
    if match:
        digit = match.group(1)
        if digit in ("7", "8", "9"):
            return "7-9"
        return digit

    return raw


def normalize_pos_filter(value: Optional[str]) -> Optional[str]:
    """Memetakan alias kelas kata Indonesia/Inggris/Mandarin ke tag `part_of_speech` atau idiom."""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None

    cleaned = re.sub(r"[\s_]+", " ", raw.lower()).strip()
    if cleaned in _POS_ALIASES:
        return _POS_ALIASES[cleaned]

    stripped_punct = re.sub(r"[()\[\]{}.,:;!?'\"]+", "", cleaned).strip()
    if stripped_punct in _POS_ALIASES:
        return _POS_ALIASES[stripped_punct]

    for tag in _MANDARIN_POS_TAGS:
        if tag in raw:
            return tag

    for hint in (
        "idiom", "chengyu", "frasa", "frase", "phrase", "ungkapan", "peribahasa",
        "kata kerja", "kata benda", "kata sifat", "kata keterangan", "kata satuan",
        "kata bantu bilangan", "kata ganti", "kata hubung", "kata sambung", "kata seru",
        "kata bilangan", "preposisi", "partikel", "measure word", "classifier",
        "verb", "noun", "adjective", "adverb", "pronoun", "conjunction",
        "preposition", "particle", "interjection", "numeral",
    ):
        if hint in cleaned:
            return _POS_ALIASES[hint]

    return raw


def _build_level_where_clause(
    level_col_sql: str,
    normalized_level: str,
) -> Tuple[str, List[Any]]:
    """Menyusun klausa WHERE level HSK secara presisi tanpa bocor ke level lain (misal 1 vs 10)."""
    norm_sql = (
        f"REPLACE(REPLACE(LOWER(TRIM(COALESCE(CAST({level_col_sql} AS TEXT), ''))), '-', ' '), '_', ' ')"
    )

    if normalized_level == "7-9":
        candidates = [
            "7 9", "hsk 7 9", "hsk7 9", "level 7 9",
            "7", "8", "9", "hsk 7", "hsk 8", "hsk 9",
        ]
        placeholders = ", ".join("?" for _ in candidates)
        return f"{norm_sql} IN ({placeholders})", candidates

    if normalized_level in ("1", "2", "3", "4", "5", "6"):
        num_eq_sql = (
            f"((typeof({level_col_sql}) IN ('integer', 'real') "
            f"OR (TRIM(CAST({level_col_sql} AS TEXT)) GLOB '[0-9]*' "
            f"AND TRIM(CAST({level_col_sql} AS TEXT)) NOT GLOB '*[-a-zA-Z]*')) "
            f"AND CAST(TRIM(CAST({level_col_sql} AS TEXT)) AS REAL) = ?)"
        )
        text_candidates = [
            normalized_level,
            f"hsk {normalized_level}",
            f"hsk{normalized_level}",
            f"level {normalized_level}",
            f"hsk level {normalized_level}",
        ]
        return (
            f"({norm_sql} IN (?, ?, ?, ?, ?) OR {num_eq_sql})",
            [*text_candidates, float(normalized_level)],
        )

    low = normalized_level.lower()
    return f"{norm_sql} IN (?, ?, ?)", [low, f"hsk {low}", f"level {low}"]


def _build_pos_where_clause(
    pos_col_sql: Optional[str],
    hanzi_col_sql: Optional[str],
    normalized_pos: str,
) -> Optional[Tuple[str, List[Any]]]:
    """Menyusun klausa WHERE kelas kata (substring LIKE untuk tag gabungan) atau mode idiom/frasa."""
    if normalized_pos == POS_IDIOM_PHRASE:
        parts: List[str] = []
        if pos_col_sql:
            parts.append(f"({pos_col_sql} IS NULL OR TRIM(CAST({pos_col_sql} AS TEXT)) = '')")
        if hanzi_col_sql:
            parts.append(f"LENGTH(TRIM(COALESCE(CAST({hanzi_col_sql} AS TEXT), ''))) = 4")
        if not parts:
            return None
        return f"({' OR '.join(parts)})", []

    if not pos_col_sql:
        return None

    dummy_alias = _DUMMY_POS_TEXT_ALIASES.get(normalized_pos)
    if dummy_alias:
        return (
            f"(COALESCE(CAST({pos_col_sql} AS TEXT), '') LIKE ? "
            f"OR LOWER(COALESCE(CAST({pos_col_sql} AS TEXT), '')) LIKE ?)",
            [f"%{normalized_pos}%", f"%{dummy_alias}%"],
        )
    return f"COALESCE(CAST({pos_col_sql} AS TEXT), '') LIKE ?", [f"%{normalized_pos}%"]


def _build_hsk_where(
    actual_columns: List[str],
    level: Optional[Union[str, int]] = None,
    pos: Optional[str] = None,
    char_length: Optional[int] = None,
    table_alias: str = "t",
) -> Tuple[List[str], List[Any], Dict[str, Any]]:
    """Membangun klausa WHERE gabungan untuk filter level, kelas kata, dan panjang Hanzi."""
    prefix = f"{db._quote_ident(table_alias)}." if table_alias else ""
    clauses: List[str] = []
    params: List[Any] = []
    applied: Dict[str, Any] = {}

    norm_level = normalize_hsk_level(level)
    level_col = db._resolve_column_name("level", actual_columns)
    if norm_level and level_col:
        lvl_sql, lvl_params = _build_level_where_clause(
            f"{prefix}{db._quote_ident(level_col)}", norm_level
        )
        clauses.append(lvl_sql)
        params.extend(lvl_params)
        applied["level"] = norm_level

    norm_pos = normalize_pos_filter(pos)
    pos_col = db._resolve_column_name("part_of_speech", actual_columns)
    hanzi_col = db._resolve_column_name("hanzi", actual_columns)
    if norm_pos:
        pos_clause = _build_pos_where_clause(
            f"{prefix}{db._quote_ident(pos_col)}" if pos_col else None,
            f"{prefix}{db._quote_ident(hanzi_col)}" if hanzi_col else None,
            norm_pos,
        )
        if pos_clause:
            clauses.append(pos_clause[0])
            params.extend(pos_clause[1])
            applied["part_of_speech"] = (
                "idiom_or_phrase" if norm_pos == POS_IDIOM_PHRASE else norm_pos
            )

    if char_length is not None and hanzi_col:
        try:
            length_int = int(char_length)
        except (TypeError, ValueError):
            length_int = 0
        if length_int > 0:
            clauses.append(
                f"LENGTH(TRIM(COALESCE(CAST({prefix}{db._quote_ident(hanzi_col)} AS TEXT), ''))) = ?"
            )
            params.append(length_int)
            applied["char_length"] = length_int

    return clauses, params, applied


def _is_generic_hsk_query(raw_query: str) -> bool:
    """Mengembalikan True jika query hanya kata niat umum saat filter aktif."""
    if _CJK_SEQ_RE.search(raw_query or ""):
        return False
    words = re.findall(r"[A-Za-z0-9_]+", (raw_query or "").lower())
    if not words:
        return True
    return all(
        word in db._STOPWORDS
        or word in _GENERIC_HSK_WORDS
        or re.fullmatch(r"[1-9]", word)
        for word in words
    )


def _strip_pinyin_tones(text: str) -> str:
    """Menghapus tanda nada/diakritik Pinyin dan spasi/tanda hubung untuk pencocokan longgar."""
    replaced = (text or "").replace("ü", "v").replace("Ü", "v")
    decomposed = unicodedata.normalize("NFD", replaced)
    no_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", no_marks.lower())


def _level_rank_from_row(row: sqlite3.Row, level_col: Optional[str]) -> int:
    """Mengembalikan urutan numerik level HSK (1..6, 7-9=7) untuk sorting."""
    if not level_col:
        return 99
    norm = normalize_hsk_level(row[level_col])
    return _LEVEL_SORT_ORDER.get(norm or "", 99)


def _lookup_hanzi_records(
    conn: sqlite3.Connection,
    raw_query: str,
    actual_columns: List[str],
    output_columns: List[str],
    where_clauses: List[str],
    where_params: List[Any],
    is_random: bool,
    limit: int,
) -> List[Dict[str, Any]]:
    """Mencari entri HSK berdasarkan Hanzi: exact match dulu (lengkap homograf), lalu substring."""
    hanzi_col = db._resolve_column_name("hanzi", actual_columns)
    if not hanzi_col:
        return []

    entry_col = db._resolve_column_name("entry", actual_columns)
    level_col = db._resolve_column_name("level", actual_columns)

    cjk_terms: List[str] = []
    seen_terms: set[str] = set()
    for seq in _CJK_SEQ_RE.findall(raw_query):
        if seq not in seen_terms:
            seen_terms.add(seq)
            cjk_terms.append(seq)
    if not cjk_terms:
        return []

    entry_terms = re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]+\d+", raw_query)

    fetch_cols = list(output_columns)
    for extra in (hanzi_col, level_col):
        if extra and extra not in fetch_cols:
            fetch_cols.append(extra)
    select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in fetch_cols)
    hanzi_sql = f"TRIM(COALESCE(CAST(t.{db._quote_ident(hanzi_col)} AS TEXT), ''))"

    # 1. Exact Hanzi (dan opsional entry bernomor seperti 会1) -> semua homograf/polifonik tampil
    placeholders = ", ".join("?" for _ in cjk_terms)
    match_expr = f"{hanzi_sql} IN ({placeholders})"
    match_params: List[Any] = list(cjk_terms)

    if entry_col and entry_terms:
        entry_sql = f"TRIM(COALESCE(CAST(t.{db._quote_ident(entry_col)} AS TEXT), ''))"
        e_placeholders = ", ".join("?" for _ in entry_terms)
        match_expr = f"({match_expr} OR {entry_sql} IN ({e_placeholders}))"
        match_params.extend(entry_terms)

    exact_where = [match_expr, *where_clauses]
    order_clause = "RANDOM()" if is_random else "t.rowid ASC"
    exact_sql = (
        f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
        f"WHERE {' AND '.join(exact_where)} ORDER BY {order_clause}"
    )
    rows = conn.execute(exact_sql, [*match_params, *where_params]).fetchall()
    if rows:
        if not is_random:
            term_index = {term: idx for idx, term in enumerate(cjk_terms)}
            rows = sorted(
                rows,
                key=lambda r: (
                    term_index.get(str(r[hanzi_col] or "").strip(), len(cjk_terms)),
                    _level_rank_from_row(r, level_col),
                ),
            )
        return [_format_hsk_row(r, output_columns) for r in rows[:limit]]

    # 2. Substring match pada kolom hanzi
    like_parts = [f"COALESCE(CAST(t.{db._quote_ident(hanzi_col)} AS TEXT), '') LIKE ?" for _ in cjk_terms]
    like_params = [f"%{t}%" for t in cjk_terms]
    sub_where = [f"({' OR '.join(like_parts)})", *where_clauses]
    sub_sql = (
        f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
        f"WHERE {' AND '.join(sub_where)} "
        f"ORDER BY {'RANDOM()' if is_random else f'LENGTH({hanzi_sql}) ASC, t.rowid ASC'} LIMIT ?"
    )
    sub_rows = conn.execute(sub_sql, [*like_params, *where_params, limit]).fetchall()
    if sub_rows:
        return [_format_hsk_row(r, output_columns) for r in sub_rows]

    # 3. Contained-word fallback (misal query frasa/kalimat panjang '我想吃包子')
    long_terms = [t for t in cjk_terms if len(t) >= 2]
    if long_terms:
        contain_parts = [f"({hanzi_sql} != '' AND ? LIKE '%' || {hanzi_sql} || '%')" for _ in long_terms]
        contain_where = [f"({' OR '.join(contain_parts)})", *where_clauses]
        contain_sql = (
            f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
            f"WHERE {' AND '.join(contain_where)} "
            f"ORDER BY {'RANDOM()' if is_random else f'LENGTH({hanzi_sql}) DESC, t.rowid ASC'} LIMIT ?"
        )
        contain_rows = conn.execute(contain_sql, [*long_terms, *where_params, limit]).fetchall()
        if contain_rows:
            return [_format_hsk_row(r, output_columns) for r in contain_rows]

    return []


def _search_fts5_hsk(
    conn: sqlite3.Connection,
    fts_query_text: str,
    actual_columns: List[str],
    output_columns: List[str],
    where_clauses: List[str],
    where_params: List[Any],
    explicit_sort_sql: Optional[str],
    is_random: bool,
    limit: int,
) -> List[Dict[str, Any]]:
    """Menjalankan FTS5 BM25 pada kolom teks HSK (`hanzi`, `pinyin`, `definition`, dll.)."""
    token_expr = db._build_fts5_query(fts_query_text)
    if not token_expr:
        return []

    fts_table = "hsk_vocab_fts"
    fts_cols = db._get_table_columns(conn, fts_table)
    if not fts_cols:
        return []

    preferred_fts = [
        fc
        for fc in ("f_hanzi", "f_pinyin", "f_definition", "f_meaning_id", "f_example_sentence", "f_entry")
        if fc in fts_cols
    ]
    match_expr = (
        f"{{{' '.join(preferred_fts)}}} : ({token_expr})"
        if preferred_fts
        else token_expr
    )

    select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in output_columns)
    fts_q = db._quote_ident(fts_table)
    and_where = f"AND {' AND '.join(where_clauses)}" if where_clauses else ""
    order_sql = (
        "RANDOM()"
        if is_random
        else (explicit_sort_sql or f"bm25({fts_q}) ASC, t.rowid ASC")
    )
    sql = (
        f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
        f"INNER JOIN {fts_q} ON t.rowid = {fts_q}.rowid "
        f"WHERE {fts_q} MATCH ? {and_where} "
        f"ORDER BY {order_sql} LIMIT ?"
    )
    try:
        rows = conn.execute(sql, [match_expr, *where_params, limit]).fetchall()
        return [_format_hsk_row(r, output_columns) for r in rows]
    except sqlite3.OperationalError:
        return []


def _search_like_and_pinyin_hsk(
    conn: sqlite3.Connection,
    raw_query: str,
    actual_columns: List[str],
    output_columns: List[str],
    where_clauses: List[str],
    where_params: List[Any],
    explicit_sort_sql: Optional[str],
    is_random: bool,
    limit: int,
) -> List[Dict[str, Any]]:
    """Fallback LIKE terparameterisasi pada kolom teks + pencocokan Pinyin tanpa tanda nada."""
    text_candidates = ("hanzi", "pinyin", "definition", "meaning_id", "example_sentence", "entry")
    search_cols = [
        c
        for c in (db._resolve_column_name(name, actual_columns) for name in text_candidates)
        if c
    ]
    if not search_cols:
        search_cols = output_columns

    like_tokens = db._extract_tokens(raw_query, extract_cjk_chars=False)
    if not like_tokens:
        cleaned = re.sub(r"[\"*:\-\(\)\^\+~{}\[\]\\/|!@#$%&=<>?,.;']+", " ", raw_query).strip()
        if cleaned:
            like_tokens = [cleaned]

    select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in output_columns)
    if like_tokens:
        score_parts: List[str] = []
        score_params: List[Any] = []
        for tok in like_tokens:
            per_col = [
                f"LOWER(COALESCE(CAST(t.{db._quote_ident(col)} AS TEXT), '')) LIKE ?"
                for col in search_cols
            ]
            score_parts.append(f"(CASE WHEN ({' OR '.join(per_col)}) THEN 1 ELSE 0 END)")
            pattern = f"%{tok.lower()}%"
            score_params.extend([pattern] * len(search_cols))

        score_expr = " + ".join(score_parts)
        all_where = [f"({score_expr}) > 0", *where_clauses]
        order_sql = (
            "RANDOM()"
            if is_random
            else (explicit_sort_sql or "_like_score DESC, t.rowid ASC")
        )
        sql = (
            f"SELECT {select_sql}, ({score_expr}) AS _like_score "
            f"FROM {db._quote_ident('hsk_vocab')} AS t "
            f"WHERE {' AND '.join(all_where)} ORDER BY {order_sql} LIMIT ?"
        )
        rows = conn.execute(
            sql, [*score_params, *score_params, *where_params, limit]
        ).fetchall()
        if rows:
            return [_format_hsk_row(r, output_columns) for r in rows]

    # Pinyin tanpa nada / spasi (misal 'buhaoyisi', 'nu'/'nv' -> 'nǚ')
    pinyin_col = db._resolve_column_name("pinyin", actual_columns)
    norm_q = _strip_pinyin_tones(raw_query)
    if pinyin_col and norm_q and re.fullmatch(r"[a-z]+", norm_q):
        q_variants = {norm_q}
        if "u" in norm_q:
            q_variants.add(norm_q.replace("u", "v"))
        if "v" in norm_q:
            q_variants.add(norm_q.replace("v", "u"))

        fetch_cols = list(output_columns)
        if pinyin_col not in fetch_cols:
            fetch_cols.append(pinyin_col)
        p_select = ", ".join(f"t.{db._quote_ident(c)}" for c in fetch_cols)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        candidates = conn.execute(
            f"SELECT {p_select} FROM {db._quote_ident('hsk_vocab')} AS t {where_sql} "
            f"ORDER BY {'RANDOM()' if is_random else 't.rowid ASC'}",
            where_params,
        ).fetchall()

        exact_hits: List[Dict[str, Any]] = []
        partial_hits: List[Dict[str, Any]] = []
        for row in candidates:
            norm_py = _strip_pinyin_tones(str(row[pinyin_col] or ""))
            if not norm_py:
                continue
            if norm_py in q_variants:
                exact_hits.append(_format_hsk_row(row, output_columns))
            elif any(v in norm_py for v in q_variants if len(v) >= 2):
                partial_hits.append(_format_hsk_row(row, output_columns))
            if len(exact_hits) >= limit:
                break

        combined = (exact_hits + partial_hits)[:limit]
        if combined:
            return combined

    return []


def _translate_indonesian_query_hints(raw_query: str) -> str:
    """Menerjemahkan kata kunci tema umum Bahasa Indonesia ke kata kunci Inggris untuk kolom `definition`."""
    tokens = re.findall(r"[A-Za-z]+", (raw_query or "").lower())
    mapped: List[str] = []
    seen: set[str] = set()
    for tok in tokens:
        hint = _ID_TO_EN_SEARCH_HINTS.get(tok)
        if hint:
            for word in hint.split():
                if word not in seen:
                    seen.add(word)
                    mapped.append(word)
    return " ".join(mapped)


def query_hsk_records(
    query: str = "",
    level: Optional[Union[str, int]] = None,
    hsk_level: Optional[Union[str, int]] = None,
    pos: Optional[str] = None,
    part_of_speech: Optional[str] = None,
    char_length: Optional[int] = None,
    randomize: bool = False,
    sort_by: Optional[str] = None,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Menjalankan retrieval kosakata HSK 3.0 presisi (Exact Hanzi, FTS5, filter level/POS, random kuis)."""
    db.ensure_db_initialized()
    safe_limit = max(1, min(int(limit), 20))
    is_random = str(randomize).strip().lower() in ("true", "1", "yes") if isinstance(randomize, str) else bool(randomize)

    target_level = level if level is not None and str(level).strip() != "" else hsk_level
    target_pos = pos if pos is not None and str(pos).strip() != "" else part_of_speech
    raw_query = (query or "").strip()

    conn = db._connect()
    try:
        actual_columns = db._get_table_columns(conn, "hsk_vocab")
        if not actual_columns:
            return []

        output_columns = _resolve_hsk_output_columns(actual_columns)
        if not output_columns:
            return []

        where_clauses, where_params, _ = _build_hsk_where(
            actual_columns=actual_columns,
            level=target_level,
            pos=target_pos,
            char_length=char_length,
            table_alias="t",
        )
        has_filters = bool(where_clauses)

        sort_col = db._resolve_column_name(sort_by or "", actual_columns) if sort_by else None
        explicit_sort_sql = f"t.{db._quote_ident(sort_col)} ASC, t.rowid ASC" if sort_col else None

        # A. Query mengandung Hanzi -> dahulukan exact Hanzi (lengkap homograf/polifonik)
        if raw_query and _CJK_SEQ_RE.search(raw_query):
            return _lookup_hanzi_records(
                conn=conn,
                raw_query=raw_query,
                actual_columns=actual_columns,
                output_columns=output_columns,
                where_clauses=where_clauses,
                where_params=where_params,
                is_random=is_random,
                limit=safe_limit,
            )

        # B. Query hanya kata niat umum saat filter aktif -> langsung jalankan filter
        effective_query = raw_query
        if has_filters and effective_query and _is_generic_hsk_query(effective_query):
            effective_query = ""

        # C. Query teks non-CJK (Pinyin atau kata kunci arti Inggris/Indonesia)
        if effective_query:
            fts_rows = _search_fts5_hsk(
                conn=conn,
                fts_query_text=effective_query,
                actual_columns=actual_columns,
                output_columns=output_columns,
                where_clauses=where_clauses,
                where_params=where_params,
                explicit_sort_sql=explicit_sort_sql,
                is_random=is_random,
                limit=safe_limit,
            )
            if fts_rows:
                return fts_rows

            like_rows = _search_like_and_pinyin_hsk(
                conn=conn,
                raw_query=effective_query,
                actual_columns=actual_columns,
                output_columns=output_columns,
                where_clauses=where_clauses,
                where_params=where_params,
                explicit_sort_sql=explicit_sort_sql,
                is_random=is_random,
                limit=safe_limit,
            )
            if like_rows:
                return like_rows

            en_hints = _translate_indonesian_query_hints(effective_query)
            if en_hints:
                hint_rows = _search_fts5_hsk(
                    conn=conn,
                    fts_query_text=en_hints,
                    actual_columns=actual_columns,
                    output_columns=output_columns,
                    where_clauses=where_clauses,
                    where_params=where_params,
                    explicit_sort_sql=explicit_sort_sql,
                    is_random=is_random,
                    limit=safe_limit,
                )
                if hint_rows:
                    return hint_rows

            if not has_filters:
                return []

        # D. Query kosong / filter-only / mode kuis acak
        select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in output_columns)
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        order_sql = "RANDOM()" if is_random else (explicit_sort_sql or "t.rowid ASC")
        plain_sql = (
            f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
            f"{where_sql} ORDER BY {order_sql} LIMIT ?"
        )
        rows = conn.execute(plain_sql, [*where_params, safe_limit]).fetchall()
        return [_format_hsk_row(r, output_columns) for r in rows]
    finally:
        conn.close()


def fetch_hsk_pool(
    level: Optional[Union[str, int]] = None,
    pos_filter: Optional[str] = None,
    limit: int = 500,
    exclude_hanzi: Optional[set[str]] = None,
    *,
    norm_level: Optional[str] = None,
    pos_arg: Optional[str] = None,
    require_definition: bool = True,
    db_path: Optional[Path] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Mengambil pool kosakata acak `hsk_vocab` lengkap dengan metadata homograf, multi-POS, & variasi Pinyin."""
    raw_level = norm_level if norm_level is not None else level
    raw_level_str = str(raw_level or "").strip()
    if raw_level_str in ("", "__ALL__", "all", "ALL"):
        where_level: Optional[Union[str, int]] = None
        fallback_level = ""
    else:
        where_level = normalize_hsk_level(raw_level) or raw_level_str
        fallback_level = str(where_level)

    raw_pos = pos_arg if pos_arg is not None else pos_filter
    raw_pos_str = str(raw_pos or "").strip()
    effective_pos = None if raw_pos_str.lower() in ("", "all") else raw_pos_str

    db.ensure_db_initialized(db_path)
    conn = db._connect(db_path)
    try:
        actual_cols = db._get_table_columns(conn, "hsk_vocab")
        if not actual_cols:
            return [], 0

        output_cols = _resolve_hsk_output_columns(actual_cols)
        hanzi_col = db._resolve_column_name("hanzi", actual_cols)
        def_col = db._resolve_column_name("definition", actual_cols) or db._resolve_column_name(
            "meaning_id", actual_cols
        )
        level_col = db._resolve_column_name("level", actual_cols)
        pos_col = db._resolve_column_name("part_of_speech", actual_cols)
        pinyin_col = db._resolve_column_name("pinyin", actual_cols)
        entry_col = db._resolve_column_name("entry", actual_cols)
        homo_col = db._resolve_column_name("homograph", actual_cols)
        level_label_col = db._resolve_column_name("level_label", actual_cols)
        page_col = db._resolve_column_name("source_pdf_page", actual_cols)

        fetch_cols = list(output_cols)
        for col in (
            hanzi_col,
            def_col,
            level_col,
            pos_col,
            pinyin_col,
            entry_col,
            homo_col,
            level_label_col,
            page_col,
        ):
            if col and col not in fetch_cols:
                fetch_cols.append(col)
        if not fetch_cols:
            return [], 0

        where_clauses, where_params, _ = _build_hsk_where(
            actual_columns=actual_cols,
            level=where_level,
            pos=effective_pos,
            table_alias="t",
        )
        if require_definition and def_col:
            where_clauses.append(
                f"TRIM(COALESCE(CAST(t.{db._quote_ident(def_col)} AS TEXT), '')) != ''"
            )

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        cnt_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM {db._quote_ident('hsk_vocab')} AS t {where_sql}",
            where_params,
        ).fetchone()
        slice_count = int(cnt_row["cnt"] or 0) if cnt_row else 0

        safe_limit = max(1, int(limit))
        select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in fetch_cols)
        rows = conn.execute(
            f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
            f"{where_sql} ORDER BY RANDOM() LIMIT ?",
            [*where_params, max(safe_limit * 3, 40)],
        ).fetchall()

        results: List[Dict[str, Any]] = []
        seen_hz = set(exclude_hanzi or set())
        for r in rows:
            hz = str(r[hanzi_col] or "").strip() if hanzi_col else ""
            if not hz or hz in seen_hz:
                continue
            seen_hz.add(hz)
            pinyin_val = str(r[pinyin_col] or "").strip() if pinyin_col else ""
            pos_val = str(r[pos_col] or "").strip() if pos_col else ""
            defn = str(r[def_col] or "").strip() if def_col else ""
            lvl = (normalize_hsk_level(r[level_col]) if level_col else None) or fallback_level
            entry_val = str(r[entry_col] or "").strip() if entry_col else ""
            homo_val = _format_homograph_value(r[homo_col]) if homo_col else ""
            lvl_label_val = str(r[level_label_col] or "").strip() if level_label_col else ""
            page_val = parse_int(r[page_col]) if page_col else None

            results.append(
                strip_internal_fields(
                    {
                        "hanzi": hz,
                        "pinyin": pinyin_val,
                        "level": lvl,
                        "part_of_speech": pos_val,
                        "definition": defn,
                        "entry": entry_val or hz,
                        "homograph": homo_val,
                        "level_label": lvl_label_val or lvl,
                        "source_pdf_page": page_val,
                        "is_multi_pos": is_multi_pos_tag(pos_val),
                        "pinyin_variants": parse_pinyin_variants(pinyin_val),
                    }
                )
            )
            if len(results) >= safe_limit:
                break
        return results, slice_count
    finally:
        conn.close()


def find_homograph_notes(
    hanzi_list: Sequence[str],
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Mendeteksi entri homograf (`会1`/`会2`) maupun kosakata lintas-level (`level_label` seperti `1（4）`)."""
    if not hanzi_list:
        return []
    db.ensure_db_initialized(db_path)
    conn = db._connect(db_path)
    try:
        actual_cols = db._get_table_columns(conn, "hsk_vocab")
        hanzi_col = db._resolve_column_name("hanzi", actual_cols)
        pinyin_col = db._resolve_column_name("pinyin", actual_cols)
        def_col = db._resolve_column_name("definition", actual_cols) or db._resolve_column_name(
            "meaning_id", actual_cols
        )
        entry_col = db._resolve_column_name("entry", actual_cols)
        homo_col = db._resolve_column_name("homograph", actual_cols)
        level_col = db._resolve_column_name("level", actual_cols)
        level_label_col = db._resolve_column_name("level_label", actual_cols)
        pos_col = db._resolve_column_name("part_of_speech", actual_cols)

        if not hanzi_col or not pinyin_col:
            return []

        def _col_or_empty(col_name: Optional[str], alias: str) -> str:
            return f"{db._quote_ident(col_name)} AS {alias}" if col_name else f"'' AS {alias}"

        select_parts = [
            _col_or_empty(pinyin_col, "pinyin"),
            _col_or_empty(def_col, "defn"),
            _col_or_empty(entry_col, "entry"),
            (f"{db._quote_ident(homo_col)} AS homograph" if homo_col else "NULL AS homograph"),
            _col_or_empty(level_col, "level"),
            _col_or_empty(level_label_col, "level_label"),
            _col_or_empty(pos_col, "part_of_speech"),
        ]

        notes: List[Dict[str, Any]] = []
        seen: set[str] = set()
        for raw_hz in hanzi_list:
            hz = str(raw_hz or "").strip()
            if not hz or hz in seen:
                continue
            seen.add(hz)
            rows = conn.execute(
                f"SELECT {', '.join(select_parts)} "
                f"FROM {db._quote_ident('hsk_vocab')} "
                f"WHERE TRIM(CAST({db._quote_ident(hanzi_col)} AS TEXT)) = ? "
                f"ORDER BY rowid ASC",
                (hz,),
            ).fetchall()
            if not rows:
                continue

            readings: List[str] = []
            entries: List[str] = []
            homograph_indices: List[str] = []
            level_labels: List[str] = []
            unique_levels: set[str] = set()
            has_homograph_marker = False
            has_cross_level_label = False

            for r in rows:
                entry_val = str(r["entry"] or "").strip() or hz
                homo_val = _format_homograph_value(r["homograph"])
                lvl_raw = normalize_hsk_level(r["level"]) or str(r["level"] or "").strip()
                lvl_lbl = str(r["level_label"] or "").strip() or lvl_raw
                pinyin_val = str(r["pinyin"] or "").strip()
                pos_val = str(r["part_of_speech"] or "").strip()
                defn_short = short_definition(r["defn"], 45)

                if homo_val:
                    has_homograph_marker = True
                    if homo_val not in homograph_indices:
                        homograph_indices.append(homo_val)
                if entry_val not in entries:
                    entries.append(entry_val)
                if lvl_raw:
                    unique_levels.add(lvl_raw)
                if lvl_lbl and lvl_lbl not in level_labels:
                    level_labels.append(lvl_lbl)
                if lvl_lbl and (re.search(r"[（(]", lvl_lbl) or (lvl_raw and lvl_lbl != lvl_raw)):
                    has_cross_level_label = True

                if len(readings) < 6:
                    entry_prefix = f"{entry_val} " if entry_val != hz else ""
                    lvl_tag = f"[HSK {lvl_lbl}] " if lvl_lbl else ""
                    pos_tag = f" [{pos_val}]" if pos_val else ""
                    readings.append(f"{entry_prefix}{lvl_tag}{pinyin_val}{pos_tag} — {defn_short}".strip())

            is_homograph = len(rows) > 1 or has_homograph_marker
            is_cross_level = len(unique_levels) > 1 or has_cross_level_label
            if not (is_homograph or is_cross_level):
                continue

            notes.append(
                {
                    "hanzi": hz,
                    "entries_count": len(rows),
                    "readings": readings,
                    "entries": entries,
                    "homograph_indices": homograph_indices,
                    "level_labels": level_labels,
                    "is_homograph": is_homograph,
                    "is_cross_level": is_cross_level,
                }
            )
        return notes
    finally:
        conn.close()


@tool
def get_hsk_vocab(
    query: str = "",
    level: Optional[Union[str, int]] = None,
    hsk_level: Optional[Union[str, int]] = None,
    pos: Optional[str] = None,
    part_of_speech: Optional[str] = None,
    char_length: Optional[int] = None,
    randomize: bool = False,
    sort_by: Optional[str] = None,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mengambil kosakata, lookup Hanzi/Pinyin/arti, flashcard, atau soal kuis HSK 3.0 dari tabel SQLite `hsk_vocab`.

    Panduan parameter:
    - `query`: isi Hanzi (misal '不好意思', '中', '会' untuk exact lookup beserta homograf), Pinyin (misal 'baozi'), atau kata kunci arti Bahasa Inggris (misal 'tea', 'eat', 'food', 'family'). Kosongkan jika hanya memfilter berdasarkan level/kelas kata atau membuat kuis acak.
    - `level`: filter level HSK ('1'-'6', 'HSK 3', 'tingkat 4', atau '7'/'8'/'9'/'7-9'/'lanjutan' yang otomatis dipetakan ke '7-9').
    - `pos`: filter kelas kata Indonesia/Inggris/Mandarin (misal 'kata kerja'/'verb', 'kata benda'/'noun', 'kata sifat'/'adjective', 'kata keterangan'/'adverb', 'kata satuan'/'measure word', 'kata ganti', 'kata hubung', 'preposisi', 'partikel', 'bilangan', 'kata seru', atau 'idiom'/'frasa'/'chengyu').
    - `char_length`: opsional filter jumlah karakter Hanzi (1-4).
    - `randomize`: set `True` saat membuat kuis, latihan soal, atau meminta kosakata acak agar tidak mengulang kata awal alfabet.
    """
    records = query_hsk_records(
        query=query,
        level=level,
        hsk_level=hsk_level,
        pos=pos,
        part_of_speech=part_of_speech,
        char_length=char_length,
        randomize=randomize,
        sort_by=sort_by,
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
    hsk_level: Optional[Union[str, int]] = None,
    pos: Optional[str] = None,
    part_of_speech: Optional[str] = None,
    char_length: Optional[int] = None,
    group_by: str = "level",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah total, distribusi per level (1..6, 7-9), distribusi kelas kata, atau distribusi panjang karakter (1-4 huruf) di tabel `hsk_vocab`."""
    db.ensure_db_initialized()
    target_level = level if level is not None and str(level).strip() != "" else hsk_level
    target_pos = pos if pos is not None and str(pos).strip() != "" else part_of_speech

    conn = db._connect()
    try:
        actual_columns = db._get_table_columns(conn, "hsk_vocab")
        if not actual_columns:
            return json.dumps(
                {
                    "table": "hsk_vocab",
                    "aggregate": {
                        "table": "hsk_vocab",
                        "total_count": 0,
                        "filters_applied": {},
                        "available_columns": [],
                        "group_by_column": None,
                        "groups": [],
                        "numeric_stats": None,
                    },
                },
                ensure_ascii=False,
            )

        where_clauses, where_params, applied_filters = _build_hsk_where(
            actual_columns=actual_columns,
            level=target_level,
            pos=target_pos,
            char_length=char_length,
            table_alias="",
        )
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM {db._quote_ident('hsk_vocab')} {where_sql}",
            where_params,
        ).fetchone()
        total_count = int(total_row["cnt"]) if total_row else 0

        grp_key = (group_by or "level").strip().lower()
        resolved_group_col: Optional[str] = None
        groups: List[Dict[str, Any]] = []

        if grp_key in ("char_length", "hanzi_length", "length", "panjang", "panjang_karakter"):
            hanzi_col = db._resolve_column_name("hanzi", actual_columns)
            if hanzi_col:
                resolved_group_col = "char_length"
                len_expr = f"LENGTH(TRIM(COALESCE(CAST({db._quote_ident(hanzi_col)} AS TEXT), '')))"
                rows = conn.execute(
                    f"SELECT {len_expr} AS group_value, COUNT(*) AS cnt "
                    f"FROM {db._quote_ident('hsk_vocab')} {where_sql} "
                    f"GROUP BY group_value ORDER BY group_value ASC",
                    where_params,
                ).fetchall()
                groups = [{"value": int(r["group_value"]), "count": int(r["cnt"])} for r in rows]
        elif grp_key in ("pos", "part_of_speech", "kelas_kata"):
            pos_col = db._resolve_column_name("part_of_speech", actual_columns)
            if pos_col:
                resolved_group_col = pos_col
                pos_expr = (
                    f"COALESCE(NULLIF(TRIM(CAST({db._quote_ident(pos_col)} AS TEXT)), ''), "
                    f"'(kosong / frasa-idiom)')"
                )
                rows = conn.execute(
                    f"SELECT {pos_expr} AS group_value, COUNT(*) AS cnt "
                    f"FROM {db._quote_ident('hsk_vocab')} {where_sql} "
                    f"GROUP BY group_value ORDER BY cnt DESC, group_value ASC LIMIT 50",
                    where_params,
                ).fetchall()
                groups = [{"value": str(r["group_value"]), "count": int(r["cnt"])} for r in rows]
        else:
            target_col_key = "level" if grp_key in ("level", "hsk_level", "hsk") else grp_key
            resolved_col = db._resolve_column_name(target_col_key, actual_columns)
            if resolved_col:
                resolved_group_col = resolved_col
                col_expr = (
                    f"COALESCE(NULLIF(TRIM(CAST({db._quote_ident(resolved_col)} AS TEXT)), ''), '(kosong)')"
                )
                rows = conn.execute(
                    f"SELECT {col_expr} AS group_value, COUNT(*) AS cnt "
                    f"FROM {db._quote_ident('hsk_vocab')} {where_sql} "
                    f"GROUP BY group_value ORDER BY cnt DESC, group_value ASC LIMIT 50",
                    where_params,
                ).fetchall()
                raw_groups = [{"value": str(r["group_value"]), "count": int(r["cnt"])} for r in rows]
                if resolved_col.lower() in ("level", "hsk_level"):
                    raw_groups.sort(
                        key=lambda g: (
                            _LEVEL_SORT_ORDER.get(normalize_hsk_level(g["value"]) or "", 99),
                            g["value"],
                        )
                    )
                groups = raw_groups

        return json.dumps(
            {
                "table": "hsk_vocab",
                "aggregate": {
                    "table": "hsk_vocab",
                    "total_count": total_count,
                    "filters_applied": applied_filters,
                    "available_columns": actual_columns,
                    "group_by_column": resolved_group_col,
                    "groups": groups,
                    "numeric_stats": None,
                },
            },
            ensure_ascii=False,
        )
    finally:
        conn.close()
