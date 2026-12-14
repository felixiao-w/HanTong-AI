"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";

export interface SharedAxisTextProps {
  phrases: readonly string[];
  intervalMs?: number;
  paused?: boolean;
  className?: string;
}

export function SharedAxisText({
  phrases,
  intervalMs = 2100,
  paused = false,
  className = "",
}: SharedAxisTextProps) {
  const prefersReducedMotion = useReducedMotion();
  const [activeIndex, setActiveIndex] = useState<number>(0);

  useEffect(() => {
    if (prefersReducedMotion || paused || phrases.length <= 1) {
      return;
    }

    const delay = Math.max(900, intervalMs);
    const timer = window.setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % phrases.length);
    }, delay);

    return () => {
      window.clearInterval(timer);
    };
  }, [prefersReducedMotion, paused, phrases.length, intervalMs]);

  if (phrases.length === 0) {
    return null;
  }

  const safeIndex = activeIndex % phrases.length;
  const currentPhrase = phrases[safeIndex] ?? phrases[0];

  return (
    <span className={`inline-grid overflow-hidden py-[0.08em] ${className}`}>
      {/* Ghost sizers untuk mengunci lebar slot kanan terhadap frasa terpanjang (0 layout shift) */}
      {phrases.map((phrase, idx) => (
        <span
          key={`sizer-${idx}`}
          aria-hidden="true"
          className="invisible pointer-events-none col-start-1 row-start-1 select-none whitespace-nowrap"
        >
          {phrase}
        </span>
      ))}

      <span className="sr-only" aria-live="polite" aria-atomic="true">
        {prefersReducedMotion ? phrases[0] : currentPhrase}
      </span>

      {prefersReducedMotion ? (
        <span
          aria-hidden="true"
          className="col-start-1 row-start-1 block whitespace-nowrap text-center md:text-left"
        >
          {phrases[0]}
        </span>
      ) : (
        <AnimatePresence initial={false}>
          <motion.span
            key={safeIndex}
            aria-hidden="true"
            initial={{ y: "100%", opacity: 0 }}
            animate={{ y: "0%", opacity: 1 }}
            exit={{ y: "-100%", opacity: 0 }}
            transition={{ duration: 0.36, ease: [0.22, 1, 0.36, 1] }}
            className="col-start-1 row-start-1 block whitespace-nowrap text-center will-change-transform md:text-left"
          >
            {currentPhrase}
          </motion.span>
        </AnimatePresence>
      )}
    </span>
  );
}
