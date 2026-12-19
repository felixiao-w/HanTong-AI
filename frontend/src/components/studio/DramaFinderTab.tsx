"use client";

import { motion } from "framer-motion";
import { Check, ExternalLink, Sparkles, X } from "lucide-react";
import { FormEvent, useEffect, useRef, useState } from "react";
import { FilmIcon, StarIcon } from "@/components/Icons";
import {
  containsCjk,
  extractCjkOnly,
  FormattedAiText,
  InspectHanziButton,
  RelaxedNoticeBanner,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  recommendDramasStudio,
  type DramaItem,
  type DramaRecommendRequest,
  type DramaRecommendResponse,
  type DramaTimeBudget,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";

interface DramaFinderTabProps {
  onUnauthorized: () => void;
  onInspectHanzi?: (chars: string) => void;
}

const TIME_BUDGET_OPTIONS: { value: DramaTimeBudget; label: string }[] = [
  { value: "any", label: "Waktu: Bebas" },
  { value: "movie", label: "Film (< 2 Jam)" },
  { value: "short_series", label: "Mini-Series" },
  { value: "marathon", label: "Maraton Panjang" },
];

const MOOD_PRESETS = [
  "Ringan anti-stres",
  "Misteri tegang",
  "Romantis kampus",
  "Healing santai",
  "Strategi sejarah",
];

const SELECT_GENRE_OPTIONS = [
  { value: "Romance", label: "Romantis", group: "romance" },
  { value: "Comedy", label: "Komedi", group: "comedy" },
  { value: "Historical", label: "Sejarah", group: "historical" },
  { value: "Wuxia", label: "Wuxia", group: "wuxia" },
  { value: "Fantasy", label: "Fantasi", group: "fantasy" },
  { value: "Thriller", label: "Thriller", group: "thriller" },
  { value: "Mystery", label: "Misteri", group: "mystery" },
  { value: "Action", label: "Aksi", group: "action" },
  { value: "Youth", label: "Youth / Kampus", group: "youth" },
  { value: "Family", label: "Keluarga", group: "family" },
  { value: "Sci-Fi", label: "Sci-Fi", group: "scifi" },
  { value: "Melodrama", label: "Melodrama", group: "melodrama" },
  { value: "Horror", label: "Horor", group: "horror" },
];

const REGION_OPTIONS = [
  { value: "", label: "Wilayah: Semua" },
  { value: "China", label: "China" },
  { value: "Taiwan", label: "Taiwan" },
  { value: "Hong Kong", label: "Hong Kong" },
];

const MIN_RATING_OPTIONS = [
  { value: "", label: "Rating: Semua" },
  { value: "8.0", label: "Minimal 8.0+" },
  { value: "8.5", label: "Minimal 8.5+" },
  { value: "9.0", label: "Minimal 9.0+" },
];

const MIN_VOTES_OPTIONS = [
  { value: "", label: "Kredibilitas: Semua Judul" },
  { value: "500", label: "Populer (≥ 500 voter)" },
  { value: "1000", label: "Teruji (≥ 1.000 voter)" },
];

const AVOID_GENRE_OPTIONS = [
  { value: "Romance", label: "Romantis", group: "romance" },
  { value: "Horror", label: "Horor", group: "horror" },
  { value: "Thriller", label: "Thriller", group: "thriller" },
  { value: "Historical", label: "Sejarah", group: "historical" },
  { value: "Fantasy", label: "Fantasi", group: "fantasy" },
  { value: "Comedy", label: "Komedi", group: "comedy" },
  { value: "Melodrama", label: "Melodrama", group: "melodrama" },
  { value: "Action", label: "Aksi", group: "action" },
];

const GENRE_GROUP_MAP: Record<string, string> = {
  romantis: "romance",
  romance: "romance",
  romantic: "romance",
  percintaan: "romance",
  cinta: "romance",
  komedi: "comedy",
  comedy: "comedy",
  lucu: "comedy",
  fantasi: "fantasy",
  fantasy: "fantasy",
  xianxia: "fantasy",
  xuanhuan: "fantasy",
  sejarah: "historical",
  historical: "historical",
  history: "historical",
  kolosal: "historical",
  horor: "horror",
  horror: "horror",
  thriller: "thriller",
  tegang: "thriller",
  kriminal: "thriller",
  crime: "thriller",
  aksi: "action",
  action: "action",
  laga: "action",
  wuxia: "wuxia",
  silat: "wuxia",
  persilatan: "wuxia",
  misteri: "mystery",
  mystery: "mystery",
  youth: "youth",
  kampus: "youth",
  sekolah: "youth",
  school: "youth",
  remaja: "youth",
  family: "family",
  keluarga: "family",
  healing: "healing",
  "slice of life": "healing",
  "sci-fi": "scifi",
  scifi: "scifi",
  "science fiction": "scifi",
  melodrama: "melodrama",
};

function genreGroupKey(raw: string): string {
  const norm = (raw || "").trim().toLowerCase();
  return GENRE_GROUP_MAP[norm] ?? norm;
}

function normalizeRestoredSelectedGenres(
  rawGenres: unknown,
  rawGenre: unknown
): string[] {
  const rawList: string[] = [];
  if (Array.isArray(rawGenres) && rawGenres.length > 0) {
    for (const entry of rawGenres) {
      if (typeof entry === "string") {
        rawList.push(...entry.split(/[,;|/]+/));
      }
    }
  } else if (typeof rawGenre === "string" && rawGenre.trim()) {
    rawList.push(...rawGenre.split(/[,;|/]+/));
  }

  const seen = new Set<string>();
  const result: string[] = [];
  for (const entry of rawList) {
    const trimmed = entry.trim();
    if (!trimmed) {
      continue;
    }
    const grp = genreGroupKey(trimmed);
    const optMatch = SELECT_GENRE_OPTIONS.find(
      (opt) => opt.group === grp || opt.value.toLowerCase() === trimmed.toLowerCase()
    );
    const canonical = optMatch ? optMatch.value : trimmed;
    const dedupKey = canonical.toLowerCase();
    if (!seen.has(dedupKey)) {
      seen.add(dedupKey);
      result.push(canonical);
    }
  }
  return result;
}

function normalizeRestoredAvoidGenres(raw: unknown): string[] {
  if (!Array.isArray(raw)) {
    return [];
  }
  const seen = new Set<string>();
  const result: string[] = [];
  for (const entry of raw) {
    const str = typeof entry === "string" ? entry.trim() : "";
    if (!str) {
      continue;
    }
    const grp = genreGroupKey(str);
    const optMatch = AVOID_GENRE_OPTIONS.find(
      (opt) => opt.group === grp || opt.value.toLowerCase() === str.toLowerCase()
    );
    const canonical = optMatch ? optMatch.value : str;
    const dedupKey = canonical.toLowerCase();
    if (!seen.has(dedupKey)) {
      seen.add(dedupKey);
      result.push(canonical);
    }
  }
  return result;
}

function normalizeRestoredMinVotes(raw: unknown): string {
  if (raw === null || raw === undefined || raw === "") {
    return "";
  }
  const num = Number(raw);
  if (!Number.isFinite(num) || num <= 0) {
    return "";
  }
  const intVal = Math.floor(num);
  if (intVal >= 1000) {
    return "1000";
  }
  if (intVal >= 500) {
    return "500";
  }
  return "";
}

function parseListField(
  raw: string | string[] | null | undefined,
  maxItems?: number
): string[] {
  const rawItems = Array.isArray(raw)
    ? raw
    : typeof raw === "string"
    ? raw.split(/[|,]+/)
    : [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const entry of rawItems) {
    const trimmed = typeof entry === "string" ? entry.trim() : "";
    if (!trimmed) {
      continue;
    }
    const key = trimmed.toLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    result.push(trimmed);
    if (maxItems && result.length >= maxItems) {
      break;
    }
  }
  return result;
}

function buildRuntimeMetaParts(item: DramaItem): string[] {
  const rawType = (item.type || item.content_type || "").trim();
  const typeLabel =
    rawType.toLowerCase() === "movie"
      ? "Film"
      : rawType.toLowerCase() === "tv show"
      ? "Serial"
      : rawType || null;
  const isMovie = Boolean(
    (item.episodes !== null && item.episodes !== undefined && item.episodes <= 1) ||
      (typeLabel && typeLabel.toLowerCase() === "film")
  );

  const durationText =
    item.duration_min != null && item.duration_min > 0
      ? isMovie
        ? `${item.duration_min} mnt`
        : `${item.duration_min} mnt/ep`
      : item.duration || null;

  const totalHoursText =
    item.total_runtime_min != null &&
    item.total_runtime_min >= 60 &&
    (item.episodes ?? 0) > 1
      ? `~${Math.round(item.total_runtime_min / 60)} jam`
      : null;

  return [
    item.year ? String(item.year) : null,
    typeLabel,
    item.region || null,
    item.episodes && item.episodes > 0 ? `${item.episodes} ep` : null,
    durationText,
    totalHoursText,
  ].filter((part): part is string => Boolean(part));
}

function getSafeExternalUrl(raw?: string | null): string | null {
  const trimmed = (raw || "").trim();
  if (!trimmed || !/^https?:\/\//i.test(trimmed)) {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
  } catch {
    return null;
  }
  return null;
}

export function DramaFinderTab({
  onUnauthorized,
  onInspectHanzi,
}: DramaFinderTabProps) {
  const [timeBudget, setTimeBudget] = useState<DramaTimeBudget>("any");
  const [mood, setMood] = useState<string>("Ringan anti-stres");
  const [selectedGenres, setSelectedGenres] = useState<string[]>([]);
  const [region, setRegion] = useState<string>("");
  const [minRating, setMinRating] = useState<string>("");
  const [minVotes, setMinVotes] = useState<string>("");
  const [avoidGenres, setAvoidGenres] = useState<string[]>([]);

  const [result, setResult] = useState<DramaRecommendResponse | null>(null);
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const successTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  function handleToggleSelectedGenre(targetValue: string) {
    const targetGroup = genreGroupKey(targetValue);
    setSelectedGenres((prev) => {
      const exists = prev.some(
        (item) => genreGroupKey(item) === targetGroup
      );
      if (exists) {
        return prev.filter((item) => genreGroupKey(item) !== targetGroup);
      }
      setAvoidGenres((avoidPrev) =>
        avoidPrev.filter((item) => genreGroupKey(item) !== targetGroup)
      );
      return [...prev, targetValue];
    });
  }

  function handleToggleAvoidGenre(targetValue: string) {
    const targetGroup = genreGroupKey(targetValue);
    setAvoidGenres((prev) => {
      const exists = prev.some(
        (item) => item.toLowerCase() === targetValue.toLowerCase()
      );
      if (exists) {
        return prev.filter(
          (item) => item.toLowerCase() !== targetValue.toLowerCase()
        );
      }
      setSelectedGenres((selPrev) =>
        selPrev.filter((item) => genreGroupKey(item) !== targetGroup)
      );
      return [...prev, targetValue];
    });
  }

  async function runRecommend(overrideMood?: string) {
    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);
    setErrorMsg("");
    setIsLoading(true);
    try {
      const selectedGroups = new Set(selectedGenres.map((g) => genreGroupKey(g)));
      const effectiveAvoid = avoidGenres.filter(
        (item) => !selectedGroups.has(genreGroupKey(item))
      );
      const res = await recommendDramasStudio({
        time_budget: timeBudget,
        mood: (overrideMood ?? mood).trim(),
        genre: selectedGenres.length === 1 ? selectedGenres[0] : null,
        genres: selectedGenres.length > 0 ? selectedGenres : undefined,
        avoid_genres: effectiveAvoid.length > 0 ? effectiveAvoid : undefined,
        region: region || null,
        min_rating: minRating ? Number(minRating) : null,
        min_votes: minVotes ? Number(minVotes) : null,
      });
      setResult(res);
      setHistoryRefreshKey((k) => k + 1);
      setJustSucceeded(true);
      successTimerRef.current = window.setTimeout(() => {
        setJustSucceeded(false);
        successTimerRef.current = null;
      }, 1200);
    } catch (err) {
      setJustSucceeded(false);
      if (err instanceof ApiError) {
        if (err.status === 401) {
          onUnauthorized();
          return;
        }
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Gagal mencari rekomendasi tontonan.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runRecommend();
  }

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<
      DramaRecommendRequest,
      DramaRecommendResponse
    >
  ) {
    const req = detail.request || {};
    if (
      req.time_budget === "movie" ||
      req.time_budget === "short_series" ||
      req.time_budget === "marathon" ||
      req.time_budget === "any"
    ) {
      setTimeBudget(req.time_budget);
    }
    setMood(typeof req.mood === "string" ? req.mood : "");
    setSelectedGenres(normalizeRestoredSelectedGenres(req.genres, req.genre));
    setRegion(typeof req.region === "string" ? req.region : "");
    setMinRating(
      req.min_rating != null && Number.isFinite(Number(req.min_rating))
        ? Number(req.min_rating).toFixed(1)
        : ""
    );
    setAvoidGenres(normalizeRestoredAvoidGenres(req.avoid_genres));
    setMinVotes(normalizeRestoredMinVotes(req.min_votes));
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Pencarian Mood & Filter */}
      <div className="hsk-glass-liquid p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="relative z-10 space-y-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="studio-search-shell hsk-clear-select h-11 flex-1 gap-3 px-3.5">
              <FilmIcon className="h-5 w-5 shrink-0 text-[var(--text-muted)]" />
              <input
                type="text"
                value={mood}
                onChange={(e) => setMood(e.target.value)}
                placeholder="Ceritakan mood saat ini: ringan anti-stres, misteri tegang..."
                className="h-full w-full bg-transparent text-[15px] text-[var(--text-primary)] outline-none placeholder:text-[var(--text-muted)]"
              />
            </div>

            <StatefulActionButton
              type="submit"
              variant="primary"
              size="lg"
              isLoading={isLoading}
              isSuccess={justSucceeded}
              loadingText="Mencocokkan..."
              successText="Selesai"
              icon={<Sparkles className="h-4 w-4" />}
              className="shrink-0"
            >
              Cocokkan
            </StatefulActionButton>
          </div>

          {/* Preset Mood Cepat */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              Mood:
            </span>
            {MOOD_PRESETS.map((preset) => {
              const active = mood === preset;
              return (
                <button
                  key={preset}
                  type="button"
                  data-selected={active ? "true" : undefined}
                  onClick={() => setMood(preset)}
                  style={active ? { color: "rgb(var(--mod-rgb))" } : undefined}
                  className="hsk-clear-tile inline-flex h-8 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                >
                  {preset}
                </button>
              );
            })}
          </div>

          {/* 4 Filter Dropdown Terstruktur */}
          <div className="grid grid-cols-1 gap-3 border-t border-[var(--border-soft)] pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <select
              aria-label="Waktu Luang"
              value={timeBudget}
              onChange={(e) =>
                setTimeBudget(e.target.value as DramaTimeBudget)
              }
              className="studio-select hsk-clear-select h-11 w-full"
            >
              {TIME_BUDGET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              aria-label="Wilayah"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              className="studio-select hsk-clear-select h-11 w-full"
            >
              {REGION_OPTIONS.map((r) => (
                <option key={r.label} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>

            <select
              aria-label="Rating Minimal"
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              className="studio-select hsk-clear-select h-11 w-full"
            >
              {MIN_RATING_OPTIONS.map((opt) => (
                <option key={opt.label} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              aria-label="Kredibilitas Rating"
              value={minVotes}
              onChange={(e) => setMinVotes(e.target.value)}
              className="studio-select hsk-clear-select h-11 w-full"
            >
              {MIN_VOTES_OPTIONS.map((opt) => (
                <option key={opt.value || "all"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Chip Multi-Select Pilih Genre */}
          <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border-soft)] pt-4">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              Pilih genre:
            </span>
            {SELECT_GENRE_OPTIONS.map((opt) => {
              const active = selectedGenres.some(
                (item) => genreGroupKey(item) === opt.group
              );
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  data-selected={active ? "true" : undefined}
                  onClick={() => handleToggleSelectedGenre(opt.value)}
                  style={
                    active
                      ? {
                          borderColor: "rgba(var(--mod-rgb), 0.7)",
                          color: "rgb(var(--mod-rgb))",
                        }
                      : undefined
                  }
                  className="hsk-clear-tile inline-flex h-9 items-center gap-1.5 rounded-xl px-3 text-xs font-medium text-[var(--text-secondary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                >
                  {active && (
                    <Check aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                  )}
                  <span className={active ? "font-semibold" : undefined}>
                    {opt.label}
                  </span>
                </button>
              );
            })}
            {selectedGenres.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedGenres([])}
                className="hsk-clear-tile inline-flex h-9 items-center rounded-xl px-3 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
              >
                Reset
              </button>
            )}
          </div>

          {/* Chip Multi-Select Hindari Genre */}
          <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border-soft)] pt-4">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              Hindari genre:
            </span>
            {AVOID_GENRE_OPTIONS.map((opt) => {
              const active = avoidGenres.some(
                (item) => item.toLowerCase() === opt.value.toLowerCase()
              );
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  data-selected={active ? "true" : undefined}
                  onClick={() => handleToggleAvoidGenre(opt.value)}
                  style={active ? { color: "rgb(var(--mod-rgb))" } : undefined}
                  className="hsk-clear-tile inline-flex h-8 items-center gap-1 rounded-lg px-2.5 text-xs font-medium text-[var(--text-secondary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                >
                  {active && <X aria-hidden="true" className="h-3 w-3 shrink-0" />}
                  <span>{opt.label}</span>
                </button>
              );
            })}
            {avoidGenres.length > 0 && (
              <button
                type="button"
                onClick={() => setAvoidGenres([])}
                className="hsk-clear-tile inline-flex h-8 items-center rounded-lg px-2.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
              >
                Reset
              </button>
            )}
          </div>
        </form>
      </div>

      <StudioHistoryBar<DramaRecommendRequest, DramaRecommendResponse>
        module="drama"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard
          variant="grid-3"
          title="Mengurasi Top 3 judul terbaik sesuai mood & waktu Anda..."
        />
      )}

      {/* Hasil Kurasi Top 3 (Nol Kuis, Nol Pinyin) */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Ringkasan Rekomendasi */}
          <motion.div variants={resultUnfoldVariants}>
            <div className="hsk-glass-liquid hsk-glass-liquid-accent p-6">
              <div className="relative z-10">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">
                  Ringkasan Rekomendasi
                </h3>
                <FormattedAiText
                  text={result.ai_vibe_check}
                  className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]"
                />
              </div>
            </div>
          </motion.div>

          {result.items.length === 0 ? (
            <StudioEmptyState message="Belum ada tontonan yang cocok dengan kriteria saat ini." />
          ) : (
            <motion.div
              variants={resultUnfoldVariants}
              className="hsk-glass-liquid p-6 lg:p-7"
            >
              <div className="relative z-10 space-y-5">
                <div className="flex items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
                  <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                    Top{" "}
                    <span className="font-mono-nums tabular-nums">
                      {result.items.length}
                    </span>{" "}
                    Kurasi Tontonan
                  </h3>
                </div>

                <div
                  className={`grid gap-4 ${
                    result.items.length === 1
                      ? "md:grid-cols-1"
                      : result.items.length === 2
                      ? "md:grid-cols-2"
                      : "md:grid-cols-2 lg:grid-cols-3"
                  }`}
                >
                  {result.items.map((item, idx) => {
                    const genreTags = parseListField(item.genre);
                    const castList = parseListField(item.main_cast, 4);
                    const topicTags = parseListField(item.tags, 3);
                    const runtimeParts = buildRuntimeMetaParts(item);
                    const votesCount =
                      typeof item.mdl_votes === "number" &&
                      Number.isFinite(item.mdl_votes) &&
                      item.mdl_votes > 0
                        ? item.mdl_votes
                        : 0;
                    const showAvgRating =
                      item.rating_avg != null &&
                      item.rating != null &&
                      Math.abs(item.rating_avg - item.rating) > 0.1;
                    const detailUrl = getSafeExternalUrl(item.url);
                    const cjkTitle = extractCjkOnly(item.title_zh || "");

                    return (
                      <motion.article
                        key={`${item.title}-${idx}`}
                        variants={resultUnfoldVariants}
                        tabIndex={0}
                        className="hsk-clear-tile flex h-full flex-col justify-between gap-4 rounded-2xl p-5 focus-visible:outline-none lg:p-6"
                      >
                        <div>
                          <div className="mb-4 flex items-start justify-between gap-2">
                            <span
                              style={{ color: "rgb(var(--mod-rgb))" }}
                              className="font-mono-nums tabular-nums text-sm font-bold"
                            >
                              0{idx + 1}
                            </span>

                            <div className="flex flex-col items-end gap-1">
                              {item.rating !== null && (
                                <span className="hsk-clear-tile font-mono-nums tabular-nums inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-bold text-[var(--warn-text)]">
                                  <StarIcon className="h-3.5 w-3.5 shrink-0" />
                                  <span>{item.rating.toFixed(1)}</span>
                                  {votesCount > 0 && (
                                    <span className="font-medium text-[var(--text-secondary)]">
                                      &middot;{" "}
                                      {votesCount.toLocaleString("id-ID")} voter
                                    </span>
                                  )}
                                </span>
                              )}
                              {showAvgRating && item.rating_avg != null && (
                                <span className="font-mono-nums text-[11px] text-[var(--text-muted)]">
                                  Rata-rata {item.rating_avg.toFixed(1)}
                                </span>
                              )}
                            </div>
                          </div>

                          <h4 className="text-lg font-bold leading-snug text-[var(--text-primary)] lg:text-xl">
                            {item.title}
                          </h4>
                          {item.title_zh && item.title_zh !== item.title && (
                            <p className="font-hanzi-display mt-1 text-base text-[var(--text-muted)]">
                              {item.title_zh}
                            </p>
                          )}

                          {runtimeParts.length > 0 && (
                            <p className="font-mono-nums mt-3 text-xs font-medium text-[var(--text-secondary)] sm:text-sm">
                              {runtimeParts.join(" · ")}
                            </p>
                          )}

                          {genreTags.length > 0 && (
                            <div className="mt-3 flex flex-wrap gap-1.5">
                              {genreTags.map((tag) => (
                                <span
                                  key={tag}
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="hsk-clear-tile inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold"
                                >
                                  {tag}
                                </span>
                              ))}
                            </div>
                          )}

                          <p className="mt-4 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {item.synopsis || "Sinopsis tidak tersedia."}
                          </p>

                          {castList.length > 0 && (
                            <div className="mt-3.5 rounded-xl border border-[var(--border-soft)] px-3 py-2 text-xs leading-relaxed">
                              <span className="font-semibold text-[var(--text-primary)]">
                                Pemeran Utama:{" "}
                              </span>
                              <span className="text-[var(--text-secondary)]">
                                {castList.join(", ")}
                              </span>
                            </div>
                          )}

                          {topicTags.length > 0 && (
                            <div className="mt-3 flex flex-wrap gap-1.5">
                              {topicTags.map((tag) => (
                                <span
                                  key={tag}
                                  className="hsk-clear-tile inline-flex items-center rounded-lg px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]"
                                >
                                  {tag}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        {(detailUrl ||
                          (onInspectHanzi && containsCjk(cjkTitle))) && (
                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-soft)] pt-3">
                            {onInspectHanzi && containsCjk(cjkTitle) ? (
                              <InspectHanziButton
                                label="Bedah Hanzi"
                                compact
                                onClick={() => onInspectHanzi(cjkTitle)}
                              />
                            ) : (
                              <span />
                            )}

                            {detailUrl && (
                              <a
                                href={detailUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--border-soft)] px-2.5 text-xs font-semibold transition-colors hover:border-[rgba(var(--mod-rgb),0.45)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                              >
                                <span>Detail</span>
                                <ExternalLink
                                  aria-hidden="true"
                                  className="h-3 w-3 shrink-0"
                                />
                              </a>
                            )}
                          </div>
                        )}
                      </motion.article>
                    );
                  })}
                </div>
              </div>
            </motion.div>
          )}
        </motion.div>
      )}
    </div>
  );
}
