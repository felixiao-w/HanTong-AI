"use client";

import { motion } from "framer-motion";
import {
  ArrowRight,
  ChevronDown,
  Clock,
  History,
  Loader2,
  Trash2,
} from "lucide-react";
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

const INLINE_MARKDOWN_PATTERN =
  /(\*\*([^*\n]+)\*\*|__([^_\n]+)__|`([^`\n]+)`|\*(?!\s)([^*\n]+?)(?<!\s)\*)/g;

function renderInlineMarkdownTokens(raw: string, keyPrefix: string): ReactNode[] {
  if (!raw) {
    return [];
  }
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null = null;
  let tokenIdx = 0;
  INLINE_MARKDOWN_PATTERN.lastIndex = 0;

  while ((match = INLINE_MARKDOWN_PATTERN.exec(raw)) !== null) {
    if (match.index > lastIndex) {
      const plain = raw.slice(lastIndex, match.index).replace(/\*\*/g, "");
      if (plain) {
        nodes.push(plain);
      }
    }

    if (match[2] !== undefined || match[3] !== undefined) {
      const inner = (match[2] ?? match[3] ?? "").replace(/\*\*/g, "");
      nodes.push(
        <strong
          key={`${keyPrefix}-b-${tokenIdx}`}
          className="font-semibold text-[var(--text-primary)]"
        >
          {inner}
        </strong>
      );
    } else if (match[4] !== undefined) {
      const inner = match[4].replace(/\*\*/g, "");
      nodes.push(
        <span
          key={`${keyPrefix}-c-${tokenIdx}`}
          className="font-medium text-[var(--text-primary)]"
        >
          {inner}
        </span>
      );
    } else if (match[5] !== undefined) {
      const inner = match[5].replace(/\*\*/g, "");
      nodes.push(
        <em key={`${keyPrefix}-i-${tokenIdx}`} className="italic">
          {inner}
        </em>
      );
    }

    lastIndex = match.index + match[0].length;
    tokenIdx += 1;
  }

  if (lastIndex < raw.length) {
    const tail = raw.slice(lastIndex).replace(/\*\*/g, "");
    if (tail) {
      nodes.push(tail);
    }
  }

  return nodes;
}

export function FormattedAiText({
  text,
  className = "",
}: {
  text: string;
  className?: string;
}) {
  if (!text || !text.trim()) {
    return null;
  }

  const normalized = text.replace(/\r\n?/g, "\n").trim();
  const blocks = normalized
    .split(/\n\s*\n+/)
    .map((block) => block.trim())
    .filter(Boolean);

  const renderedBlocks: ReactNode[] = [];

  blocks.forEach((block, blockIdx) => {
    const lines = block
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);

    let lineIdx = 0;
    let groupIdx = 0;

    while (lineIdx < lines.length) {
      const current = lines[lineIdx];

      if (/^\d+\.\s+/.test(current)) {
        const items: string[] = [];
        while (lineIdx < lines.length && /^\d+\.\s+/.test(lines[lineIdx])) {
          items.push(lines[lineIdx].replace(/^\d+\.\s+/, ""));
          lineIdx += 1;
        }
        renderedBlocks.push(
          <ol
            key={`b-${blockIdx}-ol-${groupIdx}`}
            className="list-decimal space-y-1.5 pl-5 marker:text-[var(--text-muted)]"
          >
            {items.map((itemText, itemIdx) => (
              <li key={`b-${blockIdx}-ol-${groupIdx}-${itemIdx}`}>
                {renderInlineMarkdownTokens(
                  itemText,
                  `b-${blockIdx}-ol-${groupIdx}-${itemIdx}`
                )}
              </li>
            ))}
          </ol>
        );
      } else if (/^[-*•]\s+/.test(current)) {
        const items: string[] = [];
        while (lineIdx < lines.length && /^[-*•]\s+/.test(lines[lineIdx])) {
          items.push(lines[lineIdx].replace(/^[-*•]\s+/, ""));
          lineIdx += 1;
        }
        renderedBlocks.push(
          <ul
            key={`b-${blockIdx}-ul-${groupIdx}`}
            className="list-disc space-y-1.5 pl-5 marker:text-[var(--text-muted)]"
          >
            {items.map((itemText, itemIdx) => (
              <li key={`b-${blockIdx}-ul-${groupIdx}-${itemIdx}`}>
                {renderInlineMarkdownTokens(
                  itemText,
                  `b-${blockIdx}-ul-${groupIdx}-${itemIdx}`
                )}
              </li>
            ))}
          </ul>
        );
      } else {
        const paraLines: string[] = [];
        while (
          lineIdx < lines.length &&
          !/^\d+\.\s+/.test(lines[lineIdx]) &&
          !/^[-*•]\s+/.test(lines[lineIdx])
        ) {
          paraLines.push(lines[lineIdx]);
          lineIdx += 1;
        }
        renderedBlocks.push(
          <p key={`b-${blockIdx}-p-${groupIdx}`}>
            {paraLines.map((pLine, pIdx) => (
              <span key={`b-${blockIdx}-p-${groupIdx}-${pIdx}`}>
                {pIdx > 0 && <br />}
                {renderInlineMarkdownTokens(
                  pLine,
                  `b-${blockIdx}-p-${groupIdx}-${pIdx}`
                )}
              </span>
            ))}
          </p>
        );
      }

      groupIdx += 1;
    }
  });

  return <div className={`space-y-2 ${className}`.trim()}>{renderedBlocks}</div>;
}

function formatRelativeTimeId(iso?: string): string {
  if (!iso) {
    return "";
  }
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) {
    return "";
  }
  const diffMs = Math.max(0, Date.now() - ms);
  if (diffMs < 60_000) {
    return "Baru saja";
  }
  if (diffMs < 3_600_000) {
    return `${Math.floor(diffMs / 60_000)} mnt lalu`;
  }
  if (diffMs < 86_400_000) {
    return `${Math.floor(diffMs / 3_600_000)} jam lalu`;
  }
  if (diffMs < 7 * 86_400_000) {
    return `${Math.floor(diffMs / 86_400_000)} hari lalu`;
  }
  return new Intl.DateTimeFormat("id-ID", {
    day: "numeric",
    month: "short",
  }).format(new Date(ms));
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
        className={`inline-flex h-11 items-center gap-2 rounded-full px-3.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-canvas)] disabled:opacity-45 ${
          locked
            ? "cursor-not-allowed border border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-muted)]"
            : isActive
            ? "studio-liquid-pill text-[var(--text-primary)]"
            : "studio-liquid-pill text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        }`}
      >
        <span className="font-hanzi-display text-base font-bold leading-none">
          拼
        </span>
        <span>Pinyin</span>
        <span
          aria-hidden="true"
          style={
            isActive
              ? {
                  backgroundColor: "rgb(var(--mod-rgb))",
                  boxShadow: "0 0 10px rgba(var(--mod-rgb), 0.35)",
                }
              : undefined
          }
          className={`relative inline-flex h-[18px] w-8 shrink-0 items-center rounded-full p-[2px] transition-colors duration-200 ${
            isActive ? "justify-end" : "justify-start bg-[var(--border-strong)]"
          }`}
        >
          <motion.span
            layout
            transition={PILL_SPRING}
            className="h-3.5 w-3.5 rounded-full bg-[#FFFFFF] shadow-[0_1px_2px_rgba(0,0,0,0.2)]"
          />
        </span>
        <span
          style={isActive ? { color: "rgb(var(--mod-rgb))" } : undefined}
          className="font-mono-nums text-xs font-semibold uppercase"
        >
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
        className="hsk-glass-liquid rounded-2xl px-4 py-3 text-sm leading-relaxed"
      >
        <div className="relative z-10 flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="hsk-clear-tile inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-[var(--warn-text)]">
              <ShieldIcon className="h-4 w-4" />
            </span>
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
              className="hsk-clear-tile inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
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
      className="hsk-glass-liquid rounded-2xl px-4 py-3 text-sm leading-relaxed"
    >
      <div className="relative z-10 flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="hsk-clear-tile inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-[var(--danger-text)]">
            <AlertTriangleIcon className="h-4 w-4" />
          </span>
          <span className="pt-1 font-medium text-[var(--danger-text)]">
            {message}
          </span>
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            className="hsk-clear-tile inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[var(--text-muted)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
            aria-label="Tutup error"
          >
            <XIcon className="h-4 w-4" />
          </button>
        )}
      </div>
    </motion.div>
  );
}

const TIME_BUDGET_HUMAN_LABELS: Record<string, string> = {
  movie: "durasi film",
  short_series: "serial singkat",
  marathon: "serial maraton",
};

function humanizeRelaxedNotice(raw: string): string {
  return raw
    .replace(
      /\bmin_rating\s*>=\s*([0-9]+(?:\.[0-9]+)?)/gi,
      "rating minimal $1"
    )
    .replace(/\bmin_votes\s*>=\s*(\d+)/gi, (_match, digits: string) => {
      const parsed = Number(digits);
      return Number.isFinite(parsed)
        ? `minimal ${parsed.toLocaleString("id-ID")} voter`
        : `minimal ${digits} voter`;
    })
    .replace(/\bmin_year\s*>=\s*(\d{4})/gi, "tahun rilis minimal $1")
    .replace(/\bavoid_genres\s*=\s*([^,;)]+)/gi, (_match, value: string) => {
      return `hindari genre ${value.trim().replace(/^['"]|['"]$/g, "")}`;
    })
    .replace(
      /\btime_budget\s*=\s*['"]?(movie|short_series|marathon)['"]?/gi,
      (_match, key: string) =>
        TIME_BUDGET_HUMAN_LABELS[key.toLowerCase()] ?? key
    )
    .replace(/\bstatus\s*=\s*['"]?airing['"]?/gi, "status masih tayang")
    .replace(/\bregion\s*=\s*['"]?([^'",;)]+)['"]?/gi, "wilayah $1")
    .replace(/\bgenre\s*=\s*['"]([^'"]+)['"]/gi, "genre $1")
    .replace(/\btaste\s*=\s*['"]([^'"]+)['"]/gi, "rasa $1");
}

export function RelaxedNoticeBanner({
  notice,
}: {
  notice: string | null | undefined;
}) {
  if (!notice) {
    return null;
  }

  const displayNotice = humanizeRelaxedNotice(notice);

  return (
    <motion.div
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={MODULE_TRANSITION}
      className="hsk-glass-liquid rounded-2xl px-4 py-3 text-sm leading-relaxed"
    >
      <div className="relative z-10 flex items-start gap-3">
        <span className="hsk-clear-tile inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-[var(--warn-text)]">
          <AlertTriangleIcon className="h-4 w-4" />
        </span>
        <div className="pt-1">
          <span className="font-semibold text-[var(--warn-text)]">
            Penyesuaian Filter Otomatis:{" "}
          </span>
          <span className="text-[var(--text-primary)]">{displayNotice}</span>
        </div>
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
      className="hsk-glass-liquid hsk-glass-liquid-accent px-6 py-5"
    >
      <div className="relative z-10 space-y-3.5">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            style={{
              backgroundColor: "rgb(var(--mod-rgb))",
              boxShadow: "0 0 12px rgba(var(--mod-rgb), 0.45)",
            }}
            className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full"
          />
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[var(--text-primary)]">
              {title}
            </p>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
              {subtitle}
            </p>
          </div>
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--border-soft)]">
          <div
            className="studio-shimmer h-full w-2/3 rounded-full"
            style={{ backgroundColor: "rgba(var(--mod-rgb), 0.35)" }}
          />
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
      className={`studio-segmented rounded-2xl ${className}`.trim()}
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
            className={`relative flex h-10 items-center justify-center rounded-xl px-2.5 sm:px-3.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-45 ${
              active
                ? "text-[var(--text-primary)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            } ${buttonClassName}`.trim()}
          >
            {active && (
              <motion.div
                layoutId={layoutId}
                transition={PILL_SPRING}
                className="studio-segmented-active pointer-events-none absolute inset-0 rounded-xl"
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
              style={isActive ? { color: "rgb(var(--mod-rgb))" } : undefined}
              className={`rounded-sm underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                isActive
                  ? "font-semibold"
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
      className={`hsk-glass-liquid p-6 text-center text-sm text-[var(--text-secondary)] sm:p-8 ${className}`.trim()}
    >
      <div className="relative z-10 rounded-2xl border border-dashed border-[var(--border-soft)] px-6 py-8">
        {title && (
          <p className="mb-1.5 text-base font-semibold text-[var(--text-primary)]">
            {title}
          </p>
        )}
        <div>{message}</div>
        {action && <div className="mt-4 flex justify-center">{action}</div>}
      </div>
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
      style={{ color: "rgb(var(--mod-rgb))" }}
      className={`studio-liquid-pill-inline group inline-flex shrink-0 items-center gap-1.5 rounded-full font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
        compact ? "h-8 px-3 text-xs" : "h-9 px-3.5 text-sm"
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
      className={`studio-sheet rounded-2xl px-4 py-3 sm:px-5 ${className}`.trim()}
    >
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)]">
            <History
              aria-hidden="true"
              className="h-3.5 w-3.5"
              style={{ color: "rgb(var(--mod-rgb))" }}
            />
            <span>Riwayat</span>
            <span className="hsk-clear-tile font-mono-nums rounded-full px-2 py-0.5 text-[11px] font-semibold text-[var(--text-primary)]">
              {items.length}
            </span>
          </span>

          {!expanded && (
            <div className="flex flex-wrap items-center gap-1.5">
              {visibleItems.map((item) => {
                const isBusy = activeId === item.id;
                const isDeleting = deletingId === item.id;
                return (
                  <div
                    key={item.id}
                    className="hsk-clear-tile group inline-flex max-w-[260px] items-center gap-0.5 rounded-full py-1 pl-3.5 pr-1.5 text-xs"
                  >
                    <button
                      type="button"
                      disabled={Boolean(activeId) || isDeleting}
                      onClick={() => void handleSelect(item.id)}
                      title={item.title}
                      className="inline-flex h-6 min-w-0 items-center gap-1.5 rounded-full pr-1 font-medium text-[var(--text-primary)] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-50"
                    >
                      {isBusy ? (
                        <Loader2
                          aria-hidden="true"
                          className="h-3 w-3 shrink-0 animate-spin"
                          style={{ color: "rgb(var(--mod-rgb))" }}
                        />
                      ) : (
                        <Clock
                          aria-hidden="true"
                          className="h-3 w-3 shrink-0 text-[var(--text-muted)]"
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
                      className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] opacity-65 transition-[opacity,background-color,color] duration-150 hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] group-hover:opacity-100 group-focus-within:opacity-100 disabled:pointer-events-none disabled:opacity-45 sm:opacity-0"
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
          )}
        </div>

        {hasOverflow && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="hsk-clear-tile inline-flex h-8 shrink-0 items-center gap-1 rounded-full px-3 text-xs font-medium text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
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

      {expanded && (
        <div className="mt-2.5 space-y-1.5">
          {visibleItems.map((item) => {
            const isBusy = activeId === item.id;
            const isDeleting = deletingId === item.id;
            const relTime = formatRelativeTimeId(
              item.updated_at || item.created_at
            );
            return (
              <div
                key={item.id}
                className="hsk-clear-tile group flex items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-sm"
              >
                <button
                  type="button"
                  disabled={Boolean(activeId) || isDeleting}
                  onClick={() => void handleSelect(item.id)}
                  className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-50"
                >
                  {isBusy ? (
                    <Loader2
                      aria-hidden="true"
                      className="h-4 w-4 shrink-0 animate-spin"
                      style={{ color: "rgb(var(--mod-rgb))" }}
                    />
                  ) : (
                    <Clock
                      aria-hidden="true"
                      className="h-4 w-4 shrink-0 text-[var(--text-muted)]"
                    />
                  )}
                  <span className="truncate font-medium text-[var(--text-primary)]">
                    {item.title}
                  </span>
                </button>
                <div className="flex shrink-0 items-center gap-2">
                  {relTime && (
                    <span className="font-mono-nums text-xs text-[var(--text-muted)]">
                      {relTime}
                    </span>
                  )}
                  <button
                    type="button"
                    disabled={isDeleting || isBusy}
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDelete(item.id);
                    }}
                    title="Hapus riwayat ini"
                    aria-label={`Hapus riwayat ${item.title}`}
                    className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[var(--text-muted)] opacity-70 transition-[opacity,background-color,color] duration-150 hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] group-hover:opacity-100 group-focus-within:opacity-100 disabled:pointer-events-none disabled:opacity-45 sm:opacity-0"
                  >
                    {isDeleting ? (
                      <Loader2
                        aria-hidden="true"
                        className="h-3.5 w-3.5 animate-spin"
                      />
                    ) : (
                      <Trash2 aria-hidden="true" className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {errorMsg && (
        <p className="mt-1.5 text-xs text-[var(--danger-text)]">{errorMsg}</p>
      )}
    </div>
  );
}
