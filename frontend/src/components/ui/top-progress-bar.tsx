"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  clearNavigation,
  getProgressSnapshot,
  startNavigation,
  subscribeProgress,
  type ProgressSnapshot,
} from "@/lib/progress";

function ProgressRouteWatcher() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchKey = searchParams?.toString() ?? "";

  useEffect(() => {
    clearNavigation();
  }, [pathname, searchKey]);

  return null;
}

export function TopProgressBar() {
  const [snap, setSnap] = useState<ProgressSnapshot>(getProgressSnapshot);

  useEffect(() => {
    return subscribeProgress(setSnap);
  }, []);

  // Mulai progress bar hanya pada link internal lintas-pathname yang belum ditangani TransitionLink
  useEffect(() => {
    const handleDocumentClick = (e: MouseEvent) => {
      if (
        e.defaultPrevented ||
        e.button !== 0 ||
        e.metaKey ||
        e.ctrlKey ||
        e.shiftKey ||
        e.altKey
      ) {
        return;
      }

      const target = e.target as HTMLElement | null;
      const anchor = target?.closest("a[href]") as HTMLAnchorElement | null;
      if (
        !anchor ||
        anchor.dataset.transitionLink === "true" ||
        anchor.target === "_blank" ||
        anchor.hasAttribute("download")
      ) {
        return;
      }

      const hrefAttr = anchor.getAttribute("href") || "";
      if (
        !hrefAttr ||
        hrefAttr.startsWith("#") ||
        hrefAttr.startsWith("mailto:") ||
        hrefAttr.startsWith("tel:")
      ) {
        return;
      }

      let parsedUrl: URL;
      try {
        parsedUrl = new URL(anchor.href, window.location.href);
      } catch {
        return;
      }

      if (parsedUrl.origin !== window.location.origin) {
        return;
      }
      if (parsedUrl.pathname === window.location.pathname) {
        return;
      }

      startNavigation();
    };

    document.addEventListener("click", handleDocumentClick);
    return () => {
      document.removeEventListener("click", handleDocumentClick);
    };
  }, []);

  return (
    <>
      <Suspense fallback={null}>
        <ProgressRouteWatcher />
      </Suspense>
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-x-0 top-0 z-[100] h-[2.5px] overflow-hidden motion-reduce:!transition-none ${
          snap.visible ? "opacity-100" : "opacity-0"
        }`}
        style={{
          transitionProperty: "opacity",
          transitionDuration:
            snap.phase === "idle"
              ? "0ms"
              : snap.phase === "fading"
              ? "120ms"
              : "90ms",
          transitionTimingFunction: "cubic-bezier(0.22, 1, 0.36, 1)",
        }}
      >
        <div
          className="h-full w-full bg-[var(--accent)] motion-reduce:!transition-none"
          style={{
            transform: `translate3d(${snap.progress - 100}%, 0, 0)`,
            transitionProperty: "transform",
            transitionDuration:
              snap.phase === "idle"
                ? "0ms"
                : snap.phase === "nav-exiting"
                ? "180ms"
                : snap.phase === "fading"
                ? "120ms"
                : "160ms",
            transitionTimingFunction:
              snap.phase === "nav-exiting"
                ? "cubic-bezier(0.4, 0, 1, 1)"
                : "cubic-bezier(0.22, 1, 0.36, 1)",
            boxShadow: "0 0 10px var(--accent), 0 0 4px var(--accent)",
          }}
        />
      </div>
    </>
  );
}
