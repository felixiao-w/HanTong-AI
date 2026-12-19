"use client";

import { ArrowRight } from "lucide-react";
import {
  type CSSProperties,
  type KeyboardEvent as ReactKeyboardEvent,
  useEffect,
  useState,
} from "react";

export interface RiffleCardItem {
  id: string;
  code: string;
  title: string;
  subtitle: string;
  statLabel: string;
  accentRgb: string;
  badgeText?: string;
}

export interface HairlineRiffleTrayProps {
  items: RiffleCardItem[];
  activeId: string | null;
  onHighlight: (id: string | null) => void;
  onSelect: (id: string) => void;
  className?: string;
}

export function HairlineRiffleTray({
  items,
  activeId,
  onHighlight,
  onSelect,
  className = "",
}: HairlineRiffleTrayProps) {
  const [reducedMotion, setReducedMotion] = useState<boolean>(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (event: MediaQueryListEvent) => {
      setReducedMotion(event.matches);
    };
    mq.addEventListener("change", onChange);
    return () => {
      mq.removeEventListener("change", onChange);
    };
  }, []);

  const activeIndex =
    activeId !== null ? items.findIndex((item) => item.id === activeId) : -1;
  const activeItem = activeIndex >= 0 ? items[activeIndex] : null;
  const count = items.length;
  const centerIndex = (count - 1) / 2;

  function handleKeyDown(e: ReactKeyboardEvent<HTMLDivElement>) {
    if (count === 0) {
      return;
    }
    if (e.key === "ArrowRight" || e.key === "ArrowUp") {
      e.preventDefault();
      const nextIdx = activeIndex < 0 ? 0 : (activeIndex + 1) % count;
      onHighlight(items[nextIdx].id);
      return;
    }
    if (e.key === "ArrowLeft" || e.key === "ArrowDown") {
      e.preventDefault();
      const prevIdx =
        activeIndex < 0 ? count - 1 : (activeIndex - 1 + count) % count;
      onHighlight(items[prevIdx].id);
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      onHighlight(null);
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      const target = activeItem ?? items[0];
      if (target) {
        onSelect(target.id);
      }
    }
  }

  return (
    <div
      tabIndex={0}
      role="group"
      aria-label="Baki katalog 6 modul HanTong"
      onKeyDown={handleKeyDown}
      onMouseLeave={() => onHighlight(null)}
      className={`group/tray flex h-full flex-col justify-between rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${className}`.trim()}
    >
      {/* Stage Isometrik + Baki Garis Tipis Arsitektural */}
      <div className="relative flex min-h-[380px] flex-1 items-center justify-center overflow-hidden sm:min-h-[420px]">
        {/* Lapisan SVG Baki Isometrik (1px Hairline, Dual-Theme) */}
        <svg
          aria-hidden="true"
          viewBox="0 0 560 360"
          preserveAspectRatio="xMidYMid meet"
          className="pointer-events-none absolute inset-0 h-full w-full"
        >
          {/* Rel grid halus alas baki */}
          <line
            x1="128"
            y1="278"
            x2="458"
            y2="146"
            stroke="var(--border-soft)"
            strokeWidth="1"
            strokeDasharray="4 5"
            vectorEffect="non-scaling-stroke"
          />
          <line
            x1="88"
            y1="234"
            x2="418"
            y2="102"
            stroke="var(--border-soft)"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />

          {/* Alas poligon baki isometrik */}
          <polygon
            points="66,246 402,112 496,174 160,308"
            fill="none"
            stroke="var(--border-strong)"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />

          {/* Dinding samping depan & belakang baki */}
          <polyline
            points="66,246 66,266 160,328 160,308"
            fill="none"
            stroke="var(--border-strong)"
            strokeWidth="1"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />
          <polyline
            points="160,328 496,194 496,174"
            fill="none"
            stroke="var(--border-strong)"
            strokeWidth="1"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
          />

          {/* Garis registrasi sudut baki */}
          <path
            d="M 52 240 L 66 246 M 496 174 L 510 168 M 160 328 L 160 340"
            fill="none"
            stroke="var(--text-muted)"
            strokeOpacity="0.45"
            strokeWidth="1"
            vectorEffect="non-scaling-stroke"
          />

          {/* Penanda takik 01-06 di bibir depan kanan baki */}
          {items.map((item, idx) => {
            const t = count > 1 ? idx / (count - 1) : 0.5;
            const nx = 176 + t * 290;
            const ny = 301 - t * 116;
            const isActive = idx === activeIndex;
            return (
              <g key={item.id}>
                <line
                  x1={nx}
                  y1={ny}
                  x2={nx}
                  y2={ny + (isActive ? 14 : 9)}
                  stroke={
                    isActive
                      ? `rgba(${item.accentRgb}, 0.9)`
                      : "var(--text-muted)"
                  }
                  strokeOpacity={isActive ? 1 : 0.45}
                  strokeWidth={isActive ? "1.5" : "1"}
                  vectorEffect="non-scaling-stroke"
                />
                <circle
                  cx={nx}
                  cy={ny + 18}
                  r={isActive ? 2.5 : 1.5}
                  fill={
                    isActive
                      ? `rgba(${item.accentRgb}, 0.95)`
                      : "var(--text-muted)"
                  }
                  fillOpacity={isActive ? 1 : 0.4}
                />
              </g>
            );
          })}
        </svg>

        {/* Tumpukan 6 Kartu Folder Isometrik */}
        <div className="relative flex h-[300px] w-full max-w-[540px] items-center justify-center [perspective:1100px] sm:h-[330px]">
          {items.map((item, idx) => {
            const isActive = idx === activeIndex;
            const isInFront = activeIndex >= 0 && idx < activeIndex;
            const isBehind = activeIndex >= 0 && idx > activeIndex;

            const baseX = (idx - centerIndex) * 26;
            const baseY = (centerIndex - idx) * 24;

            let transformValue = `translate3d(${baseX}px, ${baseY}px, 0px) rotateX(22deg) rotateY(-18deg) rotateZ(4deg)`;
            let zIndexValue = 20 - idx;
            let delayMs = 0;
            let opacityValue = 1;

            if (isActive) {
              transformValue = `translate3d(${baseX - 6}px, ${
                baseY - 46
              }px, 28px) rotateX(4deg) rotateY(-4deg) rotateZ(0deg) scale(1.04)`;
              zIndexValue = 30;
              delayMs = 0;
            } else if (isInFront) {
              const dist = activeIndex - idx;
              const lean = Math.min(dist, 3);
              transformValue = `translate3d(${baseX - 10 - lean * 4}px, ${
                baseY + 22 + lean * 7
              }px, -10px) rotateX(34deg) rotateY(-16deg) rotateZ(6deg)`;
              zIndexValue = 16 - dist;
              delayMs = Math.max(0, (dist - 1) * 28);
              opacityValue = 0.85;
            } else if (isBehind) {
              const dist = idx - activeIndex;
              const lean = Math.min(dist, 3);
              transformValue = `translate3d(${baseX + 12 + lean * 4}px, ${
                baseY - 12 - lean * 4
              }px, -14px) rotateX(10deg) rotateY(-24deg) rotateZ(2deg)`;
              zIndexValue = 10 - dist;
              delayMs = Math.max(0, (dist - 1) * 28);
              opacityValue = 0.8;
            }

            const cardStyle: CSSProperties = {
              transform: reducedMotion
                ? `translate3d(${baseX}px, ${
                    isActive ? baseY - 18 : baseY
                  }px, 0px) rotateX(18deg) rotateY(-14deg) rotateZ(3deg)`
                : transformValue,
              zIndex: zIndexValue,
              opacity: opacityValue,
              transitionDelay: reducedMotion ? "0ms" : `${delayMs}ms`,
              borderColor: isActive
                ? `rgba(${item.accentRgb}, 0.85)`
                : "var(--border-strong)",
              backgroundImage: isActive
                ? `linear-gradient(145deg, rgba(${item.accentRgb}, 0.16) 0%, rgba(${item.accentRgb}, 0.04) 55%, transparent 100%)`
                : `linear-gradient(145deg, rgba(${item.accentRgb}, 0.06) 0%, transparent 52%)`,
              boxShadow: isActive
                ? `0 20px 34px -18px rgba(${item.accentRgb}, 0.45), 0 8px 18px -12px rgba(0, 0, 0, 0.25)`
                : "0 10px 20px -16px rgba(0, 0, 0, 0.28)",
            };

            return (
              <button
                key={item.id}
                type="button"
                aria-label={`${item.code} ${item.title} — ${item.subtitle}`}
                aria-pressed={isActive}
                onMouseEnter={() => onHighlight(item.id)}
                onFocus={() => onHighlight(item.id)}
                onClick={() => onSelect(item.id)}
                style={cardStyle}
                className={`absolute flex h-[160px] w-[238px] cursor-pointer flex-col justify-between rounded-2xl border bg-[var(--bg-surface)] p-4 text-left will-change-transform focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.5)] sm:h-[172px] sm:w-[266px] ${
                  reducedMotion
                    ? "transition-[transform,border-color,box-shadow,opacity] duration-150 ease-out"
                    : "transition-[transform,border-color,box-shadow,opacity] duration-[700ms] ease-[cubic-bezier(0.22,1,0.36,1)]"
                }`}
              >
                {/* Tab Indeks Folder di Sisi Kiri Atas */}
                <span
                  aria-hidden="true"
                  style={{
                    borderColor: isActive
                      ? `rgba(${item.accentRgb}, 0.85)`
                      : "var(--border-strong)",
                    color: isActive
                      ? `rgb(${item.accentRgb})`
                      : "var(--text-muted)",
                    backgroundColor: "var(--bg-surface)",
                  }}
                  className="font-mono-nums absolute -top-[19px] left-3 inline-flex h-5 items-center gap-1.5 rounded-t-lg border border-b-0 px-2.5 text-[10px] font-semibold tracking-wider"
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: isActive
                        ? `rgb(${item.accentRgb})`
                        : `rgba(${item.accentRgb}, 0.55)`,
                    }}
                  />
                  <span>{item.code}</span>
                </span>

                {/* Isi Atas Kartu */}
                <div className="space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-sm font-semibold leading-snug text-[var(--text-primary)] sm:text-[15px]">
                      {item.title}
                    </span>
                    {item.badgeText && (
                      <span className="hsk-clear-tile shrink-0 rounded-lg px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]">
                        {item.badgeText}
                      </span>
                    )}
                  </div>
                  <p className="line-clamp-1 text-xs text-[var(--text-secondary)]">
                    {item.subtitle}
                  </p>
                </div>

                {/* 3 Garis Editorial Tipis (Hairline DNA) */}
                <div aria-hidden="true" className="space-y-1.5 py-1">
                  <div
                    className="h-px w-full"
                    style={{
                      backgroundColor: isActive
                        ? `rgba(${item.accentRgb}, 0.40)`
                        : "var(--border-soft)",
                    }}
                  />
                  <div className="h-px w-4/5 bg-[var(--border-soft)]" />
                  <div className="h-px w-3/5 bg-[var(--border-soft)]" />
                </div>

                {/* Footer Kartu */}
                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <span className="font-mono-nums text-[11px] font-medium text-[var(--text-muted)]">
                    {item.statLabel}
                  </span>
                  <span
                    style={{
                      color: isActive
                        ? `rgb(${item.accentRgb})`
                        : "var(--text-muted)",
                    }}
                    className={`inline-flex items-center gap-1 text-[11px] font-semibold transition-opacity duration-200 ${
                      isActive ? "opacity-100" : "opacity-60"
                    }`}
                  >
                    <span>Buka</span>
                    <ArrowRight aria-hidden="true" className="h-3 w-3" />
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Caption Status Live (Aksesibel) */}
      <div
        aria-live="polite"
        className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-soft)] pt-3 text-xs text-[var(--text-muted)]"
      >
        <span className="truncate font-medium text-[var(--text-secondary)]">
          {activeItem ? (
            <>
              <span
                className="font-mono-nums mr-1.5 font-semibold"
                style={{ color: `rgb(${activeItem.accentRgb})` }}
              >
                {activeItem.code}
              </span>
              {activeItem.title}
            </>
          ) : (
            "Arahkan kursor ke salah satu kartu untuk mengangkatnya"
          )}
        </span>
        <span className="whitespace-nowrap">
          Klik atau tekan Enter untuk membuka &bull; Panah untuk jelajah
        </span>
      </div>
    </div>
  );
}
