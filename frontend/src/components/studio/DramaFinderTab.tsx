"use client";

import { motion } from "framer-motion";
import { Sparkles } from "lucide-react";
import { FormEvent, useEffect, useRef, useState } from "react";
import { FilmIcon, StarIcon } from "@/components/Icons";
import {
  RelaxedNoticeBanner,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioPresetStrip,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  recommendDramasStudio,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type {
  DramaRecommendRequest,
  DramaRecommendResponse,
  DramaTimeBudget,
} from "@/types/api";

interface DramaFinderTabProps {
  onUnauthorized: () => void;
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

const GENRE_OPTIONS = [
  "Romantis",
  "Misteri",
  "Komedi",
  "Healing",
  "Fantasi",
  "Sejarah",
  "Sci-Fi",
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

export function DramaFinderTab({ onUnauthorized }: DramaFinderTabProps) {
  const [timeBudget, setTimeBudget] = useState<DramaTimeBudget>("any");
  const [mood, setMood] = useState<string>("Ringan anti-stres");
  const [genre, setGenre] = useState<string>("");
  const [region, setRegion] = useState<string>("");
  const [minRating, setMinRating] = useState<string>("");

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

  async function runRecommend(overrideMood?: string) {
    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);
    setErrorMsg("");
    setIsLoading(true);
    try {
      const res = await recommendDramasStudio({
        time_budget: timeBudget,
        mood: (overrideMood ?? mood).trim(),
        genre: genre || null,
        region: region || null,
        min_rating: minRating ? Number(minRating) : null,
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
    setGenre(typeof req.genre === "string" ? req.genre : "");
    setRegion(typeof req.region === "string" ? req.region : "");
    setMinRating(
      req.min_rating != null && Number.isFinite(Number(req.min_rating))
        ? Number(req.min_rating).toFixed(1)
        : ""
    );
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Pencarian Mood & Filter */}
      <div className="studio-sheet p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="studio-search-shell flex-1 gap-3 px-3.5">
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

          {/* Preset Mood + 4 Inline Dropdowns */}
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border-soft)] pt-4">
            <StudioPresetStrip
              label="Mood"
              activeValue={mood}
              items={MOOD_PRESETS.map((preset) => ({
                label: preset,
                value: preset,
                onClick: () => setMood(preset),
              }))}
            />

            <div className="flex flex-wrap items-center gap-2.5">
              <select
                aria-label="Waktu Luang"
                value={timeBudget}
                onChange={(e) =>
                  setTimeBudget(e.target.value as DramaTimeBudget)
                }
                className="studio-select h-11"
              >
                {TIME_BUDGET_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>

              <select
                aria-label="Genre"
                value={genre}
                onChange={(e) => setGenre(e.target.value)}
                className="studio-select h-11"
              >
                <option value="">Genre: Semua</option>
                {GENRE_OPTIONS.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>

              <select
                aria-label="Wilayah"
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="studio-select h-11"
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
                className="studio-select h-11"
              >
                {MIN_RATING_OPTIONS.map((opt) => (
                  <option key={opt.label} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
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

          {/* Kecocokan Mood */}
          <motion.div variants={resultUnfoldVariants}>
            <div className="studio-pastel-card p-6">
              <h3 className="text-base font-semibold text-[var(--text-primary)]">
                Kecocokan Mood
              </h3>
              <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-[var(--text-secondary)] lg:text-[15px]">
                {result.ai_vibe_check}
              </p>
            </div>
          </motion.div>

          <div className="flex items-center justify-between gap-3">
            <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
              Top{" "}
              <span className="font-mono-nums tabular-nums">
                {result.items.length}
              </span>{" "}
              Kurasi Tontonan
            </h3>
          </div>

          {result.items.length === 0 ? (
            <StudioEmptyState message="Belum ada tontonan yang cocok dengan kriteria saat ini." />
          ) : (
            <motion.div
              variants={resultContainerVariants}
              className={`grid gap-4 ${
                result.items.length === 1
                  ? "md:grid-cols-1"
                  : result.items.length === 2
                  ? "md:grid-cols-2"
                  : "md:grid-cols-2 lg:grid-cols-3"
              }`}
            >
              {result.items.map((item, idx) => {
                const genreTags = (item.genre || "")
                  .split(/[,/·]/)
                  .map((g) => g.trim())
                  .filter(Boolean);
                return (
                  <motion.article
                    key={`${item.title}-${idx}`}
                    variants={resultUnfoldVariants}
                    tabIndex={0}
                    className="studio-interactive-card flex h-full flex-col justify-between p-6 focus-visible:outline-none"
                  >
                    <div>
                      <div className="mb-4 flex items-center justify-between gap-2">
                        <span
                          style={{ color: "rgb(var(--mod-rgb))" }}
                          className="font-mono-nums tabular-nums text-sm font-bold"
                        >
                          0{idx + 1}
                        </span>
                        {item.rating !== null && (
                          <span className="font-mono-nums tabular-nums inline-flex items-center gap-1.5 rounded-full border border-[var(--warn-border)] bg-[var(--warn-bg)] px-2.5 py-0.5 text-xs font-bold text-[var(--warn-text)]">
                            <StarIcon className="h-3.5 w-3.5" />
                            <span>{item.rating.toFixed(1)}</span>
                          </span>
                        )}
                      </div>

                      <h4 className="text-lg font-bold leading-snug text-[var(--text-primary)] lg:text-xl">
                        {item.title}
                      </h4>
                      {item.title_zh && item.title_zh !== item.title && (
                        <p className="font-hanzi-display mt-1 text-base text-[var(--text-muted)]">
                          {item.title_zh}
                        </p>
                      )}

                      <p className="font-mono-nums mt-3 text-xs font-medium text-[var(--text-secondary)] sm:text-sm">
                        {[
                          item.year ? String(item.year) : null,
                          item.type || null,
                          item.region || null,
                          item.episodes ? `${item.episodes} ep` : null,
                          item.duration || null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>

                      {genreTags.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {genreTags.map((tag) => (
                            <span
                              key={tag}
                              className="inline-flex items-center rounded-full border border-[var(--border-soft)] bg-[var(--bg-surface)] px-2.5 py-0.5 text-xs font-medium text-[var(--text-secondary)]"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>
                      )}

                      <p className="mt-4 text-sm leading-relaxed text-[var(--text-secondary)]">
                        {item.synopsis || "Sinopsis tidak tersedia."}
                      </p>
                    </div>
                  </motion.article>
                );
              })}
            </motion.div>
          )}
        </motion.div>
      )}
    </div>
  );
}
