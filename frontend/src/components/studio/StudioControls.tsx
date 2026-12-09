"use client";

import { motion } from "framer-motion";
import {
  AlertTriangleIcon,
  LockIcon,
  ShieldIcon,
  XIcon,
} from "@/components/Icons";
import { MODULE_TRANSITION, PILL_SPRING } from "@/lib/motion";

const CJK_CHAR_PATTERN =
  /[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/;
const CJK_GLOBAL_PATTERN =
  /[\u2e80-\u2eff\u2f00-\u2fdf\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+/g;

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
  const isActive = checked && !locked;

  return (
    <div className="flex flex-wrap items-center gap-2.5">
      <motion.button
        type="button"
        role="switch"
        aria-checked={isActive}
        disabled={isDisabled}
        whileTap={!isDisabled ? { scale: 0.97 } : undefined}
        title={
          locked
            ? lockReason
            : isActive
            ? "Sembunyikan Pinyin"
            : "Tampilkan Pinyin"
        }
        onClick={() => {
          if (!isDisabled) {
            onChange(!checked);
          }
        }}
        className={`inline-flex h-10 items-center gap-2.5 rounded-xl border px-4 text-sm font-medium transition-colors ${
          locked
            ? "cursor-not-allowed border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-muted)]"
            : isActive
            ? "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]"
            : "border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
        }`}
      >
        <span className="font-hanzi-display text-base font-bold leading-none">
          拼
        </span>
        <span>Pinyin</span>
        <span
          aria-hidden="true"
          className={`relative inline-flex h-[18px] w-8 shrink-0 items-center rounded-full p-[2px] transition-colors duration-200 ${
            isActive
              ? "justify-end bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.45)] dark:bg-emerald-400 dark:shadow-[0_0_10px_rgba(52,211,153,0.4)]"
              : "justify-start bg-[var(--border-strong)]"
          }`}
        >
          <motion.span
            layout
            transition={PILL_SPRING}
            className="h-3.5 w-3.5 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)]"
          />
        </span>
        <span className="font-mono-nums text-xs font-semibold uppercase">
          {isActive ? "ON" : "OFF"}
        </span>
      </motion.button>

      {locked && (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--warn-text)]">
          <LockIcon className="h-3.5 w-3.5 shrink-0" />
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
      <motion.div
        role="alert"
        initial={{ opacity: 0, y: -6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={MODULE_TRANSITION}
        className="rounded-2xl border border-[var(--warn-border)] bg-[var(--warn-bg)] p-5 text-[var(--warn-text)]"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <ShieldIcon className="mt-0.5 h-5 w-5 shrink-0 text-[var(--accent)]" />
            <div className="space-y-1.5 text-sm leading-relaxed">
              <p className="font-semibold text-[var(--text-primary)]">
                Di Luar Cakupan Modul
              </p>
              {lines.map((line, idx) => (
                <p key={idx} className="text-[var(--text-secondary)]">
                  {line}
                </p>
              ))}
            </div>
          </div>
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              className="rounded-lg p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
              aria-label="Tutup peringatan"
            >
              <XIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      </motion.div>
    );
  }

  return (
    <motion.div
      role="alert"
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={MODULE_TRANSITION}
      className="flex items-start justify-between gap-3 rounded-2xl border border-[var(--danger-border)] bg-[var(--danger-bg)] p-5 text-sm leading-relaxed text-[var(--danger-text)]"
    >
      <div className="flex items-start gap-3">
        <AlertTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-lg p-1.5 opacity-75 transition-opacity hover:opacity-100"
          aria-label="Tutup error"
        >
          <XIcon className="h-4 w-4" />
        </button>
      )}
    </motion.div>
  );
}

export function RelaxedNoticeBanner({
  notice,
}: {
  notice: string | null | undefined;
}) {
  if (!notice) {
    return null;
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={MODULE_TRANSITION}
      className="flex items-start gap-3 rounded-2xl border border-[var(--warn-border)] bg-[var(--warn-bg)] p-5 text-sm leading-relaxed text-[var(--warn-text)]"
    >
      <AlertTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
      <div>
        <span className="font-semibold">Penyesuaian Filter Otomatis: </span>
        <span className="text-[var(--text-primary)] opacity-90">{notice}</span>
      </div>
    </motion.div>
  );
}

export function StudioLoadingCard({
  title,
  subtitle = "Menyiapkan hasil untuk Anda...",
}: {
  title: string;
  subtitle?: string;
  variant?: "grid-2" | "grid-3" | "single";
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={MODULE_TRANSITION}
      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-5 py-4"
    >
      <div className="flex items-center gap-3">
        <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-[var(--accent)]" />
        <div>
          <p className="text-sm font-semibold text-[var(--text-primary)]">
            {title}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">{subtitle}</p>
        </div>
      </div>
    </motion.div>
  );
}
