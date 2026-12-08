"use client";

import { FormEvent, useState } from "react";
import {
  CheckIcon,
  CopyIcon,
  LanguagesIcon,
  PenToolIcon,
  ShieldIcon,
} from "@/components/Icons";
import {
  containsCjk,
  extractCjkOnly,
  PinyinToggle,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { ApiError, translateSentenceStudio } from "@/lib/api";
import type {
  SentenceAudience,
  SentenceDirection,
  SentenceTranslateResponse,
} from "@/types/api";

interface SentenceStudioTabProps {
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
}

const DIRECTION_OPTIONS: { value: SentenceDirection; label: string }[] = [
  { value: "auto", label: "Otomatis" },
  { value: "id_to_zh", label: "Indonesia → Mandarin" },
  { value: "zh_to_id", label: "Mandarin → Indonesia" },
];

const AUDIENCE_OPTIONS: {
  value: SentenceAudience;
  label: string;
  hint: string;
}[] = [
  { value: "teman", label: "Teman Sebaya", hint: "Kasual & akrab (你)" },
  { value: "dosen_atasan", label: "Dosen / Atasan", hint: "Sopan & hormat (您)" },
  { value: "umum", label: "Pelayan / Umum", hint: "Netral & santun (请)" },
];

const QUICK_EXAMPLES = [
  "Maaf, saya terlambat datang ke kelas",
  "Permisi, apakah produk ini masih ada stok?",
  "服务员，请给我一份麻婆豆腐，少辣。",
];

export function SentenceStudioTab({
  onInspectHanzi,
  onUnauthorized,
}: SentenceStudioTabProps) {
  const [text, setText] = useState<string>("");
  const [direction, setDirection] = useState<SentenceDirection>("auto");
  const [audience, setAudience] = useState<SentenceAudience>("dosen_atasan");
  const [showPinyin, setShowPinyin] = useState<boolean>(true);

  const [result, setResult] = useState<SentenceTranslateResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [copied, setCopied] = useState<boolean>(false);

  async function runTranslate(customText?: string, overridePinyin?: boolean) {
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
    } catch (err) {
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

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runTranslate();
  }

  function handleTogglePinyin(next: boolean) {
    setShowPinyin(next);
    if (result && next && !result.pinyin && text.trim()) {
      void runTranslate(text, true);
    }
  }

  async function handleCopyTranslation() {
    if (!result?.translated_text) return;
    try {
      await navigator.clipboard.writeText(result.translated_text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard failure in restricted context
    }
  }

  return (
    <div className="space-y-6">
      {/* Form Terjemahan Kontekstual */}
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 pb-4">
          <div>
            <h2 className="text-lg font-bold tracking-tight text-zinc-900">
              Social Context &amp; Anti-Canggung Translator
            </h2>
            <p className="mt-0.5 text-xs text-stone-500">
              Terjemahan sesuai lawan bicara (teman vs dosen/atasan vs umum) dengan catatan tata bahasa dan kesopanan.
            </p>
          </div>
          <PinyinToggle checked={showPinyin} onChange={handleTogglePinyin} />
        </div>

        <div>
          <label
            htmlFor="studio-translate-text"
            className="mb-1.5 block text-xs font-semibold text-zinc-800"
          >
            Kalimat Sumber (Bahasa Indonesia atau Mandarin)
          </label>
          <textarea
            id="studio-translate-text"
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Contoh: Maaf Pak/Bu, saya izin bertanya tentang tugas hari ini..."
            className="font-cjk w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm text-zinc-900 outline-none transition placeholder:text-stone-400 focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100"
          />
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-stone-500">Contoh cepat:</span>
            {QUICK_EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => setText(ex)}
                className="font-cjk rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] text-stone-700 transition hover:border-red-200 hover:bg-red-50 hover:text-[#B91C1C]"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>

        <div className="grid gap-4 lg:grid-cols-12">
          {/* Arah Terjemahan */}
          <div className="lg:col-span-5">
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              Arah Terjemahan
            </label>
            <div className="grid grid-cols-3 gap-2">
              {DIRECTION_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setDirection(opt.value)}
                  className={`rounded-xl border px-2.5 py-2 text-xs font-semibold transition ${
                    direction === opt.value
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Lawan Bicara */}
          <div className="lg:col-span-7">
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              Lawan Bicara (Register Sosial)
            </label>
            <div className="grid gap-2 sm:grid-cols-3">
              {AUDIENCE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setAudience(opt.value)}
                  className={`rounded-xl border p-2.5 text-left transition ${
                    audience === opt.value
                      ? "border-[#B91C1C] bg-red-50 text-zinc-900 shadow-sm"
                      : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                  }`}
                >
                  <p className="text-xs font-bold">{opt.label}</p>
                  <p className="text-[11px] text-stone-500">{opt.hint}</p>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="flex justify-end pt-1">
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
          >
            <LanguagesIcon className="h-4 w-4" />
            <span>{isLoading ? "Menerjemahkan..." : "Terjemahkan Kontekstual"}</span>
          </button>
        </div>
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && (
        <StudioLoadingCard title="Menyusun terjemahan sesuai konteks kesopanan..." />
      )}

      {/* Hasil Terjemahan */}
      {!isLoading && result && (
        <div className="space-y-5">
          {/* Kartu Terjemahan Utama */}
          <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0 flex-1">
                <span className="inline-block rounded-lg bg-red-50 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-[#B91C1C]">
                  {result.direction === "id_to_zh"
                    ? "Indonesia → Mandarin"
                    : "Mandarin → Indonesia"}{" "}
                  &bull; {result.audience.replace("_", " / ")}
                </span>

                <p className="font-cjk mt-3 text-2xl font-bold leading-snug text-zinc-900 sm:text-3xl">
                  {result.translated_text}
                </p>

                {showPinyin && result.pinyin && (
                  <p className="mt-2 font-mono text-sm font-medium text-[#B91C1C]">
                    {result.pinyin}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={() => void handleCopyTranslation()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-xs font-semibold text-zinc-800 transition hover:bg-stone-50"
              >
                {copied ? (
                  <>
                    <CheckIcon className="h-3.5 w-3.5 text-emerald-700" />
                    <span className="text-emerald-700">Disalin</span>
                  </>
                ) : (
                  <>
                    <CopyIcon className="h-3.5 w-3.5" />
                    <span>Salin</span>
                  </>
                )}
              </button>
            </div>

            {/* Catatan Kesopanan Anti-Canggung */}
            <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4">
              <div className="flex items-start gap-2.5">
                <ShieldIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                <div className="text-xs leading-relaxed text-emerald-950">
                  <p className="font-bold">Catatan Kesopanan (Anti-Canggung)</p>
                  <p className="mt-0.5">{result.politeness_note}</p>
                </div>
              </div>
            </div>

            {/* Token Hanzi untuk Bedah Goresan */}
            {result.hanzi_tokens.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-stone-100 pt-4">
                <span className="text-[11px] font-semibold text-stone-500">
                  Bedah Hanzi:
                </span>
                {result.hanzi_tokens.map((ch) => (
                  <button
                    key={ch}
                    type="button"
                    onClick={() => onInspectHanzi(ch)}
                    className="font-cjk inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50/60 px-2.5 py-1 text-sm font-bold text-[#B91C1C] transition hover:bg-red-100"
                  >
                    <span>{ch}</span>
                    <PenToolIcon className="h-3 w-3" />
                  </button>
                ))}
                {result.hanzi_tokens.length > 1 && (
                  <button
                    type="button"
                    onClick={() => onInspectHanzi(result.hanzi_tokens.join(""))}
                    className="rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] font-semibold text-zinc-700 transition hover:bg-stone-100"
                  >
                    Bedah Semua Sekaligus
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Grammar Breakdown */}
            <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">
                Grammar Breakdown
              </h3>
              <div className="mt-3 space-y-2.5">
                {result.grammar_breakdown.map((item, idx) => {
                  const cjkPart = extractCjkOnly(item.segment);
                  return (
                    <div
                      key={`${item.segment}-${idx}`}
                      className="flex items-start justify-between gap-3 rounded-xl border border-stone-100 bg-stone-50/70 p-3"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-cjk text-sm font-bold text-zinc-900">
                            {item.segment}
                          </span>
                          {item.role && (
                            <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-semibold text-stone-600 ring-1 ring-stone-200">
                              {item.role}
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-stone-600">
                          {item.note}
                        </p>
                      </div>
                      {containsCjk(cjkPart) && (
                        <button
                          type="button"
                          onClick={() => onInspectHanzi(cjkPart)}
                          className="shrink-0 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-[#B91C1C] transition hover:bg-red-50"
                        >
                          Bedah
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Contoh Kalimat Pembanding SQLite */}
            <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">
                Contoh Kalimat Pembanding (SQLite)
              </h3>
              {result.corpus_examples.length === 0 ? (
                <p className="mt-3 text-xs text-stone-500">
                  Tidak ada kalimat pembanding di korpus lokal.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {result.corpus_examples.map((ex, idx) => (
                    <div
                      key={`${ex.mandarin}-${idx}`}
                      className="rounded-xl border border-stone-100 bg-stone-50/70 p-3"
                    >
                      <p className="font-cjk text-sm font-bold text-zinc-900">
                        {ex.mandarin}
                      </p>
                      {showPinyin && ex.pinyin && (
                        <p className="mt-0.5 font-mono text-[11px] text-[#B91C1C]">
                          {ex.pinyin}
                        </p>
                      )}
                      <p className="mt-1 text-xs text-stone-700">
                        {ex.indonesian}
                      </p>
                      {ex.grammar_note && (
                        <p className="mt-1 text-[11px] text-stone-500">
                          {ex.grammar_note}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
