"use client";

import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";

export interface ScrollLinkedRevealProps {
  children: ReactNode;
  index?: number;
  className?: string;
  isBottomEdge?: boolean;
  bottomMargin?: string;
}

export function ScrollLinkedReveal({
  children,
  index = 0,
  className = "",
  bottomMargin = "-52%",
}: ScrollLinkedRevealProps) {
  const observerRef = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const observerEl = observerRef.current;
    if (!observerEl) {
      return;
    }

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setVisible(true);
      return;
    }

    const percentMatch = /-?(\d+(?:\.\d+)?)%/.exec(bottomMargin.trim());
    const percent = percentMatch ? Number(percentMatch[1]) : 52;
    const triggerY = window.innerHeight * (1 - percent / 100);
    if (observerEl.getBoundingClientRect().top < triggerY) {
      setVisible(true);
    }

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) {
          return;
        }
        if (entry.isIntersecting || entry.boundingClientRect.top < 0) {
          setVisible(true);
        } else {
          setVisible(false);
        }
      },
      { rootMargin: `0px 0px ${bottomMargin} 0px`, threshold: 0 }
    );

    observer.observe(observerEl);

    return () => {
      observer.disconnect();
    };
  }, [bottomMargin]);

  const revealDelay = `${Math.min(index * 45, 160)}ms`;

  return (
    <div ref={observerRef} className={className}>
      <div
        data-reveal={visible ? "visible" : "hidden"}
        style={{ "--reveal-delay": revealDelay } as CSSProperties}
        className="scroll-driven-reveal h-full"
      >
        {children}
      </div>
    </div>
  );
}
