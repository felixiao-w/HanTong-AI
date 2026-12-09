"use client";

import { motion } from "framer-motion";
import { PenTool } from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import { analyzeHanziStudio, ApiError } from "@/lib/api";
import {
  PILL_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type { HanziAnalyzeResponse, HanziMode } from "@/types/api";

interface HanziLabTabProps {
  showPinyin: boolean;
  relayRequest: { chars: string; nonce: number } | null;
  onRelayConsumed?: (nonce: number) => void;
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

function getComplexityClass(complexity: string): string {
  const low = (complexity || "").toLowerCase();
  if (low.includes("mudah")) {
    return "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]";
  }
  if (low.includes("sedang")) {
    return "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-text)]";
  }
  return "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]";
}

export function HanziLabTab({
  showPinyin,
  relayRequest,
  onRelayConsumed,
  onUnauthorized,
}: HanziLabTabProps) {
  const [subMode, setSubMode] = useState<HanziMode>("inspect");
  const [characters, setCharacters] = useState<string>("麻婆豆腐");
  const [compareChars, setCompareChars] = useState<string>("大太犬");
  const [radical, setRadical] = useState<string>("氵");
  const [minStrokes, setMinStrokes] = useState<string>("");
  const [maxStrokes, setMaxStrokes] = useState<string>("8");
  const [etymologyType, setEtymologyType] = useState<string>("");

  const [result, setResult] = useState<HanziAnalyzeResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const lastHandledNonceRef = useRef<number>(0);
  const successTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  const runAnalysis = useCallback(
    async (override?: { mode?: HanziMode; chars?: string; rad?: string }) => {
      const targetMode = override?.mode ?? subMode;

      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
        successTimerRef.current = null;
      }
      setJustSucceeded(false);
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
          radical:
            targetMode === "filter" ? (override?.rad ?? radical) || null : null,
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
          show_pinyin: showPinyin,
        });
        setResult(res);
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

  // Estafet Lintas-Modul: eksekusi tepat 1x per nonce baru & bersihkan setelah dikonsumsi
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
    onRelayConsumed?.(relayRequest.nonce);
    void runAnalysis({ mode: "inspect", chars: relayRequest.chars });
  }, [relayRequest, runAnalysis, onRelayConsumed]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAnalysis();
  }

  return (
    <div className="space-y-6">
      {/* Control Strip dengan Spring Slider */}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="studio-segmented">
            {(
              [
                { id: "inspect", label: "Bedah" },
                { id: "compare", label: "Bandingkan" },
                { id: "filter", label: "Filter" },
              ] as { id: HanziMode; label: string }[]
            ).map((tab) => {
              const active = subMode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSubMode(tab.id)}
                  className={`relative h-10 rounded-xl px-4 text-sm font-semibold transition-colors ${
                    active
                      ? "text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {active && (
                    <motion.div
                      layoutId="hanzi-submode-pill"
                      transition={PILL_SPRING}
                      className="pointer-events-none absolute inset-0 rounded-xl bg-[var(--bg-canvas)] shadow-sm ring-1 ring-[var(--border-soft)]"
                    />
                  )}
                  <span className="relative z-10">{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Hero Search Bar (Bedah & Bandingkan) */}
        {subMode !== "filter" ? (
          <div className="space-y-2.5">
            <div className="flex items-center gap-2.5 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-2 transition-colors focus-within:border-[var(--accent)] focus-within:bg-[var(--bg-canvas)] focus-within:ring-2 focus-within:ring-[var(--accent-soft)]">
              <input
                type="text"
                value={subMode === "inspect" ? characters : compareChars}
                onChange={(e) =>
                  subMode === "inspect"
                    ? setCharacters(e.target.value)
                    : setCompareChars(e.target.value)
                }
                placeholder={
                  subMode === "inspect"
                    ? "Ketik satu atau beberapa karakter Hanzi, misal: 麻婆豆腐"
                    : "Masukkan 2–4 karakter mirip untuk dibandingkan, misal: 大太犬"
                }
                className="font-hanzi-body h-12 w-full bg-transparent px-3.5 text-lg text-[var(--text-primary)] outline-none placeholder:font-sans placeholder:text-sm placeholder:text-[var(--text-muted)]"
              />
              <StatefulActionButton
                type="submit"
                variant="primary"
                size="lg"
                isLoading={isLoading}
                isSuccess={justSucceeded}
                loadingText="Membedah..."
                successText="Selesai"
                icon={<PenTool className="h-4 w-4" />}
                className="shrink-0"
              >
                Analisis
              </StatefulActionButton>
            </div>

            {subMode === "compare" && (
              <p className="text-sm text-[var(--text-muted)]">
                Coba bandingkan:{" "}
                {COMPARE_PRESETS.map((preset, idx) => (
                  <span key={preset}>
                    <button
                      type="button"
                      onClick={() => {
                        setCompareChars(preset);
                        void runAnalysis({ mode: "compare", chars: preset });
                      }}
                      className="font-hanzi-body text-base font-semibold text-[var(--text-secondary)] underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--accent)]"
                    >
                      {preset}
                    </button>
                    {idx < COMPARE_PRESETS.length - 1 && (
                      <span className="mx-2 text-[var(--text-muted)]">
                        &middot;
                      </span>
                    )}
                  </span>
                ))}
              </p>
            )}
          </div>
        ) : (
          /* Baris Filter Ringkas */
          <div>
            <SpotlightCard variant="surface" className="space-y-3 p-6">
            <div className="grid gap-4 sm:grid-cols-5">
              <div>
                <label className="studio-micro-label mb-1.5 block">
                  Radikal
                </label>
                <input
                  type="text"
                  value={radical}
                  onChange={(e) => setRadical(e.target.value)}
                  placeholder="氵"
                  className="studio-input font-hanzi-body h-11 px-3.5 text-base"
                />
              </div>
              <div>
                <label className="studio-micro-label mb-1.5 block">
                  Min Goresan
                </label>
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={minStrokes}
                  onChange={(e) => setMinStrokes(e.target.value)}
                  placeholder="1"
                  className="studio-input font-mono-nums h-11 px-3.5"
                />
              </div>
              <div>
                <label className="studio-micro-label mb-1.5 block">
                  Max Goresan
                </label>
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={maxStrokes}
                  onChange={(e) => setMaxStrokes(e.target.value)}
                  placeholder="8"
                  className="studio-input font-mono-nums h-11 px-3.5"
                />
              </div>
              <div>
                <label className="studio-micro-label mb-1.5 block">
                  Etimologi
                </label>
                <select
                  value={etymologyType}
                  onChange={(e) => setEtymologyType(e.target.value)}
                  className="studio-select h-11 w-full"
                >
                  {ETYMOLOGY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <StatefulActionButton
                  type="submit"
                  variant="primary"
                  size="md"
                  fullWidth
                  isLoading={isLoading}
                  isSuccess={justSucceeded}
                  loadingText="Membedah..."
                  successText="Selesai"
                >
                  Terapkan
                </StatefulActionButton>
              </div>
            </div>

            <p className="text-sm text-[var(--text-muted)]">
              Radikal populer:{" "}
              {RADICAL_PRESETS.map((rad, idx) => (
                <span key={rad}>
                  <button
                    type="button"
                    onClick={() => setRadical(rad)}
                    className={`font-hanzi-body text-base font-semibold transition-colors hover:text-[var(--accent)] ${
                      radical === rad
                        ? "text-[var(--accent)] underline underline-offset-4"
                        : "text-[var(--text-secondary)]"
                    }`}
                  >
                    {rad}
                  </button>
                  {idx < RADICAL_PRESETS.length - 1 && (
                    <span className="mx-2 text-[var(--text-muted)]">
                      &middot;
                    </span>
                  )}
                </span>
              ))}
            </p>
            </SpotlightCard>
          </div>
        )}
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard title="Membedah struktur radikal & urutan goresan..." />
      )}

      {/* Hasil Analisis */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          {result.ai_summary && (
            <motion.div variants={resultUnfoldVariants}>
              <SpotlightCard variant="inset" className="p-6">
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  Ringkasan
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]">
                  {result.ai_summary}
                </p>
              </SpotlightCard>
            </motion.div>
          )}

          {/* Tabel Perbandingan (Mode Compare) */}
          {result.mode === "compare" && result.comparison_matrix && (
            <motion.div variants={resultUnfoldVariants}>
              <SpotlightCard variant="elevated" className="p-6 lg:p-8">
              <div className="border-b border-[var(--border-soft)] pb-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                  Perbandingan Karakter:{" "}
                  <span className="font-hanzi-display text-xl text-[var(--accent)]">
                    {result.comparison_matrix.characters.join(" · ")}
                  </span>
                </h3>
              </div>

              <div className="mt-4 overflow-x-auto">
                <table className="w-full min-w-[520px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border-soft)] text-[var(--text-muted)]">
                      <th className="py-3 pr-4 font-semibold">Dimensi</th>
                      {result.items.map((item) => (
                        <th
                          key={item.character}
                          className="font-hanzi-display px-4 py-3 text-2xl font-bold text-[var(--text-primary)]"
                        >
                          {item.character}
                          {showPinyin && (item.pinyin_raw || item.pinyin) && (
                            <span className="font-mono-nums ml-2 text-sm font-normal text-[var(--accent)]">
                              ({item.pinyin_raw || item.pinyin})
                            </span>
                          )}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-soft)] text-[var(--text-secondary)]">
                    <tr>
                      <td className="py-3 pr-4 font-medium text-[var(--text-primary)]">
                        Radikal
                      </td>
                      {result.items.map((item) => (
                        <td
                          key={`${item.character}-rad`}
                          className="font-hanzi-body px-4 py-3 text-base"
                        >
                          {item.radical || "-"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-[var(--text-primary)]">
                        Jumlah Goresan
                      </td>
                      {result.items.map((item) => (
                        <td
                          key={`${item.character}-str`}
                          className="font-mono-nums px-4 py-3 font-semibold text-[var(--text-primary)]"
                        >
                          {item.stroke_count}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-[var(--text-primary)]">
                        Struktur IDS
                      </td>
                      {result.items.map((item) => (
                        <td
                          key={`${item.character}-ids`}
                          className="font-hanzi-body px-4 py-3"
                        >
                          {item.decomposition || "-"}{" "}
                          <span className="text-[var(--text-muted)]">
                            ({item.structure_type || "-"})
                          </span>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-[var(--text-primary)]">
                        Goresan Pertama
                      </td>
                      {result.items.map((item) => (
                        <td
                          key={`${item.character}-fst`}
                          className="font-hanzi-body px-4 py-3"
                        >
                          {item.stroke_steps[0]?.stroke || "-"}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="mt-5 rounded-xl bg-[var(--warn-bg)] px-4 py-3 text-sm leading-relaxed text-[var(--warn-text)]">
                <strong className="font-semibold">Tips Anti-Tertukar: </strong>
                <span className="text-[var(--text-primary)] opacity-90">
                  {result.comparison_matrix.ai_memory_tip}
                </span>
              </div>
              </SpotlightCard>
            </motion.div>
          )}

          {/* Kartu Karakter 2 Kolom Lapang */}
          {result.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] p-10 text-center text-sm text-[var(--text-muted)]">
              Tidak ada karakter Hanzi yang cocok dengan kriteria tersebut.
            </div>
          ) : (
            <motion.div
              variants={resultContainerVariants}
              className="grid gap-5 md:grid-cols-2"
            >
              {result.items.map((card) => {
                const displayPinyin = showPinyin
                  ? card.pinyin_raw || card.pinyin
                  : "";
                return (
                  <motion.div
                    key={card.character}
                    variants={resultUnfoldVariants}
                  >
                    <SpotlightCard
                      as="article"
                      variant="surface"
                      className="h-full p-6 lg:p-8"
                    >
                    <div className="flex items-start gap-5">
                      {/* Kotak Kaligrafi Mi Zi Ge Skala Besar */}
                      <div className="mizige-box flex h-28 w-28 shrink-0 items-center justify-center rounded-xl border border-[var(--border-strong)] lg:h-32 lg:w-32">
                        <span className="font-hanzi-display text-6xl font-bold leading-none text-[var(--text-primary)] lg:text-7xl">
                          {card.character}
                        </span>
                      </div>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2.5">
                          {displayPinyin && (
                            <span className="font-mono-nums text-base font-bold text-[var(--accent)] lg:text-lg">
                              {displayPinyin}
                            </span>
                          )}
                          {card.stroke_complexity && (
                            <span
                              className={`rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${getComplexityClass(
                                card.stroke_complexity
                              )}`}
                            >
                              {card.stroke_complexity}
                            </span>
                          )}
                        </div>

                        <p className="mt-2 text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                          {card.definition || "Definisi tidak tersedia"}
                        </p>

                        <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-sm text-[var(--text-secondary)]">
                          <span>
                            Radikal:{" "}
                            <strong className="font-hanzi-body text-base text-[var(--text-primary)]">
                              {card.radical || "-"}
                            </strong>
                          </span>
                          <span>&bull;</span>
                          <span>
                            <strong className="font-mono-nums text-[var(--text-primary)]">
                              {card.stroke_count}
                            </strong>{" "}
                            goresan
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Blok Terstruktur Hairline Bento 2-Kolom */}
                    <div className="mt-5 grid gap-px overflow-hidden rounded-2xl border border-[var(--border-soft)] bg-[var(--border-soft)] sm:grid-cols-2">
                      <div className="bg-[var(--bg-canvas)]">
                        <div className="h-full bg-[var(--bg-subtle)]/70 p-4 text-sm">
                          <p className="studio-micro-label">Struktur IDS</p>
                          <p className="font-hanzi-body mt-1.5 text-base font-semibold text-[var(--text-primary)]">
                            {card.decomposition || "-"}
                          </p>
                          <p className="mt-0.5 text-sm text-[var(--text-secondary)]">
                            {card.structure_type || "-"}
                          </p>
                        </div>
                      </div>

                      <div className="bg-[var(--bg-canvas)]">
                        <div className="h-full bg-[var(--bg-subtle)]/70 p-4 text-sm">
                          <p className="studio-micro-label">
                            Etimologi ({card.etymology_type || "-"})
                          </p>
                          <p className="font-hanzi-body mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {card.etymology_hint ||
                              "Tidak ada catatan etimologi."}
                          </p>
                        </div>
                      </div>
                    </div>

                    {/* Urutan Goresan Bernomor */}
                    <div className="mt-5 border-t border-[var(--border-soft)] pt-4">
                      <p className="studio-micro-label mb-2.5">Urutan Goresan</p>
                      {card.stroke_steps.length > 0 ? (
                        <div className="flex flex-wrap gap-2">
                          {card.stroke_steps.map((step) => (
                            <span
                              key={`${card.character}-${step.step}`}
                              className="font-hanzi-body inline-flex items-center gap-1.5 rounded-lg bg-[var(--bg-subtle)] px-2.5 py-1 text-xs text-[var(--text-primary)]"
                            >
                              <span className="font-mono-nums font-bold text-[var(--accent)]">
                                {step.step}.
                              </span>
                              <span>{step.stroke}</span>
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="text-sm text-[var(--text-muted)]">
                          {card.stroke_order_summary || "-"}
                        </p>
                      )}
                    </div>
                    </SpotlightCard>
                  </motion.div>
                );
              })}
            </motion.div>
          )}
        </motion.div>
      )}
    </div>
  );
}
