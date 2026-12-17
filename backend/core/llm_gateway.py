"""Universal Model-Agnostic LLM Gateway dengan retry/backoff 429 & 503."""

import json
import random
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from backend.core import config


class LLMConfigurationError(ValueError):
    """Muncul saat konfigurasi LLM_PROVIDER, LLM_MODEL, atau LLM_API_KEY tidak valid."""


class LLMRateLimitError(RuntimeError):
    """Muncul saat API LLM mengembalikan error 429 (rate limit / quota exceeded)."""


class LLMServiceUnavailableError(RuntimeError):
    """Muncul saat layanan LLM tidak tersedia (503 / 502 / 504 / overloaded)."""


def classify_transient_error(exc: Exception) -> Optional[int]:
    """Mengklasifikasikan error menjadi status HTTP 429 atau 503 jika bersifat transien."""
    status_code = getattr(exc, "status_code", None)
    if status_code is None and hasattr(exc, "response"):
        status_code = getattr(exc.response, "status_code", None)

    if status_code == 429:
        return 429
    if status_code in (502, 503, 504):
        return 503

    exc_text = f"{type(exc).__name__} {exc}".lower()
    if any(
        marker in exc_text
        for marker in ("429", "rate limit", "rate_limit", "ratelimit", "too many requests", "resourceexhausted", "quota")
    ):
        return 429
    if any(
        marker in exc_text
        for marker in ("503", "502", "504", "service unavailable", "overloaded", "temporarily unavailable", "unavailable")
    ):
        return 503
    return None


def get_llm(
    temperature: float = 0.2,
    model: Optional[str] = None,
    provider: Optional[str] = None,
) -> BaseChatModel:
    """Factory universal yang mengembalikan BaseChatModel sesuai LLM_PROVIDER."""
    target_provider = (provider or config.LLM_PROVIDER or "openai").strip().lower()
    target_model = (model or config.LLM_MODEL or "gpt-4o-mini").strip()
    api_key = config.LLM_API_KEY
    base_url = config.LLM_BASE_URL

    is_local_compatible = bool(
        target_provider == "openai_compatible"
        and base_url
        and ("localhost" in base_url.lower() or "127.0.0.1" in base_url.lower())
    )

    if not config.is_api_key_configured() and not is_local_compatible:
        raise LLMConfigurationError(
            "LLM_API_KEY belum dikonfigurasi atau masih menggunakan placeholder. "
            "Salin .env.example menjadi .env lalu isi LLM_PROVIDER, LLM_MODEL, dan LLM_API_KEY."
        )

    if target_provider == "openai":
        kwargs: Dict[str, Any] = {
            "model": target_model,
            "api_key": api_key,
            "temperature": temperature,
            "max_retries": 0,
        }
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOpenAI(**kwargs)

    if target_provider == "openai_compatible":
        if not base_url:
            raise LLMConfigurationError(
                "LLM_BASE_URL wajib diisi saat menggunakan LLM_PROVIDER=openai_compatible "
                "(misalnya https://openrouter.ai/api/v1 atau http://localhost:11434/v1)."
            )
        return ChatOpenAI(
            model=target_model,
            api_key=api_key or "not-needed",
            base_url=base_url,
            temperature=temperature,
            max_retries=0,
        )

    if target_provider == "groq":
        try:
            return init_chat_model(
                model=target_model,
                model_provider="groq",
                api_key=api_key,
                temperature=temperature,
                max_retries=0,
            )
        except ImportError:
            return ChatOpenAI(
                model=target_model,
                api_key=api_key,
                base_url=base_url or "https://api.groq.com/openai/v1",
                temperature=temperature,
                max_retries=0,
            )

    if target_provider == "google_genai":
        try:
            return init_chat_model(
                model=target_model,
                model_provider="google_genai",
                google_api_key=api_key,
                temperature=temperature,
                max_retries=0,
            )
        except ImportError as exc:
            raise LLMConfigurationError(
                "Paket 'langchain-google-genai' belum terpasang. Jalankan: pip install langchain-google-genai"
            ) from exc

    return init_chat_model(
        model=target_model,
        model_provider=target_provider,
        api_key=api_key,
        temperature=temperature,
    )


def invoke_with_retry(
    runnable: Any,
    payload: Any,
    max_retries: Optional[int] = None,
    base_delay: Optional[float] = None,
) -> Any:
    """Memanggil runnable LLM dengan exponential backoff untuk error 429 dan 503."""
    retries = config.LLM_MAX_RETRIES if max_retries is None else max(0, max_retries)
    delay = config.LLM_RETRY_BASE_DELAY if base_delay is None else max(0.05, base_delay)

    for attempt in range(retries + 1):
        try:
            return runnable.invoke(payload)
        except Exception as exc:
            code = classify_transient_error(exc)
            if code in (429, 503) and attempt < retries:
                sleep_seconds = delay * (2 ** attempt) + random.uniform(0.0, 0.25)
                time.sleep(sleep_seconds)
                continue
            if code == 429:
                raise LLMRateLimitError(
                    f"Kuota atau batas kecepatan API LLM tercapai (HTTP 429): {exc}"
                ) from exc
            if code == 503:
                raise LLMServiceUnavailableError(
                    f"Layanan provider LLM sedang sibuk atau tidak tersedia (HTTP 503): {exc}"
                ) from exc
            raise


def extract_text_content(content: Any) -> str:
    """Menormalisasi konten AIMessage (str atau list blok) menjadi string bersih."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(part for part in parts if part).strip()
    return str(content or "").strip()


def _parse_tool_records(agent_name: str, raw_output: Any) -> List[Dict[str, Any]]:
    """Mengekstrak daftar baris SQLite atau ringkasan agregat dari output JSON tool."""
    if isinstance(raw_output, str):
        try:
            parsed = json.loads(raw_output)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_output, dict):
        parsed = raw_output
    else:
        return []

    table_name = parsed.get("table", "")
    records = parsed.get("records", [])
    annotated: List[Dict[str, Any]] = []

    if isinstance(records, list) and records:
        for row in records:
            if isinstance(row, dict):
                enriched = dict(row)
                enriched.setdefault("_agent", agent_name)
                if table_name:
                    enriched.setdefault("_table", table_name)
                annotated.append(enriched)
        return annotated

    aggregate = parsed.get("aggregate")
    if isinstance(aggregate, dict):
        agg_entry: Dict[str, Any] = {
            "_agent": agent_name,
            "_type": "aggregate",
            "total_count": aggregate.get("total_count", 0),
        }
        if table_name:
            agg_entry["_table"] = table_name
        if aggregate.get("numeric_stats"):
            agg_entry["numeric_stats"] = aggregate["numeric_stats"]
        if aggregate.get("groups"):
            agg_entry["groups"] = aggregate["groups"][:10]
        annotated.append(agg_entry)

    return annotated


def _merge_data_references(
    existing: Optional[List[Dict[str, Any]]],
    incoming: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Menggabungkan referensi data SQLite tanpa menimpa dan tanpa duplikasi."""
    merged: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for source in (existing or [], incoming or []):
        for item in source:
            if not isinstance(item, dict):
                continue
            key = json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)
            if key not in seen:
                seen.add(key)
                merged.append(item)

    return merged


def _extract_context_parts(
    context: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Mendukung struktur relay {'results': ..., 'data_references': ...} maupun dict legacy."""
    if not context or not isinstance(context, dict):
        return {}, []

    if "results" in context or "data_references" in context:
        results = context.get("results")
        refs = context.get("data_references")
        return (
            results if isinstance(results, dict) else {},
            refs if isinstance(refs, list) else [],
        )

    return context, []


def _format_prior_context(context: Optional[Dict[str, Any]]) -> str:
    """Meringkas output dan data_references sub-agent sebelumnya sebagai konteks berurutan."""
    results_map, refs_list = _extract_context_parts(context)
    if not results_map and not refs_list:
        return ""

    sections: List[str] = []
    for prior_agent, payload in results_map.items():
        if isinstance(payload, dict):
            snippet = str(payload.get("content", "")).strip()
        else:
            snippet = str(payload).strip()
        if snippet:
            sections.append(f"- [{prior_agent}] Ringkasan output:\n{snippet[:1000]}")

    if refs_list:
        ref_lines: List[str] = []
        for ref in refs_list[:8]:
            if not isinstance(ref, dict):
                continue
            agent_tag = ref.get("_agent", "agent")
            table_tag = ref.get("_table", "table")
            fields = [
                f"{k}={v}"
                for k, v in ref.items()
                if not str(k).startswith("_") and v not in (None, "")
            ]
            if fields:
                ref_lines.append(f"  - [{agent_tag}/{table_tag}] {', '.join(fields[:6])}")
        if ref_lines:
            sections.append("- Data referensi SQLite sebelumnya:\n" + "\n".join(ref_lines))

    if not sections:
        return ""
    return "\n\nKonteks dari sub-agent sebelumnya:\n" + "\n\n".join(sections)


def build_relay_query(
    user_message: str,
    context: Optional[Dict[str, Any]] = None,
    prioritize_cjk: bool = False,
) -> str:
    """Menggabungkan pesan user dengan entitas/Hanzi dari hasil & referensi sub-agent sebelumnya."""
    base_msg = (user_message or "").strip()
    results_map, refs_list = _extract_context_parts(context)
    if not results_map and not refs_list:
        return base_msg

    prior_texts: List[str] = []
    priority_keys = (
        "dish_name_zh",
        "dish_zh",
        "dish_name_en",
        "dish_id",
        "product_name_zh",
        "product_zh",
        "product_name_id",
        "product_id",
        "title_native",
        "title_zh",
        "title_en",
        "hanzi",
        "character",
        "mandarin",
        "indonesian",
        "title",
        "name",
    )

    for ref in refs_list:
        if not isinstance(ref, dict):
            continue
        for key in priority_keys:
            val = ref.get(key)
            if val:
                prior_texts.append(str(val))
        for k, v in ref.items():
            if not str(k).startswith("_") and k not in priority_keys and isinstance(v, str) and v.strip():
                if re.search(r"[\u4e00-\u9fff]", v):
                    prior_texts.append(v.strip())

    for payload in results_map.values():
        content_text = (
            str(payload.get("content", "")).strip()
            if isinstance(payload, dict)
            else str(payload).strip()
        )
        if content_text:
            prior_texts.append(content_text)

    if prioritize_cjk:
        ordered_chars: List[str] = []
        seen_chars: set[str] = set()
        for source_text in [base_msg, *prior_texts]:
            for ch in re.findall(r"[\u4e00-\u9fff]", source_text):
                if ch not in seen_chars:
                    seen_chars.add(ch)
                    ordered_chars.append(ch)
                if len(ordered_chars) >= 12:
                    break
            if len(ordered_chars) >= 12:
                break
        if ordered_chars:
            return f"{''.join(ordered_chars)} {base_msg}".strip()
        return base_msg

    relay_terms: List[str] = []
    seen_terms: set[str] = set()
    for text in prior_texts:
        for seq in re.findall(r"[\u4e00-\u9fff]+", text):
            if seq not in seen_terms:
                seen_terms.add(seq)
                relay_terms.append(seq)
            if len(relay_terms) >= 6:
                break
        if len(relay_terms) >= 6:
            break

    if not relay_terms and refs_list:
        for ref in refs_list[:3]:
            if isinstance(ref, dict):
                for key in priority_keys:
                    val = ref.get(key)
                    if val and str(val) not in seen_terms:
                        seen_terms.add(str(val))
                        relay_terms.append(str(val))

    if relay_terms:
        return f"{base_msg} {' '.join(relay_terms[:6])}".strip()
    return base_msg


def _build_history_messages(history: Optional[List[Dict[str, Any]]]) -> List[BaseMessage]:
    """Mengubah maksimal 6 giliran history percakapan menjadi pesan LangChain."""
    if not history:
        return []
    messages: List[BaseMessage] = []
    for item in history[-6:]:
        role = str(item.get("role", "")).lower()
        content = str(item.get("content", "")).strip()
        if not content:
            continue
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    return messages


def _has_valid_data_references(refs: Optional[List[Dict[str, Any]]]) -> bool:
    """Memeriksa apakah daftar referensi memuat minimal 1 baris data nyata atau agregat > 0."""
    if not refs:
        return False
    for item in refs:
        if not isinstance(item, dict):
            continue
        if item.get("_type") == "aggregate":
            if int(item.get("total_count", 0) or 0) > 0:
                return True
        else:
            return True
    return False


_EMPTY_RESPONSE_MARKERS = (
    "belum tersedia",
    "tidak tersedia",
    "tidak ditemukan",
    "data kosong",
    "hasil kosong",
    "count: 0",
    '"count": 0',
)


def _looks_like_empty_data_response(text: str) -> bool:
    """Mendeteksi jika teks jawaban LLM mengklaim data kosong/belum tersedia."""
    low = (text or "").strip().lower()
    if not low:
        return False
    return any(marker in low for marker in _EMPTY_RESPONSE_MARKERS)


def _normalize_fallback_fn_result(
    agent_name: str,
    raw_result: Any,
) -> Tuple[List[Dict[str, Any]], str]:
    """Menormalisasi output `fallback_fn` (list of dicts / dict / JSON str) menjadi records + JSON str."""
    if raw_result is None:
        return [], json.dumps({"count": 0, "records": []}, ensure_ascii=False)

    if isinstance(raw_result, str):
        records = _parse_tool_records(agent_name, raw_result)
        return records, raw_result

    if isinstance(raw_result, dict):
        payload_str = json.dumps(raw_result, ensure_ascii=False)
        records = _parse_tool_records(agent_name, raw_result)
        return records, payload_str

    if isinstance(raw_result, list):
        annotated: List[Dict[str, Any]] = []
        for row in raw_result:
            if isinstance(row, dict):
                enriched = dict(row)
                enriched.setdefault("_agent", agent_name)
                annotated.append(enriched)
        payload_str = json.dumps(
            {"count": len(annotated), "records": annotated},
            ensure_ascii=False,
        )
        return annotated, payload_str

    return [], json.dumps({"count": 0, "records": []}, ensure_ascii=False)


def run_tool_augmented_agent(
    agent_name: str,
    system_prompt: str,
    user_message: str,
    tools: List[BaseTool],
    fallback_tool: Optional[BaseTool] = None,
    fallback_args: Optional[Dict[str, Any]] = None,
    history: Optional[List[Dict[str, Any]]] = None,
    context: Optional[Dict[str, Any]] = None,
    temperature: float = 0.2,
    fallback_fn: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    """Menjalankan sub-agent dengan tool SQLite + sinkronisasi fallback_fn/fallback_tool ke LLM."""
    llm = get_llm(temperature=temperature)
    tool_map = {tool_obj.name: tool_obj for tool_obj in tools}

    prior_context = _format_prior_context(context)
    prompt_text = f"{user_message}{prior_context}"

    messages: List[BaseMessage] = [
        SystemMessage(content=system_prompt),
        *_build_history_messages(history),
        HumanMessage(content=prompt_text),
    ]

    data_references: List[Dict[str, Any]] = []
    used_any_tool = False
    initial_final_text = ""

    try:
        llm_with_tools = llm.bind_tools(tools)
        for _ in range(2):
            ai_msg = invoke_with_retry(llm_with_tools, messages)
            messages.append(ai_msg)

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                initial_final_text = extract_text_content(getattr(ai_msg, "content", ""))
                break

            used_any_tool = True
            for call in tool_calls:
                tool_name = call.get("name", "")
                tool_args = call.get("args", {}) or {}
                call_id = call.get("id") or f"{tool_name}_call"
                tool_fn = tool_map.get(tool_name)

                if tool_fn is None:
                    tool_output = json.dumps(
                        {"error": f"Tool {tool_name} tidak ditemukan.", "count": 0, "records": []},
                        ensure_ascii=False,
                    )
                else:
                    try:
                        raw_res = tool_fn.invoke(tool_args)
                        tool_output = (
                            raw_res
                            if isinstance(raw_res, str)
                            else json.dumps(raw_res, ensure_ascii=False)
                        )
                        data_references = _merge_data_references(
                            data_references, _parse_tool_records(agent_name, tool_output)
                        )
                    except Exception as tool_exc:
                        tool_output = json.dumps(
                            {"error": str(tool_exc), "count": 0, "records": []},
                            ensure_ascii=False,
                        )

                messages.append(ToolMessage(content=tool_output, tool_call_id=call_id))

        has_valid_refs = _has_valid_data_references(data_references)
        if used_any_tool and has_valid_refs and not _looks_like_empty_data_response(initial_final_text):
            last_msg = messages[-1]
            if isinstance(last_msg, ToolMessage):
                final_ai = invoke_with_retry(llm, messages)
                final_text = extract_text_content(getattr(final_ai, "content", ""))
            else:
                final_text = initial_final_text or extract_text_content(
                    getattr(last_msg, "content", "")
                )
            if final_text and not _looks_like_empty_data_response(final_text):
                return {
                    "agent": agent_name,
                    "content": final_text,
                    "data_references": data_references,
                }
            if final_text:
                initial_final_text = final_text
    except (LLMRateLimitError, LLMServiceUnavailableError, LLMConfigurationError):
        raise
    except Exception:
        # Beberapa endpoint lokal/OpenAI-compatible belum mendukung native function calling;
        # lanjutkan ke fallback lookup deterministik di bawah.
        pass

    # Jaminan deterministik terpusat: jalankan fallback_fn (prioritas) atau fallback_tool
    # jika data_references masih kosong atau jawaban awal LLM mengklaim data kosong.
    fallback_records: List[Dict[str, Any]] = []
    fallback_str = json.dumps({"count": 0, "records": []}, ensure_ascii=False)
    fallback_label = "sqlite_fallback"

    if not _has_valid_data_references(data_references):
        if fallback_fn is not None:
            fallback_label = "fallback_fn"
            raw_fb = fallback_fn()
            fallback_records, fallback_str = _normalize_fallback_fn_result(agent_name, raw_fb)
        elif fallback_tool is not None:
            fallback_label = fallback_tool.name
            fallback_output = fallback_tool.invoke(fallback_args or {})
            fallback_str = (
                fallback_output
                if isinstance(fallback_output, str)
                else json.dumps(fallback_output, ensure_ascii=False)
            )
            fallback_records = _parse_tool_records(agent_name, fallback_str)
    else:
        # Sudah ada data_references valid, tetapi teks awal LLM keliru menyebut kosong -> sinkronkan ulang
        fallback_records = list(data_references)
        fallback_str = json.dumps(
            {"count": len(fallback_records), "records": fallback_records},
            ensure_ascii=False,
        )

    fallback_has_data = _has_valid_data_references(fallback_records)
    if fallback_has_data:
        non_empty_existing = [
            ref
            for ref in data_references
            if not (ref.get("_type") == "aggregate" and int(ref.get("total_count", 0) or 0) == 0)
        ]
        data_references = _merge_data_references(non_empty_existing, fallback_records)
    else:
        data_references = _merge_data_references(data_references, fallback_records)
        if used_any_tool and initial_final_text:
            return {
                "agent": agent_name,
                "content": initial_final_text,
                "data_references": data_references,
            }

    # Sintesis ulang maksimal 1x ke LLM agar jawaban teks 100% sinkron dengan data fallback SQLite
    grounded_messages: List[BaseMessage] = [
        SystemMessage(content=system_prompt),
        *_build_history_messages(history),
        HumanMessage(
            content=(
                f"{prompt_text}\n\n"
                f"Hasil query database SQLite ({fallback_label}):\n{fallback_str}\n\n"
                "Jawab pertanyaan pengguna secara akurat HANYA berdasarkan data SQLite di atas. "
                "Sertakan Hanzi, Pinyin bernada, dan arti Bahasa Indonesia."
            )
        ),
    ]
    final_ai = invoke_with_retry(llm, grounded_messages)
    return {
        "agent": agent_name,
        "content": extract_text_content(getattr(final_ai, "content", "")),
        "data_references": data_references,
    }
