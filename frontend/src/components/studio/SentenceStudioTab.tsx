"use client";

import { motion } from "framer-motion";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  CheckIcon,
  CopyIcon,
  LanguagesIcon,
  ShieldIcon,
} from "@/components/Icons";
import {
  containsCjk,
  extractCjkOnly,
  InspectHanziButton,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioPresetStrip,
} from "@/components/studio/StudioControls";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  type StudioModuleHistoryDetail,
  translateSentenceStudio,
} from "@/lib/api";
import {
  CARD_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type {
  SentenceAudience,
  SentenceDirection,
  SentenceTranslateRequest,
  SentenceTranslateResponse,
} from "@/types/api";

interface SentenceStudioTabProps {
  showPinyin: boolean;
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
}

const DIRECTION_OPTIONS: { value: SentenceDirection; label: string }[] = [
  { value: "auto", label: "Deteksi Otomatis" },
  { value: "id_to_zh", label: "Indonesia → Mandarin" },
  { value: "zh_to_id", label: "Mandarin → Indonesia" },
];

const AUDIENCE_OPTIONS: { value: SentenceAudience; label: string }[] = [
  { value: "teman", label: "Lawan Bicara: Teman Sebaya" },
  { value: "dosen_atasan", label: "Lawan Bicara: Dosen / Atasan" },
  { value: "umum", label: "Lawan Bicara: Pelayan / Umum" },
];

const QUICK_EXAMPLES = [
  "Maaf, saya terlambat datang ke kelas",
  "Permisi, apakah produk ini masih ada stok?",
  "服务员，请给我一份麻婆豆腐，少辣。",
];

export function SentenceStudioTab({
  showPinyin,
  onInspectHanzi,
  onUnauthorized,
}: SentenceStudioTabProps) {
  const [text, setText] = useState<string>("");
  const [direction, setDirection] = useState<SentenceDirection>("auto");
  const [audience, setAudience] = useState<SentenceAudience>("dosen_atasan");

  const [result, setResult] = useState<SentenceTranslateResponse | null>(null);
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [copied, setCopied] = useState<boolean>(false);
  const successTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  async function runTranslate(customText?: string, overridePinyin?: boolean) {
    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);

    const targetText = (customText ?? text).trim();
    if (!targetText) {
      setErrorMsg("Masukkan kalimat yang ingin diterjemahkan.");
      return;
    }

    const targetPinyin = overridePinyin ?? showPinyin;
    setErrorMsg("");
    setIsLoading(true);
    setCopied(false);

    try {
      const res = await translateSentenceStudio({
        text: targetText,
        direction,
        audience,
        show_pinyin: targetPinyin,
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
        setErrorMsg("Gagal menerjemahkan kalimat.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  // Jika pil Pinyin dinyalakan kembali setelah request sebelumnya show_pinyin=false
  useEffect(() => {
    if (showPinyin && result && !result.pinyin && text.trim() && !isLoading) {
      void runTranslate(text, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showPinyin]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runTranslate();
  }

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<
      SentenceTranslateRequest,
      SentenceTranslateResponse
    >
  ) {
    const req = detail.request || {};
    if (typeof req.text === "string") {
      setText(req.text);
    }
    if (
      req.direction === "auto" ||
      req.direction === "id_to_zh" ||
      req.direction === "zh_to_id"
    ) {
      setDirection(req.direction);
    }
    if (
      req.audience === "teman" ||
      req.audience === "dosen_atasan" ||
      req.audience === "umum"
    ) {
      setAudience(req.audience);
    }
    setCopied(false);
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  async function handleCopy() {
    if (!result?.translated_text) return;
    try {
      await navigator.clipboard.writeText(result.translated_text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failures
    }
  }

  return (
    <div className="space-y-6">
      {/* Unified DeepL-Style 2-Column Split Frame */}
      <div>
        <SpotlightCard variant="elevated" className="overflow-hidden">
          <form onSubmit={handleSubmit}>
        <div className="grid grid-cols-1 divide-y divide-[var(--border-soft)] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
          {/* Kolom Kiri: Sumber */}
          <div className="flex flex-col justify-between p-6 lg:p-7">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-soft)] pb-4">
                <select
                  aria-label="Arah Terjemahan"
                  value={direction}
                  onChange={(e) =>
                    setDirection(e.target.value as SentenceDirection)
                  }
                  className="studio-select h-11"
                >
                  {DIRECTION_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>

                <StudioPresetStrip
                  label="Contoh"
                  activeValue={text}
                  items={QUICK_EXAMPLES.map((ex, idx) => ({
                    label: `#${idx + 1}`,
                    value: ex,
                    onClick: () => setText(ex),
                  }))}
                />
              </div>

              <textarea
                rows={5}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Ketik kalimat Bahasa Indonesia atau Mandarin..."
                className="font-hanzi-body mt-4 w-full resize-none bg-transparent text-lg leading-relaxed text-[var(--text-primary)] outline-none placeholder:font-sans placeholder:text-base placeholder:text-[var(--text-muted)]"
              />
            </div>

            <div className="mt-5 flex items-center justify-between border-t border-[var(--border-soft)] pt-4">
              <button
                type="button"
                onClick={() => {
                  if (successTimerRef.current !== null) {
                    window.clearTimeout(successTimerRef.current);
                    successTimerRef.current = null;
                  }
                  setJustSucceeded(false);
                  setText("");
                  setResult(null);
                  setErrorMsg("");
                }}
                className="rounded-lg px-2 py-1 text-sm font-medium text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
              >
                Bersihkan
              </button>

              <StatefulActionButton
                type="submit"
                variant="primary"
                size="lg"
                isLoading={isLoading}
                isSuccess={justSucceeded}
                loadingText="Menerjemahkan..."
                successText="Selesai"
                icon={<LanguagesIcon className="h-4 w-4" />}
              >
                Terjemahkan
              </StatefulActionButton>
            </div>
          </div>

          {/* Kolom Kanan: Hasil + Lawan Bicara */}
          <div className="flex flex-col justify-between bg-[var(--bg-subtle)]/35 p-6 lg:p-7">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-soft)] pb-4">
                <select
                  aria-label="Lawan Bicara"
                  value={audience}
                  onChange={(e) =>
                    setAudience(e.target.value as SentenceAudience)
                  }
                  className="studio-select h-11"
                >
                  {AUDIENCE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>

                {result?.translated_text && (
                  <motion.button
                    type="button"
                    whileTap={{ scale: 0.96 }}
                    onClick={() => void handleCopy()}
                    className="inline-flex h-9 items-center gap-2 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-3.5 text-sm font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
                  >
                    {copied ? (
                      <>
                        <CheckIcon className="h-4 w-4 text-[var(--ok-text)]" />
                        <span className="text-[var(--ok-text)]">Disalin</span>
                      </>
                    ) : (
                      <>
                        <CopyIcon className="h-4 w-4" />
                        <span>Salin</span>
                      </>
                    )}
                  </motion.button>
                )}
              </div>

              {isLoading ? (
                <div className="mt-6 space-y-3.5">
                  <div className="studio-shimmer h-9 w-3/4 rounded-lg" />
                  <div className="studio-shimmer h-5 w-1/2 rounded-lg" />
                </div>
              ) : result ? (
                <div className="mt-5 space-y-2.5">
                  <p
                    className={`text-3xl font-bold leading-snug text-[var(--text-primary)] lg:text-[34px] ${
                      containsCjk(result.translated_text)
                        ? "font-hanzi-display"
                        : "font-sans"
                    }`}
                  >
                    {result.translated_text}
                  </p>
                  {showPinyin && result.pinyin && (
                    <p className="font-mono-nums text-base font-medium text-[var(--accent)] lg:text-lg">
                      {result.pinyin}
                    </p>
                  )}
                </div>
              ) : (
                <p className="mt-7 text-base text-[var(--text-muted)]">
                  Hasil terjemahan adaptif sesuai lawan bicara akan tampil di
                  sini.
                </p>
              )}
            </div>

            {result && result.hanzi_tokens.length > 0 && (
              <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-[var(--border-soft)] pt-4 text-sm">
                <span className="text-[var(--text-muted)]">
                  Bedah karakter:
                </span>
                {result.hanzi_tokens.map((ch) => (
                  <motion.button
                    key={ch}
                    type="button"
                    whileHover={{ y: -2 }}
                    whileTap={{ scale: 0.96 }}
                    transition={CARD_SPRING}
                    onClick={() => onInspectHanzi(ch)}
                    className="font-hanzi-body rounded-lg bg-[var(--accent-soft)] px-2.5 py-1 text-base font-semibold text-[var(--accent)] transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
                  >
                    {ch}
                  </motion.button>
                ))}
                {result.hanzi_tokens.length > 1 && (
                  <InspectHanziButton
                    label="Bedah semua"
                    onClick={() => onInspectHanzi(result.hanzi_tokens.join(""))}
                  />
                )}
              </div>
            )}
          </div>
        </div>
          </form>
        </SpotlightCard>
      </div>

      <StudioHistoryBar<SentenceTranslateRequest, SentenceTranslateResponse>
        module="translator"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard title="Menganalisis register sosial & struktur tata bahasa..." />
      )}

      {/* Penjelasan di bawah bingkai utama */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          {/* Catatan Kesopanan Anti-Canggung (Tonal Inset tanpa garis tepi berlebih) */}
          <motion.div
            variants={resultUnfoldVariants}
            className="rounded-2xl bg-[var(--ok-bg)] p-5 lg:p-6"
          >
            <div className="flex items-start gap-3">
              <ShieldIcon className="mt-0.5 h-5 w-5 shrink-0 text-[var(--ok-text)]" />
              <div className="text-sm leading-relaxed lg:text-[15px]">
                <p className="font-semibold text-[var(--ok-text)]">
                  Catatan Kesopanan
                </p>
                <p className="mt-1 text-[var(--text-primary)] opacity-90">
                  {result.politeness_note}
                </p>
              </div>
            </div>
          </motion.div>

          {/* Hairline Bento 2 Kolom: Grammar Breakdown | Contoh Pembanding */}
          <div className="studio-bento-grid lg:grid-cols-2">
            {/* Grammar Breakdown */}
            <div className="bg-[var(--bg-canvas)]">
              <motion.div variants={resultUnfoldVariants} className="h-full">
                <SpotlightCard variant="flush" className="h-full p-6 lg:p-7">
                  <div className="border-b border-[var(--border-soft)] pb-4">
                    <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                      Grammar Breakdown
                    </h3>
                  </div>

                  <div className="mt-3 divide-y divide-[var(--border-soft)]">
                    {result.grammar_breakdown.map((item, idx) => {
                      const cjkPart = extractCjkOnly(item.segment);
                      return (
                        <motion.div
                          key={`${item.segment}-${idx}`}
                          whileHover={{ x: 2 }}
                          transition={CARD_SPRING}
                          className="flex items-start justify-between gap-4 py-3.5"
                        >
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2.5">
                              <span className="font-hanzi-body text-base font-bold text-[var(--text-primary)] lg:text-lg">
                                {item.segment}
                              </span>
                              {item.role && (
                                <span className="rounded-lg bg-[var(--bg-subtle)] px-2 py-0.5 text-xs font-medium text-[var(--text-secondary)]">
                                  {item.role}
                                </span>
                              )}
                            </div>
                            <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">
                              {item.note}
                            </p>
                          </div>
                          {containsCjk(cjkPart) && (
                            <InspectHanziButton
                              label="Bedah"
                              onClick={() => onInspectHanzi(cjkPart)}
                            />
                          )}
                        </motion.div>
                      );
                    })}
                  </div>
                </SpotlightCard>
              </motion.div>
            </div>

            {/* Contoh Kalimat Pembanding SQLite */}
            <div className="bg-[var(--bg-canvas)]">
              <motion.div variants={resultUnfoldVariants} className="h-full">
                <SpotlightCard variant="flush" className="h-full p-6 lg:p-7">
                  <div className="border-b border-[var(--border-soft)] pb-4">
                    <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                      Contoh Kalimat Pembanding
                    </h3>
                  </div>

                  {result.corpus_examples.length === 0 ? (
                    <p className="mt-4 text-sm text-[var(--text-muted)]">
                      Belum ada contoh kalimat pembanding yang cocok.
                    </p>
                  ) : (
                    <div className="mt-3 divide-y divide-[var(--border-soft)]">
                      {result.corpus_examples.map((ex, idx) => (
                        <div key={`${ex.mandarin}-${idx}`} className="py-3.5">
                          <p className="font-hanzi-body text-xl font-semibold text-[var(--text-primary)] lg:text-2xl">
                            {ex.mandarin}
                          </p>
                          {showPinyin && ex.pinyin && (
                            <p className="font-mono-nums mt-1 text-sm text-[var(--accent)]">
                              {ex.pinyin}
                            </p>
                          )}
                          <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {ex.indonesian}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </SpotlightCard>
              </motion.div>
            </div>
          </div>
        </motion.div>
      )}
    </div>
  );
}
