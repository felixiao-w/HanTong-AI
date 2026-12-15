"""Router REST API terstruktur untuk 6-Module Interactive Problem-Solving Studio HanTong AI."""

import json
import random
import re
from collections import Counter
from itertools import combinations
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from backend.agents.hanzi_stroke.tools import (
    extract_unique_cjk_chars,
    normalize_etymology_type,
    query_hanzi_records,
)
from backend.agents.hsk_quiz.tools import (
    _build_hsk_where,
    _resolve_hsk_output_columns,
    normalize_hsk_level,
    normalize_pos_filter,
)
from backend.core import db, llm_gateway, studio_cache, user_db
from backend.core.auth import get_current_user
from backend.core.guardrail import check_domain_scope
from backend.core.studio_assistant import (
    AssistantRateLimitError,
    AssistantSessionListResponse,
    AssistantSessionMessagesResponse,
    AssistantSessionSummary,
    AssistantSessionTurn,
    StudioAssistantChatRequest,
    StudioAssistantChatResponse,
    get_assistant_starters,
    parse_stored_action_handoff,
    run_studio_assistant,
)

router = APIRouter(prefix="/api/v1/studio", tags=["Interactive Studio"])

_VALID_HSK_LEVELS = {"1", "2", "3", "4", "5", "6", "7-9"}

_POS_LABEL_MAP: Dict[str, str] = {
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
    "kata kerja": "Kata Kerja (动词)",
    "kata benda": "Kata Benda (名词)",
    "kata sifat": "Kata Sifat (形容词)",
    "salam": "Salam / Ungkapan",
    "ungkapan": "Ungkapan",
}

_ALL_POS_LABELS: List[str] = [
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


# ---------------------------------------------------------------------------
# Pydantic Request Schemas
# ---------------------------------------------------------------------------

class HskSessionRequest(BaseModel):
    level: Union[str, int] = "1"
    mode: Literal["latihan", "kuis", "ujian"] = "latihan"
    pos_filter: Literal["all", "verb", "noun", "adj", "idiom"] = "all"
    question_count: int = Field(default=5, ge=5, le=20)
    show_pinyin: bool = True
    focus_weak_words: bool = False


class HskAnswerItem(BaseModel):
    hanzi: str = Field(..., min_length=1)
    pinyin: str = ""
    level: str = ""
    part_of_speech: str = ""
    definition: str = ""
    user_answer: str = ""
    correct_answer: str = ""
    is_correct: bool


class HskEvaluateRequest(BaseModel):
    level: Union[str, int] = "1"
    mode: Literal["latihan", "kuis", "ujian"] = "latihan"
    show_pinyin: bool = True
    duration_seconds: int = Field(default=0, ge=0)
    answers: List[HskAnswerItem] = Field(..., min_length=1)


class HanziAnalyzeRequest(BaseModel):
    mode: Literal["inspect", "compare", "filter"] = "inspect"
    characters: Optional[str] = None
    radical: Optional[str] = None
    min_strokes: Optional[int] = Field(default=None, ge=1, le=64)
    max_strokes: Optional[int] = Field(default=None, ge=1, le=64)
    etymology_type: Optional[str] = None
    limit: int = Field(default=12, ge=1, le=20)
    show_pinyin: bool = True


class SentenceTranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    direction: Literal["auto", "id_to_zh", "zh_to_id"] = "auto"
    audience: Literal["teman", "dosen_atasan", "umum"] = "umum"
    show_pinyin: bool = True


class DramaRecommendRequest(BaseModel):
    time_budget: Literal["movie", "short_series", "marathon", "any"] = "any"
    mood: str = ""
    genre: Optional[str] = None
    region: Optional[str] = None
    min_rating: Optional[float] = Field(default=None, ge=0.0, le=10.0)


class CulinaryDecideRequest(BaseModel):
    situation: Literal["bingung_pilihkan", "makan_cepat", "rombongan"] = "bingung_pilihkan"
    taste: Literal["any", "pedas", "gurih", "manis", "asam", "berkuah"] = "any"
    restrictions: List[Literal["no_pork", "no_seafood", "not_spicy", "vegetarian"]] = Field(
        default_factory=list
    )
    main_ingredient: Optional[str] = None


class ShoppingAdviseRequest(BaseModel):
    mode: Literal["single_best", "budget_bundle"] = "single_best"
    category: Optional[str] = None
    keyword: Optional[str] = None
    max_budget: float = Field(..., gt=0)
    priority: Literal["safe_trusted", "max_savings"] = "safe_trusted"


# ---------------------------------------------------------------------------
# Smart Deterministic Shared Cache & Private History Helpers (Non-HSK Only)
# ---------------------------------------------------------------------------

def _persist_private_history_if_http_user(
    module: str,
    payload: Dict[str, Any],
    req_fp: str,
    result_json: str,
    response: Optional[Response],
    current_user: Optional[Dict[str, Any]],
) -> None:
    if response is None or not isinstance(current_user, dict):
        return
    uid = str(current_user.get("id") or "").strip()
    if not uid or uid == "assistant":
        return
    user_db.save_studio_module_history(
        user_id=uid,
        module=module,
        title=studio_cache.build_history_title(module, payload),
        request_fingerprint=req_fp,
        request_json=json.dumps(payload, ensure_ascii=False),
        response_json=result_json,
    )


def _try_module_cache_hit(
    module: str,
    payload: Dict[str, Any],
    response: Optional[Response],
    current_user: Optional[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], str, str, bool]:
    db_fp = studio_cache.get_knowledge_db_fingerprint()
    req_fp = studio_cache.build_request_fingerprint(module, payload)
    eligible = studio_cache.is_safe_for_shared_cache(module, payload)

    if eligible:
        cache_key = studio_cache.build_shared_cache_key(module, payload, db_fp)
        cached = user_db.get_shared_cache(cache_key=cache_key, expected_db_fingerprint=db_fp)
        if isinstance(cached, dict):
            if response is not None:
                response.headers["X-Studio-Cache"] = "HIT"
            _persist_private_history_if_http_user(
                module=module,
                payload=payload,
                req_fp=req_fp,
                result_json=json.dumps(cached, ensure_ascii=False),
                response=response,
                current_user=current_user,
            )
            return cached, db_fp, req_fp, eligible

    return None, db_fp, req_fp, eligible


def _finalize_module_cache_miss(
    module: str,
    payload: Dict[str, Any],
    result: Dict[str, Any],
    db_fp: str,
    req_fp: str,
    eligible: bool,
    response: Optional[Response],
    current_user: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    if response is not None:
        response.headers["X-Studio-Cache"] = "MISS"

    result_json = json.dumps(result, ensure_ascii=False)
    if eligible:
        cache_key = studio_cache.build_shared_cache_key(module, payload, db_fp)
        user_db.set_shared_cache(
            cache_key=cache_key,
            module=module,
            db_fingerprint=db_fp,
            response_json=result_json,
            expires_at=studio_cache.get_module_expires_at(module),
        )

    _persist_private_history_if_http_user(
        module=module,
        payload=payload,
        req_fp=req_fp,
        result_json=result_json,
        response=response,
        current_user=current_user,
    )
    return result


# ---------------------------------------------------------------------------
# Shared Graceful LLM & Dynamic Schema Helpers
# ---------------------------------------------------------------------------

def _call_llm_text(
    system_prompt: str,
    user_prompt: str,
    fallback: str,
    temperature: float = 0.2,
) -> str:
    """Memanggil LLM Gateway secara aman dengan fallback deterministik bila API gagal/429."""
    try:
        llm = llm_gateway.get_llm(temperature=temperature)
        ai_msg = llm_gateway.invoke_with_retry(
            llm,
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ],
            max_retries=0,
        )
        text = llm_gateway.extract_text_content(getattr(ai_msg, "content", ""))
        if text:
            return text
    except Exception:
        pass
    return fallback


def _call_llm_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> Optional[Dict[str, Any]]:
    """Memanggil LLM Gateway dan mengurai output JSON secara aman (None jika gagal/429)."""
    raw = _call_llm_text(system_prompt, user_prompt, fallback="", temperature=temperature)
    if not raw:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.DOTALL)
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _load_table_with_schema(
    table_name: str,
    limit: int = 1000,
) -> Tuple[List[str], List[Dict[str, Any]], int]:
    """Menginspeksi kolom aktual via PRAGMA table_info dan mengambil baris dari mandarin.db."""
    db.ensure_db_initialized()
    conn = db._connect()
    try:
        actual_columns = db._get_table_columns(conn, table_name)
        if not actual_columns:
            return [], [], 0
        count_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM {db._quote_ident(table_name)}"
        ).fetchone()
        total_count = int(count_row["cnt"]) if count_row else 0
        select_sql = ", ".join(db._quote_ident(col) for col in actual_columns)
        rows = conn.execute(
            f"SELECT {select_sql} FROM {db._quote_ident(table_name)} LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
        records = [db._format_row(row, actual_columns) for row in rows]
        return actual_columns, records, total_count
    finally:
        conn.close()


def _pick_col(actual_columns: List[str], candidates: Sequence[str]) -> Optional[str]:
    """Mencocokkan kandidat nama kolom terhadap daftar kolom aktual hasil PRAGMA table_info."""
    if not actual_columns:
        return None
    lookup = {col.lower(): col for col in actual_columns}
    for cand in candidates:
        if cand.lower() in lookup:
            return lookup[cand.lower()]
    return None


def _pick_val(row: Dict[str, Any], actual_columns: List[str], candidates: Sequence[str], default: Any = "") -> Any:
    """Mengambil nilai kolom non-kosong pertama berdasarkan kandidat nama kolom dinamis."""
    lookup = {col.lower(): col for col in actual_columns}
    for cand in candidates:
        col = lookup.get(cand.lower())
        if col and col in row and row[col] not in (None, ""):
            val = row[col]
            if isinstance(val, float) and val != val:  # NaN check
                continue
            return val
    return default


def _parse_float(value: Any) -> Optional[float]:
    """Mengurai angka float secara aman dari nilai bertipe teks harga/rating/persentase."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if value != value else float(value)
    text = str(value).strip()
    if not text:
        return None
    cleaned = re.sub(r"[,¥$€£₹%a-zA-Z\s]+", "", text)
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _parse_int(value: Any) -> Optional[int]:
    """Mengurai integer secara aman dari angka atau teks (misal '1,234 reviews' -> 1234)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return None if value != value else int(round(value))
    text = str(value).replace(",", "").strip()
    match = re.search(r"-?\d+", text)
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _row_blob(row: Dict[str, Any]) -> str:
    """Menggabungkan seluruh nilai string pada 1 baris menjadi teks lowercase untuk pencocokan."""
    return " ".join(str(v).lower() for v in row.values() if v not in (None, ""))


# ---------------------------------------------------------------------------
# 1. POST /api/v1/studio/hsk/session
# ---------------------------------------------------------------------------

def _short_definition(raw_def: Any, max_len: int = 95) -> str:
    """Memadatkan definisi kamus menjadi ringkas agar opsi pilihan ganda bersih."""
    text = re.sub(r"\s+", " ", str(raw_def or "")).strip()
    if not text:
        return ""
    clauses = [c.strip() for c in text.split(";") if c.strip()]
    concise = "; ".join(clauses[:2]) if clauses else text
    if len(concise) <= max_len:
        return concise
    return concise[: max_len - 3].rstrip(" ;,") + "..."


def _pos_to_label(raw_pos: Any) -> Optional[str]:
    """Memetakan tag `part_of_speech` SQLite ke label kelas kata Bahasa Indonesia."""
    text = str(raw_pos or "").strip()
    if not text:
        return None
    low = text.lower()
    if low in _POS_LABEL_MAP:
        return _POS_LABEL_MAP[low]
    for tag, label in _POS_LABEL_MAP.items():
        if len(tag) == 1 and tag in text:
            return label
    return None


def _all_pos_labels_for_word(raw_pos: Any) -> set[str]:
    """Mengembalikan semua label POS yang cocok untuk kata agar distraktor POS tidak ambigu."""
    text = str(raw_pos or "").strip()
    labels: set[str] = set()
    if text.lower() in _POS_LABEL_MAP:
        labels.add(_POS_LABEL_MAP[text.lower()])
    for tag, label in _POS_LABEL_MAP.items():
        if len(tag) == 1 and tag in text:
            labels.add(label)
    return labels


def _fetch_hsk_pool(
    norm_level: str,
    pos_arg: Optional[str],
    limit: int,
    exclude_hanzi: Optional[set[str]] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Mengambil baris acak dari `hsk_vocab` dengan `ORDER BY RANDOM()` + total baris slice."""
    db.ensure_db_initialized()
    conn = db._connect()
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

        where_clauses, where_params, _ = _build_hsk_where(
            actual_columns=actual_cols,
            level=norm_level if norm_level != "__ALL__" else None,
            pos=pos_arg,
            table_alias="t",
        )
        if def_col:
            where_clauses.append(f"TRIM(COALESCE(CAST(t.{db._quote_ident(def_col)} AS TEXT), '')) != ''")

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        cnt_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM {db._quote_ident('hsk_vocab')} AS t {where_sql}",
            where_params,
        ).fetchone()
        slice_count = int(cnt_row["cnt"] or 0) if cnt_row else 0

        select_sql = ", ".join(f"t.{db._quote_ident(c)}" for c in output_cols)
        rows = conn.execute(
            f"SELECT {select_sql} FROM {db._quote_ident('hsk_vocab')} AS t "
            f"{where_sql} ORDER BY RANDOM() LIMIT ?",
            [*where_params, max(limit * 3, 40)],
        ).fetchall()

        results: List[Dict[str, Any]] = []
        seen_hz = set(exclude_hanzi or set())
        for r in rows:
            hz = str(r[hanzi_col] or "").strip() if hanzi_col else ""
            if not hz or hz in seen_hz:
                continue
            seen_hz.add(hz)
            defn = str(r[def_col] or "").strip() if def_col else ""
            lvl = normalize_hsk_level(r[level_col]) if level_col else norm_level
            results.append(
                {
                    "hanzi": hz,
                    "pinyin": str(r[pinyin_col] or "").strip() if pinyin_col else "",
                    "level": lvl or norm_level,
                    "part_of_speech": str(r[pos_col] or "").strip() if pos_col else "",
                    "definition": defn,
                }
            )
            if len(results) >= limit:
                break
        return results, slice_count
    finally:
        conn.close()


@router.post("/hsk/session")
def create_hsk_session(
    request: HskSessionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Membuat sesi kuis/latihan/ujian HSK terstruktur dari 11.000 data `hsk_vocab`."""
    norm_level = normalize_hsk_level(request.level)
    if norm_level not in _VALID_HSK_LEVELS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Level HSK tidak valid. Gunakan '1'-'6', '7'-'9', atau '7-9'.",
        )

    effective_show_pinyin = False if request.mode == "ujian" else bool(request.show_pinyin)
    time_limit_seconds = request.question_count * 30 if request.mode == "ujian" else None
    pos_arg = None if request.pos_filter == "all" else request.pos_filter

    selected_items: List[Dict[str, Any]] = []
    used_hanzi: set[str] = set()

    if request.focus_weak_words:
        weak_rows = user_db.get_user_weak_words(
            user_id=current_user["id"],
            level=norm_level,
            limit=request.question_count,
        )
        if not weak_rows:
            weak_rows = user_db.get_user_weak_words(
                user_id=current_user["id"],
                level=None,
                limit=request.question_count,
            )
        for w in weak_rows:
            hz = str(w.get("hanzi") or "").strip()
            defn = str(w.get("definition") or "").strip()
            if hz and defn and hz not in used_hanzi:
                used_hanzi.add(hz)
                selected_items.append(
                    {
                        "hanzi": hz,
                        "pinyin": w.get("pinyin") or "",
                        "level": w.get("level") or norm_level,
                        "part_of_speech": w.get("part_of_speech") or "",
                        "definition": defn,
                    }
                )

    needed = max(0, request.question_count - len(selected_items))
    primary_pool, slice_count = _fetch_hsk_pool(
        norm_level=norm_level,
        pos_arg=pos_arg,
        limit=max(request.question_count, needed),
        exclude_hanzi=used_hanzi,
    )
    for item in primary_pool:
        if len(selected_items) >= request.question_count:
            break
        used_hanzi.add(item["hanzi"])
        selected_items.append(item)

    if len(selected_items) < request.question_count and pos_arg is not None:
        more_level, _ = _fetch_hsk_pool(
            norm_level=norm_level,
            pos_arg=None,
            limit=request.question_count - len(selected_items),
            exclude_hanzi=used_hanzi,
        )
        for item in more_level:
            used_hanzi.add(item["hanzi"])
            selected_items.append(item)

    if len(selected_items) < request.question_count:
        fallback_all, total_vocab_count = _fetch_hsk_pool(
            norm_level="__ALL__",
            pos_arg=None,
            limit=request.question_count - len(selected_items),
            exclude_hanzi=used_hanzi,
        )
        for item in fallback_all:
            used_hanzi.add(item["hanzi"])
            selected_items.append(item)
        if slice_count == 0:
            slice_count = total_vocab_count

    distractor_pool, _ = _fetch_hsk_pool(norm_level=norm_level, pos_arg=None, limit=60)
    if len(distractor_pool) < 12:
        extra_pool, _ = _fetch_hsk_pool(norm_level="__ALL__", pos_arg=None, limit=40)
        seen_d = {d["hanzi"] for d in distractor_pool}
        for d in extra_pool:
            if d["hanzi"] not in seen_d:
                seen_d.add(d["hanzi"])
                distractor_pool.append(d)

    questions: List[Dict[str, Any]] = []
    for idx, item in enumerate(selected_items[: request.question_count], start=1):
        short_def = _short_definition(item["definition"])
        pos_label = _pos_to_label(item["part_of_speech"])
        mod = (idx - 1) % 3
        if mod == 2 and not pos_label:
            mod = 0

        if mod == 1:
            q_type = "def_to_hanzi"
            correct_ans = item["hanzi"]
            distractors = []
            for d in distractor_pool:
                cand_hz = d["hanzi"]
                if cand_hz != correct_ans and cand_hz not in distractors:
                    distractors.append(cand_hz)
                if len(distractors) == 3:
                    break
            prompt = f'Pilih Hanzi yang tepat untuk arti: "{short_def}"'
            hint = f"Pinyin: {item['pinyin']}" if effective_show_pinyin and item["pinyin"] else None
        elif mod == 2 and pos_label:
            q_type = "pos_match"
            correct_ans = pos_label
            word_pos_set = _all_pos_labels_for_word(item["part_of_speech"])
            distractors = [lbl for lbl in _ALL_POS_LABELS if lbl not in word_pos_set][:3]
            if len(distractors) < 3:
                for lbl in _ALL_POS_LABELS:
                    if lbl != correct_ans and lbl not in distractors:
                        distractors.append(lbl)
                    if len(distractors) == 3:
                        break
            if effective_show_pinyin and item["pinyin"]:
                prompt = f"Apa kelas kata dari kosakata {item['hanzi']} ({item['pinyin']})?"
                hint = f"Arti singkat: {short_def}"
            else:
                prompt = f"Apa kelas kata dari kosakata {item['hanzi']}?"
                hint = None
        else:
            q_type = "hanzi_to_def"
            correct_ans = short_def
            distractors = []
            for d in distractor_pool:
                cand_def = _short_definition(d["definition"])
                if d["hanzi"] != item["hanzi"] and cand_def and cand_def != correct_ans and cand_def not in distractors:
                    distractors.append(cand_def)
                if len(distractors) == 3:
                    break
            if effective_show_pinyin and item["pinyin"]:
                prompt = f"Apa arti dari {item['hanzi']} ({item['pinyin']})?"
                hint = f"Kelas kata: {item['part_of_speech'] or '-'}"
            else:
                prompt = f"Apa arti dari karakter {item['hanzi']}?"
                hint = None

        options = [correct_ans, *distractors[:3]]
        random.shuffle(options)

        questions.append(
            {
                "id": idx,
                "question_type": q_type,
                "prompt": prompt,
                "hanzi": item["hanzi"],
                "pinyin": item["pinyin"],
                "level": item["level"],
                "part_of_speech": item["part_of_speech"],
                "definition": short_def,
                "options": options,
                "correct_answer": correct_ans,
                "hint": hint,
            }
        )

    return {
        "session_meta": {
            "level": norm_level,
            "mode": request.mode,
            "show_pinyin": effective_show_pinyin,
            "time_limit_seconds": time_limit_seconds,
            "source_row_count": slice_count,
        },
        "questions": questions,
    }


# ---------------------------------------------------------------------------
# 2. POST /api/v1/studio/hsk/evaluate  &  3. GET /api/v1/studio/hsk/progress
# ---------------------------------------------------------------------------

def _find_homograph_notes(wrong_hanzi: List[str]) -> List[Dict[str, Any]]:
    """Mengecek apakah ada Hanzi salah yang memiliki homograf/lafal ganda di `hsk_vocab`."""
    if not wrong_hanzi:
        return []
    db.ensure_db_initialized()
    conn = db._connect()
    try:
        actual_cols = db._get_table_columns(conn, "hsk_vocab")
        hanzi_col = db._resolve_column_name("hanzi", actual_cols)
        pinyin_col = db._resolve_column_name("pinyin", actual_cols)
        def_col = db._resolve_column_name("definition", actual_cols) or db._resolve_column_name(
            "meaning_id", actual_cols
        )
        if not hanzi_col or not pinyin_col:
            return []

        notes: List[Dict[str, Any]] = []
        seen: set[str] = set()
        def_expr = db._quote_ident(def_col) if def_col else "''"
        for hz in wrong_hanzi:
            if hz in seen:
                continue
            seen.add(hz)
            rows = conn.execute(
                f"SELECT {db._quote_ident(pinyin_col)} AS pinyin, "
                f"{def_expr} AS defn "
                f"FROM {db._quote_ident('hsk_vocab')} "
                f"WHERE TRIM(CAST({db._quote_ident(hanzi_col)} AS TEXT)) = ?",
                (hz,),
            ).fetchall()
            if len(rows) > 1:
                readings = []
                for r in rows[:4]:
                    readings.append(f"{r['pinyin']} ({_short_definition(r['defn'], 45)})")
                notes.append(
                    {
                        "hanzi": hz,
                        "entries_count": len(rows),
                        "readings": readings,
                    }
                )
        return notes
    finally:
        conn.close()


@router.post("/hsk/evaluate")
def evaluate_hsk_session(
    request: HskEvaluateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Menilai jawaban HSK secara eksak, mencatat kata lemah user, dan menyusun umpan balik diagnostik."""
    norm_level = normalize_hsk_level(request.level) or str(request.level)
    total_questions = len(request.answers)
    correct_count = sum(1 for ans in request.answers if ans.is_correct)
    wrong_answers = [ans for ans in request.answers if not ans.is_correct]
    wrong_count = len(wrong_answers)
    score_percent = round((correct_count / total_questions) * 100.0, 2)

    wrong_items = [ans.model_dump() for ans in wrong_answers]
    correct_hanzi = [ans.hanzi for ans in request.answers if ans.is_correct]

    pos_counter: Counter[str] = Counter()
    for item in wrong_answers:
        pos_label = _pos_to_label(item.part_of_speech) or (item.part_of_speech.strip() or "Lainnya")
        pos_counter[pos_label] += 1

    dominant_weak_pos = pos_counter.most_common(1)[0][0] if pos_counter else None
    wrong_hanzi_list = [w.hanzi for w in wrong_answers]
    homograph_notes = _find_homograph_notes(wrong_hanzi_list)
    recommended_hanzi_drill = extract_unique_cjk_chars("".join(wrong_hanzi_list))[:8]

    weakness_summary = {
        "wrong_count": wrong_count,
        "dominant_weak_pos": dominant_weak_pos,
        "pos_breakdown": dict(pos_counter),
        "homograph_notes": homograph_notes,
        "recommended_hanzi_drill": recommended_hanzi_drill,
    }

    if wrong_count == 0:
        fallback_feedback = (
            f"Luar biasa! Anda menjawab benar {correct_count}/{total_questions} soal ({score_percent}%) "
            f"pada HSK {norm_level} mode {request.mode}. Pertahankan konsistensi atau naikkan tantangan ke mode Ujian tanpa Pinyin."
        )
    else:
        wrong_preview = ", ".join(
            f"{w.hanzi} ({w.pinyin})" if w.pinyin else w.hanzi for w in wrong_answers[:4]
        )
        pos_part = f" Pola kesalahan terbanyak ada pada kelas kata **{dominant_weak_pos}**." if dominant_weak_pos else ""
        homo_part = (
            f" Perhatikan kata bermakna ganda/homograf: {', '.join(h['hanzi'] for h in homograph_notes)}."
            if homograph_notes
            else ""
        )
        drill_part = (
            f" Segera bedah karakter **{''.join(recommended_hanzi_drill[:6])}** di modul Hanzi Lab untuk memperkuat memori visual."
            if recommended_hanzi_drill
            else ""
        )
        fallback_feedback = (
            f"Skor Anda {score_percent}% ({correct_count}/{total_questions} benar) pada HSK {norm_level}. "
            f"Terdapat {wrong_count} kosakata yang perlu diulang: {wrong_preview}.{pos_part}{homo_part}{drill_part}"
        )

    llm_prompt = (
        f"Hasil HSK {norm_level} (mode {request.mode}, skor {score_percent}%, {correct_count}/{total_questions} benar).\n"
        f"Daftar salah: {json.dumps(wrong_items[:8], ensure_ascii=False)}\n"
        f"Homograf: {json.dumps(homograph_notes, ensure_ascii=False)}\n"
        "Berikan analisis diagnostik singkat (3-4 kalimat Bahasa Indonesia): "
        "pola kelas kata yang lemah, catatan pembeda homograf bila ada, dan saran karakter untuk dibedah di Hanzi Lab."
    )
    ai_feedback = _call_llm_text(
        system_prompt="Kamu adalah coach evaluasi HSK HanTong AI. Jawab ringkas, konkret, dan suportif dalam Bahasa Indonesia.",
        user_prompt=llm_prompt,
        fallback=fallback_feedback,
        temperature=0.2,
    )

    user_db.record_hsk_attempt(
        user_id=current_user["id"],
        level=norm_level,
        mode=request.mode,
        show_pinyin=request.show_pinyin,
        total_questions=total_questions,
        correct_count=correct_count,
        score_percent=score_percent,
        duration_seconds=request.duration_seconds,
        ai_feedback=ai_feedback,
        wrong_items=wrong_items,
        correct_hanzi=correct_hanzi,
    )

    return {
        "score_percent": score_percent,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "total_questions": total_questions,
        "wrong_items": wrong_items,
        "weakness_summary": weakness_summary,
        "ai_feedback": ai_feedback,
    }


@router.get("/hsk/progress")
def get_hsk_user_progress(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mengembalikan statistik agregat, riwayat terbaru, dan daftar kata lemah milik user aktif."""
    return user_db.get_hsk_progress(user_id=current_user["id"])


# ---------------------------------------------------------------------------
# 4. POST /api/v1/studio/hanzi/analyze
# ---------------------------------------------------------------------------

def _split_stroke_steps(stroke_order_summary: Any) -> List[Dict[str, Any]]:
    """Memecah ringkasan urutan goresan menjadi array langkah bernomor yang rapi."""
    raw = str(stroke_order_summary or "").strip()
    if not raw:
        return []
    parts = [p.strip() for p in re.split(r"\s*(?:→|->)\s*", raw) if p.strip()]
    return [{"step": idx, "stroke": part} for idx, part in enumerate(parts, start=1)]


def _normalize_hanzi_card(record: Dict[str, Any], show_pinyin: bool) -> Dict[str, Any]:
    """Menormalisasi baris `hanzi_strokes` agar aman untuk skema penuh maupun dummy fallback."""
    stroke_summary = (
        record.get("stroke_order_summary") or record.get("stroke_order") or ""
    )
    definition = record.get("definition") or record.get("meaning_id") or ""
    decomposition = record.get("decomposition") or record.get("components") or ""
    etymology_hint = record.get("etymology_hint") or record.get("mnemonic") or ""
    steps = _split_stroke_steps(stroke_summary)
    return {
        "character": record.get("character", ""),
        "pinyin": (record.get("pinyin") or "") if show_pinyin else "",
        "pinyin_raw": record.get("pinyin") or "",
        "definition": definition,
        "radical": record.get("radical") or "",
        "stroke_count": _parse_int(record.get("stroke_count")) or len(steps),
        "stroke_complexity": record.get("stroke_complexity") or "",
        "decomposition": decomposition,
        "structure_type": record.get("structure_type") or "",
        "etymology_type": record.get("etymology_type") or "",
        "etymology_hint": etymology_hint,
        "stroke_order_summary": stroke_summary,
        "stroke_steps": steps,
    }


def _build_comparison_matrix(cards: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Menyusun matriks pembeda deterministik untuk 2-4 karakter Hanzi mirip."""
    radicals = [f"{c['character']}: {c['radical'] or '-'}" for c in cards]
    strokes = [f"{c['character']}: {c['stroke_count']} goresan" for c in cards]
    structures = [
        f"{c['character']}: {c['decomposition'] or '-'} ({c['structure_type'] or '-'})"
        for c in cards
    ]
    first_strokes = [
        f"{c['character']}: {c['stroke_steps'][0]['stroke'] if c['stroke_steps'] else '-'}"
        for c in cards
    ]

    key_differences: List[str] = []
    if len({c["radical"] for c in cards}) > 1:
        key_differences.append("Radikal berbeda: " + "; ".join(radicals))
    if len({c["stroke_count"] for c in cards}) > 1:
        key_differences.append("Jumlah goresan berbeda: " + "; ".join(strokes))
    if len({c["decomposition"] for c in cards}) > 1:
        key_differences.append("Struktur/komponen IDS berbeda: " + "; ".join(structures))
    if not key_differences:
        key_differences.append("Perhatikan posisi titik/komponen serta arti masing-masing karakter.")

    fallback_tip = (
        f"Tips anti-tertukar ({''.join(c['character'] for c in cards)}): "
        + " | ".join(key_differences)
    )
    ai_memory_tip = _call_llm_text(
        system_prompt="Kamu adalah pakar etimologi Hanzi HanTong AI. Buat tips memori singkat & tajam dalam Bahasa Indonesia agar pembelajar tidak tertukar karakter mirip.",
        user_prompt=f"Bandingkan karakter berikut:\n{json.dumps(cards, ensure_ascii=False)}",
        fallback=fallback_tip,
        temperature=0.2,
    )

    return {
        "characters": [c["character"] for c in cards],
        "radical_diff": radicals,
        "stroke_count_diff": strokes,
        "structure_ids_diff": structures,
        "first_stroke_diff": first_strokes,
        "key_differences": key_differences,
        "ai_memory_tip": ai_memory_tip,
    }


@router.post("/hanzi/analyze")
def analyze_hanzi(
    request: HanziAnalyzeRequest,
    response: Response = None,  # type: ignore[assignment]
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Membedah, membandingkan karakter mirip, atau memfilter 9.512 karakter di `hanzi_strokes`."""
    if request.mode == "inspect":
        chars = extract_unique_cjk_chars(request.characters or "")
        if not chars:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Masukkan minimal 1 karakter Hanzi untuk mode 'inspect'.",
            )
    elif request.mode == "compare":
        chars_check = extract_unique_cjk_chars(request.characters or "")
        if len(chars_check) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mode 'compare' membutuhkan minimal 2 karakter Hanzi unik (maksimal 4), misal '大太犬'.",
            )

    req_payload = request.model_dump()
    cached, db_fp, req_fp, eligible = _try_module_cache_hit(
        module="hanzi",
        payload=req_payload,
        response=response,
        current_user=_current_user,
    )
    if cached is not None:
        return cached

    if request.mode == "inspect":
        chars = extract_unique_cjk_chars(request.characters or "")
        raw_records = query_hanzi_records(query="".join(chars), limit=max(len(chars), request.limit))
        cards = [_normalize_hanzi_card(r, request.show_pinyin) for r in raw_records]
        fallback_summary = (
            f"Berhasil membedah {len(cards)} karakter Hanzi ({''.join(c['character'] for c in cards)}) "
            "lengkap dengan radikal, dekomposisi IDS, etimologi, dan urutan goresan."
            if cards
            else "Karakter Hanzi tidak ditemukan di tabel `hanzi_strokes`."
        )
        ai_summary = (
            _call_llm_text(
                system_prompt="Kamu adalah instruktur kaligrafi & Hanzi HanTong AI. Ringkas pola komponen dan urutan goresan karakter ini dalam 2-3 kalimat Bahasa Indonesia.",
                user_prompt=json.dumps(cards[:6], ensure_ascii=False),
                fallback=fallback_summary,
            )
            if cards
            else fallback_summary
        )
        result = {
            "mode": request.mode,
            "show_pinyin": request.show_pinyin,
            "items": cards,
            "comparison_matrix": None,
            "ai_summary": ai_summary,
        }
        return _finalize_module_cache_miss(
            module="hanzi",
            payload=req_payload,
            result=result,
            db_fp=db_fp,
            req_fp=req_fp,
            eligible=eligible,
            response=response,
            current_user=_current_user,
        )

    if request.mode == "compare":
        chars = extract_unique_cjk_chars(request.characters or "")[:4]
        raw_records = query_hanzi_records(query="".join(chars), limit=len(chars))
        cards = [_normalize_hanzi_card(r, request.show_pinyin) for r in raw_records]
        matrix = _build_comparison_matrix(cards) if len(cards) >= 2 else None
        ai_summary = matrix["ai_memory_tip"] if matrix else "Data karakter pembanding belum lengkap."
        result = {
            "mode": request.mode,
            "show_pinyin": request.show_pinyin,
            "items": cards,
            "comparison_matrix": matrix,
            "ai_summary": ai_summary,
        }
        return _finalize_module_cache_miss(
            module="hanzi",
            payload=req_payload,
            result=result,
            db_fp=db_fp,
            req_fp=req_fp,
            eligible=eligible,
            response=response,
            current_user=_current_user,
        )

    # Mode "filter"
    norm_ety = normalize_etymology_type(request.etymology_type)
    raw_records = query_hanzi_records(
        query="",
        radical=request.radical,
        min_strokes=request.min_strokes,
        max_strokes=request.max_strokes,
        etymology_type=norm_ety,
        limit=request.limit,
    )
    cards = [_normalize_hanzi_card(r, request.show_pinyin) for r in raw_records]
    fallback_summary = (
        f"Ditemukan {len(cards)} karakter Hanzi yang cocok dengan kriteria filter."
        if cards
        else "Tidak ditemukan karakter Hanzi yang cocok dengan filter radikal/goresan/etimologi tersebut."
    )
    result = {
        "mode": request.mode,
        "show_pinyin": request.show_pinyin,
        "items": cards,
        "comparison_matrix": None,
        "ai_summary": fallback_summary,
    }
    return _finalize_module_cache_miss(
        module="hanzi",
        payload=req_payload,
        result=result,
        db_fp=db_fp,
        req_fp=req_fp,
        eligible=eligible,
        response=response,
        current_user=_current_user,
    )


# ---------------------------------------------------------------------------
# 5. POST /api/v1/studio/sentence/translate
# ---------------------------------------------------------------------------

def _search_corpus_sentences(query_text: str, limit: int = 4) -> List[Dict[str, Any]]:
    """Menginspeksi skema `sentences` secara dinamis dan mengambil contoh kalimat relevan."""
    actual_cols, _, _ = _load_table_with_schema("sentences", limit=1)
    if not actual_cols:
        return []
    raw_rows = db.search_table_ranked(
        table_name="sentences",
        query=query_text,
        selected_columns=actual_cols[:8],
        limit=limit,
    )
    if not raw_rows:
        _, all_rows, _ = _load_table_with_schema("sentences", limit=limit)
        raw_rows = all_rows

    normalized: List[Dict[str, Any]] = []
    for row in raw_rows:
        mandarin = str(_pick_val(row, actual_cols, ("mandarin", "chinese", "zh", "sentence_zh", "hanzi", "text")) or "")
        pinyin = str(_pick_val(row, actual_cols, ("pinyin", "pronunciation")) or "")
        indonesian = str(_pick_val(row, actual_cols, ("indonesian", "meaning_id", "english", "translation", "meaning")) or "")
        category = str(_pick_val(row, actual_cols, ("category", "topic", "context", "tag")) or "")
        grammar_note = str(_pick_val(row, actual_cols, ("grammar_note", "note", "explanation")) or "")
        normalized.append(
            {
                "mandarin": mandarin,
                "pinyin": pinyin,
                "indonesian": indonesian,
                "category": category,
                "grammar_note": grammar_note,
            }
        )
    return normalized


def _deterministic_translate_fallback(
    text: str,
    direction: str,
    audience: str,
    corpus_examples: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Menyusun terjemahan deterministik, catatan kesopanan, dan breakdown tata bahasa saat LLM offline/429."""
    audience_notes = {
        "teman": "Gunakan kata ganti kasual '你 (nǐ)' dan partikel santai seperti '吧 (ba)' atau '啊 (a)' agar terasa akrab.",
        "dosen_atasan": "Gunakan kata ganti hormat '您 (nín)', awali dengan '请问 (qǐngwèn)' atau '不好意思 (bù hǎoyìsi)' agar sopan kepada dosen/atasan.",
        "umum": "Gunakan bentuk netral-sopan standar dengan '请 (qǐng)' atau '谢谢 (xièxie)' yang aman untuk situasi sehari-hari.",
    }
    politeness_note = audience_notes.get(audience, audience_notes["umum"])

    if direction == "zh_to_id":
        # Cek kecocokan langsung di korpus sentences atau hsk_vocab
        for ex in corpus_examples:
            if ex["mandarin"] and (ex["mandarin"] in text or text in ex["mandarin"]) and ex["indonesian"]:
                return {
                    "translated_text": ex["indonesian"],
                    "pinyin": ex["pinyin"],
                    "politeness_note": politeness_note,
                    "grammar_breakdown": [
                        {
                            "segment": ex["mandarin"],
                            "role": ex["category"] or "Kalimat Utuh",
                            "note": ex["grammar_note"] or ex["indonesian"],
                        }
                    ],
                }

        chars = extract_unique_cjk_chars(text)
        hanzi_cards = query_hanzi_records(query="".join(chars), limit=max(1, min(len(chars), 12))) if chars else []
        char_map = {r.get("character"): r for r in hanzi_cards if r.get("character")}
        breakdown: List[Dict[str, str]] = []
        pinyin_parts: List[str] = []
        meaning_parts: List[str] = []
        for ch in chars[:10]:
            info = char_map.get(ch, {})
            py = str(info.get("pinyin") or "").strip()
            defn = _short_definition(info.get("definition") or info.get("meaning_id") or "", 40)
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
            "pinyin": " ".join(pinyin_parts),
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

    # Cek apakah kalimat korpus mendekati permintaan
    best_corpus = None
    best_overlap = 0
    input_words = set(re.findall(r"[a-z]+", low))
    for ex in corpus_examples:
        ex_words = set(re.findall(r"[a-z]+", ex["indonesian"].lower()))
        overlap = len(input_words & ex_words)
        if overlap > best_overlap:
            best_overlap = overlap
            best_corpus = ex

    if best_corpus and best_overlap >= 3:
        zh_text = best_corpus["mandarin"]
        py_text = best_corpus["pinyin"]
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
                    "role": best_corpus["category"] or "Pola Referensi",
                    "note": best_corpus["grammar_note"] or best_corpus["indonesian"],
                }
            ],
        }

    prefix_zh, prefix_py = (
        ("请问，", "Qǐngwèn, ")
        if audience == "dosen_atasan"
        else ("", "")
    )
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


@router.post("/sentence/translate")
def translate_sentence_studio(
    request: SentenceTranslateRequest,
    response: Response = None,  # type: ignore[assignment]
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Menerjemahkan kalimat sesuai audiens sosial (teman/dosen/umum) lengkap dengan breakdown & guardrail."""
    is_allowed, rejection_reason = check_domain_scope(request.text)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=rejection_reason,
        )

    req_payload = request.model_dump()
    cached, db_fp, req_fp, eligible = _try_module_cache_hit(
        module="translator",
        payload=req_payload,
        response=response,
        current_user=_current_user,
    )
    if cached is not None:
        return cached

    effective_direction = request.direction
    if effective_direction == "auto":
        effective_direction = "zh_to_id" if extract_unique_cjk_chars(request.text) else "id_to_zh"

    corpus_examples = _search_corpus_sentences(request.text, limit=4)
    fallback_data = _deterministic_translate_fallback(
        text=request.text,
        direction=effective_direction,
        audience=request.audience,
        corpus_examples=corpus_examples,
    )

    llm_payload = _call_llm_json(
        system_prompt=(
            "Kamu adalah Social Context Mandarin Translator untuk HanTong AI. "
            "Kembalikan HANYA JSON valid dengan key: translated_text (str), pinyin (str), "
            "politeness_note (str Bahasa Indonesia menjelaskan alasan tingkat kesopanan), "
            "dan grammar_breakdown (list objek {segment, role, note}). "
            f"Sesuaikan register dengan audiens='{request.audience}' dan arah='{effective_direction}'."
        ),
        user_prompt=(
            f"Teks sumber: {request.text}\n"
            f"Contoh korpus SQLite: {json.dumps(corpus_examples[:3], ensure_ascii=False)}"
        ),
        temperature=0.2,
    )

    translated_text = fallback_data["translated_text"]
    pinyin = fallback_data["pinyin"]
    politeness_note = fallback_data["politeness_note"]
    grammar_breakdown = fallback_data["grammar_breakdown"]

    if llm_payload and str(llm_payload.get("translated_text") or "").strip():
        translated_text = str(llm_payload["translated_text"]).strip()
        pinyin = str(llm_payload.get("pinyin") or pinyin).strip()
        politeness_note = str(llm_payload.get("politeness_note") or politeness_note).strip()
        raw_gb = llm_payload.get("grammar_breakdown")
        if isinstance(raw_gb, list) and raw_gb:
            cleaned_gb = [
                {
                    "segment": str(item.get("segment") or ""),
                    "role": str(item.get("role") or ""),
                    "note": str(item.get("note") or ""),
                }
                for item in raw_gb
                if isinstance(item, dict)
            ]
            if cleaned_gb:
                grammar_breakdown = cleaned_gb

    hanzi_source = translated_text if effective_direction == "id_to_zh" else request.text
    hanzi_tokens = extract_unique_cjk_chars(hanzi_source)

    result = {
        "source_text": request.text,
        "direction": effective_direction,
        "audience": request.audience,
        "show_pinyin": request.show_pinyin,
        "translated_text": translated_text,
        "pinyin": pinyin if request.show_pinyin else "",
        "hanzi_tokens": hanzi_tokens,
        "politeness_note": politeness_note,
        "grammar_breakdown": grammar_breakdown,
        "corpus_examples": corpus_examples,
    }
    return _finalize_module_cache_miss(
        module="translator",
        payload=req_payload,
        result=result,
        db_fp=db_fp,
        req_fp=req_fp,
        eligible=eligible,
        response=response,
        current_user=_current_user,
    )


# ---------------------------------------------------------------------------
# 6. POST /api/v1/studio/drama/recommend
# ---------------------------------------------------------------------------

def _normalize_drama_row(row: Dict[str, Any], actual_cols: List[str]) -> Dict[str, Any]:
    """Menormalisasi baris tabel `dramas` secara dinamis (dummy maupun CSV Kaggle) tanpa Pinyin/kuis."""
    title_zh = str(_pick_val(row, actual_cols, ("title_zh", "chinese_title", "native_title")) or "")
    title_en = str(_pick_val(row, actual_cols, ("title_en", "title", "name", "show_title")) or title_zh)
    media_type = str(_pick_val(row, actual_cols, ("type", "format", "media_type")) or "Drama")
    genre = str(_pick_val(row, actual_cols, ("genre", "genres", "listed_in", "category", "tags")) or "")
    region = str(_pick_val(row, actual_cols, ("region", "country", "origin", "area")) or "Tiongkok")
    year = _parse_int(_pick_val(row, actual_cols, ("year", "release_year", "aired_year")))
    rating = _parse_float(_pick_val(row, actual_cols, ("rating", "score", "douban_rating", "imdb_rating")))
    episodes = _parse_int(_pick_val(row, actual_cols, ("episodes", "num_episodes", "episode_count")))
    duration = str(_pick_val(row, actual_cols, ("duration", "runtime")) or "")
    synopsis = str(_pick_val(row, actual_cols, ("synopsis_id", "synopsis", "description", "overview", "plot")) or "")

    return {
        "title": title_en or title_zh,
        "title_en": title_en,
        "title_zh": title_zh,
        "type": media_type,
        "genre": genre,
        "region": region,
        "year": year,
        "rating": rating,
        "episodes": episodes,
        "duration": duration,
        "synopsis": synopsis,
        "_blob": _row_blob(row),
    }


def _matches_drama_time_budget(item: Dict[str, Any], time_budget: str) -> bool:
    """Memeriksa kecocokan durasi/format tontonan (`movie`, `short_series`, `marathon`)."""
    if time_budget == "any":
        return True
    t_low = item["type"].lower()
    ep = item["episodes"]
    if time_budget == "movie":
        return "film" in t_low or "movie" in t_low or (ep is not None and ep <= 1)
    if time_budget == "short_series":
        if "film" in t_low or "movie" in t_low:
            return False
        if ep is not None:
            return ep <= 24
        return True
    if time_budget == "marathon":
        if "film" in t_low or "movie" in t_low:
            return False
        if ep is not None:
            return ep >= 24
        return True
    return True


def _filter_dramas(
    items: List[Dict[str, Any]],
    time_budget: Optional[str],
    genre: Optional[str],
    region: Optional[str],
    min_rating: Optional[float],
) -> List[Dict[str, Any]]:
    """Menyaring daftar drama yang telah dinormalisasi sesuai filter aktif."""
    out: List[Dict[str, Any]] = []
    for item in items:
        if min_rating is not None and (item["rating"] is None or item["rating"] < min_rating):
            continue
        if region:
            reg_low = region.strip().lower()
            region_aliases = {"china", "tiongkok", "mainland", "cina", "prc"}
            if reg_low in region_aliases:
                if not any(alias in item["region"].lower() or alias in item["_blob"] for alias in region_aliases):
                    continue
            elif reg_low not in item["region"].lower() and reg_low not in item["_blob"]:
                continue
        if genre:
            gen_low = genre.strip().lower()
            if gen_low not in item["genre"].lower() and gen_low not in item["_blob"]:
                continue
        if time_budget and not _matches_drama_time_budget(item, time_budget):
            continue
        out.append(item)
    return out


@router.post("/drama/recommend")
def recommend_dramas(
    request: DramaRecommendRequest,
    response: Response = None,  # type: ignore[assignment]
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Matchmaker tontonan Tiongkok anti-scroll (maksimal Top 3 + auto filter-relaxation)."""
    req_payload = request.model_dump()
    cached, db_fp, req_fp, eligible = _try_module_cache_hit(
        module="drama",
        payload=req_payload,
        response=response,
        current_user=_current_user,
    )
    if cached is not None:
        return cached

    actual_cols, raw_rows, _ = _load_table_with_schema("dramas", limit=1000)
    normalized = [_normalize_drama_row(r, actual_cols) for r in raw_rows]

    active_rating = request.min_rating
    active_region = request.region.strip() if request.region and request.region.strip() else None
    active_genre = request.genre.strip() if request.genre and request.genre.strip() else None
    active_budget = request.time_budget

    candidates = _filter_dramas(normalized, active_budget, active_genre, active_region, active_rating)
    relaxed_steps: List[str] = []

    if not candidates and active_rating is not None:
        relaxed_steps.append(f"min_rating>={active_rating}")
        active_rating = None
        candidates = _filter_dramas(normalized, active_budget, active_genre, active_region, active_rating)

    if not candidates and active_region is not None:
        relaxed_steps.append(f"region='{active_region}'")
        active_region = None
        candidates = _filter_dramas(normalized, active_budget, active_genre, active_region, active_rating)

    if not candidates and active_genre is not None:
        relaxed_steps.append(f"genre='{active_genre}'")
        active_genre = None
        candidates = _filter_dramas(normalized, active_budget, active_genre, active_region, active_rating)

    if not candidates and active_budget != "any":
        relaxed_steps.append(f"time_budget='{active_budget}'")
        active_budget = "any"
        candidates = _filter_dramas(normalized, active_budget, active_genre, active_region, active_rating)

    relaxed_notice = (
        f"Filter {', '.join(relaxed_steps)} dilonggarkan otomatis karena 0 judul cocok persis."
        if relaxed_steps
        else None
    )

    mood_tokens = [tok for tok in re.findall(r"[a-zA-Z\u4e00-\u9fff]+", (request.mood or "").lower()) if len(tok) >= 3]

    def _score_drama(item: Dict[str, Any]) -> Tuple[int, float, int]:
        mood_hits = sum(1 for tok in mood_tokens if tok in item["_blob"])
        return (mood_hits, item["rating"] or 0.0, item["year"] or 0)

    ranked = sorted(candidates, key=_score_drama, reverse=True)
    top3 = [{k: v for k, v in item.items() if k != "_blob"} for item in ranked[:3]]

    fallback_vibe = (
        f"Top {len(top3)} kurasi tontonan paling pas untuk waktu '{request.time_budget}' "
        f"dan mood '{request.mood or 'bebas'}': "
        + "; ".join(f"{d['title']} ({d['genre']}, rating {d['rating'] or '-'})" for d in top3)
        if top3
        else "Belum ada data tontonan di tabel `dramas`."
    )
    ai_vibe_check = (
        _call_llm_text(
            system_prompt=(
                "Kamu adalah kurator tontonan C-Drama/C-Movie HanTong AI. "
                "Jelaskan kecocokan maksimal 3 judul ini dengan waktu luang dan mood user dalam Bahasa Indonesia yang ringkas. "
                "Jangan masukkan kuis atau Pinyin."
            ),
            user_prompt=(
                f"Time budget: {request.time_budget}, Mood: {request.mood}\n"
                f"Kandidat Top 3: {json.dumps(top3, ensure_ascii=False)}"
            ),
            fallback=fallback_vibe,
        )
        if top3
        else fallback_vibe
    )

    result = {
        "time_budget": request.time_budget,
        "mood": request.mood,
        "relaxed_notice": relaxed_notice,
        "items": top3,
        "ai_vibe_check": ai_vibe_check,
    }
    return _finalize_module_cache_miss(
        module="drama",
        payload=req_payload,
        result=result,
        db_fp=db_fp,
        req_fp=req_fp,
        eligible=eligible,
        response=response,
        current_user=_current_user,
    )


# ---------------------------------------------------------------------------
# 7. POST /api/v1/studio/culinary/decide
# ---------------------------------------------------------------------------

_NEGATED_SPICY_RE = re.compile(
    r"\b(?:tidak\s+pedas|tanpa\s+pedas|not\s+spicy|non[\s-]spicy|bukan\s+pedas|tanpa\s+cabai|no\s+chili)\b",
    re.IGNORECASE,
)
_SPICY_MARKER_RE = re.compile(
    r"(?:\b(?:pedas|spicy|chili|chilli|cabai|cabe|mala|huajiao|merica\s+sichuan)\b|辣|麻辣|麻婆)",
    re.IGNORECASE,
)
_NEGATED_PORK_RE = re.compile(
    r"\b(?:no\s+pork|bebas\s+babi|tanpa\s+babi|tidak\s+mengandung\s+babi)\b",
    re.IGNORECASE,
)
_PORK_MARKER_RE = re.compile(r"(?:\b(?:pork|babi|bacon|ham|lard|swine|pig)\b|猪)", re.IGNORECASE)
_NEGATED_SEAFOOD_RE = re.compile(
    r"\b(?:no\s+seafood|tanpa\s+seafood|bebas\s+seafood)\b",
    re.IGNORECASE,
)
_SEAFOOD_MARKER_RE = re.compile(
    r"(?:\b(?:seafood|shrimp|prawn|fish|crab|lobster|squid|clam|oyster|udang|ikan|kepiting|cumi|kerang)\b|虾|鱼|蟹)",
    re.IGNORECASE,
)
_VEG_NOISE_RE = re.compile(
    r"\b(?:telur\s+ayam|chicken\s+egg|versi\s+vegetarian|untuk\s+vegetarian|opsi\s+vegetarian)\b",
    re.IGNORECASE,
)
_MEAT_MARKER_RE = re.compile(
    r"(?:\b(?:pork|babi|beef|sapi|chicken|ayam|duck|bebek|lamb|kambing|meat|daging|bacon|ham|lard|"
    r"seafood|shrimp|prawn|udang|fish|ikan|crab|kepiting|cumi|kerang)\b|猪|牛|鸡|鸭|羊|肉|虾|鱼|蟹)",
    re.IGNORECASE,
)


def _normalize_culinary_row(row: Dict[str, Any], actual_cols: List[str]) -> Dict[str, Any]:
    """Menormalisasi baris tabel `culinary` secara dinamis."""
    dish_zh = str(_pick_val(row, actual_cols, ("dish_zh", "chinese_name", "name_zh", "hanzi")) or "")
    pinyin = str(_pick_val(row, actual_cols, ("pinyin",)) or "")
    dish_id = str(_pick_val(row, actual_cols, ("dish_id", "dish_name", "name", "title", "menu_name")) or dish_zh)
    region = str(_pick_val(row, actual_cols, ("region", "cuisine", "origin", "province")) or "")
    flavor_profile = str(_pick_val(row, actual_cols, ("flavor_profile", "flavor", "taste")) or "")
    main_ingredients = str(_pick_val(row, actual_cols, ("main_ingredients", "ingredients", "ingredient")) or "")
    spicy_level = str(_pick_val(row, actual_cols, ("spicy_level", "spiciness")) or "")
    halal_note = str(_pick_val(row, actual_cols, ("halal_note", "dietary_note", "note")) or "")
    description_id = str(_pick_val(row, actual_cols, ("description_id", "description", "summary")) or "")

    return {
        "dish_zh": dish_zh,
        "pinyin": pinyin,
        "dish_id": dish_id,
        "region": region,
        "flavor_profile": flavor_profile,
        "main_ingredients": main_ingredients,
        "spicy_level": spicy_level,
        "halal_note": halal_note,
        "description_id": description_id,
        "_blob": _row_blob(row),
    }


def _passes_hard_culinary_restrictions(item: Dict[str, Any], restrictions: List[str]) -> bool:
    """Pantangan keras yang TIDAK PERNAH dilonggarkan secara deterministik."""
    blob = item["_blob"]
    if "no_pork" in restrictions:
        cleaned_pork = _NEGATED_PORK_RE.sub(" ", blob)
        if _PORK_MARKER_RE.search(cleaned_pork):
            return False
    if "no_seafood" in restrictions:
        cleaned_sf = _NEGATED_SEAFOOD_RE.sub(" ", blob)
        if _SEAFOOD_MARKER_RE.search(cleaned_sf):
            return False
    if "not_spicy" in restrictions:
        cleaned_spicy = _NEGATED_SPICY_RE.sub(" ", blob)
        if _SPICY_MARKER_RE.search(cleaned_spicy):
            return False
        spicy_lvl_low = item["spicy_level"].strip().lower()
        if spicy_lvl_low and not _NEGATED_SPICY_RE.search(spicy_lvl_low):
            if any(lvl in spicy_lvl_low for lvl in ("sedang", "tinggi", "medium", "high", "hot")):
                return False
    if "vegetarian" in restrictions:
        cleaned_veg = _VEG_NOISE_RE.sub(" ", blob)
        if _MEAT_MARKER_RE.search(cleaned_veg):
            return False
    return True


@router.post("/culinary/decide")
def decide_culinary_menu(
    request: CulinaryDecideRequest,
    response: Response = None,  # type: ignore[assignment]
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Meal Decider anti-bingung dengan pantangan keras (tidak pernah bocor/dilonggarkan)."""
    req_payload = request.model_dump()
    cached, db_fp, req_fp, eligible = _try_module_cache_hit(
        module="culinary",
        payload=req_payload,
        response=response,
        current_user=_current_user,
    )
    if cached is not None:
        return cached

    actual_cols, raw_rows, _ = _load_table_with_schema("culinary", limit=1000)
    normalized = [_normalize_culinary_row(r, actual_cols) for r in raw_rows]

    restrictions = list(dict.fromkeys(request.restrictions))
    safe_pool = [item for item in normalized if _passes_hard_culinary_restrictions(item, restrictions)]

    safety_note = (
        f"Pantangan keras aktif dan terkunci: {', '.join(restrictions)}."
        if restrictions
        else "Tidak ada pantangan keras yang diaktifkan."
    )

    if not safe_pool:
        result_empty = {
            "situation": request.situation,
            "taste": request.taste,
            "restrictions": restrictions,
            "relaxed_notice": None,
            "safety_note": f"{safety_note} Tidak ada menu yang lolos seluruh pantangan keras tersebut.",
            "primary_dish": None,
            "companion_dish": None,
            "items": [],
            "hanzi_extract": [],
            "ai_decision_reason": "Tidak ditemukan menu aman yang memenuhi seluruh pantangan keras Anda.",
        }
        return _finalize_module_cache_miss(
            module="culinary",
            payload=req_payload,
            result=result_empty,
            db_fp=db_fp,
            req_fp=req_fp,
            eligible=eligible,
            response=response,
            current_user=_current_user,
        )

    def _soft_filter(pool: List[Dict[str, Any]], taste: str, ingredient: Optional[str]) -> List[Dict[str, Any]]:
        out = []
        for item in pool:
            if ingredient and ingredient.strip().lower() not in item["_blob"]:
                continue
            if taste != "any":
                if taste == "berkuah":
                    if not any(k in item["_blob"] for k in ("kuah", "kaldu", "sup", "hotpot", "mi", "soup")):
                        continue
                elif taste == "pedas":
                    cleaned_blob = _NEGATED_SPICY_RE.sub(" ", item["_blob"])
                    if not _SPICY_MARKER_RE.search(cleaned_blob):
                        continue
                elif taste not in item["_blob"]:
                    continue
            out.append(item)
        return out

    active_ing = request.main_ingredient.strip() if request.main_ingredient and request.main_ingredient.strip() else None
    active_taste = request.taste
    candidates = _soft_filter(safe_pool, active_taste, active_ing)
    relaxed_parts: List[str] = []

    if not candidates and active_ing is not None:
        relaxed_parts.append(f"main_ingredient='{active_ing}'")
        active_ing = None
        candidates = _soft_filter(safe_pool, active_taste, active_ing)

    if not candidates and active_taste != "any":
        relaxed_parts.append(f"taste='{active_taste}'")
        active_taste = "any"
        candidates = _soft_filter(safe_pool, active_taste, active_ing)

    relaxed_notice = (
        f"Filter selera ({', '.join(relaxed_parts)}) dilonggarkan sementara pantangan keras tetap dijaga 100%."
        if relaxed_parts
        else None
    )

    def _situation_score(item: Dict[str, Any]) -> Tuple[int, str]:
        blob = item["_blob"]
        score = 0
        if request.situation == "makan_cepat":
            if any(k in blob for k in ("cepat", "mi", "tumis", "rumahan", "pangsit")):
                score += 2
            if "hotpot" in blob:
                score -= 1
        elif request.situation == "rombongan":
            if any(k in blob for k in ("bersama", "hotpot", "peking", "panggang", "porsi")):
                score += 2
        else:
            if item["dish_zh"]:
                score += 1
        return (score, item["dish_id"])

    ranked = sorted(candidates, key=_situation_score, reverse=True)
    clean_items = [{k: v for k, v in item.items() if k != "_blob"} for item in ranked[:5]]
    primary_dish = clean_items[0] if clean_items else None
    companion_dish = clean_items[1] if len(clean_items) >= 2 else None
    hanzi_extract = [
        d["dish_zh"]
        for d in (primary_dish, companion_dish)
        if d and str(d.get("dish_zh") or "").strip()
    ]

    fallback_reason = (
        f"Pilihan utama untuk situasi '{request.situation}': {primary_dish['dish_id']} ({primary_dish['dish_zh']})"
        + (
            f", dipadukan dengan {companion_dish['dish_id']} ({companion_dish['dish_zh']})."
            if companion_dish
            else "."
        )
        if primary_dish
        else "Tidak ada kandidat."
    )
    ai_decision_reason = (
        _call_llm_text(
            system_prompt="Kamu adalah penentu keputusan kuliner HanTong AI. Jelaskan dalam 2-3 kalimat Bahasa Indonesia mengapa kombinasi menu ini paling pas.",
            user_prompt=(
                f"Situasi: {request.situation}, Selera: {request.taste}, Pantangan: {restrictions}\n"
                f"Utama: {json.dumps(primary_dish, ensure_ascii=False)}\n"
                f"Pendamping: {json.dumps(companion_dish, ensure_ascii=False)}"
            ),
            fallback=fallback_reason,
        )
        if primary_dish
        else fallback_reason
    )

    result = {
        "situation": request.situation,
        "taste": request.taste,
        "restrictions": restrictions,
        "relaxed_notice": relaxed_notice,
        "safety_note": safety_note,
        "primary_dish": primary_dish,
        "companion_dish": companion_dish,
        "items": clean_items,
        "hanzi_extract": hanzi_extract,
        "ai_decision_reason": ai_decision_reason,
    }
    return _finalize_module_cache_miss(
        module="culinary",
        payload=req_payload,
        result=result,
        db_fp=db_fp,
        req_fp=req_fp,
        eligible=eligible,
        response=response,
        current_user=_current_user,
    )


# ---------------------------------------------------------------------------
# 8. POST /api/v1/studio/shopping/advise
# ---------------------------------------------------------------------------

def _audit_product(item: Dict[str, Any]) -> Dict[str, Any]:
    """Menjalankan audit kepercayaan & kewajaran diskon deterministik di Python."""
    rating = item["rating"]
    review_count = item["review_count"]
    discount = item["discount_percent"]
    specs = item["specs"]
    platform = item["platform"]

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

    enriched = {k: v for k, v in item.items() if k != "_blob"}
    enriched["trust_score"] = trust_score
    enriched["audit_badge"] = badge
    enriched["audit_reason"] = "; ".join(reasons).capitalize() + "."
    return enriched


def _normalize_product_row(row: Dict[str, Any], actual_cols: List[str]) -> Optional[Dict[str, Any]]:
    """Menormalisasi baris tabel `products` secara dinamis tanpa mencampur kuis atau Pinyin."""
    price = _parse_float(
        _pick_val(
            row,
            actual_cols,
            ("discounted_price", "price_cny", "price", "price_usd", "price_idr", "cost", "amount", "actual_price"),
        )
    )
    if price is None or price <= 0:
        return None

    name = str(
        _pick_val(
            row,
            actual_cols,
            ("product_name", "name", "title", "item_name", "product_title", "product_id", "product_zh"),
        )
        or "Produk"
    ).strip()
    product_zh = str(_pick_val(row, actual_cols, ("product_zh", "name_zh")) or "")
    category = str(_pick_val(row, actual_cols, ("category", "main_category", "categories", "type")) or "")
    platform = str(_pick_val(row, actual_cols, ("platform", "store", "marketplace", "seller")) or "")
    original_price = _parse_float(_pick_val(row, actual_cols, ("actual_price", "original_price", "mrp", "list_price")))
    discount_pct = _parse_float(
        _pick_val(row, actual_cols, ("discount_percentage", "discount_percent", "discount"))
    )
    if discount_pct is None and original_price and original_price > price:
        discount_pct = round(((original_price - price) / original_price) * 100.0, 1)

    rating = _parse_float(_pick_val(row, actual_cols, ("rating", "rating_score", "score")))
    review_count = _parse_int(
        _pick_val(row, actual_cols, ("rating_count", "review_count", "reviews_count", "num_reviews", "total_reviews", "reviews"))
    )
    specs = str(
        _pick_val(row, actual_cols, ("key_specs_id", "about_product", "long_description", "description", "specs", "features"))
        or ""
    )

    base = {
        "name": name,
        "product_zh": product_zh,
        "category": category,
        "platform": platform,
        "price": round(price, 2),
        "original_price": round(original_price, 2) if original_price else None,
        "discount_percent": discount_pct,
        "rating": rating,
        "review_count": review_count,
        "specs": specs,
        "_blob": _row_blob(row),
    }
    return _audit_product(base)


def _select_budget_bundle(
    ranked: List[Dict[str, Any]],
    max_budget: float,
    priority: str,
) -> List[Dict[str, Any]]:
    """Merakit paket optimal 2-3 produk berbeda dengan total harga <= max_budget."""
    pool = ranked[:25]
    best_combo: Optional[List[Dict[str, Any]]] = None
    best_score: Tuple[int, float, float] = (-1, -1.0, -1.0)

    for size in (3, 2):
        if len(pool) < size:
            continue
        for combo in combinations(pool, size):
            total_price = sum(item["price"] for item in combo)
            if total_price > max_budget + 1e-9:
                continue
            distinct_cats = len({item["category"].lower() for item in combo if item["category"]})
            if priority == "safe_trusted":
                avg_trust = sum(item["trust_score"] for item in combo) / size
                score = (distinct_cats, avg_trust, total_price)
            else:
                avg_savings = sum((item["discount_percent"] or 0.0) for item in combo) / size
                avg_trust = sum(item["trust_score"] for item in combo) / size
                score = (distinct_cats, avg_savings + avg_trust * 0.25, total_price)
            if score > best_score:
                best_score = score
                best_combo = list(combo)

    if best_combo:
        return best_combo
    return ranked[:1]


@router.post("/shopping/advise")
def advise_shopping(
    request: ShoppingAdviseRequest,
    response: Response = None,  # type: ignore[assignment]
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Budget Bundler & Anti-Trap Deal Auditor deterministik berbasis tabel `products`."""
    req_payload = request.model_dump()
    cached, db_fp, req_fp, eligible = _try_module_cache_hit(
        module="shopping",
        payload=req_payload,
        response=response,
        current_user=_current_user,
    )
    if cached is not None:
        return cached

    actual_cols, raw_rows, _ = _load_table_with_schema("products", limit=1000)
    normalized = [
        prod
        for r in raw_rows
        if (prod := _normalize_product_row(r, actual_cols)) is not None
        and prod["price"] <= request.max_budget
    ]

    if not normalized:
        result_empty = {
            "mode": request.mode,
            "priority": request.priority,
            "max_budget": request.max_budget,
            "relaxed_notice": None,
            "bundle_total": 0.0,
            "remaining_budget": round(request.max_budget, 2),
            "winner": None,
            "alternatives": [],
            "items": [],
            "ai_tradeoff_summary": f"Tidak ada produk di database dengan harga <= {request.max_budget}.",
        }
        return _finalize_module_cache_miss(
            module="shopping",
            payload=req_payload,
            result=result_empty,
            db_fp=db_fp,
            req_fp=req_fp,
            eligible=eligible,
            response=response,
            current_user=_current_user,
        )

    def _soft_filter_products(
        pool: List[Dict[str, Any]],
        category: Optional[str],
        keyword: Optional[str],
    ) -> List[Dict[str, Any]]:
        out = []
        for p in pool:
            if category and category.strip().lower() not in (p["category"] + " " + p["name"]).lower():
                continue
            if keyword:
                kw = keyword.strip().lower()
                hay = f"{p['name']} {p['product_zh']} {p['category']} {p['specs']}".lower()
                if kw not in hay:
                    continue
            out.append(p)
        return out

    active_cat = request.category.strip() if request.category and request.category.strip() else None
    active_kw = request.keyword.strip() if request.keyword and request.keyword.strip() else None
    candidates = _soft_filter_products(normalized, active_cat, active_kw)
    relaxed_parts: List[str] = []

    if not candidates and active_kw is not None:
        relaxed_parts.append(f"keyword='{active_kw}'")
        active_kw = None
        candidates = _soft_filter_products(normalized, active_cat, active_kw)

    if not candidates and active_cat is not None:
        relaxed_parts.append(f"category='{active_cat}'")
        active_cat = None
        candidates = _soft_filter_products(normalized, active_cat, active_kw)

    relaxed_notice = (
        f"Filter {', '.join(relaxed_parts)} dilonggarkan sementara batas budget <= {request.max_budget} tetap dijaga."
        if relaxed_parts
        else None
    )

    if request.priority == "max_savings":
        ranked = sorted(
            candidates,
            key=lambda p: (
                -(p["discount_percent"] or 0.0),
                p["price"],
                -p["trust_score"],
            ),
        )
    else:
        ranked = sorted(
            candidates,
            key=lambda p: (
                -p["trust_score"],
                -(p["rating"] or 0.0),
                p["price"],
            ),
        )

    if request.mode == "budget_bundle":
        chosen = _select_budget_bundle(ranked, request.max_budget, request.priority)
        winner = chosen[0] if chosen else None
        alternatives = chosen[1:] if len(chosen) > 1 else []
        items = chosen
        bundle_total = round(sum(p["price"] for p in chosen), 2)
    else:
        winner = ranked[0] if ranked else None
        alternatives = ranked[1:3]
        items = ranked[:3]
        bundle_total = round(winner["price"], 2) if winner else 0.0

    remaining_budget = round(request.max_budget - bundle_total, 2)

    if len(items) >= 2:
        a, b = items[0], items[1]
        fallback_tradeoff = (
            f"Pilih **{a['name']}** (harga {a['price']}, {a['audit_badge']}) jika mengutamakan "
            f"skor kepercayaan {a['trust_score']}/100; pilih **{b['name']}** (harga {b['price']}, {b['audit_badge']}) "
            "sebagai alternatif sesuai prioritas belanja Anda."
        )
    elif winner:
        fallback_tradeoff = (
            f"Pilihan paling rasional dalam budget: **{winner['name']}** (harga {winner['price']}, {winner['audit_badge']})."
        )
    else:
        fallback_tradeoff = "Tidak ada kandidat produk."

    ai_tradeoff_summary = _call_llm_text(
        system_prompt=(
            "Kamu adalah Shopping Trade-Off Advisor HanTong AI. "
            "Buat ringkasan keputusan singkat berpola 'Pilih A jika..., Pilih B jika...' dalam Bahasa Indonesia. "
            "Jangan campurkan kuis atau Pinyin."
        ),
        user_prompt=(
            f"Mode: {request.mode}, Prioritas: {request.priority}, Max Budget: {request.max_budget}, "
            f"Bundle Total: {bundle_total}\nKandidat: {json.dumps(items, ensure_ascii=False)}"
        ),
        fallback=fallback_tradeoff,
    )

    result = {
        "mode": request.mode,
        "priority": request.priority,
        "max_budget": request.max_budget,
        "relaxed_notice": relaxed_notice,
        "bundle_total": bundle_total,
        "remaining_budget": remaining_budget,
        "winner": winner,
        "alternatives": alternatives,
        "items": items,
        "ai_tradeoff_summary": ai_tradeoff_summary,
    }
    return _finalize_module_cache_miss(
        module="shopping",
        payload=req_payload,
        result=result,
        db_fp=db_fp,
        req_fp=req_fp,
        eligible=eligible,
        response=response,
        current_user=_current_user,
    )


# ---------------------------------------------------------------------------
# 8. Private Per-User Module History Endpoints (Non-HSK)
# ---------------------------------------------------------------------------

@router.get("/history")
def list_studio_history(
    module: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mengembalikan daftar ringkas riwayat modul privat milik user aktif (anti-IDOR)."""
    norm_mod: Optional[str] = None
    if module is not None and module.strip():
        candidate = module.strip().lower()
        if candidate not in studio_cache.CACHEABLE_MODULES:
            return {"items": []}
        norm_mod = candidate

    items = user_db.list_studio_module_history(
        user_id=str(current_user["id"]),
        module=norm_mod,
        limit=limit,
    )
    return {"items": items}


@router.get("/history/{history_id}")
def get_studio_history_detail(
    history_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mengambil 1 detail riwayat modul milik user aktif lengkap dengan request & response."""
    item = user_db.get_studio_module_history_item(
        user_id=str(current_user["id"]),
        history_id=history_id,
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat tidak ditemukan.",
        )
    return item


@router.delete("/history/{history_id}")
def delete_studio_history_item(
    history_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Menghapus 1 entri riwayat modul milik user aktif (anti-IDOR)."""
    deleted = user_db.delete_studio_module_history_item(
        user_id=str(current_user["id"]),
        history_id=history_id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat tidak ditemukan.",
        )
    return {"deleted": True, "id": history_id}


# ---------------------------------------------------------------------------
# 8. Studio Contextual Assistant Endpoints
# ---------------------------------------------------------------------------

@router.get("/assistant/starters")
def get_studio_assistant_starters(
    active_module: Optional[str] = None,
    _current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Mengembalikan 3 starter prompt kontekstual untuk Studio Contextual Assistant."""
    return {
        "starters": [item.model_dump() for item in get_assistant_starters(active_module)]
    }


@router.post("/assistant/chat", response_model=StudioAssistantChatResponse)
def post_studio_assistant_chat(
    request: StudioAssistantChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> StudioAssistantChatResponse:
    """Menjalankan orkestrator Studio Contextual Assistant dengan 6 lapis keamanan."""
    try:
        return run_studio_assistant(request=request, current_user=current_user)
    except AssistantRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=exc.detail,
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc


@router.get("/assistant/sessions", response_model=AssistantSessionListResponse)
def list_studio_assistant_sessions(
    limit: int = Query(default=30, ge=1, le=50),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> AssistantSessionListResponse:
    """Mengembalikan daftar riwayat sesi Studio Assistant milik user aktif (anti-IDOR)."""
    rows = user_db.list_user_assistant_sessions(
        user_id=str(current_user["id"]),
        limit=limit,
    )
    return AssistantSessionListResponse(
        sessions=[AssistantSessionSummary(**row) for row in rows]
    )


@router.get(
    "/assistant/sessions/{session_id}/messages",
    response_model=AssistantSessionMessagesResponse,
)
def get_studio_assistant_session_history(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> AssistantSessionMessagesResponse:
    """Mengambil seluruh pesan & action_handoff pada satu sesi Studio Assistant milik user aktif."""
    turns = user_db.get_user_assistant_session_messages(
        user_id=str(current_user["id"]),
        session_id=session_id,
    )
    if turns is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat percakapan tidak ditemukan.",
        )

    parsed_turns = [
        AssistantSessionTurn(
            id=int(item["id"]),
            user_message=item["user_message"],
            assistant_reply=item["assistant_reply"],
            status=item["status"],
            modules_used=list(item.get("modules_used") or []),
            action_handoff=parse_stored_action_handoff(item.get("action_handoff")),
            created_at=item["created_at"],
        )
        for item in turns
    ]
    return AssistantSessionMessagesResponse(session_id=session_id, turns=parsed_turns)


@router.delete("/assistant/sessions/{session_id}")
def remove_studio_assistant_session(
    session_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Menghapus seluruh pesan pada satu sesi Studio Assistant milik user aktif."""
    deleted = user_db.delete_user_assistant_session(
        user_id=str(current_user["id"]),
        session_id=session_id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Riwayat percakapan tidak ditemukan.",
        )
    return {"deleted": True, "session_id": session_id}
