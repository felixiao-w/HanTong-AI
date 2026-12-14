"use client";

import {
  useEffect,
  useRef,
  type HTMLAttributes,
  type MouseEvent,
} from "react";

export interface SpotlightCardProps extends HTMLAttributes<HTMLElement> {
  variant?: "surface" | "elevated" | "inset" | "flush";
  interactive?: boolean;
  as?: "div" | "article" | "section";
}

const VARIANT_CLASSES: Record<
  NonNullable<SpotlightCardProps["variant"]>,
  string
> = {
  surface: "spotlight-card-surface",
  elevated: "spotlight-card-elevated",
  inset: "spotlight-card-inset",
  flush: "spotlight-card-flush",
};

export function SpotlightCard({
  variant = "surface",
  interactive = true,
  as = "div",
  className = "",
  children,
  onMouseMove,
  ...rest
}: SpotlightCardProps) {
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  function handleMouseMove(e: MouseEvent<HTMLElement>) {
    if (interactive) {
      const target = e.currentTarget;
      const clientX = e.clientX;
      const clientY = e.clientY;
      if (rafRef.current === null) {
        rafRef.current = window.requestAnimationFrame(() => {
          rafRef.current = null;
          const rect = target.getBoundingClientRect();
          target.style.setProperty("--spot-x", `${clientX - rect.left}px`);
          target.style.setProperty("--spot-y", `${clientY - rect.top}px`);
        });
      }
    }
    onMouseMove?.(e);
  }

  const combinedClassName = [
    "spotlight-card",
    VARIANT_CLASSES[variant],
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const innerContent = (
    <>
      {children}
      {interactive && (
        <>
          <span aria-hidden="true" className="spotlight-surface-glow !m-0" />
          {variant !== "flush" && (
            <span aria-hidden="true" className="spotlight-border-glow !m-0" />
          )}
        </>
      )}
    </>
  );

  if (as === "article") {
    return (
      <article
        onMouseMove={handleMouseMove}
        className={combinedClassName}
        {...rest}
      >
        {innerContent}
      </article>
    );
  }

  if (as === "section") {
    return (
      <section
        onMouseMove={handleMouseMove}
        className={combinedClassName}
        {...rest}
      >
        {innerContent}
      </section>
    );
  }

  return (
    <div
      onMouseMove={handleMouseMove}
      className={combinedClassName}
      {...rest}
    >
      {innerContent}
    </div>
  );
}

export interface SpotlightBentoGridProps extends HTMLAttributes<HTMLDivElement> {
  columnsClassName?: string;
}

export function SpotlightBentoGrid({
  columnsClassName = "",
  className = "",
  children,
  onMouseMove,
  ...rest
}: SpotlightBentoGridProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const pointerPosRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  function handleMouseMove(e: MouseEvent<HTMLDivElement>) {
    pointerPosRef.current = { x: e.clientX, y: e.clientY };
    if (rafRef.current === null) {
      rafRef.current = window.requestAnimationFrame(() => {
        rafRef.current = null;
        const container = containerRef.current;
        if (!container) {
          return;
        }
        const rect = container.getBoundingClientRect();
        container.style.setProperty(
          "--bento-x",
          `${pointerPosRef.current.x - rect.left}px`
        );
        container.style.setProperty(
          "--bento-y",
          `${pointerPosRef.current.y - rect.top}px`
        );
      });
    }
    onMouseMove?.(e);
  }

  return (
    <div
      ref={containerRef}
      onMouseMove={handleMouseMove}
      className={`bento-spotlight-grid relative overflow-hidden rounded-2xl bg-[var(--border-soft)] p-px ${className}`}
      {...rest}
    >
      <div aria-hidden="true" className="bento-border-layer" />
      <div
        className={`relative z-[1] grid gap-px overflow-hidden rounded-[15px] ${columnsClassName}`}
      >
        {children}
      </div>
      <div aria-hidden="true" className="bento-surface-sheen" />
    </div>
  );
}
