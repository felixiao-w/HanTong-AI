"use client";

import { motion } from "framer-motion";
import { PenTool } from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioPresetStrip,
  StudioSegmentedControl,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  analyzeHanziStudio,
  ApiError,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type {
  HanziAnalyzeRequest,
  HanziAnalyzeResponse,
  HanziMode,
} from "@/types/api";

interface HanziLabTabProps {
  showPinyin: boolean;
  relayRequest: {
    chars: string;
    nonce: number;
    mode?: "inspect" | "compare";
  } | null;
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
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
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
    const targetMode: HanziMode =
      relayRequest.mode === "compare" ? "compare" : "inspect";
    setSubMode(targetMode);
    if (targetMode === "compare") {
      setCompareChars(relayRequest.chars);
    } else {
      setCharacters(relayRequest.chars);
    }
    onRelayConsumed?.(relayRequest.nonce);
    void runAnalysis({ mode: targetMode, chars: relayRequest.chars });
  }, [relayRequest, runAnalysis, onRelayConsumed]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAnalysis();
  }

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<HanziAnalyzeRequest, HanziAnalyzeResponse>
  ) {
    const req = detail.request || {};
    const restoredMode: HanziMode =
      req.mode === "compare" || req.mode === "filter" ? req.mode : "inspect";
    setSubMode(restoredMode);
    if (restoredMode === "compare") {
      setCompareChars(req.characters ?? "");
    } else if (restoredMode === "inspect") {
      setCharacters(req.characters ?? "");
    } else {
      setRadical(req.radical ?? "");
      setMinStrokes(req.min_strokes != null ? String(req.min_strokes) : "");
      setMaxStrokes(req.max_strokes != null ? String(req.max_strokes) : "");
      setEtymologyType(req.etymology_type ?? "");
    }
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol & Mode */}
      <div className="studio-sheet p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <StudioSegmentedControl
              ariaLabel="Mode Analisis Hanzi"
              layoutId="hanzi-submode-pill"
              value={subMode}
              onChange={setSubMode}
              options={[
                { value: "inspect", label: "Bedah" },
                { value: "compare", label: "Bandingkan" },
                { value: "filter", label: "Filter" },
              ]}
            />
          </div>

          {/* Hero Search Bar (Bedah & Bandingkan) */}
          {subMode !== "filter" ? (
            <div className="space-y-2.5">
              <div className="flex items-center gap-2.5">
                <div className="studio-search-shell flex-1 px-3.5">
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
                    className="font-hanzi-body h-full w-full bg-transparent text-base text-[var(--text-primary)] outline-none placeholder:font-sans placeholder:text-sm placeholder:text-[var(--text-muted)]"
                  />
                </div>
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
                <StudioPresetStrip
                  label="Coba bandingkan"
                  activeValue={compareChars}
                  items={COMPARE_PRESETS.map((preset) => ({
                    label: preset,
                    value: preset,
                    onClick: () => {
                      setCompareChars(preset);
                      void runAnalysis({ mode: "compare", chars: preset });
                    },
                  }))}
                />
              )}
            </div>
          ) : (
            /* Baris Filter Ringkas */
            <div className="space-y-4 border-t border-[var(--border-soft)] pt-4">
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

              <StudioPresetStrip
                label="Radikal populer"
                activeValue={radical}
                items={RADICAL_PRESETS.map((rad) => ({
                  label: rad,
                  value: rad,
                  onClick: () => setRadical(rad),
                }))}
              />
            </div>
          )}
        </form>
      </div>

      <StudioHistoryBar<HanziAnalyzeRequest, HanziAnalyzeResponse>
        module="hanzi"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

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
              <div className="studio-pastel-card p-6">
                <h3 className="text-base font-semibold text-[var(--text-primary)]">
                  Ringkasan Karakter
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]">
                  {result.ai_summary}
                </p>
              </div>
            </motion.div>
          )}

          {/* Grid Perbandingan (Mode Compare) */}
          {result.mode === "compare" && result.comparison_matrix && (
            <motion.div variants={resultUnfoldVariants} className="space-y-4">
              <div className="studio-sheet space-y-5 p-6 lg:p-7">
                <div className="border-b border-[var(--border-soft)] pb-4">
                  <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                    Perbandingan Karakter:{" "}
                    <span
                      style={{ color: "rgb(var(--mod-rgb))" }}
                      className="font-hanzi-display text-xl"
                    >
                      {result.comparison_matrix.characters.join(" · ")}
                    </span>
                  </h3>
                </div>

                <div
                  className={`grid gap-4 sm:grid-cols-2 ${
                    result.items.length >= 3 ? "lg:grid-cols-3" : ""
                  }`}
                >
                  {result.items.map((item) => {
                    const displayPinyin = showPinyin
                      ? item.pinyin_raw || item.pinyin
                      : "";
                    return (
                      <div
                        key={item.character}
                        tabIndex={0}
                        className="studio-interactive-card space-y-3.5 p-5 focus-visible:outline-none"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-baseline gap-2.5">
                            <span className="font-hanzi-display text-4xl font-bold leading-none text-[var(--text-primary)]">
                              {item.character}
                            </span>
                            {displayPinyin && (
                              <span
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="font-mono-nums text-sm font-semibold"
                              >
                                {displayPinyin}
                              </span>
                            )}
                          </div>
                          <span className="font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2 text-xs font-semibold text-[var(--text-secondary)]">
                            {item.stroke_count} goresan
                          </span>
                        </div>

                        <dl className="space-y-2 border-t border-[var(--border-soft)] pt-3 text-sm">
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-[var(--text-muted)]">Radikal</dt>
                            <dd className="font-hanzi-body font-semibold text-[var(--text-primary)]">
                              {item.radical || "-"}
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-[var(--text-muted)]">
                              Struktur IDS
                            </dt>
                            <dd className="font-hanzi-body text-right text-[var(--text-primary)]">
                              {item.decomposition || "-"}{" "}
                              <span className="text-xs text-[var(--text-muted)]">
                                ({item.structure_type || "-"})
                              </span>
                            </dd>
                          </div>
                          <div className="flex items-center justify-between gap-2">
                            <dt className="text-[var(--text-muted)]">
                              Goresan Pertama
                            </dt>
                            <dd className="font-hanzi-body text-[var(--text-primary)]">
                              {item.stroke_steps[0]?.stroke || "-"}
                            </dd>
                          </div>
                        </dl>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="studio-pastel-card p-5 lg:p-6">
                <p
                  style={{ color: "rgb(var(--mod-rgb))" }}
                  className="text-sm font-semibold"
                >
                  Tips Anti-Tertukar
                </p>
                <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-primary)]">
                  {result.comparison_matrix.ai_memory_tip}
                </p>
              </div>
            </motion.div>
          )}

          {/* Kartu Karakter 2 Kolom Lapang (Specimen Cards) */}
          {result.items.length === 0 ? (
            <StudioEmptyState message="Tidak ada karakter Hanzi yang cocok dengan kriteria tersebut." />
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
                    <article
                      tabIndex={0}
                      className="studio-interactive-card h-full p-6 focus-visible:outline-none lg:p-7"
                    >
                      <div className="flex items-start gap-5">
                        {/* Kotak Kaligrafi Mi Zi Ge */}
                        <div className="mizige-box flex h-28 w-28 shrink-0 items-center justify-center rounded-2xl border border-[var(--border-strong)] lg:h-32 lg:w-32">
                          <span className="font-hanzi-display text-6xl font-bold leading-none text-[var(--text-primary)] lg:text-7xl">
                            {card.character}
                          </span>
                        </div>

                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2.5">
                            {displayPinyin && (
                              <span
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="font-mono-nums text-base font-bold lg:text-lg"
                              >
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
                              <strong className="font-mono-nums tabular-nums text-[var(--text-primary)]">
                                {card.stroke_count}
                              </strong>{" "}
                              goresan
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Sub-blok IDS & Etimologi */}
                      <div className="mt-5 grid gap-3 sm:grid-cols-2">
                        <div className="rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-4 text-sm">
                          <p className="studio-micro-label">Struktur IDS</p>
                          <p className="font-hanzi-body mt-1.5 text-base font-semibold text-[var(--text-primary)]">
                            {card.decomposition || "-"}
                          </p>
                          <p className="mt-0.5 text-sm text-[var(--text-secondary)]">
                            {card.structure_type || "-"}
                          </p>
                        </div>

                        <div className="rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-4 text-sm">
                          <p className="studio-micro-label">
                            Etimologi ({card.etymology_type || "-"})
                          </p>
                          <p className="font-hanzi-body mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {card.etymology_hint ||
                              "Tidak ada catatan etimologi."}
                          </p>
                        </div>
                      </div>

                      {/* Urutan Goresan Bernomor */}
                      <div className="mt-5 border-t border-[var(--border-soft)] pt-4">
                        <p className="studio-micro-label mb-2.5">
                          Urutan Goresan
                        </p>
                        {card.stroke_steps.length > 0 ? (
                          <div className="flex flex-wrap gap-2">
                            {card.stroke_steps.map((step) => (
                              <span
                                key={`${card.character}-${step.step}`}
                                className="font-hanzi-body inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)]"
                              >
                                <span
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="font-mono-nums font-bold"
                                >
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
                    </article>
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
