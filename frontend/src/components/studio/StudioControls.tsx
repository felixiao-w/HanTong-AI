"use client";

import {
  AlertTriangleIcon,
  LockIcon,
  ShieldIcon,
  XIcon,
} from "@/components/Icons";

const CJK_CHAR_PATTERN = /[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/;
const CJK_GLOBAL_PATTERN = /[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+/g;

export function containsCjk(text: string): boolean {
  return CJK_CHAR_PATTERN.test(text || "");
}

export function extractCjkOnly(text: string): string {
  const matches = (text || "").match(CJK_GLOBAL_PATTERN);
  return matches ? matches.join("") : "";
}

interface PinyinToggleProps {
  checked: boolean;
  onChange: (nextValue: boolean) => void;
  locked?: boolean;
  lockReason?: string;
  disabled?: boolean;
}

export function PinyinToggle({
  checked,
  onChange,
  locked = false,
  lockReason = "Mode Ujian: Pinyin dinonaktifkan",
  disabled = false,
}: PinyinToggleProps) {
  const isDisabled = disabled || locked;

  return (
    <div className="flex flex-wrap items-center gap-2.5">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={isDisabled}
        onClick={() => {
          if (!isDisabled) {
            onChange(!checked);
          }
        }}
        className={`inline-flex items-center gap-2.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
          locked
            ? "cursor-not-allowed border-stone-200 bg-stone-100 text-stone-500"
            : checked
            ? "border-emerald-300 bg-emerald-50 text-emerald-900 hover:bg-emerald-100/70"
            : "border-stone-300 bg-white text-stone-700 hover:bg-stone-50"
        }`}
      >
        <span className="text-[11px] uppercase tracking-wide">Pinyin</span>
        <span
          className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors ${
            checked && !locked ? "bg-emerald-600" : "bg-stone-300"
          }`}
        >
          <span
            className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform ${
              checked && !locked ? "translate-x-[18px]" : "translate-x-[3px]"
            }`}
          />
        </span>
        <span className="font-mono text-[11px]">
          {checked && !locked ? "ON" : "OFF"}
        </span>
      </button>

      {locked && (
        <span className="inline-flex items-center gap-1 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-900">
          <LockIcon className="h-3.5 w-3.5 shrink-0 text-amber-700" />
          <span>{lockReason}</span>
        </span>
      )}
    </div>
  );
}

interface StudioErrorBannerProps {
  message: string;
  onDismiss?: () => void;
}

export function StudioErrorBanner({ message, onDismiss }: StudioErrorBannerProps) {
  if (!message) {
    return null;
  }

  const isGuardrail =
    message.includes("6 modul resmi") ||
    message.toLowerCase().includes("di luar fungsi");

  if (isGuardrail) {
    const lines = message
      .split("\n")
      .map((line) => line.replace(/\*\*/g, "").trim())
      .filter(Boolean);

    return (
      <div
        role="alert"
        className="rounded-2xl border border-amber-300 bg-amber-50/90 p-4 text-amber-950 shadow-sm"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <ShieldIcon className="mt-0.5 h-5 w-5 shrink-0 text-[#B91C1C]" />
            <div className="space-y-1.5 text-xs leading-relaxed">
              <p className="font-bold text-zinc-900">
                Pembatasan Domain Aktif (Strict Guardrail)
              </p>
              {lines.map((line, idx) => (
                <p key={idx} className="text-stone-700">
                  {line}
                </p>
              ))}
            </div>
          </div>
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              className="rounded-lg p-1 text-stone-500 transition hover:bg-amber-100 hover:text-zinc-900"
              aria-label="Tutup peringatan"
            >
              <XIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs leading-relaxed text-red-900"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#B91C1C]" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-lg p-1 text-red-700 transition hover:bg-red-100"
          aria-label="Tutup error"
        >
          <XIcon className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}

export function RelaxedNoticeBanner({ notice }: { notice: string | null | undefined }) {
  if (!notice) {
    return null;
  }

  return (
    <div className="flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-xs leading-relaxed text-amber-950">
      <AlertTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
      <div>
        <span className="font-semibold">Penyesuaian Filter Otomatis: </span>
        <span>{notice}</span>
      </div>
    </div>
  );
}

export function StudioLoadingCard({
  title,
  subtitle = "Mengambil data terstruktur dari SQLite dan menyusun analisis...",
}: {
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
      <div className="flex items-center gap-3">
        <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-[#B91C1C] border-t-transparent" />
        <div>
          <p className="text-sm font-semibold text-zinc-900">{title}</p>
          <p className="text-xs text-stone-500">{subtitle}</p>
        </div>
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <div className="h-24 animate-pulse rounded-xl bg-stone-100" />
        <div className="h-24 animate-pulse rounded-xl bg-stone-100" />
      </div>
    </div>
  );
}
