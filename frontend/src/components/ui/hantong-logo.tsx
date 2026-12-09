"use client";

export interface HanTongLogoProps {
  size?: "sm" | "md" | "lg" | "xl";
  showWordmark?: boolean;
  animated?: boolean;
  className?: string;
}

const SIZE_CLASSES: Record<NonNullable<HanTongLogoProps["size"]>, string> = {
  sm: "h-9 w-9",
  md: "h-10 w-10",
  lg: "h-12 w-12",
  xl: "h-14 w-14",
};

export function HanTongLogo({
  size = "md",
  showWordmark = false,
  animated = false,
  className = "",
}: HanTongLogoProps) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-2.5 ${className}`}>
      <span
        className={`relative inline-flex shrink-0 select-none items-center justify-center ${
          SIZE_CLASSES[size]
        } ${animated ? "animate-pulse motion-reduce:animate-none" : ""}`}
        aria-hidden="true"
      >
        <svg
          viewBox="0 0 100 100"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-full w-full text-[var(--text-primary)]"
        >
          {/* 4 Pilar Gerbang (currentColor: Obsidian di Light, Off-White di Dark) */}
          <path
            d="M 14 10 L 32.8 18.9 Q 35 20 35 22.5 L 35 41.9 Q 24.5 44.6 14 51 Z"
            fill="currentColor"
          />
          <path
            d="M 86 10 L 67.2 18.9 Q 65 20 65 22.5 L 65 41.9 Q 75.5 44.6 86 51 Z"
            fill="currentColor"
          />
          <path
            d="M 14 67.5 Q 24.5 60.5 35 57.5 L 35 77.5 Q 35 80 32.8 81.1 L 14 90 Z"
            fill="currentColor"
          />
          <path
            d="M 86 67.5 Q 75.5 60.5 65 57.5 L 65 77.5 Q 65 80 67.2 81.1 L 86 90 Z"
            fill="currentColor"
          />
          {/* Jembatan Batu Vermilion (dirender terakhir di atas pilar agar nol celah sub-pixel) */}
          <path
            d="M 14 56.5 Q 50 34.5 86 56.5 L 86 68 Q 75.5 61 65 58 L 65 68 A 15 12.5 0 0 0 35 68 L 35 58 Q 24.5 61 14 68 Z"
            fill="var(--accent)"
          />
        </svg>
      </span>

      {showWordmark && (
        <span className="text-base font-bold tracking-tight text-[var(--text-primary)]">
          HanTong
        </span>
      )}
    </span>
  );
}
