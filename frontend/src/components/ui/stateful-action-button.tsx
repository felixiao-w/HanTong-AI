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
      ? "border border-[var(--border-soft)] bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-[inset_0_1px_0_rgba(255,255,255,0.65),0_1px_2px_rgba(24,24,27,0.04)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-canvas)] hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.85),0_6px_16px_-8px_rgba(24,24,27,0.12)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_1px_2px_rgba(0,0,0,0.3)] dark:hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.10),0_8px_18px_-8px_rgba(0,0,0,0.5)]"
      : "studio-cta-primary";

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
    "group relative inline-flex items-center justify-center overflow-hidden rounded-[14px] font-semibold whitespace-nowrap tabular-nums select-none",
    "transition-[background-color,border-color,color,opacity,box-shadow] duration-200",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-canvas)]",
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
                      ? "text-emerald-400 dark:text-emerald-600"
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
