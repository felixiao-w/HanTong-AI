"""Single Source of Truth deterministik untuk Chinese Drama & Movie Recommender (Studio + LangGraph)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from langchain_core.tools import tool

from backend.core.domain_utils import (
    StudioQueryResult,
    clean_pipe_tokens,
    format_relaxed_notice,
    load_table_rows,
    normalize_plain,
    parse_float,
    parse_int,
    strip_internal_fields,
)

# Proyeksi kolom eksplisit untuk tabel `dramas` (mencakup penuh skema CSV MDL 2.216 baris & fallback dummy)
DRAMA_COLUMNS: Tuple[str, ...] = (
    "title_en",
    "title_native",
    "title",
    "title_zh",
    "native_title",
    "chinese_title",
    "genres",
    "genre",
    "listed_in",
    "year",
    "release_year",
    "aired_year",
    "rating_mdl",
    "rating_avg",
    "rating",
    "score",
    "douban_rating",
    "imdb_rating",
    "mdl_votes",
    "episodes",
    "num_episodes",
    "episode_count",
    "duration_min",
    "total_runtime_min",
    "duration",
    "runtime",
    "main_cast",
    "tags",
    "synopsis_id",
    "synopsis",
    "description",
    "overview",
    "plot",
    "status",
    "url",
    "country",
    "region",
    "origin",
    "area",
    "content_type",
    "type",
    "format",
    "media_type",
)

# Kolom prioritas untuk output @tool LangChain (membuka penuh kolom EDA bernilai tinggi)
SELECTED_COLUMNS: List[str] = [
    "title_en",
    "title_native",
    "genres",
    "year",
    "rating_mdl",
    "rating_avg",
    "mdl_votes",
    "episodes",
    "duration_min",
    "total_runtime_min",
    "duration",
    "main_cast",
    "tags",
    "synopsis",
    "status",
    "url",
]

_CHINA_REGION_ALIASES = frozenset(
    {"china", "tiongkok", "mainland", "cina", "prc", "mainland china"}
)
_NO_REGION_VALUES = frozenset({"", "all", "semua", "any", "bebas"})

_GENRE_ALIASES: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...]], ...] = (
    (("romantis", "romance", "romantic", "percintaan", "cinta"), ("romantis", "romance", "romantic")),
    (("komedi", "comedy", "lucu", "humour", "humor"), ("komedi", "comedy")),
    (("misteri", "mystery", "detektif", "detective"), ("misteri", "mystery", "suspense")),
    (("fantasi", "fantasy", "xianxia", "xuanhuan", "sihir"), ("fantasi", "fantasy", "xianxia", "supernatural")),
    (("sejarah", "historical", "history", "kolosal", "kerajaan"), ("sejarah", "historical", "history", "costume", "war")),
    (("wuxia", "silat", "persilatan", "martial arts"), ("wuxia", "martial arts", "action")),
    (("healing", "slice of life", "life", "kehidupan", "santai"), ("healing", "slice of life", "life", "youth")),
    (("aksi", "laga", "action"), ("aksi", "laga", "action", "martial arts", "wuxia")),
    (("thriller", "tegang", "kriminal", "crime"), ("thriller", "suspense", "crime", "psychological")),
    (("keluarga", "family"), ("keluarga", "family")),
    (("kampus", "sekolah", "school", "youth", "remaja"), ("kampus", "sekolah", "school", "youth")),
    (("sci-fi", "scifi", "science fiction", "fiksi ilmiah"), ("sci-fi", "scifi", "science fiction")),
    (("horor", "horror", "hantu"), ("horor", "horror")),
    (("politik", "strategi", "political", "hukum", "law"), ("politik", "strategi", "political", "law", "historical")),
    (("olahraga", "sports", "sport"), ("olahraga", "sports")),
    (("medis", "dokter", "medical"), ("medis", "medical")),
    (("kuliner", "makanan", "food"), ("kuliner", "food")),
    (("petualangan", "adventure"), ("petualangan", "adventure")),
    (("musik", "music"), ("musik", "music")),
    (("bisnis", "kantor", "business", "workplace"), ("bisnis", "business")),
    (("drama",), ("drama",)),
    (("melodrama",), ("melodrama",)),
)

_MOOD_TOKEN_EXPANSIONS: Dict[str, Tuple[str, ...]] = {
    "ringan": ("comedy", "youth", "life", "lighthearted", "slice of life", "romantis"),
    "santai": ("life", "comedy", "youth", "healing", "slice of life"),
    "anti": ("comedy", "life", "youth", "healing"),
    "stres": ("comedy", "life", "romance", "youth", "healing"),
    "antistres": ("comedy", "life", "romance", "youth", "healing"),
    "tegang": ("thriller", "suspense", "mystery", "crime", "action"),
    "misteri": ("mystery", "suspense", "crime", "investigation"),
    "romantis": ("romance", "romantis", "love", "sweet"),
    "baper": ("romance", "melodrama", "first love", "secret crush"),
    "kampus": ("youth", "school", "college", "kampus"),
    "healing": ("healing", "life", "warm", "youth", "slice of life"),
    "sejarah": ("historical", "wuxia", "war", "political", "sejarah"),
    "strategi": ("political", "historical", "law", "smart", "strategi"),
    "fantasi": ("fantasy", "xianxia", "supernatural", "fantasi"),
    "lucu": ("comedy", "komedi"),
    "komedi": ("comedy", "komedi"),
    "sedih": ("melodrama", "tragedy", "tearjerker"),
}

_GENERIC_DRAMA_QUERY_WORDS = frozenset(
    {
        "drama", "cdrama", "c-drama", "cmovie", "c-movie", "film", "movie", "serial",
        "tontonan", "nonton", "tiongkok", "china", "mandarin", "rekomendasi",
        "rekomendasikan", "sarankan", "saran", "cari", "carikan", "tampilkan",
        "tolong", "yang", "dan", "atau", "dengan", "untuk", "terbaik", "bagus",
        "rating", "tinggi", "tertinggi", "populer", "terbaru", "baru", "tahun",
        "genre", "judul", "sinopsis", "episode", "durasi", "pemeran", "cast",
    }
)


def _pick_first_val(row: Dict[str, Any], candidates: Sequence[str], default: Any = None) -> Any:
    """Mengambil nilai non-kosong & non-NaN pertama dari kandidat nama kolom secara case-insensitive."""
    lookup = {str(k).lower(): k for k in row.keys()}
    for cand in candidates:
        actual_key = lookup.get(cand.lower())
        if actual_key is None:
            continue
        val = row.get(actual_key)
        if val is None or val == "":
            continue
        if isinstance(val, float) and val != val:
            continue
        return val
    return default


def _expand_genre_terms(genre: str) -> List[str]:
    """Menerjemahkan istilah genre Indonesia/Inggris menjadi daftar padanan pencarian aman."""
    norm = normalize_plain(genre)
    if not norm:
        return []
    terms: List[str] = [norm]
    for triggers, targets in _GENRE_ALIASES:
        if norm in triggers or any(trig == norm or trig in norm.split() for trig in triggers):
            terms.extend(targets)
    return list(dict.fromkeys(t for t in terms if t))


def _tokenize_mood(mood: str) -> List[str]:
    """Memecah teks mood menjadi token kata kunci plus ekspansi bilingual Indonesia -> Inggris."""
    norm = normalize_plain(mood)
    if not norm:
        return []
    raw_tokens = re.findall(r"[a-z0-9\-\u4e00-\u9fff]+", norm)
    expanded: List[str] = []
    seen: set[str] = set()
    for tok in raw_tokens:
        if len(tok) < 3 and not re.search(r"[\u4e00-\u9fff]", tok):
            continue
        if tok not in seen:
            seen.add(tok)
            expanded.append(tok)
        for ext in _MOOD_TOKEN_EXPANSIONS.get(tok, ()):
            if ext not in seen:
                seen.add(ext)
                expanded.append(ext)
    return expanded


def normalize_drama_row(
    row: Dict[str, Any],
    actual_cols: Optional[Sequence[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Menormalisasi baris tabel `dramas` (CSV MDL 2.216 baris maupun fallback dummy) secara deterministik."""
    _ = actual_cols  # dipertahankan untuk kompatibilitas tanda tangan 1 atau 2 argumen
    if not isinstance(row, dict):
        return None

    title_zh = str(
        _pick_first_val(row, ("title_native", "title_zh", "chinese_title", "native_title"), "") or ""
    ).strip()
    title_en = str(
        _pick_first_val(row, ("title_en", "title", "name", "show_title"), "") or ""
    ).strip()
    if not title_en and not title_zh:
        return None
    canonical_title_en = title_en or title_zh

    episodes = parse_int(_pick_first_val(row, ("episodes", "num_episodes", "episode_count")))
    duration_min = parse_int(_pick_first_val(row, ("duration_min",)))
    total_runtime_min = parse_int(_pick_first_val(row, ("total_runtime_min",)))
    if total_runtime_min is None and episodes is not None and episodes > 0 and duration_min is not None and duration_min > 0:
        total_runtime_min = episodes * duration_min

    raw_type = str(
        _pick_first_val(row, ("content_type", "type", "format", "media_type"), "") or ""
    ).strip()
    is_movie = (
        "film" in raw_type.lower()
        or "movie" in raw_type.lower()
        or (not raw_type and episodes is not None and episodes <= 1)
    )
    media_type = raw_type if raw_type else ("Film" if is_movie else "Drama")
    content_type = "Movie" if is_movie else "TV Show"

    duration = str(_pick_first_val(row, ("duration", "runtime"), "") or "").strip()
    if not duration:
        if duration_min is not None and duration_min > 0:
            duration = f"{duration_min} mnt" if is_movie else f"{duration_min} mnt/ep"
        elif total_runtime_min is not None and total_runtime_min > 0:
            duration = f"{total_runtime_min} mnt total"

    raw_genre = str(_pick_first_val(row, ("genres", "genre", "listed_in"), "") or "").strip()
    genre_tokens: List[str] = []
    seen_g: set[str] = set()
    for part in re.split(r"[|,]+", raw_genre):
        cleaned_g = part.strip()
        if cleaned_g and cleaned_g.lower() not in seen_g:
            seen_g.add(cleaned_g.lower())
            genre_tokens.append(cleaned_g)
    genre_str = ", ".join(genre_tokens)

    region = str(
        _pick_first_val(row, ("country", "region", "origin", "area"), "China") or "China"
    ).strip()
    year = parse_int(_pick_first_val(row, ("year", "release_year", "aired_year")))

    rating_mdl_raw = parse_float(_pick_first_val(row, ("rating_mdl",)))
    rating_avg_raw = parse_float(_pick_first_val(row, ("rating_avg",)))
    rating_fallback = parse_float(_pick_first_val(row, ("rating", "score", "douban_rating", "imdb_rating")))
    chosen_rating = (
        rating_mdl_raw
        if rating_mdl_raw is not None
        else (rating_avg_raw if rating_avg_raw is not None else rating_fallback)
    )
    rating = round(chosen_rating, 2) if chosen_rating is not None else None
    rating_mdl = round(rating_mdl_raw, 2) if rating_mdl_raw is not None else rating
    rating_avg = round(rating_avg_raw, 2) if rating_avg_raw is not None else None

    mdl_votes = parse_int(_pick_first_val(row, ("mdl_votes",)), default=0)
    votes_val = max(0, mdl_votes if mdl_votes is not None else 0)

    main_cast = ", ".join(clean_pipe_tokens(_pick_first_val(row, ("main_cast",), ""), sep="|"))
    tags = ", ".join(clean_pipe_tokens(_pick_first_val(row, ("tags",), ""), sep="|"))
    synopsis = str(
        _pick_first_val(row, ("synopsis_id", "synopsis", "description", "overview", "plot"), "") or ""
    ).strip()
    status_val = str(_pick_first_val(row, ("status",), "released") or "released").strip().lower()
    url_val = str(_pick_first_val(row, ("url",), "") or "").strip()

    uid = (
        url_val.lower()
        if url_val
        else f"{canonical_title_en.lower()}|{title_zh}|{year or ''}"
    )

    genre_blob = normalize_plain(genre_str)
    tags_blob = normalize_plain(tags)
    searchable_blob = normalize_plain(
        " ".join(
            part
            for part in (
                canonical_title_en,
                title_zh,
                genre_str,
                tags,
                main_cast,
                synopsis,
                region,
            )
            if part
        )
    )

    return {
        "title": canonical_title_en,
        "title_en": canonical_title_en,
        "title_zh": title_zh,
        "title_native": title_zh,
        "type": media_type,
        "content_type": content_type,
        "genre": genre_str,
        "genres": genre_str,
        "region": region,
        "year": year,
        "rating": rating,
        "rating_mdl": rating_mdl,
        "rating_avg": rating_avg,
        "mdl_votes": votes_val,
        "episodes": episodes,
        "duration_min": duration_min,
        "total_runtime_min": total_runtime_min,
        "duration": duration,
        "main_cast": main_cast,
        "tags": tags,
        "synopsis": synopsis,
        "status": status_val,
        "url": url_val,
        "_uid": uid,
        "_genre_blob": genre_blob,
        "_tags_blob": tags_blob,
        "_blob": searchable_blob,
    }


def _matches_time_budget(item: Dict[str, Any], time_budget: str) -> bool:
    """Memeriksa kecocokan format durasi (`movie`, `short_series`, `marathon`, `any`)."""
    budget = str(time_budget or "any").strip().lower()
    if budget in ("", "any"):
        return True

    t_low = f"{item.get('type', '')} {item.get('content_type', '')}".lower()
    is_movie = "film" in t_low or "movie" in t_low
    ep = item.get("episodes")
    total_rt = item.get("total_runtime_min")

    if budget == "movie":
        return is_movie or (ep is not None and ep <= 1)

    if is_movie:
        return False

    if budget == "short_series":
        if ep is not None:
            return 2 <= ep <= 24
        if total_rt is not None:
            return total_rt <= 1080
        return True

    if budget == "marathon":
        if ep is not None:
            return ep >= 25
        if total_rt is not None:
            return total_rt > 1080
        return True

    return True


def _matches_region(item: Dict[str, Any], region: Optional[str]) -> bool:
    if not region:
        return True
    reg_low = normalize_plain(region)
    if reg_low in _NO_REGION_VALUES:
        return True
    item_reg = normalize_plain(item.get("region") or "")
    item_blob = item.get("_blob") or ""
    if reg_low in _CHINA_REGION_ALIASES:
        return any(alias in item_reg or alias in item_blob for alias in _CHINA_REGION_ALIASES)
    return reg_low in item_reg or reg_low in item_blob


_CANONICAL_GENRE_DISPLAY: Dict[str, str] = {
    "romantis": "Romance",
    "romance": "Romance",
    "romantic": "Romance",
    "percintaan": "Romance",
    "cinta": "Romance",
    "komedi": "Comedy",
    "comedy": "Comedy",
    "lucu": "Comedy",
    "humor": "Comedy",
    "humour": "Comedy",
    "misteri": "Mystery",
    "mystery": "Mystery",
    "detektif": "Mystery",
    "detective": "Mystery",
    "fantasi": "Fantasy",
    "fantasy": "Fantasy",
    "xianxia": "Fantasy",
    "xuanhuan": "Fantasy",
    "sihir": "Fantasy",
    "sejarah": "Historical",
    "historical": "Historical",
    "history": "Historical",
    "kolosal": "Historical",
    "kerajaan": "Historical",
    "wuxia": "Wuxia",
    "silat": "Wuxia",
    "persilatan": "Wuxia",
    "martial arts": "Wuxia",
    "aksi": "Action",
    "laga": "Action",
    "action": "Action",
    "thriller": "Thriller",
    "tegang": "Thriller",
    "kriminal": "Thriller",
    "crime": "Thriller",
    "horor": "Horror",
    "horror": "Horror",
    "hantu": "Horror",
    "sci-fi": "Sci-Fi",
    "scifi": "Sci-Fi",
    "science fiction": "Sci-Fi",
    "fiksi ilmiah": "Sci-Fi",
    "melodrama": "Melodrama",
    "keluarga": "Family",
    "family": "Family",
    "kampus": "Youth",
    "sekolah": "Youth",
    "school": "Youth",
    "youth": "Youth",
    "remaja": "Youth",
    "olahraga": "Sports",
    "sports": "Sports",
    "sport": "Sports",
    "medis": "Medical",
    "dokter": "Medical",
    "medical": "Medical",
    "kuliner": "Food",
    "makanan": "Food",
    "food": "Food",
    "petualangan": "Adventure",
    "adventure": "Adventure",
    "musik": "Music",
    "music": "Music",
    "bisnis": "Business",
    "kantor": "Business",
    "business": "Business",
    "workplace": "Business",
    "healing": "Life",
    "slice of life": "Life",
    "life": "Life",
    "drama": "Drama",
}


def _canonical_genre_label(raw: str) -> str:
    cleaned = str(raw or "").strip()
    if not cleaned:
        return ""
    norm = normalize_plain(cleaned)
    return _CANONICAL_GENRE_DISPLAY.get(norm, cleaned)


def _parse_selected_genres(
    genre: Optional[str] = None,
    genres: Optional[Sequence[str]] = None,
) -> List[str]:
    """Menggabungkan parameter `genre` (string/koma) dan `genres` (list) menjadi daftar unik ter-normalisasi."""
    raw_items: List[str] = []
    if genre:
        raw_items.extend(re.split(r"[,;|/]+", str(genre)))
    if genres:
        for entry in genres:
            if entry is not None:
                raw_items.extend(re.split(r"[,;|/]+", str(entry)))

    result: List[str] = []
    seen: set[str] = set()
    for part in raw_items:
        label = _canonical_genre_label(part)
        if not label:
            continue
        norm = normalize_plain(label)
        if not norm or norm in _NO_REGION_VALUES or norm in seen:
            continue
        seen.add(norm)
        result.append(label)
    return result


def _matches_genre(item: Dict[str, Any], genre: Optional[str]) -> bool:
    if not genre:
        return True
    terms = _expand_genre_terms(genre)
    if not terms:
        return True
    genre_blob = item.get("_genre_blob") or ""
    tags_blob = item.get("_tags_blob") or ""
    return any(term in genre_blob or term in tags_blob for term in terms)


def _matches_selected_genres(
    item: Dict[str, Any],
    selected_genres: Sequence[str],
    *,
    match_mode: str = "all",
) -> bool:
    if not selected_genres:
        return True
    if match_mode == "any":
        return any(_matches_genre(item, g) for g in selected_genres)
    return all(_matches_genre(item, g) for g in selected_genres)


def _passes_avoid_genres(item: Dict[str, Any], avoid_genres: Sequence[str]) -> bool:
    if not avoid_genres:
        return True
    genre_blob = item.get("_genre_blob") or ""
    tags_blob = item.get("_tags_blob") or ""
    for raw_avoid in avoid_genres:
        for term in _expand_genre_terms(str(raw_avoid or "")):
            if term in genre_blob or term in tags_blob:
                return False
    return True


def _extract_query_tokens(query: str, has_structured_filters: bool) -> List[str]:
    norm = normalize_plain(query)
    if not norm:
        return []
    tokens = re.findall(r"[a-z0-9\u4e00-\u9fff]+", norm)
    if not tokens:
        return []
    specific = [
        tok
        for tok in tokens
        if (tok not in _GENERIC_DRAMA_QUERY_WORDS)
        and (len(tok) >= 2 or bool(re.search(r"[\u4e00-\u9fff]", tok)))
    ]
    if not specific and has_structured_filters:
        return []
    return specific or tokens


def _token_matches_blob(tok: str, blob: str) -> bool:
    """Mencocokkan token pencarian langsung atau via ekspansi genre/mood bilingual ke `_blob`."""
    if tok in blob:
        return True
    for ext in _MOOD_TOKEN_EXPANSIONS.get(tok, ()):
        if ext in blob:
            return True
    for triggers, targets in _GENRE_ALIASES:
        if tok in triggers and any(tgt in blob for tgt in targets):
            return True
    return False


def _matches_query(item: Dict[str, Any], query_norm: str, query_tokens: Sequence[str]) -> bool:
    if not query_tokens:
        return True
    blob = item.get("_blob") or ""
    if query_norm and query_norm in blob:
        return True
    if all(_token_matches_blob(tok, blob) for tok in query_tokens):
        return True
    # Izinkan kecocokan parsial bila minimal separuh token (atau 1 token Hanzi) cocok
    cjk_tokens = [tok for tok in query_tokens if re.search(r"[\u4e00-\u9fff]", tok)]
    if cjk_tokens and any(tok in blob for tok in cjk_tokens):
        return True
    hits = sum(1 for tok in query_tokens if _token_matches_blob(tok, blob))
    threshold = max(1, (len(query_tokens) + 1) // 2)
    return hits >= threshold


def _filter_drama_pool(
    pool: Sequence[Dict[str, Any]],
    *,
    query_norm: str,
    query_tokens: Sequence[str],
    genre: Optional[str] = None,
    selected_genres: Optional[Sequence[str]] = None,
    genre_match_mode: str = "all",
    region: Optional[str],
    min_year: Optional[int],
    min_rating: Optional[float],
    min_votes: Optional[int],
    time_budget: str,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in pool:
        if min_votes is not None and (item.get("mdl_votes") or 0) < min_votes:
            continue
        if min_rating is not None and (item.get("rating") is None or item["rating"] < min_rating):
            continue
        if min_year is not None and (item.get("year") is None or item["year"] < min_year):
            continue
        if not _matches_region(item, region):
            continue
        if selected_genres:
            if not _matches_selected_genres(item, selected_genres, match_mode=genre_match_mode):
                continue
        elif not _matches_genre(item, genre):
            continue
        if not _matches_time_budget(item, time_budget):
            continue
        if not _matches_query(item, query_norm, query_tokens):
            continue
        out.append(item)
    return out


def _bayesian_rating(item: Dict[str, Any], prior_mean: float = 7.6, prior_weight: float = 200.0) -> float:
    rating = item.get("rating")
    if rating is None:
        return 0.0
    votes = int(item.get("mdl_votes") or 0)
    if votes <= 0:
        return float(rating)
    return (votes * float(rating) + prior_weight * prior_mean) / (votes + prior_weight)


def query_dramas(
    query: str = "",
    genre: Optional[str] = None,
    genres: Optional[Sequence[str]] = None,
    avoid_genres: Sequence[str] = (),
    region: Optional[str] = None,
    min_year: Optional[int] = None,
    min_rating: Optional[float] = None,
    min_votes: Optional[int] = None,
    time_budget: str = "any",
    mood: str = "",
    include_airing: bool = False,
    relax_filters: bool = True,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
    db_path: Optional[Path] = None,
) -> StudioQueryResult:
    """Mesin query, anti-bias ranking (`mdl_votes`), avoid_genres guard, & stepped relaxation untuk `dramas`."""
    safe_limit = max(1, min(int(limit or 5), 20))
    raw_rows, _ = load_table_rows("dramas", columns=DRAMA_COLUMNS, limit=5000, db_path=db_path)

    normalized_all: List[Dict[str, Any]] = []
    seen_uids: set[str] = set()
    for raw in raw_rows:
        norm_item = normalize_drama_row(raw)
        if norm_item is None:
            continue
        uid = norm_item["_uid"]
        if uid in seen_uids:
            continue
        seen_uids.add(uid)
        normalized_all.append(norm_item)

    avoid_clean = [str(g).strip() for g in (avoid_genres or ()) if str(g or "").strip()]
    selected_genres = _parse_selected_genres(genre, genres)
    active_genres: List[str] = list(selected_genres)
    active_genre_mode = "all"
    active_region_raw = str(region or "").strip()
    active_region = None if normalize_plain(active_region_raw) in _NO_REGION_VALUES else active_region_raw
    active_budget = str(time_budget or "any").strip().lower() or "any"
    if active_budget not in {"movie", "short_series", "marathon", "any"}:
        active_budget = "any"
    active_rating = parse_float(min_rating)
    active_votes = parse_int(min_votes)
    active_year = parse_int(min_year)

    has_structured = any(
        [
            bool(selected_genres),
            active_region is not None,
            active_rating is not None,
            active_votes is not None,
            active_year is not None,
            active_budget != "any",
        ]
    )
    query_norm = normalize_plain(query)
    query_tokens = _extract_query_tokens(query, has_structured_filters=has_structured)
    mood_tokens = _tokenize_mood(mood)

    released_pool = (
        normalized_all
        if include_airing
        else ([item for item in normalized_all if item.get("status") != "airing"] or normalized_all)
    )
    safe_pool = [item for item in released_pool if _passes_avoid_genres(item, avoid_clean)]
    avoid_relaxed = False
    if not safe_pool and avoid_clean:
        safe_pool = released_pool
        avoid_relaxed = True

    def _run_with_pool(pool: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return _filter_drama_pool(
            pool,
            query_norm=query_norm,
            query_tokens=query_tokens,
            genre=None,
            selected_genres=active_genres,
            genre_match_mode=active_genre_mode,
            region=active_region,
            min_year=active_year,
            min_rating=active_rating,
            min_votes=active_votes,
            time_budget=active_budget,
        )

    candidates = _run_with_pool(safe_pool)
    relaxed_steps: List[str] = []

    if not candidates and relax_filters:
        if len(active_genres) > 1 and active_genre_mode == "all":
            active_genre_mode = "any"
            relaxed_steps.append(
                f"kombinasi semua genre ({' & '.join(active_genres)}) menjadi salah satu genre"
            )
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_votes is not None:
            relaxed_steps.append(f"min_votes>={active_votes}")
            active_votes = None
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_rating is not None:
            relaxed_steps.append(f"min_rating>={active_rating}")
            active_rating = None
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_year is not None:
            relaxed_steps.append(f"min_year>={active_year}")
            active_year = None
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_region is not None:
            relaxed_steps.append(f"region='{active_region}'")
            active_region = None
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_genres:
            if len(active_genres) > 1:
                relaxed_steps.append(f"salah satu genre ({', '.join(active_genres)})")
            else:
                relaxed_steps.append(f"genre {active_genres[0]}")
            active_genres = []
            candidates = _run_with_pool(safe_pool)
        if not candidates and active_budget != "any":
            relaxed_steps.append(f"time_budget='{active_budget}'")
            active_budget = "any"
            candidates = _run_with_pool(safe_pool)
        if not candidates and not include_airing and len(normalized_all) > len(released_pool):
            relaxed_steps.append("status='airing'")
            airing_safe = [item for item in normalized_all if _passes_avoid_genres(item, avoid_clean)]
            candidates = _run_with_pool(airing_safe or normalized_all)

    if avoid_relaxed:
        relaxed_steps.append(f"avoid_genres={', '.join(avoid_clean)}")

    hard_kept = [f"avoid_genres={', '.join(avoid_clean)}"] if (avoid_clean and not avoid_relaxed) else []
    relaxed_notice = format_relaxed_notice(relaxed_steps, hard_constraints_kept=hard_kept)

    sort_key_norm = normalize_plain(sort_by) if sort_by else ""
    votes_filtered = min_votes is not None and active_votes is not None

    def _score_item(item: Dict[str, Any]) -> Tuple[Any, ...]:
        rating_val = float(item["rating"]) if item.get("rating") is not None else 0.0
        votes_val = int(item.get("mdl_votes") or 0)
        year_val = int(item.get("year") or 0)
        bayes = round(_bayesian_rating(item), 4)

        if sort_key_norm in ("rating", "rating mdl", "rating_mdl"):
            if votes_filtered:
                return (rating_val, votes_val, year_val)
            return (bayes, rating_val, votes_val, year_val)
        if sort_key_norm in ("votes", "mdl votes", "mdl_votes"):
            return (votes_val, rating_val, year_val)
        if sort_key_norm == "year":
            return (year_val, bayes, votes_val)

        title_low = normalize_plain(item.get("title_en") or "")
        title_zh_low = normalize_plain(item.get("title_zh") or "")
        exact_title_hit = 1 if (query_norm and (query_norm == title_low or query_norm == title_zh_low)) else 0
        blob = item.get("_blob") or ""
        q_hits = sum(1 for tok in query_tokens if tok in blob)
        m_hits = sum(1 for tok in mood_tokens if tok in blob)
        return (exact_title_hit, q_hits, m_hits, bayes, rating_val, votes_val, year_val)

    reverse_order = bool(sort_desc) if sort_key_norm in ("rating", "rating mdl", "rating_mdl", "votes", "mdl votes", "mdl_votes", "year") else True
    ranked = sorted(candidates, key=_score_item, reverse=reverse_order)

    clean_records = [strip_internal_fields(item) for item in ranked[:safe_limit]]
    return {
        "records": clean_records,
        "total_matches": len(ranked),
        "relaxed_steps": relaxed_steps,
        "relaxed_notice": relaxed_notice,
        "meta": {
            "source_row_count": len(normalized_all),
            "released_pool_count": len(released_pool),
            "avoid_genres_applied": avoid_clean,
            "genres": selected_genres,
            "genre_match_mode": active_genre_mode,
        },
    }


@tool
def search_dramas(
    query: str = "",
    genre: Optional[str] = None,
    min_year: Optional[int] = None,
    min_rating: Optional[float] = None,
    min_votes: Optional[int] = None,
    time_budget: str = "any",
    avoid_genres: Optional[List[str]] = None,
    sort_by: Optional[str] = None,
    sort_desc: bool = True,
    limit: int = 5,
) -> str:
    """WAJIB dipakai untuk mencari dan merekomendasikan drama/film Tiongkok dari tabel SQLite `dramas`.

    Parameter:
    - query: judul (Inggris atau Hanzi), nama aktor/aktris (`main_cast`), tag, atau kata kunci. Kosongkan jika hanya memakai filter.
    - genre: genre dalam bahasa Indonesia atau Inggris (mis. "Romance"/"Romantis", "Historical"/"Sejarah", "Fantasy", "Comedy").
    - min_year: tahun rilis minimum.
    - min_rating: rating MyDramaList minimum (skala 0-10).
    - min_votes: jumlah penilai minimum (gunakan `1000` untuk permintaan "terbaik" atau "rating tertinggi").
    - time_budget: format durasi (`"any"`, `"movie"`, `"short_series"` <= 24 ep, `"marathon"` >= 25 ep).
    - avoid_genres: daftar genre yang harus dihindari.
    - sort_by: `"rating"`, `"votes"`, `"year"`, atau kosong untuk relevansi.
    - sort_desc: True = nilai terbesar dulu.
    - limit: jumlah hasil (maks 20).
    """
    has_only_text_query = bool(str(query or "").strip()) and not any(
        [
            genre is not None,
            min_year is not None,
            min_rating is not None,
            min_votes is not None,
            str(time_budget or "any").strip().lower() not in ("", "any"),
        ]
    )
    res = query_dramas(
        query=query,
        genre=genre,
        avoid_genres=avoid_genres or (),
        min_year=min_year,
        min_rating=min_rating,
        min_votes=min_votes,
        time_budget=time_budget,
        relax_filters=not has_only_text_query,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
    )
    projected_records = [
        {col: rec[col] for col in SELECTED_COLUMNS if col in rec}
        for rec in res["records"]
    ]
    return json.dumps(
        {
            "table": "dramas",
            "count": len(projected_records),
            "total_matches": res["total_matches"],
            "selected_columns": SELECTED_COLUMNS,
            "relaxed_steps": res["relaxed_steps"],
            "relaxed_notice": res["relaxed_notice"],
            "records": projected_records,
        },
        ensure_ascii=False,
    )


@tool
def get_drama_stats(
    genre: Optional[str] = None,
    min_year: Optional[int] = None,
    group_by: str = "year",
    include_airing: bool = False,
) -> str:
    """HANYA dipakai jika pengguna menanyakan jumlah drama/film, rata-rata rating MyDramaList,
    atau distribusi per tahun/genre/status di tabel `dramas` (`group_by`: "year", "genre", "status", "content_type").
    """
    raw_rows, actual_cols = load_table_rows("dramas", columns=DRAMA_COLUMNS, limit=5000)
    normalized: List[Dict[str, Any]] = []
    seen_uids: set[str] = set()
    for raw in raw_rows:
        item = normalize_drama_row(raw)
        if item is None or item["_uid"] in seen_uids:
            continue
        seen_uids.add(item["_uid"])
        if not include_airing and item.get("status") == "airing":
            continue
        if genre and not _matches_genre(item, genre):
            continue
        if min_year is not None and (item.get("year") is None or item["year"] < min_year):
            continue
        normalized.append(item)

    ratings = [float(item["rating"]) for item in normalized if item.get("rating") is not None]
    numeric_stats: Optional[Dict[str, Any]] = (
        {
            "column": "rating_mdl",
            "count": len(ratings),
            "min": round(min(ratings), 2),
            "max": round(max(ratings), 2),
            "avg": round(sum(ratings) / len(ratings), 2),
        }
        if ratings
        else None
    )

    grp_key = normalize_plain(group_by or "year")
    buckets: Dict[str, List[Optional[float]]] = {}
    resolved_group_col = "year"

    if grp_key in ("genre", "genres"):
        resolved_group_col = "genre"
        for item in normalized:
            for g in clean_pipe_tokens(item.get("genres"), sep=","):
                buckets.setdefault(g, []).append(item.get("rating"))
    elif grp_key == "status":
        resolved_group_col = "status"
        for item in normalized:
            buckets.setdefault(str(item.get("status") or "unknown"), []).append(item.get("rating"))
    elif grp_key in ("content_type", "type"):
        resolved_group_col = "content_type"
        for item in normalized:
            buckets.setdefault(str(item.get("content_type") or "TV Show"), []).append(item.get("rating"))
    else:
        resolved_group_col = "year"
        for item in normalized:
            yr_label = str(item["year"]) if item.get("year") is not None else "(kosong)"
            buckets.setdefault(yr_label, []).append(item.get("rating"))

    groups: List[Dict[str, Any]] = []
    for val_label, grp_ratings in buckets.items():
        valid_r = [float(r) for r in grp_ratings if r is not None]
        entry: Dict[str, Any] = {"value": val_label, "count": len(grp_ratings)}
        if valid_r:
            entry["min"] = round(min(valid_r), 2)
            entry["max"] = round(max(valid_r), 2)
            entry["avg"] = round(sum(valid_r) / len(valid_r), 2)
        groups.append(entry)

    groups.sort(key=lambda g: (-g["count"], str(g["value"])))

    return json.dumps(
        {
            "table": "dramas",
            "aggregate": {
                "table": "dramas",
                "total_count": len(normalized),
                "filters_applied": {
                    k: v
                    for k, v in {
                        "status": None if include_airing else "released",
                        "genre": genre,
                        "min_year": min_year,
                    }.items()
                    if v is not None
                },
                "available_columns": sorted(actual_cols),
                "group_by_column": resolved_group_col,
                "groups": groups[:50],
                "numeric_stats": numeric_stats,
            },
        },
        ensure_ascii=False,
    )
