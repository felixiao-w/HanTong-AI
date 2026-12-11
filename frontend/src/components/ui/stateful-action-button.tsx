"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Check, Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

const BUTTON_SPRING = {
  type: "spring" as const,
  stiffness: 440,
  damping: 28,
};

export interface StatefulActionButtonProps
  extends Omit<
    ButtonHTMLAttributes<HTMLButtonElement>,
    "onAnimationStart" | "onDrag" | "onDragStart" | "onDragEnd"
  > {
  isLoading?: boolean;
  isSuccess?: boolean;
  loadingText?: string;
  successText?: string;
  icon?: ReactNode;
  variant?: "primary" | "secondary";
  size?: "sm" | "md" | "lg";
  fullWidth?: boolean;
}

export function StatefulActionButton({
  children,
  isLoading = false,
  isSuccess = false,
  loadingText = "Memproses...",
  successText = "Selesai",
  icon,
  variant = "primary",
  size = "lg",
  fullWidth = false,
  disabled = false,
  type = "button",
  className = "",
  ...rest
}: StatefulActionButtonProps) {
  const isLocked = Boolean(disabled || isLoading);
  const visualState = isLoading ? "loading" : isSuccess ? "success" : "idle";

  const variantClasses =
    variant === "secondary"
      ? "border border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-primary)] shadow-[inset_0_1px_0_rgba(255,255,255,0.6),0_1px_2px_rgba(0,0,0,0.04)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-canvas)] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.75),0_4px_12px_-4px_rgba(0,0,0,0.08)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_1px_2px_rgba(0,0,0,0.28)] dark:hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.09),0_4px_14px_-4px_rgba(0,0,0,0.45)]"
      : "border border-black/10 bg-[#141413] text-[#FAF9F6] shadow-[0_1px_2px_rgba(0,0,0,0.08)] hover:border-[var(--accent)] hover:bg-[var(--accent)] hover:text-white hover:shadow-[0_6px_18px_-6px_rgba(194,59,43,0.42)] dark:border-white/15 dark:bg-[#FAF9F6] dark:text-[#141413] dark:shadow-[0_1px_3px_rgba(0,0,0,0.35)] dark:hover:border-[var(--accent)] dark:hover:bg-[var(--accent)] dark:hover:text-white dark:hover:shadow-[0_6px_20px_-6px_rgba(224,82,66,0.45)]";

  const sizeClasses =
    size === "sm"
      ? `h-9 text-sm ${fullWidth ? "w-full px-3.5" : "px-3.5"}`
      : size === "md"
      ? `h-11 text-sm ${fullWidth ? "w-full px-4" : "px-4"}`
      : `h-11 text-sm ${fullWidth ? "w-full px-5" : "px-5"}`;

  const lockedClasses = isLoading
    ? "cursor-wait opacity-90"
    : "disabled:pointer-events-none disabled:opacity-45";

  const buttonClasses = [
    "group relative inline-flex items-center justify-center overflow-hidden rounded-xl font-semibold whitespace-nowrap tabular-nums select-none",
    "transition-[background-color,border-color,color,opacity,box-shadow] duration-200",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40",
    variantClasses,
    sizeClasses,
    lockedClasses,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <motion.button
      type={type}
      disabled={isLocked}
      whileHover={isLocked ? undefined : { y: -1 }}
      whileTap={
        isLocked
          ? undefined
          : variant === "primary"
          ? { scale: 0.975, y: 0 }
          : { scale: 0.98, y: 0 }
      }
      transition={BUTTON_SPRING}
      className={buttonClasses}
      {...rest}
    >
      <span className="inline-grid place-items-center">
        {/* Ghost sizers menjaga lebar tombol konstan (anti-layout-jump) */}
        <span
          aria-hidden="true"
          className="pointer-events-none invisible col-start-1 row-start-1 inline-flex select-none items-center gap-2 whitespace-nowrap"
        >
          {icon && (
            <span className="inline-flex shrink-0 items-center">{icon}</span>
          )}
          <span>{children}</span>
        </span>
        <span
          aria-hidden="true"
          className="pointer-events-none invisible col-start-1 row-start-1 inline-flex select-none items-center gap-2 whitespace-nowrap"
        >
          <Loader2 className="h-4 w-4 shrink-0" />
          <span>{loadingText}</span>
        </span>

        {/* Konten animasi vertikal antar state */}
        <span className="relative col-start-1 row-start-1 flex items-center justify-center">
          <AnimatePresence mode="popLayout" initial={false}>
            {visualState === "loading" && (
              <motion.span
                key="loading"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ type: "spring", stiffness: 420, damping: 30 }}
                className="inline-flex items-center justify-center gap-2 whitespace-nowrap"
              >
                <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
                <span>{loadingText}</span>
              </motion.span>
            )}

            {visualState === "success" && (
              <motion.span
                key="success"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ type: "spring", stiffness: 420, damping: 30 }}
                className="inline-flex items-center justify-center gap-2 whitespace-nowrap"
              >
                <Check
                  className={`h-4 w-4 shrink-0 ${
                    variant === "primary"
                      ? "text-emerald-400 group-hover:text-emerald-200 dark:text-emerald-600 dark:group-hover:text-emerald-200"
                      : "text-emerald-600 dark:text-emerald-400"
                  }`}
                />
                <span>{successText}</span>
              </motion.span>
            )}

            {visualState === "idle" && (
              <motion.span
                key="idle"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ type: "spring", stiffness: 420, damping: 30 }}
                className="inline-flex items-center justify-center gap-2 whitespace-nowrap"
              >
                {icon && (
                  <span className="inline-flex shrink-0 items-center">
                    {icon}
                  </span>
                )}
                <span>{children}</span>
              </motion.span>
            )}
          </AnimatePresence>
        </span>
      </span>
    </motion.button>
  );
}
