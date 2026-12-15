"use client";

import { TransitionLink } from "@/components/ui/transition-link";
import { ArrowRight, Loader2 } from "lucide-react";
import type { MouseEventHandler } from "react";

export interface InteractiveHoverButtonProps {
  text: string;
  loadingText?: string;
  href?: string;
  variant?: "surface" | "accent";
  size?: "sm" | "md" | "lg";
  shape?: "pill" | "rounded" | "sharp";
  disabled?: boolean;
  isLoading?: boolean;
  onClick?: MouseEventHandler<HTMLButtonElement | HTMLAnchorElement>;
  className?: string;
  type?: "button" | "submit" | "reset";
  "aria-label"?: string;
}

const SIZE_CLASSES: Record<
  NonNullable<InteractiveHoverButtonProps["size"]>,
  string
> = {
  sm: "h-9 px-4 text-sm font-medium",
  md: "h-10 px-5 text-sm font-semibold",
  lg: "h-11 px-6 text-[15px] font-semibold",
};

const SHAPE_CLASSES: Record<
  NonNullable<InteractiveHoverButtonProps["shape"]>,
  string
> = {
  pill: "rounded-xl",
  rounded: "rounded-xl",
  sharp: "rounded-xl",
};

export function InteractiveHoverButton({
  text,
  loadingText,
  href,
  size = "md",
  shape = "rounded",
  disabled = false,
  isLoading = false,
  onClick,
  className = "",
  type = "button",
  "aria-label": ariaLabel,
}: InteractiveHoverButtonProps) {
  const isLocked = Boolean(disabled || isLoading);

  const surfaceClasses = [
    "border border-[#141413]/15 bg-[#141413] text-[#FAF9F6] shadow-[0_1px_2px_rgba(0,0,0,0.08)]",
    "dark:border-white/20 dark:bg-[#FAF9F6] dark:text-[#141413] dark:shadow-[0_1px_3px_rgba(0,0,0,0.35)]",
    isLocked
      ? ""
      : "hover:border-[var(--accent)] dark:hover:border-[var(--accent)] hover:shadow-[0_6px_18px_-6px_rgba(194,59,43,0.42)] dark:hover:shadow-[0_6px_20px_-6px_rgba(224,82,66,0.45)]",
  ]
    .filter(Boolean)
    .join(" ");

  const stateClasses = isLocked
    ? isLoading
      ? "cursor-wait opacity-90"
      : "cursor-not-allowed opacity-60"
    : "group cursor-pointer active:scale-[0.98]";

  const sharedClassName = [
    "relative isolate inline-flex items-center justify-center overflow-hidden whitespace-nowrap select-none",
    "transition-[transform,border-color,box-shadow] duration-200 ease-out",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-canvas)]",
    SIZE_CLASSES[size],
    SHAPE_CLASSES[shape],
    surfaceClasses,
    stateClasses,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const content = (
    <>
      {/* Lapisan Idle: titik Vermilion + teks kontras terbalik */}
      <span
        aria-hidden={isLoading || undefined}
        className={`flex items-center gap-2 ${isLoading ? "invisible" : ""}`}
      >
        {!isLocked && (
          <span
            aria-hidden="true"
            className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent)] will-change-transform transition-transform duration-300 ease-out motion-reduce:transition-none group-hover:scale-[70]"
          />
        )}
        <span
          className={`relative z-10 inline-block ${
            !isLocked
              ? "will-change-transform transition-[transform,opacity] duration-300 ease-out motion-reduce:transition-none group-hover:translate-x-10 group-hover:opacity-0"
              : ""
          }`}
        >
          {text}
        </span>
      </span>

      {/* Lapisan Hover 21st.dev: teks putih + panah kanan di atas titik Vermilion */}
      {!isLocked && (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-20 flex translate-x-10 items-center justify-center gap-1.5 text-white opacity-0 will-change-transform transition-[transform,opacity] duration-300 ease-out motion-reduce:transition-none group-hover:translate-x-0 group-hover:opacity-100"
        >
          <span>{text}</span>
          <ArrowRight className="h-4 w-4 shrink-0" />
        </span>
      )}

      {/* Lapisan Loading terpusat */}
      {isLoading && (
        <span className="absolute inset-0 z-20 flex items-center justify-center gap-2 whitespace-nowrap">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
          <span>{loadingText ?? text}</span>
        </span>
      )}
    </>
  );

  if (href && !isLocked) {
    return (
      <TransitionLink
        href={href}
        onClick={onClick}
        className={sharedClassName}
        aria-label={ariaLabel}
      >
        {content}
      </TransitionLink>
    );
  }

  return (
    <button
      type={type}
      disabled={isLocked}
      onClick={isLocked ? undefined : onClick}
      className={sharedClassName}
      aria-label={ariaLabel}
    >
      {content}
    </button>
  );
}
