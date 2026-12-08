"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { PenToolIcon, ScaleIcon, SparklesIcon } from "@/components/Icons";
import {
  PinyinToggle,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { analyzeHanziStudio, ApiError } from "@/lib/api";
import type { HanziAnalyzeResponse, HanziMode } from "@/types/api";

interface HanziLabTabProps {
  relayRequest: { chars: string; nonce: number } | null;
  onUnauthorized: () => void;
}

const COMPARE_PRESETS = ["大太犬", "人入", "已己巳", "未末"];
const RADICAL_PRESETS = ["氵", "亻", "口", "木", "心", "火"];
const ETYMOLOGY_OPTIONS = [
  { value: "", label: "Semua Etimologi" },
  { value: "pictophonetic", label: "Piktofonetik (形声)" },
  { value: "ideographic", label: "Ideografis (会意)" },
  { value: "pictographic", label: "Piktografis (象形)" },
];

function getComplexityBadgeClass(complexity: string): string {
  const low = (complexity || "").toLowerCase();
  if (low.includes("mudah")) {
    return "border-emerald-200 bg-emerald-50 text-emerald-800";
  }
  if (low.includes("sedang")) {
    return "border-amber-200 bg-amber-50 text-amber-800";
  }
  if (low.includes("sulit")) {
    return "border-orange-200 bg-orange-50 text-orange-800";
  }
  return "border-red-200 bg-red-50 text-[#B91C1C]";
}

export function HanziLabTab({ relayRequest, onUnauthorized }: HanziLabTabProps) {
  const [subMode, setSubMode] = useState<HanziMode>("inspect");
  const [characters, setCharacters] = useState<string>("麻婆豆腐");
  const [compareChars, setCompareChars] = useState<string>("大太犬");
  const [radical, setRadical] = useState<string>("氵");
  const [minStrokes, setMinStrokes] = useState<string>("");
  const [maxStrokes, setMaxStrokes] = useState<string>("8");
  const [etymologyType, setEtymologyType] = useState<string>("");
  const [showPinyin, setShowPinyin] = useState<boolean>(true);

  const [result, setResult] = useState<HanziAnalyzeResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const lastHandledNonceRef = useRef<number>(0);

  const runAnalysis = useCallback(
    async (override?: {
      mode?: HanziMode;
      chars?: string;
      rad?: string;
      pinyin?: boolean;
    }) => {
      const targetMode = override?.mode ?? subMode;
      const targetPinyin = override?.pinyin ?? showPinyin;

      setErrorMsg("");
      setIsLoading(true);
      try {
        const res = await analyzeHanziStudio({
          mode: targetMode,
          characters:
            targetMode === "inspect"
              ? override?.chars ?? characters
              : targetMode === "compare"
              ? override?.chars ?? compareChars
              : null,
          radical: targetMode === "filter" ? (override?.rad ?? radical) || null : null,
          min_strokes:
            targetMode === "filter" && minStrokes.trim()
              ? Number(minStrokes)
              : null,
          max_strokes:
            targetMode === "filter" && maxStrokes.trim()
              ? Number(maxStrokes)
              : null,
          etymology_type:
            targetMode === "filter" && etymologyType ? etymologyType : null,
          limit: 12,
          show_pinyin: targetPinyin,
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
          setErrorMsg("Gagal menganalisis karakter Hanzi.");
        }
      } finally {
        setIsLoading(false);
      }
    },
    [
      subMode,
      showPinyin,
      characters,
      compareChars,
      radical,
      minStrokes,
      maxStrokes,
      etymologyType,
      onUnauthorized,
    ]
  );

  // Estafet Lintas-Modul: otomatis bedah karakter sekali per nonce estafet baru
  useEffect(() => {
    if (!relayRequest || !relayRequest.chars) {
      return;
    }
    if (lastHandledNonceRef.current === relayRequest.nonce) {
      return;
    }
    lastHandledNonceRef.current = relayRequest.nonce;
    setSubMode("inspect");
    setCharacters(relayRequest.chars);
    void runAnalysis({ mode: "inspect", chars: relayRequest.chars });
  }, [relayRequest, runAnalysis]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAnalysis();
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Hanzi Lab */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 pb-4">
          <div>
            <h2 className="text-lg font-bold tracking-tight text-zinc-900">
              Hanzi Stroke &amp; Confusable Disambiguator Lab
            </h2>
            <p className="mt-0.5 text-xs text-stone-500">
              Bedah urutan goresan, radikal, IDS, etimologi, dan pembeda karakter mirip dari 9.512 aksara SQLite.
            </p>
          </div>
          <PinyinToggle checked={showPinyin} onChange={setShowPinyin} />
        </div>

        {/* 3 Sub-mode */}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSubMode("inspect")}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              subMode === "inspect"
                ? "border-[#B91C1C] bg-red-50 text-[#B91C1C]"
                : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
            }`}
          >
            <PenToolIcon className="h-3.5 w-3.5" />
            <span>Bedah Karakter</span>
          </button>

          <button
            type="button"
            onClick={() => setSubMode("compare")}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              subMode === "compare"
                ? "border-[#B91C1C] bg-red-50 text-[#B91C1C]"
                : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
            }`}
          >
            <ScaleIcon className="h-3.5 w-3.5" />
            <span>Bandingkan Hanzi Mirip</span>
          </button>

          <button
            type="button"
            onClick={() => setSubMode("filter")}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
              subMode === "filter"
                ? "border-[#B91C1C] bg-red-50 text-[#B91C1C]"
                : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
            }`}
          >
            <span>Jelajah Filter</span>
          </button>
        </div>

        {/* Input sesuai sub-mode */}
        {subMode === "inspect" && (
          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              value={characters}
              onChange={(e) => setCharacters(e.target.value)}
              placeholder="Masukkan 1 atau lebih karakter Hanzi, misal: 麻婆豆腐"
              className="font-cjk flex-1 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-base text-zinc-900 outline-none transition focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100"
            />
            <button
              type="submit"
              disabled={isLoading}
              className="rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
            >
              {isLoading ? "Membedah..." : "Bedah Karakter"}
            </button>
          </div>
        )}

        {subMode === "compare" && (
          <div className="space-y-3">
            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                type="text"
                value={compareChars}
                onChange={(e) => setCompareChars(e.target.value)}
                placeholder="Masukkan 2–4 Hanzi mirip, misal: 大太犬"
                className="font-cjk flex-1 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-base text-zinc-900 outline-none transition focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100"
              />
              <button
                type="submit"
                disabled={isLoading}
                className="rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
              >
                {isLoading ? "Membandingkan..." : "Bandingkan"}
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-stone-500">
                Preset Mirip:
              </span>
              {COMPARE_PRESETS.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => {
                    setCompareChars(preset);
                    void runAnalysis({ mode: "compare", chars: preset });
                  }}
                  className="font-cjk rounded-lg border border-stone-200 bg-stone-50 px-3 py-1 text-xs font-bold text-zinc-800 transition hover:border-red-200 hover:bg-red-50 hover:text-[#B91C1C]"
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>
        )}

        {subMode === "filter" && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-stone-600">
                  Radikal (Bushou)
                </label>
                <input
                  type="text"
                  value={radical}
                  onChange={(e) => setRadical(e.target.value)}
                  placeholder="Misal: 氵"
                  className="font-cjk w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-stone-600">
                  Min Goresan
                </label>
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={minStrokes}
                  onChange={(e) => setMinStrokes(e.target.value)}
                  placeholder="1"
                  className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-stone-600">
                  Max Goresan
                </label>
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={maxStrokes}
                  onChange={(e) => setMaxStrokes(e.target.value)}
                  placeholder="8"
                  className="w-full rounded-xl border border-stone-300 px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-stone-600">
                  Tipe Etimologi
                </label>
                <select
                  value={etymologyType}
                  onChange={(e) => setEtymologyType(e.target.value)}
                  className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
                >
                  {ETYMOLOGY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-stone-500">Radikal Cepat:</span>
                {RADICAL_PRESETS.map((rad) => (
                  <button
                    key={rad}
                    type="button"
                    onClick={() => setRadical(rad)}
                    className={`font-cjk rounded-lg border px-2.5 py-1 text-xs font-bold transition ${
                      radical === rad
                        ? "border-[#B91C1C] bg-red-50 text-[#B91C1C]"
                        : "border-stone-200 bg-stone-50 text-zinc-700 hover:bg-white"
                    }`}
                  >
                    {rad}
                  </button>
                ))}
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="rounded-xl bg-[#B91C1C] px-5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
              >
                {isLoading ? "Mencari..." : "Terapkan Filter"}
              </button>
            </div>
          </div>
        )}
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && (
        <StudioLoadingCard title="Membedah struktur radikal & urutan goresan..." />
      )}

      {/* Hasil Analisis Hanzi */}
      {!isLoading && result && (
        <div className="space-y-5">
          {/* Ringkasan AI / Filter */}
          {result.ai_summary && (
            <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
              <div className="flex items-start gap-2.5">
                <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#B91C1C]" />
                <p className="text-xs leading-relaxed text-zinc-800">
                  {result.ai_summary}
                </p>
              </div>
            </div>
          )}

          {/* Matriks Perbandingan Hanzi Mirip */}
          {result.mode === "compare" && result.comparison_matrix && (
            <div className="rounded-2xl border border-red-200/80 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">
                Matriks Pembeda: {result.comparison_matrix.characters.join(" vs ")}
              </h3>

              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[480px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-stone-200 text-stone-500">
                      <th className="py-2 pr-4 font-semibold">Aspek Pembeda</th>
                      {result.items.map((item) => (
                        <th
                          key={item.character}
                          className="font-cjk py-2 px-3 text-base font-bold text-[#B91C1C]"
                        >
                          {item.character}
                          {showPinyin && (item.pinyin_raw || item.pinyin) && (
                            <span className="ml-1.5 font-mono text-xs font-normal text-stone-500">
                              ({item.pinyin_raw || item.pinyin})
                            </span>
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100 text-zinc-800">
                    <tr>
                      <td className="py-2.5 pr-4 font-semibold text-stone-600">
                        Radikal
                      </td>
                      {result.items.map((item) => (
                        <td key={`${item.character}-rad`} className="font-cjk px-3 py-2.5">
                          {item.radical || "-"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2.5 pr-4 font-semibold text-stone-600">
                        Jumlah Goresan
                      </td>
                      {result.items.map((item) => (
                        <td key={`${item.character}-str`} className="px-3 py-2.5 font-semibold">
                          {item.stroke_count} goresan
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2.5 pr-4 font-semibold text-stone-600">
                        Struktur IDS
                      </td>
                      {result.items.map((item) => (
                        <td key={`${item.character}-ids`} className="font-cjk px-3 py-2.5">
                          {item.decomposition || "-"}{" "}
                          <span className="text-stone-500">
                            ({item.structure_type || "-"})
                          </span>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2.5 pr-4 font-semibold text-stone-600">
                        Goresan Pertama
                      </td>
                      {result.items.map((item) => (
                        <td key={`${item.character}-fst`} className="font-cjk px-3 py-2.5">
                          {item.stroke_steps[0]?.stroke || "-"}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50/80 p-3.5 text-xs leading-relaxed text-amber-950">
                <span className="font-bold">Tips Hafalan Anti-Tertukar: </span>
                <span>{result.comparison_matrix.ai_memory_tip}</span>
              </div>
            </div>
          )}

          {/* Grid Kartu Karakter Mi Zi Ge */}
          {result.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center text-xs text-stone-500">
              Tidak ada karakter yang ditemukan untuk kriteria tersebut.
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {result.items.map((card) => {
                const displayPinyin = showPinyin
                  ? card.pinyin_raw || card.pinyin
                  : "";
                return (
                  <div
                    key={card.character}
                    className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
                  >
                    <div>
                      <div className="flex items-start gap-4">
                        {/* Kotak Kaligrafi Mi Zi Ge */}
                        <div className="mizige-box flex h-24 w-24 shrink-0 items-center justify-center rounded-xl border border-stone-300 shadow-inner">
                          <span className="font-cjk text-5xl font-bold leading-none text-zinc-900">
                            {card.character}
                          </span>
                        </div>

                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            {displayPinyin && (
                              <span className="rounded-lg bg-red-50 px-2.5 py-0.5 font-mono text-sm font-bold text-[#B91C1C]">
                                {displayPinyin}
                              </span>
                            )}
                            {card.stroke_complexity && (
                              <span
                                className={`rounded-lg border px-2 py-0.5 text-[11px] font-semibold ${getComplexityBadgeClass(
                                  card.stroke_complexity
                                )}`}
                              >
                                {card.stroke_complexity}
                              </span>
                            )}
                          </div>

                          <p className="mt-2 text-sm font-semibold text-zinc-900">
                            {card.definition || "Arti tidak tersedia"}
                          </p>

                          <div className="mt-2 flex flex-wrap gap-2 text-[11px] text-stone-600">
                            <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium">
                              Radikal:{" "}
                              <strong className="font-cjk text-zinc-900">
                                {card.radical || "-"}
                              </strong>
                            </span>
                            <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium">
                              Total: <strong>{card.stroke_count}</strong> goresan
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Blok Dekomposisi & Etimologi */}
                      <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
                        <div className="rounded-xl border border-stone-100 bg-stone-50/80 p-3 text-xs">
                          <p className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
                            Struktur &amp; IDS
                          </p>
                          <p className="font-cjk mt-1 font-semibold text-zinc-900">
                            {card.decomposition || "-"}
                          </p>
                          <p className="text-[11px] text-stone-600">
                            {card.structure_type || "-"}
                          </p>
                        </div>

                        <div className="rounded-xl border border-stone-100 bg-stone-50/80 p-3 text-xs">
                          <p className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
                            Etimologi ({card.etymology_type || "-"})
                          </p>
                          <p className="font-cjk mt-1 text-[11px] leading-relaxed text-stone-700">
                            {card.etymology_hint || "Tidak ada catatan etimologi tambahan."}
                          </p>
                        </div>
                      </div>

                      {/* Urutan Goresan Bernomor */}
                      <div className="mt-4">
                        <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-stone-400">
                          Urutan Arah Goresan
                        </p>
                        {card.stroke_steps.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5">
                            {card.stroke_steps.map((step) => (
                              <span
                                key={`${card.character}-${step.step}`}
                                className="font-cjk inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-white px-2 py-1 text-[11px] text-zinc-800"
                              >
                                <span className="font-bold text-[#B91C1C]">
                                  {step.step}.
                                </span>
                                <span>{step.stroke}</span>
                              </span>
                            ))}
                          </div>
                        ) : (
                          <p className="text-xs text-stone-500">
                            {card.stroke_order_summary || "Data urutan goresan belum tersedia."}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
