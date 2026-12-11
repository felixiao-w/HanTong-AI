"use client";

import { motion } from "framer-motion";
import { ArrowRight, ChevronDown, History, Loader2, Trash2 } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import {
  AlertTriangleIcon,
  LockIcon,
  ShieldIcon,
  XIcon,
} from "@/components/Icons";
import {
  ApiError,
  deleteStudioModuleHistory,
  getStudioModuleHistory,
  getStudioModuleHistoryDetail,
  type StudioHistoryModule,
  type StudioModuleHistoryDetail,
  type StudioModuleHistorySummary,
} from "@/lib/api";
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
        className={`inline-flex h-9 items-center gap-2 rounded-xl px-3.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45 ${
          locked
            ? "cursor-not-allowed border border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-muted)]"
            : isActive
            ? "studio-liquid-pill border-[var(--ok-border)] text-[var(--ok-text)]"
            : "studio-liquid-pill text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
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
              className="rounded-lg p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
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
          className="rounded-lg p-1.5 opacity-75 transition-opacity hover:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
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

export interface StudioSegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  disabled?: boolean;
}

export interface StudioSegmentedControlProps<T extends string> {
  options: StudioSegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  layoutId: string;
  className?: string;
  buttonClassName?: string;
  ariaLabel?: string;
}

export function StudioSegmentedControl<T extends string>({
  options,
  value,
  onChange,
  layoutId,
  className = "",
  buttonClassName = "",
  ariaLabel,
}: StudioSegmentedControlProps<T>) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={`studio-segmented ${className}`.trim()}
    >
      {options.map((opt) => {
        const active = value === opt.value;
        return (
          <button
            key={opt.value}
            type="button"
            disabled={opt.disabled}
            aria-pressed={active}
            onClick={() => {
              if (!opt.disabled) {
                onChange(opt.value);
              }
            }}
            className={`relative flex h-9 items-center justify-center rounded-[9px] px-3.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:pointer-events-none disabled:opacity-45 ${
              active
                ? "text-[var(--text-primary)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            } ${buttonClassName}`.trim()}
          >
            {active && (
              <motion.div
                layoutId={layoutId}
                transition={PILL_SPRING}
                className="studio-segmented-active pointer-events-none absolute inset-0 rounded-[9px]"
              />
            )}
            <span className="relative z-10">{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export interface StudioPresetItem {
  label: string;
  value?: string;
  onClick: () => void;
}

export interface StudioPresetStripProps {
  label: string;
  items: StudioPresetItem[];
  activeValue?: string;
  className?: string;
}

export function StudioPresetStrip({
  label,
  items,
  activeValue,
  className = "",
}: StudioPresetStripProps) {
  return (
    <p className={`text-sm text-[var(--text-muted)] ${className}`.trim()}>
      <span>{label}: </span>
      {items.map((item, idx) => {
        const itemKey = item.value ?? item.label;
        const isActive =
          activeValue !== undefined &&
          (item.value === activeValue || item.label === activeValue);

        return (
          <span key={itemKey}>
            <button
              type="button"
              onClick={item.onClick}
              className={`rounded-sm underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--accent)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                isActive
                  ? "font-semibold text-[var(--accent)]"
                  : "font-medium text-[var(--text-secondary)]"
              }`}
            >
              {item.label}
            </button>
            {idx < items.length - 1 && (
              <span className="mx-2 text-[var(--text-muted)]">&middot;</span>
            )}
          </span>
        );
      })}
    </p>
  );
}

export interface StudioEmptyStateProps {
  message: ReactNode;
  title?: string;
  action?: ReactNode;
  className?: string;
}

export function StudioEmptyState({
  message,
  title,
  action,
  className = "",
}: StudioEmptyStateProps) {
  return (
    <div
      className={`rounded-2xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] p-10 text-center text-sm text-[var(--text-muted)] ${className}`.trim()}
    >
      {title && (
        <p className="mb-1.5 text-base font-semibold text-[var(--text-primary)]">
          {title}
        </p>
      )}
      <div>{message}</div>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export interface InspectHanziButtonProps {
  onClick: () => void;
  label?: string;
  compact?: boolean;
  className?: string;
}

export function InspectHanziButton({
  onClick,
  label = "Bedah Hanzi",
  compact = false,
  className = "",
}: InspectHanziButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`studio-liquid-pill-inline group inline-flex shrink-0 items-center gap-1 font-medium text-[var(--accent)] hover:text-[var(--accent-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
        compact ? "h-8 rounded-lg px-2.5 text-xs" : "h-9 rounded-xl px-3 text-sm"
      } ${className}`.trim()}
    >
      <span>{label}</span>
      <ArrowRight
        aria-hidden="true"
        className="h-3.5 w-3.5 shrink-0 transition-transform duration-150 group-hover:translate-x-0.5"
      />
    </button>
  );
}

export interface StudioHistoryBarProps<
  TReq = Record<string, unknown>,
  TRes = Record<string, unknown>,
> {
  module: StudioHistoryModule;
  refreshKey: number;
  onSelect: (detail: StudioModuleHistoryDetail<TReq, TRes>) => void;
  onUnauthorized: () => void;
  className?: string;
}

export function StudioHistoryBar<
  TReq = Record<string, unknown>,
  TRes = Record<string, unknown>,
>({
  module,
  refreshKey,
  onSelect,
  onUnauthorized,
  className = "",
}: StudioHistoryBarProps<TReq, TRes>) {
  const [items, setItems] = useState<StudioModuleHistorySummary[]>([]);
  const [expanded, setExpanded] = useState<boolean>(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");

  const loadHistory = useCallback(
    async (isActiveRef?: { current: boolean }) => {
      try {
        const rows = await getStudioModuleHistory(module, 15);
        if (isActiveRef && !isActiveRef.current) {
          return;
        }
        setItems(rows);
        setErrorMsg("");
      } catch (err) {
        if (isActiveRef && !isActiveRef.current) {
          return;
        }
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
        }
      }
    },
    [module, onUnauthorized]
  );

  useEffect(() => {
    const activeRef = { current: true };
    void loadHistory(activeRef);
    return () => {
      activeRef.current = false;
    };
  }, [loadHistory, refreshKey]);

  async function handleSelect(itemId: string) {
    if (activeId || deletingId === itemId) {
      return;
    }
    setActiveId(itemId);
    setErrorMsg("");
    try {
      const detail = await getStudioModuleHistoryDetail<TReq, TRes>(itemId);
      onSelect(detail);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setErrorMsg(
        err instanceof ApiError ? err.message : "Gagal memuat riwayat tersimpan."
      );
    } finally {
      setActiveId(null);
    }
  }

  async function handleDelete(itemId: string) {
    if (deletingId || activeId === itemId) {
      return;
    }
    setDeletingId(itemId);
    setErrorMsg("");
    try {
      await deleteStudioModuleHistory(itemId);
      setItems((prev) => prev.filter((item) => item.id !== itemId));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setErrorMsg(
        err instanceof ApiError ? err.message : "Gagal menghapus riwayat."
      );
    } finally {
      setDeletingId(null);
    }
  }

  if (items.length === 0) {
    return null;
  }

  const hasOverflow = items.length > 4;
  const visibleItems = expanded ? items : items.slice(0, 4);

  return (
    <div
      className={`rounded-xl border border-[var(--border-soft)] bg-[var(--bg-surface)] px-3.5 py-2.5 ${className}`.trim()}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium text-[var(--text-muted)]">
            <History aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent)]" />
            <span>
              Riwayat Terbaru (
              <span className="font-mono-nums">{items.length}</span>)
            </span>
          </span>

          <div className="flex flex-wrap items-center gap-1.5">
            {visibleItems.map((item) => {
              const isBusy = activeId === item.id;
              const isDeleting = deletingId === item.id;
              return (
                <div
                  key={item.id}
                  className="inline-flex max-w-[260px] items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] text-xs transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-canvas)]"
                >
                  <button
                    type="button"
                    disabled={Boolean(activeId) || isDeleting}
                    onClick={() => void handleSelect(item.id)}
                    title={item.title}
                    className="inline-flex h-7 min-w-0 items-center gap-1.5 rounded-l-lg px-2.5 font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:pointer-events-none disabled:opacity-50"
                  >
                    {isBusy && (
                      <Loader2
                        aria-hidden="true"
                        className="h-3 w-3 shrink-0 animate-spin text-[var(--accent)]"
                      />
                    )}
                    <span className="truncate">{item.title}</span>
                  </button>
                  <button
                    type="button"
                    disabled={isDeleting || isBusy}
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDelete(item.id);
                    }}
                    title="Hapus riwayat ini"
                    aria-label={`Hapus riwayat ${item.title}`}
                    className="inline-flex h-7 w-6 shrink-0 items-center justify-center rounded-r-lg border-l border-[var(--border-soft)] text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:pointer-events-none disabled:opacity-45"
                  >
                    {isDeleting ? (
                      <Loader2
                        aria-hidden="true"
                        className="h-3 w-3 animate-spin"
                      />
                    ) : (
                      <Trash2 aria-hidden="true" className="h-3 w-3" />
                    )}
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        {hasOverflow && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg px-2 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
          >
            <span>{expanded ? "Ringkas" : "Semua"}</span>
            <ChevronDown
              aria-hidden="true"
              className={`h-3.5 w-3.5 transition-transform duration-150 ${
                expanded ? "rotate-180" : "rotate-0"
              }`}
            />
          </button>
        )}
      </div>

      {errorMsg && (
        <p className="mt-1.5 text-xs text-[var(--danger-text)]">{errorMsg}</p>
      )}
    </div>
  );
}
