"""Guardrail domain deterministik (0 panggilan LLM) untuk HanTong AI."""

import re
from typing import Tuple

GUARDRAIL_REJECTION_MESSAGE = (
    "Maaf, permintaan Anda berada di luar fungsi resmi **HanTong AI**. "
    "Platform ini dibatasi khusus untuk membantu pembelajaran dan eksplorasi seputar "
    "Bahasa Mandarin serta budaya Tiongkok melalui 6 modul resmi:\n"
    "1. **HSK Quiz & Ujian Arena** — latihan, kuis, dan ujian kosakata HSK 1–9\n"
    "2. **Hanzi Stroke & Disambiguator Lab** — bedah radikal, urutan goresan, etimologi, dan perbandingan Hanzi mirip\n"
    "3. **Mandarin Social Context Translator** — terjemahan & tata bahasa Indonesia ↔ Mandarin sesuai konteks sosial\n"
    "4. **C-Drama & C-Movie Matchmaker** — rekomendasi drama & film Tiongkok sesuai waktu luang & mood\n"
    "5. **Chinese Culinary Decider** — rekomendasi kuliner khas Tiongkok dengan filter pantangan\n"
    "6. **Mandarin Shopping Advisor** — kurasi produk, audit kualitas, dan bundling budget e-commerce Tiongkok\n\n"
    "Silakan ajukan pertanyaan atau masukkan teks yang relevan dengan salah satu dari 6 modul tersebut."
)

_CJK_RE = re.compile(r"[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_PINYIN_TONE_RE = re.compile(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛ]")

_PURE_TRANSLATION_INTENT_RE = re.compile(
    r"\b(?:terjemah\w*|translate|artikan|bahasa\s+mandarin(?:nya)?|ke\s+(?:bahasa\s+)?mandarin)\b",
    re.IGNORECASE,
)

# Pola pemrograman, matematika, sains keras -> selalu ditolak bila meminta solusi/kode/rumus.
_HARD_TECH_STEM_RE = re.compile(
    r"(?:"
    r"\b(?:python|javascript|typescript|html|css|golang|rust|php|ruby|swift|kotlin|java|sql\s+query|"
    r"react|vue|angular|nextjs|django|flask|fastapi|nodejs|docker|kubernetes|"
    r"coding|koding|pemrograman|source\s+code|kode\s+program|buatkan\s+kode|tulis\s+kode|"
    r"debug|algoritma|sorting\s+(?:array|list)|binary\s+search|machine\s+learning|neural\s+network|"
    r"kalkulus|calculus|integral|turunan\s+fungsi|diferensial|limit\s+fungsi|matriks|aljabar|"
    r"trigonometri|logaritma|persamaan\s+kuadrat|pythagoras|matematika|fisika|kimia|biologi|"
    r"hukum\s+newton|termodinamika|elektromagnet|stoikiometri|molaritas|tabel\s+periodik|"
    r"fotosintesis|mitosis|teori\s+evolusi)\b"
    r"|\b(?:rumus|soal)\s+(?:matematika|fisika|kimia|kalkulus)\b"
    r"|\b(?:luas)\s+(?:segitiga|lingkaran|persegi)\b"
    r"|\b(?:volume)\s+(?:kubus|balok|tabung|bola)\b"
    r"|\b(?:def|function)\s+\w+\s*\("
    r"|\b(?:console\.log|print)\s*\("
    r"|(?:^|\W)(?:c\+\+|c#)(?=\W|$)"
    r"|\bd/dx\b|\bf\(x\)|[∫∑]"
    r")",
    re.IGNORECASE,
)

_CODE_OR_SOLVE_ACTION_RE = re.compile(
    r"\b(?:buatkan\s+kode|tulis\s+kode|coding|koding|script|skrip|fungsi|program|hitung|selesaikan|kerjakan|tentukan\s+nilai|cari\s+nilai|turunan|integral)\b",
    re.IGNORECASE,
)

_OFF_DOMAIN_GENERAL_RE = re.compile(
    r"(?:"
    r"\b(?:politik|pemilu|pilpres|pilkada|presiden|menteri|partai\s+politik|dpr|"
    r"berita\s+(?:hari\s+ini|terbaru|terkini|politik|dunia)|geopolitik|"
    r"perang\s+(?:dunia|ukraina|gaza)|saham|ihsg|bitcoin|crypto|kripto|forex|trading|"
    r"kebijakan\s+pajak|diagnosa|diagnosis|resep\s+obat|dosis\s+obat|konsultasi\s+dokter|"
    r"hukum\s+(?:pidana|perdata)|"
    r"rendang|nasi\s+goreng|nasi\s+padang|sate\s+padang|soto\s+(?:ayam|betawi)|"
    r"gado-?gado|rawon|pempek|gudeg|seblak|bakso|pasta|spaghetti|carbonara|lasagna|"
    r"pizza|burger|steak|sushi|ramen|udon|takoyaki|kimchi|bibimbap|tteokbokki|"
    r"tom\s+yum|pad\s+thai|biryani|croissant|tiramisu|"
    r"resep\s+masakan\s+(?:indonesia|jepang|korea|italia|barat|padang|jawa|sunda)|"
    r"buatkan\s+(?:puisi|cerpen|pantun|lirik|esai|essay|makalah|skripsi|cv|resume|surat\s+lamaran)|"
    r"ceritakan\s+(?:dongeng|lelucon|humor|kisah\s+horor)|lelucon|tebak-?tebakan|"
    r"zodiak|horoskop|arti\s+mimpi|prakiraan\s+cuaca|cuaca\s+(?:hari\s+ini|besok)|"
    r"sepak\s+bola|liga\s+(?:inggris|spanyol|champions)|piala\s+dunia|"
    r"siapa\s+(?:penemu|pencipta|presiden)|apa\s+ibu\s+kota|"
    r"sejarah\s+(?:romawi|yunani|mesir|eropa|majapahit)|dinosaurus|tata\s+surya|merakit\s+pc)\b"
    r")",
    re.IGNORECASE,
)

_IN_DOMAIN_RE = re.compile(
    r"\b(?:"
    r"mandarin|tiongkok|china|cina|hanzi|pinyin|radikal|radical|bushou|goresan|stroke|strokes|etimologi|"
    r"hsk|kuis|quiz|ujian|kosakata|vocab|vocabulary|flashcard|hafalan|"
    r"terjemah\w*|translate|artikan|kalimat|tata\s+bahasa|grammar|sopan|kasual|"
    r"drama|c-?drama|c-?movie|film|movie|serial|tontonan|nonton|sinopsis|xianxia|wuxia|"
    r"kuliner|makanan|masakan|hidangan|menu|restoran|pedas|sichuan|dimsum|hotpot|tofu|halal|"
    r"belanja|shopping|produk|taobao|1688|tmall|jd|e-?commerce|harga|diskon|budget|bundling"
    r")\b",
    re.IGNORECASE,
)

_MATH_EQUATION_RE = re.compile(
    r"(?:^\s*\d+(?:\.\d+)?\s*[\+\-\*\/\^]\s*\d+(?:\.\d+)?(?:\s*=\s*\?)?\s*$|"
    r"\b(?:hitung|berapakah)\s+\d+\s*[\+\-\*\/x]\s*\d+)",
    re.IGNORECASE,
)


def check_domain_scope(text: str) -> Tuple[bool, str]:
    """Memvalidasi secara deterministik (0 LLM) apakah input masuk ke 6 modul resmi HanTong AI."""
    raw = (text or "").strip()
    if not raw:
        return False, GUARDRAIL_REJECTION_MESSAGE

    # 1. Blokir keras permintaan kode pemrograman, matematika, kalkulus, fisika, kimia, biologi
    if _HARD_TECH_STEM_RE.search(raw):
        is_pure_translate = bool(_PURE_TRANSLATION_INTENT_RE.search(raw)) and not bool(
            _CODE_OR_SOLVE_ACTION_RE.search(raw)
        )
        if not is_pure_translate:
            return False, GUARDRAIL_REJECTION_MESSAGE

    if _MATH_EQUATION_RE.search(raw):
        return False, GUARDRAIL_REJECTION_MESSAGE

    # 2. Izinkan teks dengan karakter CJK/Hanzi atau Pinyin bernada
    if _CJK_RE.search(raw) or _PINYIN_TONE_RE.search(raw):
        return True, ""

    # 3. Blokir topik umum di luar domain (politik, resep non-Tiongkok, obrolan generik, dll.)
    if _OFF_DOMAIN_GENERAL_RE.search(raw):
        if _PURE_TRANSLATION_INTENT_RE.search(raw):
            return True, ""
        return False, GUARDRAIL_REJECTION_MESSAGE

    # 4. Izinkan kata kunci resmi dari 6 modul
    if _IN_DOMAIN_RE.search(raw):
        return True, ""

    # 5. Kalimat sehari-hari netral tetap diizinkan (untuk translator maupun sesi uji normal)
    return True, ""
