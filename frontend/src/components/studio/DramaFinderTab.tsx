"use client";

import { FormEvent, useState } from "react";
import { FilmIcon, SparklesIcon, StarIcon } from "@/components/Icons";
import {
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { ApiError, recommendDramasStudio } from "@/lib/api";
import type { DramaRecommendResponse, DramaTimeBudget } from "@/types/api";

interface DramaFinderTabProps {
  onUnauthorized: () => void;
}

const TIME_BUDGET_OPTIONS: {
  value: DramaTimeBudget;
  label: string;
  sub: string;
}[] = [
  { value: "movie", label: "Film < 2 Jam", sub: "Sekali tonton selesai" },
  { value: "short_series", label: "Mini-Series", sub: "Ringkas & padat" },
  { value: "marathon", label: "Maraton Panjang", sub: "24+ episode mendalam" },
  { value: "any", label: "Bebas", sub: "Semua durasi & format" },
];

const MOOD_PRESETS = [
  "Ringan anti-stres",
  "Misteri tegang",
  "Romantis kampus",
  "Healing santai",
  "Strategi sejarah",
];

const GENRE_OPTIONS = [
  "",
  "Romantis",
  "Misteri",
  "Komedi",
  "Healing",
  "Fantasi",
  "Sejarah",
  "Sci-Fi",
];

const REGION_OPTIONS = [
  { value: "", label: "Semua Wilayah" },
  { value: "China", label: "China" },
  { value: "Taiwan", label: "Taiwan" },
  { value: "Hong Kong", label: "Hong Kong" },
];

const MIN_RATING_OPTIONS = [
  { value: "", label: "Semua Rating" },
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
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  async function runRecommend(overrideMood?: string) {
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
    } catch (err) {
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

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="border-b border-stone-100 pb-4">
          <h2 className="text-lg font-bold tracking-tight text-zinc-900">
            Anti-Scroll C-Drama &amp; C-Movie Matchmaker
          </h2>
          <p className="mt-0.5 text-xs text-stone-500">
            Kurasi maksimal Top 3 judul terbaik sesuai sisa waktu luang dan mood Anda — tanpa bingung scrolling berjam-jam.
          </p>
        </div>

        {/* Sisa Waktu Luang */}
        <div>
          <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
            1. Sisa Waktu Luang
          </label>
          <div className="grid gap-2.5 sm:grid-cols-4">
            {TIME_BUDGET_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setTimeBudget(opt.value)}
                className={`rounded-xl border p-3 text-left transition ${
                  timeBudget === opt.value
                    ? "border-[#B91C1C] bg-red-50/80 text-zinc-900 shadow-sm"
                    : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                }`}
              >
                <p className="text-xs font-bold">{opt.label}</p>
                <p className="mt-0.5 text-[11px] text-stone-500">{opt.sub}</p>
              </button>
            ))}
          </div>
        </div>

        {/* Mood & Energi */}
        <div>
          <label
            htmlFor="drama-mood-input"
            className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-stone-500"
          >
            2. Mood &amp; Energi Saat Ini
          </label>
          <input
            id="drama-mood-input"
            type="text"
            value={mood}
            onChange={(e) => setMood(e.target.value)}
            placeholder="Contoh: ringan anti-stres, misteri tegang, keluarga menyentuh"
            className="w-full rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm text-zinc-900 outline-none transition focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100"
          />
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-stone-500">Mood cepat:</span>
            {MOOD_PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setMood(preset)}
                className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                  mood === preset
                    ? "border-zinc-900 bg-zinc-900 text-white"
                    : "border-stone-200 bg-stone-50 text-stone-700 hover:bg-white"
                }`}
              >
                {preset}
              </button>
            ))}
          </div>
        </div>

        {/* Genre, Wilayah, Rating Minimal */}
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-800">
              Genre
            </label>
            <select
              value={genre}
              onChange={(e) => setGenre(e.target.value)}
              className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            >
              <option value="">Semua Genre</option>
              {GENRE_OPTIONS.filter(Boolean).map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-800">
              Wilayah
            </label>
            <select
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            >
              {REGION_OPTIONS.map((r) => (
                <option key={r.label} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-800">
              Rating Minimal
            </label>
            <select
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            >
              {MIN_RATING_OPTIONS.map((opt) => (
                <option key={opt.label} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex justify-end pt-1">
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
          >
            <FilmIcon className="h-4 w-4" />
            <span>{isLoading ? "Mencocokkan..." : "Cari Top 3 Tontonan"}</span>
          </button>
        </div>
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && (
        <StudioLoadingCard title="Mengurasi 3 rekomendasi terbaik sesuai mood Anda..." />
      )}

      {!isLoading && result && (
        <div className="space-y-5">
          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Vibe Check AI */}
          <div className="rounded-2xl border border-indigo-200/80 bg-indigo-50/60 p-5 shadow-sm">
            <div className="flex items-start gap-2.5">
              <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-indigo-700" />
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-indigo-900">
                  Vibe Check AI
                </p>
                <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-zinc-800">
                  {result.ai_vibe_check}
                </p>
              </div>
            </div>
          </div>

          {/* Top 3 Kartu Tontonan Terkurasi (Tanpa kuis & tanpa Pinyin) */}
          {result.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center text-xs text-stone-500">
              Belum ada tontonan yang tersedia di database.
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              {result.items.map((item, idx) => (
                <article
                  key={`${item.title}-${idx}`}
                  className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
                >
                  <div>
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <span className="rounded-lg bg-zinc-900 px-2.5 py-0.5 text-[11px] font-bold text-white">
                        Pilihan #{idx + 1}
                      </span>
                      {item.rating !== null && (
                        <span className="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-bold text-amber-900">
                          <StarIcon className="h-3.5 w-3.5 text-amber-500" />
                          <span>{item.rating.toFixed(1)}</span>
                        </span>
                      )}
                    </div>

                    <h3 className="text-base font-bold leading-snug text-zinc-900">
                      {item.title}
                    </h3>
                    {item.title_zh && item.title_zh !== item.title && (
                      <p className="font-cjk mt-0.5 text-sm font-medium text-stone-500">
                        {item.title_zh}
                      </p>
                    )}

                    <div className="mt-3 flex flex-wrap gap-1.5 text-[11px]">
                      {item.type && (
                        <span className="rounded-md bg-stone-100 px-2 py-0.5 font-semibold text-zinc-800">
                          {item.type}
                        </span>
                      )}
                      {item.year !== null && (
                        <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium text-stone-700">
                          {item.year}
                        </span>
                      )}
                      {item.region && (
                        <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium text-stone-700">
                          {item.region}
                        </span>
                      )}
                      {item.episodes !== null && (
                        <span className="rounded-md bg-indigo-50 px-2 py-0.5 font-medium text-indigo-800">
                          {item.episodes} ep
                        </span>
                      )}
                      {item.duration && (
                        <span className="rounded-md bg-indigo-50 px-2 py-0.5 font-medium text-indigo-800">
                          {item.duration}
                        </span>
                      )}
                    </div>

                    {item.genre && (
                      <p className="mt-3 text-[11px] font-semibold text-[#B91C1C]">
                        {item.genre}
                      </p>
                    )}

                    <p className="mt-2 text-xs leading-relaxed text-stone-600">
                      {item.synopsis || "Sinopsis tidak tersedia."}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
