"""Single Source of Truth deterministik untuk Mandarin Sentence & Translator Agent (Studio + LangGraph).

Menggabungkan pencarian korpus terindeks FTS5 pada tabel SQLite `sentences` (72.617 baris dari
`02_mandarin_sentences.csv`), deduplikasi duplikat eksak + tipis tanda baca, pembersihan placeholder
`grammar_note`, parsing 15+ kategori multi-label (`;` & koma), deteksi skrip Traditional vs Simplified,
serta fallback terjemahan deterministik di atas fondasi `backend/core/domain_utils.py`.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from langchain_core.tools import tool

from backend.core import db
from backend.core.db import get_table_aggregate
from backend.core.domain_utils import (
    StudioQueryResult,
    format_relaxed_notice,
    normalize_plain,
    normalize_punctuation_stripped,
    strip_internal_fields,
    to_pinyin,
)

TABLE = "sentences"

SENTENCE_COLUMNS: Tuple[str, ...] = (
    "sentence_id",
    "id",
    "mandarin",
    "chinese",
    "zh",
    "sentence_zh",
    "hanzi",
    "text",
    "pinyin",
    "pronunciation",
    "indonesian",
    "meaning_id",
    "english",
    "translation",
    "meaning",
    "category",
    "topic",
    "context",
    "tag",
    "grammar_note",
    "note",
    "explanation",
)

SELECTED_COLUMNS: List[str] = [
    "category",
    "mandarin",
    "pinyin",
    "indonesian",
    "grammar_note",
]

PLACEHOLDER_GRAMMAR_NOTE = "Pola tata bahasa khusus belum teridentifikasi."

_MINI_GLOSSARY_ID_TO_ZH: Dict[str, Tuple[str, str]] = {
    "terima kasih": ("谢谢", "xièxie"),
    "halo": ("你好", "nǐ hǎo"),
    "maaf": ("不好意思", "bù hǎoyìsi"),
    "permisi": ("请问", "qǐngwèn"),
    "makan": ("吃", "chī"),
    "minum": ("喝", "hē"),
    "teh": ("茶", "chá"),
    "air": ("水", "shuǐ"),
    "kopi": ("咖啡", "kāfēi"),
    "pedas": ("辣", "là"),
    "tidak pedas": ("不辣", "bú là"),
    "sedikit pedas": ("少辣", "shǎo là"),
    "murah": ("便宜", "piányi"),
    "enak": ("好吃", "hǎochī"),
    "menu": ("菜单", "càidān"),
    "tolong": ("请", "qǐng"),
    "saya": ("我", "wǒ"),
    "kami": ("我们", "wǒmen"),
    "belajar": ("学习", "xuéxí"),
    "mandarin": ("中文", "Zhōngwén"),
    "terlambat": ("迟到了", "chídào le"),
    "datang": ("来", "lái"),
    "kelas": ("上课", "shàngkè"),
    "tugas": ("作业", "zuòyè"),
    "rapat": ("开会", "kāihuì"),
    "diskon": ("打折", "dǎzhé"),
    "harga": ("价格", "jiàgé"),
    "pesan": ("点菜", "diǎncài"),
    "tagihan": ("结账", "jiézhàng"),
    "stok": ("现货", "xiànhuò"),
}

# Pemetaan alias kategori lintas CSV (`02_mandarin_sentences.csv`) & fallback dummy (`db.py`)
CATEGORY_ALIASES: Dict[str, Tuple[str, ...]] = {
    "Daily Conversation": ("daily conversation", "percakapan sehari-hari", "harian", "sehari hari"),
    "Time and Date": ("time and date", "waktu", "tanggal", "jam"),
    "Questions": ("questions", "pertanyaan", "tanya"),
    "Food and Drinks": ("food and drinks", "makanan", "minuman", "memesan makanan", "memesan_makanan", "kuliner"),
    "Family": ("family", "keluarga"),
    "Weather and Nature": ("weather and nature", "cuaca", "alam"),
    "Health and Body": ("health and body", "kesehatan", "tubuh", "sakit"),
    "Shopping": ("shopping", "belanja", "tawar", "toko"),
    "Education": ("education", "pendidikan", "sekolah", "kuliah", "belajar"),
    "Travel and Transportation": ("travel and transportation", "perjalanan", "transportasi", "wisata"),
    "Work and Career": ("work and career", "kerja", "kantor", "pekerjaan", "karir"),
    "Personal Info": ("personal info", "informasi pribadi", "pribadi", "profil"),
    "Places and Direction": ("places and direction", "tempat", "arah", "lokasi"),
    "Politeness": ("politeness", "kesopanan", "sopan"),
    "Greetings": ("greetings", "sapaan", "salam"),
    "Philosophy": ("philosophy", "filosofi"),
}

# Pasangan karakter pembeda umum Simplified vs Traditional yang saling eksklusif
# (karakter ambigu kontekstual seperti 面, 干, 后, 发, 里, 只, 表, 周, 台, 复 disisihkan).
_SCRIPT_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("们", "們"), ("这", "這"), ("说", "說"), ("会", "會"), ("来", "來"), ("时", "時"), ("过", "過"), ("为", "為"),
    ("国", "國"), ("学", "學"), ("对", "對"), ("关", "關"), ("开", "開"), ("点", "點"), ("头", "頭"), ("见", "見"),
    ("经", "經"), ("动", "動"), ("实", "實"), ("当", "當"), ("长", "長"), ("进", "進"), ("体", "體"),
    ("从", "從"), ("现", "現"), ("样", "樣"), ("还", "還"), ("间", "間"), ("话", "話"), ("问", "問"), ("谢", "謝"),
    ("请", "請"), ("机", "機"), ("车", "車"), ("钱", "錢"), ("买", "買"), ("卖", "賣"), ("书", "書"), ("写", "寫"),
    ("读", "讀"), ("听", "聽"), ("试", "試"), ("让", "讓"), ("给", "給"), ("错", "錯"), ("该", "該"), ("觉", "覺"),
    ("么", "麼"), ("与", "與"), ("于", "於"), ("无", "無"), ("种", "種"), ("讲", "講"),
    ("课", "課"), ("业", "業"), ("师", "師"), ("级", "級"), ("题", "題"), ("边", "邊"), ("门", "門"), ("电", "電"),
    ("语", "語"), ("认", "認"), ("识", "識"), ("图", "圖"), ("馆", "館"), ("画", "畫"), ("乐", "樂"), ("气", "氣"),
    ("风", "風"), ("鱼", "魚"), ("鸟", "鳥"), ("马", "馬"), ("龙", "龍"), ("东", "東"), ("网", "網"),
    ("视", "視"), ("脑", "腦"), ("贵", "貴"), ("块", "塊"), ("饿", "餓"), ("饱", "飽"), ("饭", "飯"),
    ("汤", "湯"), ("鸡", "雞"), ("鸭", "鴨"), ("猪", "豬"), ("虾", "蝦"), ("盘", "盤"), ("床", "牀"), ("厕", "廁"),
    ("医", "醫"), ("药", "藥"), ("爱", "愛"), ("欢", "歡"), ("记", "記"), ("须", "須"), ("够", "夠"),
    ("结", "結"), ("继", "繼"), ("续", "續"), ("备", "備"), ("决", "決"), ("选", "選"), ("择", "擇"),
    ("帮", "幫"), ("响", "響"), ("济", "濟"), ("艺", "藝"), ("术", "術"),
    ("环", "環"), ("条", "條"), ("验", "驗"), ("态", "態"), ("习", "習"), ("惯", "慣"), ("兴", "興"),
    ("计", "計"), ("离", "離"), ("质", "質"), ("标", "標"), ("围", "圍"),
    ("构", "構"), ("联", "聯"), ("区", "區"), ("简", "簡"), ("单", "單"),
    ("杂", "雜"), ("难", "難"), ("伤", "傷"), ("担", "擔"), ("紧", "緊"), ("张", "張"), ("满", "滿"),
    ("烦", "煩"), ("号", "號"), ("岁", "歲"), ("码", "碼"),
    ("热", "熱"), ("凉", "涼"), ("净", "淨"), ("脏", "髒"), ("红", "紅"), ("蓝", "藍"),
    ("绿", "綠"), ("黄", "黃"), ("旧", "舊"), ("轻", "輕"), ("远", "遠"),
    ("飞", "飛"), ("站", "站"), ("场", "場"), ("银", "銀"), ("铁", "鐵"), ("桥", "橋"),
    ("护", "護"), ("签", "簽"), ("证", "證"), ("订", "訂"), ("宾", "賓"), ("厅", "廳"), ("厨", "廚"),
    ("卧", "臥"), ("灯", "燈"), ("镜", "鏡"), ("纸", "紙"), ("笔", "筆"),
    ("伞", "傘"), ("裤", "褲"), ("袜", "襪"), ("衬", "襯"), ("颜", "顏"),
    ("声", "聲"), ("剧", "劇"), ("赛", "賽"), ("赢", "贏"), ("输", "輸"),
    ("练", "練"), ("运", "運"), ("篮", "籃"), ("烧", "燒"), ("咸", "鹹"), ("鲜", "鮮"),
    ("盐", "鹽"), ("酱", "醬"), ("葱", "蔥"), ("姜", "薑"), ("苹", "蘋"), ("樱", "櫻"),
    ("树", "樹"), ("叶", "葉"), ("岛", "島"), ("阳", "陽"), ("阴", "陰"), ("雾", "霧"),
    ("节", "節"), ("刚", "剛"), ("总", "總"), ("却", "卻"), ("虽", "雖"), ("仅", "僅"), ("极", "極"),
    ("确", "確"), ("应", "應"), ("愿", "願"), ("懒", "懶"), ("聪", "聰"), ("礼", "禮"),
    ("诚", "誠"), ("谦", "謙"), ("虚", "虛"), ("骄", "驕"), ("穷", "窮"),
    ("强", "強"), ("稳", "穩"), ("险", "險"), ("杀", "殺"), ("战", "戰"), ("争", "爭"), ("胜", "勝"), ("败", "敗"),
    ("军", "軍"), ("规", "規"), ("则", "則"), ("权", "權"), ("义", "義"), ("责", "責"), ("职", "職"),
    ("厂", "廠"), ("农", "農"), ("贸", "貿"), ("税", "稅"), ("贷", "貸"), ("账", "賬"),
    ("户", "戶"), ("汇", "匯"), ("兑", "兌"), ("换", "換"), ("赔", "賠"), ("偿", "償"), ("赚", "賺"),
    ("亏", "虧"), ("费", "費"), ("价", "價"), ("赠", "贈"), ("奖", "獎"), ("励", "勵"),
    ("罚", "罰"), ("评", "評"), ("赞", "贊"), ("扬", "揚"), ("骂", "罵"), ("骗", "騙"),
    ("抢", "搶"), ("报", "報"), ("导", "導"), ("编", "編"), ("辑", "輯"), ("译", "譯"), ("录", "錄"),
    ("传", "傳"), ("递", "遞"), ("询", "詢"), ("叹", "嘆"), ("梦", "夢"),
    ("驾", "駕"), ("驶", "駛"), ("转", "轉"), ("弯", "彎"), ("横", "橫"), ("竖", "豎"), ("圆", "圓"),
    ("宽", "寬"), ("浅", "淺"), ("迟", "遲"), ("软", "軟"), ("细", "細"), ("鬆", "鬆"),
    ("亮", "亮"), ("浊", "濁"), ("静", "靜"), ("闹", "鬧"), ("闲", "閒"),
    ("痒", "癢"), ("晕", "暈"), ("肿", "腫"), ("疗", "療"), ("壮", "壯"),
    ("爷", "爺"), ("儿", "兒"), ("孙", "孫"), ("亲", "親"), ("邻", "鄰"), ("领", "領"),
    ("属", "屬"), ("员", "員"), ("专", "專"), ("诗", "詩"), ("词", "詞"), ("戏", "戲"),
    ("几", "幾"), ("万", "萬"), ("亿", "億"), ("俩", "倆"), ("个", "個"), ("双", "雙"),
    ("颗", "顆"), ("辆", "輛"), ("栋", "棟"), ("层", "層"), ("项", "項"), ("类", "類"),
    ("顿", "頓"), ("遍", "遍"), ("阵", "陣"), ("并", "並"), ("将", "將"), ("凭", "憑"),
    ("据", "據"), ("顺", "順"), ("违", "違"), ("连", "連"), ("纵", "縱"), ("倘", "倘"),
    ("宁", "寧"), ("岂", "豈"),
)
_SIMP_ONLY_CHARS = frozenset(s for s, t in _SCRIPT_PAIRS if s != t)
_TRAD_ONLY_CHARS = frozenset(t for s, t in _SCRIPT_PAIRS if s != t)

_CJK_CHARS_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_CJK_CHAR_CLASS = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_CJK_PUNCT_CLASS = r"？！。，、：；「」『』《》【】（）…"
_INVISIBLE_TRANSLATION_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_CONTROL_CHARS_TRANSLATION_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_PINYIN_TONE_MARK_RE = re.compile(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛ]")
_PINYIN_TONE_TRANSLATION = str.maketrans(
    {
        "ā": "a", "á": "a", "ǎ": "a", "à": "a",
        "ē": "e", "é": "e", "ě": "e", "è": "e",
        "ī": "i", "í": "i", "ǐ": "i", "ì": "i",
        "ō": "o", "ó": "o", "ǒ": "o", "ò": "o",
        "ū": "u", "ú": "u", "ǔ": "u", "ù": "u",
        "ǖ": "v", "ǘ": "v", "ǚ": "v", "ǜ": "v", "ü": "v",
        "Ā": "a", "Á": "a", "Ǎ": "a", "À": "a",
        "Ē": "e", "É": "e", "Ě": "e", "È": "e",
        "Ī": "i", "Í": "i", "Ǐ": "i", "Ì": "i",
        "Ō": "o", "Ó": "o", "Ǒ": "o", "Ò": "o",
        "Ū": "u", "Ú": "u", "Ǔ": "u", "Ù": "u",
        "Ǖ": "v", "Ǘ": "v", "Ǚ": "v", "Ǜ": "v", "Ü": "v",
    }
)
_PINYIN_SYLLABLE_RE = re.compile(
    r"^(?:"
    r"(?:zh|ch|sh|[bpmfdtnlgkhjqxrzcsyw])"
    r"(?:iang|iong|uang|ueng|ang|eng|ing|ong|iao|ian|uan|uai|uei|iou|ia|ie|io|iu|ua|uo|ui|ue|ve|ai|ei|ao|ou|an|en|in|un|vn|er|[aeiouvaeo])"
    r"|"
    r"(?:ang|eng|ing|ong|iao|ian|uan|ai|ei|ao|ou|an|en|er|[aeo])"
    r")$"
)
_PRESERVED_LATIN_LOANWORDS = frozenset(
    {
        "wifi", "wi-fi", "pdf", "ktv", "hsk", "atm", "qr", "qris", "vip", "mrt", "lrt",
        "gps", "usb", "sim", "vpn", "whatsapp", "wechat", "alipay", "iphone", "ipad",
        "youtube", "tiktok", "email", "e-mail", "ok", "tv", "ac", "wc", "app", "cafe",
        "coffee", "taxi", "hotel", "powerbank", "bluetooth", "earbud", "earbuds",
        "headset", "laptop", "cny", "rmb", "idr", "usd", "bmi", "kfc", "spa", "pc",
        "cpu", "ram", "ssd", "url", "pin", "otp", "ai", "5g", "4g",
    }
)
_COMMON_ID_STARTERS = frozenset(
    {
        "kamu", "aku", "saya", "anda", "kita", "kami", "dia", "mereka", "ini", "itu",
        "apa", "siapa", "mana", "kapan", "kenapa", "mengapa", "bagaimana", "gimana",
        "tolong", "maaf", "permisi", "terima", "terimakasih", "apakah", "bisakah",
        "bolehkah", "kalau", "jika", "mau", "ingin", "di", "ke", "dari", "ada",
    }
)
_SOURCE_SPECIAL_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-_.+/][A-Za-z0-9]+)*")
_PARENS_SEGMENT_RE = re.compile(r"[(\（]([^()（）]{1,80})[)\）]")
_FULLWIDTH_TO_ASCII_PINYIN_PUNCT = str.maketrans(
    {
        "？": "?",
        "！": "!",
        "。": ".",
        "，": ",",
        "、": ",",
        "；": ";",
        "：": ":",
    }
)
_PLACEHOLDER_LOWER = PLACEHOLDER_GRAMMAR_NOTE.strip().lower()


def is_meaningful_grammar_note(note: Any) -> bool:
    """Mengembalikan False jika `grammar_note` kosong atau masih berupa teks placeholder CSV."""
    if note is None:
        return False
    text = str(note).strip()
    if not text:
        return False
    return text.lower() != _PLACEHOLDER_LOWER


def clean_grammar_note(note: Any) -> str:
    """Mengubah placeholder `Pola tata bahasa khusus belum teridentifikasi.` menjadi string kosong."""
    return str(note).strip() if is_meaningful_grammar_note(note) else ""


def parse_sentence_categories(raw_category: Any) -> List[str]:
    """Memecah kategori multi-label `;` sekaligus merapikan typo koma (`Personal Info, Questions`)."""
    if raw_category is None:
        return []
    text = str(raw_category).strip()
    if not text:
        return []
    parts: List[str] = []
    seen: set[str] = set()
    for raw_part in re.split(r"[;,\n]+", text):
        cleaned = raw_part.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            parts.append(cleaned)
    return parts


def detect_cjk_script(text: Any) -> str:
    """Mendeteksi aksara CJK secara O(n): 'simplified', 'traditional', 'mixed', atau 'neutral'."""
    raw = str(text or "")
    simp_hits = 0
    trad_hits = 0
    for ch in raw:
        if ch in _SIMP_ONLY_CHARS:
            simp_hits += 1
        elif ch in _TRAD_ONLY_CHARS:
            trad_hits += 1
    if simp_hits > 0 and trad_hits == 0:
        return "simplified"
    if trad_hits > 0 and simp_hits == 0:
        return "traditional"
    if simp_hits > 0 and trad_hits > 0:
        return "mixed"
    return "neutral"


def _sentence_dedup_key(mandarin: str, strip_punctuation: bool) -> str:
    if strip_punctuation:
        key = normalize_punctuation_stripped(mandarin)
        if key:
            return key
    return re.sub(r"\s+", "", mandarin).lower()


def dedupe_sentences(
    rows: Sequence[Dict[str, Any]],
    *,
    strip_punctuation: bool = True,
    prefer_meaningful_grammar: bool = True,
    prefer_script: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Mendeduplikasi kalimat Mandarin (eksak maupun variasi tanda baca seperti `一切都好！` vs `一切都好。`).

    Menjaga urutan kemunculan pertama sambil mengganti wakil bila duplikat berikutnya punya
    `grammar_note` bermakna atau skrip yang sesuai `prefer_script`.
    """
    unique: List[Dict[str, Any]] = []
    slot_by_key: Dict[str, int] = {}
    rank_by_key: Dict[str, Tuple[int, int]] = {}

    for item in rows or ():
        if not isinstance(item, dict):
            continue
        mandarin_raw = str(item.get("mandarin") or "").strip()
        if not mandarin_raw:
            unique.append(item)
            continue

        key = _sentence_dedup_key(mandarin_raw, strip_punctuation=strip_punctuation)
        grammar_rank = 1 if (prefer_meaningful_grammar and is_meaningful_grammar_note(item.get("grammar_note"))) else 0
        script_val = str(item.get("script_type") or detect_cjk_script(mandarin_raw))
        script_rank = 1 if (prefer_script and script_val == prefer_script) else 0
        rank = (grammar_rank, script_rank)

        if key not in slot_by_key:
            slot_by_key[key] = len(unique)
            rank_by_key[key] = rank
            unique.append(item)
        elif rank > rank_by_key[key]:
            rank_by_key[key] = rank
            unique[slot_by_key[key]] = item

    return unique


def normalize_translation_input(text: Any, *, max_length: int = 800) -> str:
    """Membersihkan teks input dari karakter invisible/kontrol dan spasi liar dengan menjaga tanda baca & serapan."""
    if text is None:
        return ""
    raw = str(text)
    cleaned = _INVISIBLE_TRANSLATION_RE.sub("", raw)
    cleaned = cleaned.replace("\u00a0", " ").replace("\t", " ")
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _CONTROL_CHARS_TRANSLATION_RE.sub("", cleaned)

    lines = [re.sub(r"[ \f\v]+", " ", line).strip() for line in cleaned.split("\n")]
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if max_length > 0 and len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip()
    return cleaned


def _strip_paren_non_cjk(text: str) -> str:
    """Menghapus segmen bacaan Latin/Pinyin dalam tanda kurung agar tidak mengganggu deteksi arah."""
    return re.sub(
        rf"[(\（][^()（）{_CJK_CHAR_CLASS}]*[)\）]",
        " ",
        text or "",
    )


def detect_translation_direction(text: str, requested_direction: str = "auto") -> str:
    """Menentukan arah terjemahan ('id_to_zh' atau 'zh_to_id') dengan toleransi anotasi Pinyin dalam kurung."""
    if requested_direction in ("id_to_zh", "zh_to_id"):
        return requested_direction
    raw = normalize_translation_input(text or "", max_length=2000)
    if not _CJK_CHARS_RE.search(raw):
        return "id_to_zh"

    stripped = _strip_paren_non_cjk(raw)
    cjk_count = len(_CJK_CHARS_RE.findall(stripped))
    if cjk_count == 0:
        return "zh_to_id"

    latin_words = re.findall(r"[A-Za-z]+", stripped)
    latin_chars = sum(len(w) for w in latin_words)
    asks_zh_meaning = bool(re.search(r"\b(?:arti|artinya|terjemahkan|maksud|meaning)\b", stripped, re.IGNORECASE))
    if len(latin_words) >= 4 and latin_chars >= cjk_count * 3 and not asks_zh_meaning:
        return "id_to_zh"
    return "zh_to_id"


def _is_pinyin_syllable(token: str) -> bool:
    """Mengembalikan True bila token (berdiakritik/angka nada/polos) merupakan 1 suku kata Pinyin valid."""
    raw = (token or "").strip()
    if not raw or len(raw) > 8:
        return False
    base = re.sub(r"[1-5]$", "", raw)
    if not base or not base.isalpha():
        return False
    # Lindungi kode alfanumerik atau akronim kapital pendek non-Pinyin (PDF, KTV, HSK, ATM, dll.)
    if len(base) >= 2 and base.isupper():
        return False
    plain = base.translate(_PINYIN_TONE_TRANSLATION).lower()
    if not re.fullmatch(r"[a-zv]+", plain):
        return False
    if _PINYIN_SYLLABLE_RE.fullmatch(plain):
        return True
    # Dukungan erhua singkat seperti `nar` / `dianr`
    if len(plain) >= 3 and plain.endswith("r") and _PINYIN_SYLLABLE_RE.fullmatch(plain[:-1]):
        return True
    return False


def _is_pinyin_word(token: str) -> bool:
    """Mengembalikan True bila token merupakan 1 atau rangkaian 2–4 suku kata Pinyin (mis. 'xiexie', 'nihao')."""
    if _is_pinyin_syllable(token):
        return True
    raw = (token or "").strip()
    if not raw or len(raw) > 20 or not raw.isalpha():
        return False
    if len(raw) >= 2 and raw.isupper():
        return False
    plain = raw.translate(_PINYIN_TONE_TRANSLATION).lower()
    if not re.fullmatch(r"[a-zv]{2,20}", plain):
        return False

    n = len(plain)
    dp: List[Optional[int]] = [None] * (n + 1)
    dp[0] = 0
    for i in range(n):
        if dp[i] is None or dp[i] >= 4:  # type: ignore[operator]
            continue
        for j in range(i + 1, min(n, i + 7) + 1):
            sub = plain[i:j]
            if _PINYIN_SYLLABLE_RE.fullmatch(sub):
                next_count = dp[i] + 1  # type: ignore[operator]
                if dp[j] is None or next_count < dp[j]:  # type: ignore[operator]
                    dp[j] = next_count
    return dp[n] is not None and dp[n] <= 4


def _build_source_latin_allowlist(source_text: str) -> set[str]:
    """Membangun allowlist kata serapan/akronim/brand sah yang memang muncul di teks sumber."""
    allowlist: set[str] = set(_PRESERVED_LATIN_LOANWORDS)
    raw = (source_text or "").strip()
    if not raw:
        return allowlist

    entire_source_shouting = raw.isupper() and any(ch.isalpha() for ch in raw)
    for tok in _SOURCE_SPECIAL_TOKEN_RE.findall(raw):
        if not any(ch.isalpha() for ch in tok):
            continue
        low = tok.lower()
        has_marker = bool(re.search(r"[-_.+/0-9]", tok))
        is_acronym = len(tok) >= 2 and len(tok) <= 8 and tok.isupper() and tok.isalpha() and not entire_source_shouting
        is_mixed_case = any(ch.isupper() for ch in tok[1:]) and any(ch.islower() for ch in tok)
        is_proper_noun = (
            len(tok) >= 2
            and tok[0].isupper()
            and tok.isalpha()
            and not _PINYIN_TONE_MARK_RE.search(tok)
            and low not in _COMMON_ID_STARTERS
            and not entire_source_shouting
        )
        if has_marker or is_acronym or is_mixed_case or is_proper_noun or low in _PRESERVED_LATIN_LOANWORDS:
            allowlist.add(low)
            compact = low.replace("-", "")
            if compact:
                allowlist.add(compact)
    return allowlist


def _is_allowlisted_latin_token(token: str, allowlist: set[str]) -> bool:
    low = (token or "").strip().lower()
    if not low:
        return False
    if low in allowlist or low.replace("-", "") in allowlist:
        return True
    if any(ch.isdigit() for ch in low) and not re.fullmatch(r"[a-z]+[1-5]", low):
        return True
    if len(token) >= 2 and token.isupper() and token.isalpha():
        return True
    return False


def _cleanup_cjk_spacing(text: str) -> str:
    """Merapatkan spasi liar antar-Hanzi dan tanda baca CJK tanpa menyentuh spasi di sekitar serapan sah."""
    s = re.sub(r"[ \t]+", " ", text or "").strip()
    s = re.sub(rf"(?<=[{_CJK_CHAR_CLASS}]) +(?=[{_CJK_CHAR_CLASS}])", "", s)
    s = re.sub(rf"(?<=[{_CJK_CHAR_CLASS}]) +(?=[{_CJK_PUNCT_CLASS}])", "", s)
    s = re.sub(rf"(?<=[{_CJK_PUNCT_CLASS}]) +(?=[{_CJK_CHAR_CLASS}])", "", s)
    s = re.sub(rf"(?<=[{_CJK_CHAR_CLASS}]) +(?=[?!.,;:])", "", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def sanitize_translated_mandarin(text: Any, *, source_text: str = "") -> str:
    """Gerbang akhir deterministik yang membersihkan kebocoran Pinyin/Latin di dalam teks Mandarin."""
    raw = normalize_translation_input(text, max_length=2000)
    if not raw or not _CJK_CHARS_RE.search(raw):
        return raw

    allowlist = _build_source_latin_allowlist(source_text)

    # a) Hapus segmen bacaan Pinyin di dalam tanda kurung `(...)` / `（...）`
    def _replace_paren(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if not inner or _CJK_CHARS_RE.search(inner):
            return match.group(0)
        if not re.search(r"[A-Za-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛ]", inner):
            return match.group(0)
        words = re.findall(r"[A-Za-z0-9āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛüÜ-]+", inner)
        if words and all(_is_allowlisted_latin_token(w, allowlist) for w in words):
            return match.group(0)
        if _PINYIN_TONE_MARK_RE.search(inner):
            return " "
        if words and all(_is_pinyin_word(w) for w in words):
            return " "
        return match.group(0)

    cleaned = _PARENS_SEGMENT_RE.sub(_replace_paren, raw)

    # b) Hapus token Latin yang mengandung diakritik nada Pinyin kecuali termasuk allowlist
    toned_token_re = re.compile(
        r"[A-Za-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛüÜ'’]+"
    )

    def _replace_toned(match: re.Match[str]) -> str:
        tok = match.group(0)
        if not _PINYIN_TONE_MARK_RE.search(tok):
            return tok
        if _is_allowlisted_latin_token(tok, allowlist):
            return tok
        return " "

    cleaned = toned_token_re.sub(_replace_toned, cleaned)

    # c) Hapus token/urutan suku kata Pinyin polos yang diapit langsung karakter CJK di kedua sisi
    sandwiched_re = re.compile(
        rf"(?<=[{_CJK_CHAR_CLASS}])\s*([A-Za-z0-9'-]+(?:\s+[A-Za-z0-9'-]+)*)\s*(?=[{_CJK_CHAR_CLASS}])"
    )

    def _replace_sandwiched(match: re.Match[str]) -> str:
        seq = match.group(1)
        parts = [p for p in seq.split() if p]
        if not parts:
            return match.group(0)
        if all(
            not _is_allowlisted_latin_token(p, allowlist) and _is_pinyin_word(p)
            for p in parts
        ):
            return ""
        return match.group(0)

    cleaned = sandwiched_re.sub(_replace_sandwiched, cleaned)

    # d) Rapikan spasi liar antar-Hanzi & tanda baca
    cleaned = _cleanup_cjk_spacing(cleaned)
    return cleaned if cleaned else raw.strip()


def _format_generated_pinyin(zh_text: str) -> str:
    generated = to_pinyin(zh_text)
    if not generated:
        return ""
    formatted = generated.translate(_FULLWIDTH_TO_ASCII_PINYIN_PUNCT)
    formatted = re.sub(r"\s+([?!.,;:])", r"\1", formatted)
    return re.sub(r"\s+", " ", formatted).strip()


def sync_mandarin_pinyin(
    translated_text: str,
    candidate_pinyin: str = "",
    *,
    force_resync: bool = False,
) -> str:
    """Menjaga `pinyin` 100% sinkron dengan `translated_text` bersih."""
    zh = (translated_text or "").strip()
    cjk_count = len(_CJK_CHARS_RE.findall(zh))
    cand = normalize_translation_input(candidate_pinyin, max_length=2000)
    if cjk_count == 0:
        return cand

    needs_regen = force_resync or not cand or bool(_CJK_CHARS_RE.search(cand))
    if not needs_regen:
        # Hitung perkiraan suku kata Pinyin dengan mengecualikan serapan Latin yang muncul verbatim di zh
        cand_for_count = cand
        for tok in _SOURCE_SPECIAL_TOKEN_RE.findall(zh):
            if any(ch.isalpha() for ch in tok):
                cand_for_count = re.sub(rf"\b{re.escape(tok)}\b", " ", cand_for_count, flags=re.IGNORECASE)
        vowel_clusters = re.findall(
            r"[aeiouüāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]+",
            cand_for_count.lower(),
        )
        syllable_count = len(vowel_clusters)
        if syllable_count == 0 or abs(syllable_count - cjk_count) > max(1, round(cjk_count * 0.25)):
            needs_regen = True

    if needs_regen:
        regenerated = _format_generated_pinyin(zh)
        if regenerated:
            return regenerated

    cand = cand.translate(_FULLWIDTH_TO_ASCII_PINYIN_PUNCT)
    cand = re.sub(r"\s+([?!.,;:])", r"\1", cand)
    return re.sub(r"\s+", " ", cand).strip()


def _pick_first(row: Dict[str, Any], candidates: Sequence[str], default: str = "") -> str:
    lookup = {str(k).lower(): k for k in row.keys()}
    for cand in candidates:
        actual = lookup.get(cand.lower())
        if actual is None:
            continue
        val = row.get(actual)
        if val not in (None, ""):
            if isinstance(val, float) and val != val:
                continue
            return str(val).strip()
    return default


def normalize_sentence_row(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Menormalisasi baris korpus `sentences` termasuk pembersihan placeholder & deteksi skrip."""
    mandarin = _pick_first(row, ("mandarin", "chinese", "zh", "sentence_zh", "hanzi", "text"))
    if not mandarin:
        return None

    pinyin = _pick_first(row, ("pinyin", "pronunciation")) or to_pinyin(mandarin)
    indonesian = _pick_first(row, ("indonesian", "meaning_id", "english", "translation", "meaning"))
    category = _pick_first(row, ("category", "topic", "context", "tag"))
    categories = parse_sentence_categories(category)
    raw_note = _pick_first(row, ("grammar_note", "note", "explanation"))
    meaningful = is_meaningful_grammar_note(raw_note)
    grammar_note = clean_grammar_note(raw_note)
    script_type = detect_cjk_script(mandarin)
    sentence_id = _pick_first(row, ("sentence_id", "id"))

    return {
        "sentence_id": sentence_id,
        "mandarin": mandarin,
        "pinyin": pinyin,
        "indonesian": indonesian,
        "category": category,
        "categories": categories,
        "grammar_note": grammar_note,
        "has_meaningful_grammar": meaningful,
        "script_type": script_type,
        "_dedup_key": normalize_punctuation_stripped(mandarin),
    }


def _expand_category_terms(category: Optional[str]) -> List[str]:
    norm = normalize_plain(category).strip()
    if not norm:
        return []
    terms = [norm]
    norm_space = re.sub(r"[_\-]+", " ", norm)
    if norm_space not in terms:
        terms.append(norm_space)

    for canon, aliases in CATEGORY_ALIASES.items():
        canon_low = canon.lower()
        if (
            norm == canon_low
            or norm_space == canon_low
            or norm in aliases
            or norm_space in aliases
            or any(tok in aliases for tok in norm_space.split())
        ):
            terms.append(canon_low)
            terms.extend(aliases)

    return list(dict.fromkeys(t for t in terms if t))


def _row_matches_category_terms(row: Dict[str, Any], category_terms: Sequence[str]) -> bool:
    if not category_terms:
        return True
    raw_cat = str(row.get("category") or "")
    cats = parse_sentence_categories(raw_cat)
    candidates = [normalize_plain(c).replace("_", " ") for c in [*cats, raw_cat] if c]
    return any(term in cand or cand in term for cand in candidates for term in category_terms)


_ID_CORPUS_STOPWORDS = frozenset({
    "saya", "aku", "kamu", "anda", "dia", "kami", "kita", "mereka",
    "ini", "itu", "yang", "di", "ke", "dari", "dan", "atau", "apa", "apakah",
    "untuk", "buat", "dengan", "sama", "mau", "ingin", "bisa", "dapat", "akan",
    "sudah", "telah", "belum", "sedang", "lagi", "tidak", "tak", "nggak", "gak",
    "bukan", "jangan", "ya", "iya", "dong", "sih", "deh", "nih", "kok", "kan",
    "pun", "lah", "kah", "juga", "saja", "aja", "hanya", "lebih", "sangat",
    "sekali", "ada", "adalah", "jadi", "kalau", "kalo", "jika", "bila", "karena",
    "sebab", "tapi", "tetapi", "namun", "tolong", "mohon", "silakan", "coba",
    "nya", "si", "sang", "para", "pada", "dalam",
    "the", "is", "are", "to", "of", "in", "a", "an",
})

_CJK_COMMON_FUNCTION_CHARS = frozenset(
    "的了是在我你他她它们这那一个不有和就也都吗呢吧啊呀着过把被给让对从向到很太真"
)

_CJK_CHUNK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


def _extract_cjk_chunks(text: str) -> List[str]:
    return _CJK_CHUNK_RE.findall(text or "")


def _extract_meaningful_id_tokens(text: str) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for tok in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if len(tok) >= 2 and tok not in _ID_CORPUS_STOPWORDS and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _row_matches_cjk_query(mandarin: str, cjk_chunks: Sequence[str]) -> bool:
    if not mandarin or not cjk_chunks:
        return False
    joined = "".join(cjk_chunks)
    if not joined:
        return False
    # Kata CJK pendek (1-4 karakter, mis. 偏心, 你好, 麻婆豆腐): wajib substring utuh di mandarin
    if len(joined) <= 4:
        return all(chunk in mandarin for chunk in cjk_chunks if chunk)

    # Kalimat CJK panjang (>= 5 karakter): cocok frasa utuh >= 2, bigram bermakna, atau >= 2 karakter unik bermakna
    for chunk in cjk_chunks:
        if len(chunk) >= 2 and chunk in mandarin:
            return True
    for chunk in cjk_chunks:
        for i in range(len(chunk) - 1):
            bigram = chunk[i : i + 2]
            if any(ch not in _CJK_COMMON_FUNCTION_CHARS for ch in bigram) and bigram in mandarin:
                return True
    unique_content = list(dict.fromkeys(ch for ch in joined if ch not in _CJK_COMMON_FUNCTION_CHARS))
    if unique_content:
        return sum(1 for ch in unique_content if ch in mandarin) >= 2
    unique_all = list(dict.fromkeys(joined))
    return sum(1 for ch in unique_all if ch in mandarin) >= 2


def _row_is_relevant_to_query(
    row: Dict[str, Any],
    raw_query: str,
    translated_hint: Optional[str] = None,
    *,
    allow_category_match: bool = False,
) -> bool:
    query = (raw_query or "").strip()
    if not query:
        return True
    mandarin = str(row.get("mandarin") or "")
    indonesian = str(row.get("indonesian") or "").lower()

    cjk_chunks = _extract_cjk_chunks(query)
    if cjk_chunks:
        return _row_matches_cjk_query(mandarin, cjk_chunks)

    meaningful = _extract_meaningful_id_tokens(query)
    if meaningful:
        cat_norm = re.sub(r"[_\-]+", " ", str(row.get("category") or "").lower()) if allow_category_match else ""
        for tok in meaningful:
            pat = rf"\b(?:me|mem|men|meng|meny|ber|ter|di|pe|pem|pen|peng|ke)?{re.escape(tok)}(?:kan|an|i|nya|lah|kah)?\b"
            if re.search(pat, indonesian):
                return True
            if cat_norm and re.search(rf"\b{re.escape(tok)}\b", cat_norm):
                return True
        if translated_hint:
            hint_chunks = _extract_cjk_chunks(translated_hint)
            if hint_chunks and _row_matches_cjk_query(mandarin, hint_chunks):
                return True
        return False

    # Edge case: query hanya terdiri dari stopword (mis. "apa ini?")
    stripped_q = re.sub(r"[^\w\s]+", " ", query.lower()).strip()
    stripped_ind = re.sub(r"[^\w\s]+", " ", indonesian).strip()
    if stripped_q and stripped_q in stripped_ind:
        return True
    all_toks = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2]
    if all_toks:
        return all(re.search(rf"\b{re.escape(tok)}\b", indonesian) for tok in all_toks)
    return False


def _fetch_sentence_candidates(
    conn: sqlite3.Connection,
    actual_cols: List[str],
    output_cols: List[str],
    query_text: str,
    category_terms: Sequence[str],
    fetch_limit: int,
) -> List[Dict[str, Any]]:
    """Mengambil kandidat korpus terurut secara cepat via exact CJK LIKE / FTS5 `sentences_fts` / SQL terindeks."""
    select_cols_sql = ", ".join(f"t.{db._quote_ident(col)}" for col in output_cols)
    actual_lower = {c.lower(): c for c in actual_cols}
    cat_col = actual_lower.get("category") or actual_lower.get("topic")

    cat_clauses: List[str] = []
    cat_params: List[Any] = []
    if cat_col and category_terms:
        norm_col_sql = (
            f"REPLACE(REPLACE(LOWER(COALESCE(CAST(t.{db._quote_ident(cat_col)} AS TEXT), '')), '_', ' '), '-', ' ')"
        )
        or_parts = []
        for term in category_terms:
            clean_term = re.sub(r"[_\-]+", " ", term).strip().lower()
            if clean_term:
                or_parts.append(f"{norm_col_sql} LIKE ?")
                cat_params.append(f"%{clean_term}%")
        if or_parts:
            cat_clauses.append(f"({' OR '.join(or_parts)})")

    and_cat_sql = f"AND {' AND '.join(cat_clauses)}" if cat_clauses else ""
    where_cat_sql = f"WHERE {' AND '.join(cat_clauses)}" if cat_clauses else ""

    raw_q = (query_text or "").strip()
    if not raw_q:
        rows = conn.execute(
            f"SELECT {select_cols_sql} FROM {db._quote_ident(TABLE)} AS t {where_cat_sql} ORDER BY t.rowid ASC LIMIT ?",
            [*cat_params, fetch_limit],
        ).fetchall()
        return [db._format_row(r, output_cols) for r in rows]

    collected: List[Dict[str, Any]] = []
    seen_row_sigs: set[Tuple[str, str]] = set()

    def _add_rows(sql_rows: Sequence[Any]) -> None:
        for row in sql_rows:
            d = db._format_row(row, output_cols)
            sig = (str(d.get("sentence_id") or ""), str(d.get("mandarin") or ""))
            if sig not in seen_row_sigs:
                seen_row_sigs.add(sig)
                collected.append(d)

    cjk_chunks = _extract_cjk_chunks(raw_q)
    cjk_joined = "".join(cjk_chunks)
    mandarin_col = actual_lower.get("mandarin")

    # 0) Prioritas exact substring pada kolom mandarin untuk kata CJK pendek (1-4 huruf, mis. 偏心, 你好, 麻婆豆腐)
    if cjk_chunks and len(cjk_joined) <= 4 and mandarin_col:
        chunk_clauses = [
            f"COALESCE(CAST(t.{db._quote_ident(mandarin_col)} AS TEXT), '') LIKE ?"
            for _ in cjk_chunks
        ]
        chunk_params = [f"%{chunk}%" for chunk in cjk_chunks]
        where_parts = [*chunk_clauses, *cat_clauses]
        exact_sql = (
            f"SELECT {select_cols_sql} "
            f"FROM {db._quote_ident(TABLE)} AS t "
            f"WHERE {' AND '.join(where_parts)} "
            f"ORDER BY t.rowid ASC LIMIT ?"
        )
        _add_rows(conn.execute(exact_sql, [*chunk_params, *cat_params, fetch_limit]).fetchall())
        if collected:
            return collected

    # Untuk query non-CJK, prioritaskan kata kunci bermakna (tanpa stopword umum seperti "saya"/"mau")
    meaningful_id = [] if cjk_chunks else _extract_meaningful_id_tokens(raw_q)
    search_q = " ".join(meaningful_id) if meaningful_id else raw_q

    # 1) Jalur cepat FTS5 BM25
    fts_query = db._build_fts5_query(search_q)
    if fts_query:
        fts_table = f"{TABLE}_fts"
        fts_table_q = db._quote_ident(fts_table)
        fts_sql = (
            f"SELECT {select_cols_sql} "
            f"FROM {db._quote_ident(TABLE)} AS t "
            f"INNER JOIN {fts_table_q} ON t.rowid = {fts_table_q}.rowid "
            f"WHERE {fts_table_q} MATCH ? {and_cat_sql} "
            f"ORDER BY bm25({fts_table_q}) ASC, t.rowid ASC LIMIT ?"
        )
        try:
            _add_rows(conn.execute(fts_sql, [fts_query, *cat_params, fetch_limit]).fetchall())
        except sqlite3.OperationalError:
            pass

    if collected:
        return collected

    # 2) Fallback LIKE terparameterisasi hanya bila FTS5 kosong
    if cjk_chunks and mandarin_col:
        like_tokens = [chunk for chunk in cjk_chunks if len(chunk) >= 2] or [cjk_joined]
        searchable = [mandarin_col]
    else:
        like_tokens = meaningful_id or db._extract_tokens(search_q, extract_cjk_chars=False)
        if not like_tokens:
            cleaned_raw = re.sub(r"[\"*:\-\(\)\^\+~{}\[\]\\/|!@#$%&=<>?,.;']+", " ", search_q).strip()
            if cleaned_raw:
                like_tokens = [cleaned_raw]
        searchable = [c for c in ("indonesian", "pinyin") if c in output_cols] or output_cols

    if like_tokens and searchable:
        score_parts: List[str] = []
        like_params: List[Any] = []
        for tok in like_tokens[:4]:
            per_col = [f"LOWER(COALESCE(CAST(t.{db._quote_ident(col)} AS TEXT), '')) LIKE ?" for col in searchable]
            score_parts.append(f"(CASE WHEN ({' OR '.join(per_col)}) THEN 1 ELSE 0 END)")
            pat = f"%{tok.lower()}%"
            like_params.extend([pat] * len(searchable))
        score_expr = " + ".join(score_parts)
        where_parts = [f"({score_expr}) > 0", *cat_clauses]
        like_sql = (
            f"SELECT {select_cols_sql}, ({score_expr}) AS _like_score "
            f"FROM {db._quote_ident(TABLE)} AS t "
            f"WHERE {' AND '.join(where_parts)} "
            f"ORDER BY _like_score DESC, t.rowid ASC LIMIT ?"
        )
        all_params = like_params + like_params + cat_params + [fetch_limit]
        _add_rows(conn.execute(like_sql, all_params).fetchall())

    return collected


def query_sentences(
    query: str = "",
    *,
    category: Optional[str] = None,
    meaningful_grammar_only: bool = False,
    prefer_script: Optional[str] = None,
    translated_hint: Optional[str] = None,
    limit: int = 5,
    relax_filters: bool = True,
    db_path: Optional[Path] = None,
) -> StudioQueryResult:
    """Mesin retrieval korpus `sentences` terindeks (< 50ms umum) dengan dedup tanda baca, relevansi ketat, & filter skrip."""
    safe_limit = max(1, min(int(limit or 5), 20))
    fetch_limit = min(60, max(safe_limit * 6, 30))
    raw_query = (query or "").strip()
    active_cat = category.strip() if category and category.strip() else None
    active_grammar_only = meaningful_grammar_only

    def _normalize_and_filter_relevance(
        rows: Sequence[Dict[str, Any]],
        *,
        allow_cat: bool,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for row in rows:
            norm = normalize_sentence_row(row)
            if norm is not None and _row_is_relevant_to_query(
                norm,
                raw_query,
                translated_hint,
                allow_category_match=allow_cat,
            ):
                out.append(norm)
        return out

    target_db = db_path
    db.ensure_db_initialized(target_db)
    conn = db._connect(target_db)
    try:
        actual_cols = db._get_table_columns(conn, TABLE)
        if not actual_cols:
            return {
                "records": [],
                "total_matches": 0,
                "relaxed_steps": [],
                "relaxed_notice": None,
                "meta": {"table": TABLE, "prefer_script": prefer_script},
            }
        output_cols = db.resolve_columns(actual_cols, list(SENTENCE_COLUMNS))
        if not output_cols:
            output_cols = actual_cols[:8]

        cat_terms = _expand_category_terms(active_cat)
        raw_pool = _fetch_sentence_candidates(conn, actual_cols, output_cols, raw_query, cat_terms, fetch_limit)
        normalized_pool = _normalize_and_filter_relevance(raw_pool, allow_cat=bool(cat_terms))

        relaxed_steps: List[str] = []
        if not normalized_pool and relax_filters and cat_terms:
            relaxed_steps.append(f"kategori ('{active_cat}')")
            active_cat = None
            cat_terms = []
            raw_pool = _fetch_sentence_candidates(conn, actual_cols, output_cols, raw_query, [], fetch_limit)
            normalized_pool = _normalize_and_filter_relevance(raw_pool, allow_cat=False)

        if cat_terms and normalized_pool:
            cat_filtered = [item for item in normalized_pool if _row_matches_category_terms(item, cat_terms)]
            if cat_filtered:
                normalized_pool = cat_filtered
            elif relax_filters:
                relaxed_steps.append(f"kategori ('{active_cat}')")
                active_cat = None
                cat_terms = []
            else:
                normalized_pool = []

        if active_grammar_only and normalized_pool:
            grammar_filtered = [item for item in normalized_pool if item.get("has_meaningful_grammar")]
            if grammar_filtered:
                normalized_pool = grammar_filtered
            elif relax_filters:
                relaxed_steps.append("catatan tata bahasa bermakna")
                active_grammar_only = False
            else:
                normalized_pool = []
    finally:
        conn.close()

    deduped = dedupe_sentences(
        normalized_pool,
        strip_punctuation=True,
        prefer_meaningful_grammar=True,
        prefer_script=prefer_script,
    )

    # Ranking akhir: kecocokan eksak query di atas, lalu kecocokan skrip, lalu tata bahasa bermakna, lalu urutan asal.
    q_low = raw_query.lower()
    q_stripped = normalize_punctuation_stripped(raw_query)

    def _sort_key(entry: Tuple[int, Dict[str, Any]]) -> Tuple[int, int, int, int]:
        idx, item = entry
        m = item["mandarin"]
        ind = item["indonesian"].lower()
        exact = 1 if q_low and (m.lower() == q_low or ind == q_low or (q_stripped and item.get("_dedup_key") == q_stripped)) else 0
        pref_script = 1 if (prefer_script and item.get("script_type") == prefer_script) else 0
        gram = 1 if item.get("has_meaningful_grammar") else 0
        return (-exact, -pref_script, -gram, idx)

    ranked = [item for _idx, item in sorted(enumerate(deduped), key=_sort_key)]
    clean_records = [strip_internal_fields(item) for item in ranked[:safe_limit]]
    relaxed_notice = format_relaxed_notice(relaxed_steps) if clean_records else None

    return {
        "records": clean_records,
        "total_matches": len(ranked),
        "relaxed_steps": relaxed_steps if clean_records else [],
        "relaxed_notice": relaxed_notice,
        "meta": {
            "table": TABLE,
            "category": active_cat,
            "prefer_script": prefer_script,
            "meaningful_grammar_only": active_grammar_only,
        },
    }


def search_corpus_sentences(
    query_text: str,
    limit: int = 4,
    *,
    category: Optional[str] = None,
    prefer_script: Optional[str] = None,
    translated_hint: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Wrapper ringkas untuk `/studio/sentence/translate` mengembalikan contoh korpus bersih & bebas duplikat."""
    res = query_sentences(
        query=query_text,
        category=category,
        meaningful_grammar_only=False,
        prefer_script=prefer_script,
        translated_hint=translated_hint,
        limit=limit,
        relax_filters=True,
        db_path=db_path,
    )
    return res["records"]


def build_deterministic_translation_fallback(
    text: str,
    direction: str,
    audience: str,
    show_pinyin: bool,
    corpus_examples: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Menyusun terjemahan deterministik, catatan Anti-Canggung, & breakdown tata bahasa saat LLM offline/429."""
    _ = show_pinyin
    audience_notes = {
        "teman": "Gunakan kata ganti kasual '你 (nǐ)' dan partikel santai seperti '吧 (ba)' atau '啊 (a)' agar terasa akrab.",
        "dosen_atasan": "Gunakan kata ganti hormat '您 (nín)', awali dengan '请问 (qǐngwèn)' atau '不好意思 (bù hǎoyìsi)' agar sopan kepada dosen/atasan.",
        "umum": "Gunakan bentuk netral-sopan standar dengan '请 (qǐng)' atau '谢谢 (xièxie)' yang aman untuk situasi sehari-hari.",
    }
    politeness_note = audience_notes.get(audience, audience_notes["umum"])

    if direction == "zh_to_id":
        for ex in corpus_examples:
            ex_zh = str(ex.get("mandarin") or "")
            ex_id = str(ex.get("indonesian") or "")
            if ex_zh and (ex_zh in text or text in ex_zh) and ex_id:
                return {
                    "translated_text": ex_id,
                    "pinyin": str(ex.get("pinyin") or ""),
                    "politeness_note": politeness_note,
                    "grammar_breakdown": [
                        {
                            "segment": ex_zh,
                            "role": str(ex.get("category") or "Kalimat Utuh"),
                            "note": clean_grammar_note(ex.get("grammar_note")) or ex_id,
                        }
                    ],
                }

        from backend.agents.hanzi_stroke.tools import extract_unique_cjk_chars, query_hanzi_records

        chars = extract_unique_cjk_chars(text)
        hanzi_cards = query_hanzi_records(query="".join(chars), limit=max(1, min(len(chars), 12))) if chars else []
        char_map = {r.get("character"): r for r in hanzi_cards if r.get("character")}
        breakdown: List[Dict[str, str]] = []
        pinyin_parts: List[str] = []
        meaning_parts: List[str] = []
        for ch in chars[:10]:
            info = char_map.get(ch, {})
            py = str(info.get("pinyin") or "").strip()
            raw_def = re.sub(r"\s+", " ", str(info.get("definition") or info.get("meaning_id") or "")).strip()
            defn = raw_def[:37].rstrip(" ;,") + "..." if len(raw_def) > 40 else raw_def
            if py:
                pinyin_parts.append(py)
            if defn:
                meaning_parts.append(defn.split(";")[0].strip())
            breakdown.append(
                {
                    "segment": ch,
                    "role": f"Karakter ({info.get('radical') or '-'})",
                    "note": f"{py} = {defn}" if defn else "Karakter Mandarin",
                }
            )
        translated = "; ".join(meaning_parts) if meaning_parts else f"Arti literal karakter: {' '.join(chars)}"
        return {
            "translated_text": translated,
            "pinyin": " ".join(pinyin_parts) or to_pinyin(text),
            "politeness_note": politeness_note,
            "grammar_breakdown": breakdown,
        }

    # direction == "id_to_zh"
    low = text.lower()
    matched_tokens: List[Tuple[str, str, str]] = []
    for phrase in sorted(_MINI_GLOSSARY_ID_TO_ZH.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(phrase)}\b", low):
            zh, py = _MINI_GLOSSARY_ID_TO_ZH[phrase]
            matched_tokens.append((phrase, zh, py))

    best_corpus = None
    best_overlap = 0
    input_words = set(re.findall(r"[a-z]+", low))
    for ex in corpus_examples:
        ex_words = set(re.findall(r"[a-z]+", str(ex.get("indonesian") or "").lower()))
        overlap = len(input_words & ex_words)
        if overlap > best_overlap:
            best_overlap = overlap
            best_corpus = ex

    if best_corpus and best_overlap >= 3:
        zh_text = str(best_corpus.get("mandarin") or "")
        py_text = str(best_corpus.get("pinyin") or "")
        if audience == "dosen_atasan":
            zh_text = zh_text.replace("你", "您")
            py_text = re.sub(r"\bnǐ\b", "nín", py_text, flags=re.IGNORECASE)
        return {
            "translated_text": zh_text,
            "pinyin": py_text,
            "politeness_note": politeness_note,
            "grammar_breakdown": [
                {
                    "segment": zh_text,
                    "role": str(best_corpus.get("category") or "Pola Referensi"),
                    "note": clean_grammar_note(best_corpus.get("grammar_note")) or str(best_corpus.get("indonesian") or ""),
                }
            ],
        }

    prefix_zh, prefix_py = ("请问，", "Qǐngwèn, ") if audience == "dosen_atasan" else ("", "")
    if matched_tokens:
        zh_joined = prefix_zh + "".join(item[1] for item in matched_tokens)
        py_joined = prefix_py + " ".join(item[2] for item in matched_tokens)
        breakdown = [
            {"segment": zh, "role": f"Padanan '{id_word}'", "note": f"Pinyin: {py}"}
            for id_word, zh, py in matched_tokens
        ]
    else:
        polite_zh = "麻烦您了" if audience == "dosen_atasan" else "请帮我一下"
        polite_py = "Máfan nín le" if audience == "dosen_atasan" else "Qǐng bāng wǒ yíxià"
        zh_joined = f"{prefix_zh}{polite_zh}"
        py_joined = f"{prefix_py}{polite_py}".strip()
        breakdown = [
            {
                "segment": zh_joined,
                "role": "Ekspresi Konteks",
                "note": f"Ungkapan dasar untuk audiens '{audience}' (mode fallback offline).",
            }
        ]

    return {
        "translated_text": zh_joined,
        "pinyin": py_joined.strip(),
        "politeness_note": politeness_note,
        "grammar_breakdown": breakdown,
    }


@tool
def search_sentences(
    keyword: str = "",
    query: str = "",
    category: Optional[str] = None,
    meaningful_grammar_only: bool = False,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari pola kalimat, terjemahan, & contoh kalimat praktis dari tabel SQLite `sentences`.

    Bebas duplikat tanda baca (`一切都好！` == `一切都好。`), membersihkan placeholder tata bahasa, serta
    mendukung filter kategori multi-label & deteksi aksara Simplified vs Traditional (`script_type`).
    """
    search_text = keyword or query
    res = query_sentences(
        query=search_text,
        category=category,
        meaningful_grammar_only=meaningful_grammar_only,
        limit=limit,
        relax_filters=False,
    )
    records = res["records"]
    return json.dumps(
        {
            "table": TABLE,
            "count": len(records),
            "selected_columns": SELECTED_COLUMNS,
            "records": records,
        },
        ensure_ascii=False,
    )


@tool
def get_sentences_stats(
    category: Optional[str] = None,
    group_by: str = "category",
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah total atau distribusi kategori kalimat di tabel `sentences`."""
    if group_by != "category":
        filters: Optional[Dict[str, Any]] = {"category": category} if category else None
        stats = get_table_aggregate(table_name=TABLE, group_by_col=group_by, filters=filters)
        return json.dumps({"table": TABLE, "aggregate": stats}, ensure_ascii=False)

    db.ensure_db_initialized()
    conn = db._connect()
    try:
        total_row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {db._quote_ident(TABLE)}").fetchone()
        total_count = int(total_row["cnt"]) if total_row else 0
        raw_groups = conn.execute(
            f"SELECT COALESCE(category, '') AS cat, COUNT(*) AS cnt "
            f"FROM {db._quote_ident(TABLE)} GROUP BY category"
        ).fetchall()
    finally:
        conn.close()

    split_counts: Counter[str] = Counter()
    for row in raw_groups:
        raw_cat = str(row["cat"] or "").strip()
        cnt = int(row["cnt"] or 0)
        cats = parse_sentence_categories(raw_cat)
        if not cats:
            split_counts["(Tanpa Kategori)"] += cnt
            continue
        for cat in cats:
            split_counts[cat] += cnt

    cat_terms = _expand_category_terms(category) if category else []
    groups = [
        {"value": cat, "count": cnt}
        for cat, cnt in split_counts.most_common()
        if not cat_terms or any(t in cat.lower() or cat.lower() in t for t in cat_terms)
    ]

    return json.dumps(
        {
            "table": TABLE,
            "aggregate": {
                "table": TABLE,
                "total_count": total_count,
                "group_by": "category",
                "groups": groups,
                "note": "Kategori multi-label (;) dihitung per masing-masing tag kategori.",
            },
        },
        ensure_ascii=False,
    )
