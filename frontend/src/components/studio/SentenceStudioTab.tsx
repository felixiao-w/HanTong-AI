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
  FormattedAiText,
  InspectHanziButton,
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  type SentenceAudience,
  type SentenceCorpusExample,
  type SentenceDirection,
  type SentenceStudioHandoffPayload,
  type SentenceTranslateRequest,
  type SentenceTranslateResponse,
  type StudioModuleHistoryDetail,
  translateSentenceStudio,
} from "@/lib/api";
import {
  CARD_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";

export type SentenceExternalHandoff = SentenceStudioHandoffPayload & {
  id: number;
};

interface SentenceStudioTabProps {
  showPinyin: boolean;
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
  externalHandoff?: SentenceExternalHandoff | null;
  onConsumeExternalHandoff?: () => void;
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

const CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Semua Situasi" },
  { value: "Daily Conversation", label: "Percakapan Harian" },
  { value: "Food and Drinks", label: "Makanan & Minuman" },
  { value: "Travel and Transportation", label: "Perjalanan & Transportasi" },
  { value: "Shopping", label: "Belanja" },
  { value: "Politeness", label: "Kesopanan" },
  { value: "Greetings", label: "Sapaan" },
  { value: "Time and Date", label: "Waktu & Tanggal" },
  { value: "Questions", label: "Pertanyaan" },
  { value: "Family", label: "Keluarga" },
  { value: "Work and Career", label: "Kerja & Karier" },
  { value: "Education", label: "Pendidikan" },
  { value: "Health and Body", label: "Kesehatan & Tubuh" },
  { value: "Places and Direction", label: "Tempat & Arah" },
  { value: "Weather and Nature", label: "Cuaca & Alam" },
  { value: "Personal Info", label: "Informasi Pribadi" },
];

const PLACEHOLDER_GRAMMAR_NOTE_LOWER =
  "pola tata bahasa khusus belum teridentifikasi.";

const CATEGORY_LABEL_BY_KEY: Record<string, string> = {
  ...Object.fromEntries(
    CATEGORY_OPTIONS.filter((opt) => opt.value).map((opt) => [
      opt.value.toLowerCase(),
      opt.label,
    ])
  ),
  philosophy: "Filosofi",
};

function normalizeRestoredCategory(raw?: string | null): string {
  const cleaned = (raw || "").trim();
  if (!cleaned || cleaned.toLowerCase() === "all") {
    return "";
  }
  const lower = cleaned.toLowerCase();
  const match = CATEGORY_OPTIONS.find(
    (opt) => opt.value && opt.value.toLowerCase() === lower
  );
  return match ? match.value : "";
}

function extractExampleCategories(ex: SentenceCorpusExample): string[] {
  const rawList =
    Array.isArray(ex.categories) && ex.categories.length > 0
      ? ex.categories
      : (ex.category || "").split(/[;,\n]+/);
  const seen = new Set<string>();
  const result: string[] = [];
  for (const item of rawList) {
    const trimmed = String(item || "").trim();
    if (!trimmed) {
      continue;
    }
    const key = trimmed.toLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    result.push(CATEGORY_LABEL_BY_KEY[key] ?? trimmed);
    if (result.length >= 2) {
      break;
    }
  }
  return result;
}

function getScriptBadge(
  scriptType?: string
): { label: string; tone: "simplified" | "traditional" | "mixed" } | null {
  const norm = (scriptType || "").trim().toLowerCase();
  if (norm === "simplified") {
    return { label: "Sederhana", tone: "simplified" };
  }
  if (norm === "traditional") {
    return { label: "Tradisional", tone: "traditional" };
  }
  if (norm === "mixed") {
    return { label: "Campuran", tone: "mixed" };
  }
  return null;
}

function getCleanGrammarNote(ex: SentenceCorpusExample): string {
  if (ex.has_meaningful_grammar === false) {
    return "";
  }
  const trimmed = (ex.grammar_note || "").trim();
  if (!trimmed || trimmed.toLowerCase() === PLACEHOLDER_GRAMMAR_NOTE_LOWER) {
    return "";
  }
  return trimmed;
}

const QUICK_EXAMPLES = [
  "Maaf, saya terlambat datang ke kelas",
  "Permisi, apakah produk ini masih ada stok?",
  "服务员，请给我一份麻婆豆腐，少辣。",
];

export function SentenceStudioTab({
  showPinyin,
  onInspectHanzi,
  onUnauthorized,
  externalHandoff = null,
  onConsumeExternalHandoff,
}: SentenceStudioTabProps) {
  const [text, setText] = useState<string>("");
  const [direction, setDirection] = useState<SentenceDirection>("auto");
  const [category, setCategory] = useState<string>("");
  const [audience, setAudience] = useState<SentenceAudience>("dosen_atasan");

  const [result, setResult] = useState<SentenceTranslateResponse | null>(null);
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [copied, setCopied] = useState<boolean>(false);
  const successTimerRef = useRef<number | null>(null);
  const lastHandledHandoffIdRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  async function runTranslate(
    customText?: string,
    overridePinyin?: boolean,
    overrideCategory?: string,
    overrideDirection?: SentenceDirection,
    overrideAudience?: SentenceAudience
  ) {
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
    const effectiveCategory = (overrideCategory ?? category).trim();
    const targetDirection = overrideDirection ?? direction;
    const targetAudience = overrideAudience ?? audience;
    setErrorMsg("");
    setIsLoading(true);
    setCopied(false);

    try {
      const res = await translateSentenceStudio({
        text: targetText,
        direction: targetDirection,
        audience: targetAudience,
        show_pinyin: targetPinyin,
        category:
          effectiveCategory && effectiveCategory.toLowerCase() !== "all"
            ? effectiveCategory
            : undefined,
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

  // Hidrasi instan saat tombol "Buka di Sentence Translator" diklik dari Asisten HanTong
  useEffect(() => {
    if (!externalHandoff) {
      return;
    }
    if (lastHandledHandoffIdRef.current === externalHandoff.id) {
      return;
    }
    lastHandledHandoffIdRef.current = externalHandoff.id;

    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);
    setCopied(false);
    setErrorMsg("");

    const nextDirection: SentenceDirection =
      externalHandoff.direction === "id_to_zh" ||
      externalHandoff.direction === "zh_to_id" ||
      externalHandoff.direction === "auto"
        ? externalHandoff.direction
        : externalHandoff.result?.direction === "id_to_zh" ||
          externalHandoff.result?.direction === "zh_to_id"
        ? externalHandoff.result.direction
        : "auto";
    const nextAudience: SentenceAudience =
      externalHandoff.audience === "teman" ||
      externalHandoff.audience === "dosen_atasan" ||
      externalHandoff.audience === "umum"
        ? externalHandoff.audience
        : externalHandoff.result?.audience === "teman" ||
          externalHandoff.result?.audience === "dosen_atasan" ||
          externalHandoff.result?.audience === "umum"
        ? externalHandoff.result.audience
        : "umum";
    const nextCategory = normalizeRestoredCategory(externalHandoff.category);
    const nextSource = (
      externalHandoff.source_text ||
      externalHandoff.text ||
      externalHandoff.result?.source_text ||
      ""
    ).trim();

    setText(nextSource);
    setDirection(nextDirection);
    setAudience(nextAudience);
    setCategory(nextCategory);

    if (externalHandoff.result?.translated_text?.trim()) {
      setIsLoading(false);
      setResult(externalHandoff.result);
    } else if (nextSource) {
      void runTranslate(
        nextSource,
        showPinyin,
        nextCategory,
        nextDirection,
        nextAudience
      );
    }

    onConsumeExternalHandoff?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalHandoff, onConsumeExternalHandoff, showPinyin]);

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
    setCategory(normalizeRestoredCategory(req.category));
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
      {/* Split Editorial Workbench (Input <-> Hasil) */}
      <div className="hsk-glass-liquid">
        <form onSubmit={handleSubmit} className="relative z-10">
          <div className="grid grid-cols-1 divide-y divide-[var(--border-soft)] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
            {/* Kolom Kiri: Sumber */}
            <div className="flex flex-col justify-between p-6 lg:p-7">
              <div>
                <div className="space-y-3 border-b border-[var(--border-soft)] pb-4">
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <select
                      aria-label="Arah Terjemahan"
                      value={direction}
                      onChange={(e) =>
                        setDirection(e.target.value as SentenceDirection)
                      }
                      className="studio-select hsk-clear-select h-11 w-full"
                    >
                      {DIRECTION_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>

                    <select
                      aria-label="Situasi Kalimat"
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="studio-select hsk-clear-select h-11 w-full"
                    >
                      {CATEGORY_OPTIONS.map((opt) => (
                        <option key={opt.value || "all"} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-medium text-[var(--text-muted)]">
                      Contoh:
                    </span>
                    {QUICK_EXAMPLES.map((ex, idx) => {
                      const active = text === ex;
                      return (
                        <button
                          key={ex}
                          type="button"
                          title={ex}
                          data-selected={active ? "true" : undefined}
                          onClick={() => setText(ex)}
                          style={
                            active ? { color: "rgb(var(--mod-rgb))" } : undefined
                          }
                          className="hsk-clear-tile font-mono-nums inline-flex h-8 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                        >
                          #{idx + 1}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="hsk-clear-tile mt-4 rounded-2xl p-4">
                  <textarea
                    rows={5}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Ketik kalimat Bahasa Indonesia atau Mandarin..."
                    className="font-hanzi-body w-full resize-none bg-transparent text-lg leading-relaxed text-[var(--text-primary)] outline-none placeholder:font-sans placeholder:text-base placeholder:text-[var(--text-muted)]"
                  />
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between gap-3 border-t border-[var(--border-soft)] pt-4">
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
                  className="hsk-clear-tile inline-flex h-11 items-center rounded-xl px-4 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-45"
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
            <div className="flex flex-col justify-between p-6 lg:p-7">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-[var(--border-soft)] pb-4">
                  <select
                    aria-label="Lawan Bicara"
                    value={audience}
                    onChange={(e) =>
                      setAudience(e.target.value as SentenceAudience)
                    }
                    className="studio-select hsk-clear-select h-11 min-w-0 flex-1 sm:flex-initial"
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
                      className="hsk-clear-tile inline-flex h-11 shrink-0 items-center gap-2 rounded-xl px-3.5 text-sm font-medium text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-45"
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

                <div className="hsk-clear-tile mt-4 flex min-h-[168px] flex-col justify-center rounded-2xl p-5">
                  {isLoading ? (
                    <div className="space-y-3.5">
                      <div className="studio-shimmer h-9 w-3/4 rounded-lg" />
                      <div className="studio-shimmer h-5 w-1/2 rounded-lg" />
                    </div>
                  ) : result ? (
                    <div className="space-y-2.5">
                      <p
                        className={`text-xl font-medium leading-relaxed text-[var(--text-primary)] sm:text-2xl ${
                          containsCjk(result.translated_text)
                            ? "font-hanzi-display"
                            : "font-sans"
                        }`}
                      >
                        {result.translated_text}
                      </p>
                      {showPinyin && result.pinyin && (
                        <p
                          style={{ color: "rgb(var(--mod-rgb))" }}
                          className="font-mono-nums text-base font-medium lg:text-lg"
                        >
                          {result.pinyin}
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className="text-base text-[var(--text-muted)]">
                      Hasil terjemahan adaptif sesuai lawan bicara akan tampil
                      di sini.
                    </p>
                  )}
                </div>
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
                      whileTap={{ scale: 0.96 }}
                      transition={CARD_SPRING}
                      onClick={() => onInspectHanzi(ch)}
                      className="hsk-clear-tile font-hanzi-body inline-flex h-10 min-w-[40px] items-center justify-center rounded-xl px-3 text-base font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-45"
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
          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Catatan Kesopanan */}
          <motion.div
            variants={resultUnfoldVariants}
            className="hsk-glass-liquid hsk-glass-liquid-accent p-6"
          >
            <div className="relative z-10 flex items-start gap-3.5">
              <span
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border"
                style={{
                  borderColor: "rgba(var(--mod-rgb), 0.28)",
                  backgroundColor: "rgba(var(--mod-rgb), 0.12)",
                  color: "rgb(var(--mod-rgb))",
                }}
              >
                <ShieldIcon className="h-4 w-4" />
              </span>
              <div className="text-sm leading-relaxed lg:text-[15px]">
                <p className="font-semibold text-[var(--text-primary)]">
                  Catatan Kesopanan
                </p>
                <FormattedAiText
                  text={result.politeness_note}
                  className="mt-1.5 text-[var(--text-secondary)]"
                />
              </div>
            </div>
          </motion.div>

          {/* 2 Kolom Hasil Analisis: Bedah Tata Bahasa | Contoh Kalimat Pembanding */}
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Bedah Tata Bahasa */}
            <motion.div
              variants={resultUnfoldVariants}
              className="hsk-glass-liquid p-6 lg:p-7"
            >
              <div className="relative z-10 space-y-4">
                <div className="border-b border-[var(--border-soft)] pb-4">
                  <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                    Bedah Tata Bahasa
                  </h3>
                </div>

                <div className="space-y-3">
                  {result.grammar_breakdown.map((item, idx) => {
                    const cjkPart = extractCjkOnly(item.segment);
                    return (
                      <div
                        key={`${item.segment}-${idx}`}
                        tabIndex={0}
                        className="hsk-clear-tile flex items-start justify-between gap-4 rounded-2xl p-4 focus-visible:outline-none sm:p-5"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2.5">
                            <span className="font-hanzi-body text-base font-bold text-[var(--text-primary)] lg:text-lg">
                              {item.segment}
                            </span>
                            {item.role && (
                              <span
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="hsk-clear-tile rounded-lg px-2.5 py-0.5 text-xs font-semibold"
                              >
                                {item.role}
                              </span>
                            )}
                          </div>
                          <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {item.note}
                          </p>
                        </div>
                        {containsCjk(cjkPart) && (
                          <InspectHanziButton
                            label="Bedah"
                            compact
                            onClick={() => onInspectHanzi(cjkPart)}
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </motion.div>

            {/* Contoh Kalimat Pembanding */}
            <motion.div
              variants={resultUnfoldVariants}
              className="hsk-glass-liquid p-6 lg:p-7"
            >
              <div className="relative z-10 space-y-4">
                <div className="border-b border-[var(--border-soft)] pb-4">
                  <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                    Contoh Kalimat Pembanding
                  </h3>
                </div>

                {result.corpus_examples.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-[var(--border-soft)] px-5 py-8 text-center text-sm text-[var(--text-secondary)]">
                    Belum ada contoh kalimat pembanding yang cocok.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {result.corpus_examples.map((ex, idx) => {
                      const scriptBadge = getScriptBadge(ex.script_type);
                      const categoryTags = extractExampleCategories(ex);
                      const cleanGrammarNote = getCleanGrammarNote(ex);
                      const cjkExample = extractCjkOnly(ex.mandarin);

                      return (
                        <div
                          key={`${ex.sentence_id || ex.mandarin}-${idx}`}
                          tabIndex={0}
                          className="hsk-clear-tile rounded-2xl px-4 py-4 focus-visible:outline-none sm:px-5"
                        >
                          {(scriptBadge ||
                            categoryTags.length > 0 ||
                            containsCjk(cjkExample)) && (
                            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-1.5">
                                {scriptBadge && (
                                  <span
                                    style={
                                      scriptBadge.tone === "traditional"
                                        ? { color: "rgb(var(--mod-rgb))" }
                                        : undefined
                                    }
                                    className={`hsk-clear-tile inline-flex items-center rounded-lg px-2 py-0.5 text-[11px] font-semibold ${
                                      scriptBadge.tone === "traditional"
                                        ? ""
                                        : scriptBadge.tone === "mixed"
                                        ? "text-[var(--warn-text)]"
                                        : "text-[var(--text-secondary)]"
                                    }`}
                                  >
                                    {scriptBadge.label}
                                  </span>
                                )}
                                {categoryTags.map((tag) => (
                                  <span
                                    key={tag}
                                    className="hsk-clear-tile inline-flex items-center rounded-lg px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]"
                                  >
                                    {tag}
                                  </span>
                                ))}
                              </div>

                              {containsCjk(cjkExample) && (
                                <InspectHanziButton
                                  label="Bedah"
                                  compact
                                  onClick={() => onInspectHanzi(cjkExample)}
                                />
                              )}
                            </div>
                          )}

                          <p className="font-hanzi-body text-xl font-semibold text-[var(--text-primary)] lg:text-2xl">
                            {ex.mandarin}
                          </p>
                          {showPinyin && ex.pinyin && (
                            <p
                              style={{ color: "rgb(var(--mod-rgb))" }}
                              className="font-mono-nums mt-1 text-sm font-medium"
                            >
                              {ex.pinyin}
                            </p>
                          )}
                          <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {ex.indonesian}
                          </p>

                          {cleanGrammarNote && (
                            <div className="mt-2.5 border-t border-[var(--border-soft)] pt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                              <span className="font-semibold text-[var(--text-primary)]">
                                Catatan Tata Bahasa:{" "}
                              </span>
                              <span>{cleanGrammarNote}</span>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        </motion.div>
      )}
    </div>
  );
}
