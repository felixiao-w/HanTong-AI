"use client";

import { useEffect, useRef } from "react";

export interface FluidAuroraCanvasProps {
  className?: string;
  intensity?: "hero" | "subtle" | "auth";
}

interface BlobPreset {
  baseX: number;
  baseY: number;
  radius: number;
  freqX: number;
  freqY: number;
  phaseX: number;
  phaseY: number;
  ampX: number;
  ampY: number;
  swirlDir: 1 | -1;
  lightRgb: [number, number, number];
  darkRgb: [number, number, number];
  alphaWeight: number;
}

interface BlobMotionState {
  dx: number;
  dy: number;
  vx: number;
  vy: number;
}

interface WakePoint {
  x: number;
  y: number;
  radius: number;
  life: number;
}

const CANVAS_W = 320;
const CANVAS_H = 180;

// 9 blob warna cair Vermilion, Jade Emerald, dan Warm Amber pada koordinat 320x180
const BLOB_PRESETS: BlobPreset[] = [
  // Vermilion (3 blobs)
  {
    baseX: 0.16,
    baseY: 0.24,
    radius: 92,
    freqX: 0.62,
    freqY: 0.51,
    phaseX: 0.3,
    phaseY: 1.1,
    ampX: 0.12,
    ampY: 0.11,
    swirlDir: 1,
    lightRgb: [194, 59, 43],
    darkRgb: [224, 82, 66],
    alphaWeight: 1,
  },
  {
    baseX: 0.42,
    baseY: 0.22,
    radius: 78,
    freqX: 0.74,
    freqY: 0.58,
    phaseX: 2.1,
    phaseY: 0.6,
    ampX: 0.13,
    ampY: 0.1,
    swirlDir: -1,
    lightRgb: [217, 72, 54],
    darkRgb: [234, 94, 78],
    alphaWeight: 0.92,
  },
  {
    baseX: 0.26,
    baseY: 0.85,
    radius: 88,
    freqX: 0.56,
    freqY: 0.68,
    phaseX: 4.0,
    phaseY: 2.4,
    ampX: 0.11,
    ampY: 0.1,
    swirlDir: 1,
    lightRgb: [194, 59, 43],
    darkRgb: [224, 82, 66],
    alphaWeight: 0.9,
  },
  // Jade Emerald (3 blobs)
  {
    baseX: 0.82,
    baseY: 0.86,
    radius: 96,
    freqX: 0.58,
    freqY: 0.49,
    phaseX: 1.9,
    phaseY: 4.2,
    ampX: 0.13,
    ampY: 0.1,
    swirlDir: -1,
    lightRgb: [13, 148, 136],
    darkRgb: [16, 185, 129],
    alphaWeight: 1,
  },
  {
    baseX: 0.56,
    baseY: 0.88,
    radius: 86,
    freqX: 0.71,
    freqY: 0.59,
    phaseX: 3.3,
    phaseY: 0.9,
    ampX: 0.12,
    ampY: 0.09,
    swirlDir: 1,
    lightRgb: [16, 165, 132],
    darkRgb: [16, 185, 129],
    alphaWeight: 0.92,
  },
  {
    baseX: 0.78,
    baseY: 0.24,
    radius: 76,
    freqX: 0.66,
    freqY: 0.76,
    phaseX: 5.1,
    phaseY: 1.8,
    ampX: 0.11,
    ampY: 0.12,
    swirlDir: -1,
    lightRgb: [13, 148, 136],
    darkRgb: [20, 184, 166],
    alphaWeight: 0.86,
  },
  // Warm Amber (3 blobs)
  {
    baseX: 0.52,
    baseY: 0.15,
    radius: 78,
    freqX: 0.64,
    freqY: 0.72,
    phaseX: 1.2,
    phaseY: 2.6,
    ampX: 0.14,
    ampY: 0.09,
    swirlDir: 1,
    lightRgb: [234, 88, 12],
    darkRgb: [245, 158, 11],
    alphaWeight: 0.9,
  },
  {
    baseX: 0.44,
    baseY: 0.62,
    radius: 76,
    freqX: 0.86,
    freqY: 0.62,
    phaseX: 3.7,
    phaseY: 4.5,
    ampX: 0.14,
    ampY: 0.12,
    swirlDir: -1,
    lightRgb: [245, 158, 11],
    darkRgb: [245, 158, 11],
    alphaWeight: 0.84,
  },
  {
    baseX: 0.88,
    baseY: 0.56,
    radius: 76,
    freqX: 0.72,
    freqY: 0.84,
    phaseX: 2.3,
    phaseY: 3.8,
    ampX: 0.09,
    ampY: 0.13,
    swirlDir: 1,
    lightRgb: [234, 88, 12],
    darkRgb: [251, 146, 60],
    alphaWeight: 0.86,
  },
];

// Sebaran seimbang penuh x: 0.12 .. 0.92 agar sisi kiri showcase & sisi kanan form Login/Daftar ikut berpendar merata
const AUTH_BLOB_PRESETS: BlobPreset[] = [
  // Vermilion (kiri -> tengah-atas -> kanan-bawah)
  {
    baseX: 0.14,
    baseY: 0.24,
    radius: 92,
    freqX: 0.62,
    freqY: 0.51,
    phaseX: 0.3,
    phaseY: 1.1,
    ampX: 0.11,
    ampY: 0.11,
    swirlDir: 1,
    lightRgb: [194, 59, 43],
    darkRgb: [224, 82, 66],
    alphaWeight: 1,
  },
  {
    baseX: 0.48,
    baseY: 0.2,
    radius: 80,
    freqX: 0.7,
    freqY: 0.56,
    phaseX: 2.1,
    phaseY: 0.6,
    ampX: 0.12,
    ampY: 0.1,
    swirlDir: -1,
    lightRgb: [217, 72, 54],
    darkRgb: [234, 94, 78],
    alphaWeight: 0.92,
  },
  {
    baseX: 0.84,
    baseY: 0.72,
    radius: 88,
    freqX: 0.58,
    freqY: 0.66,
    phaseX: 4.0,
    phaseY: 2.4,
    ampX: 0.1,
    ampY: 0.12,
    swirlDir: 1,
    lightRgb: [194, 59, 43],
    darkRgb: [224, 82, 66],
    alphaWeight: 0.9,
  },
  // Jade Emerald (kanan-atas -> tengah-bawah -> kiri-bawah)
  {
    baseX: 0.82,
    baseY: 0.22,
    radius: 94,
    freqX: 0.6,
    freqY: 0.5,
    phaseX: 1.9,
    phaseY: 4.2,
    ampX: 0.11,
    ampY: 0.11,
    swirlDir: -1,
    lightRgb: [13, 148, 136],
    darkRgb: [16, 185, 129],
    alphaWeight: 1,
  },
  {
    baseX: 0.54,
    baseY: 0.78,
    radius: 82,
    freqX: 0.71,
    freqY: 0.59,
    phaseX: 3.3,
    phaseY: 0.9,
    ampX: 0.12,
    ampY: 0.1,
    swirlDir: 1,
    lightRgb: [16, 165, 132],
    darkRgb: [16, 185, 129],
    alphaWeight: 0.9,
  },
  {
    baseX: 0.18,
    baseY: 0.76,
    radius: 82,
    freqX: 0.64,
    freqY: 0.74,
    phaseX: 5.1,
    phaseY: 1.8,
    ampX: 0.11,
    ampY: 0.12,
    swirlDir: -1,
    lightRgb: [13, 148, 136],
    darkRgb: [20, 184, 166],
    alphaWeight: 0.88,
  },
  // Warm Amber (tengah-kiri -> tengah-kanan -> sisi kanan penuh)
  {
    baseX: 0.34,
    baseY: 0.48,
    radius: 78,
    freqX: 0.64,
    freqY: 0.72,
    phaseX: 1.2,
    phaseY: 2.6,
    ampX: 0.12,
    ampY: 0.09,
    swirlDir: 1,
    lightRgb: [234, 88, 12],
    darkRgb: [245, 158, 11],
    alphaWeight: 0.88,
  },
  {
    baseX: 0.68,
    baseY: 0.44,
    radius: 80,
    freqX: 0.82,
    freqY: 0.6,
    phaseX: 3.7,
    phaseY: 4.5,
    ampX: 0.11,
    ampY: 0.12,
    swirlDir: -1,
    lightRgb: [245, 158, 11],
    darkRgb: [245, 158, 11],
    alphaWeight: 0.88,
  },
  {
    baseX: 0.92,
    baseY: 0.48,
    radius: 84,
    freqX: 0.7,
    freqY: 0.8,
    phaseX: 2.3,
    phaseY: 3.8,
    ampX: 0.08,
    ampY: 0.12,
    swirlDir: 1,
    lightRgb: [234, 88, 12],
    darkRgb: [251, 146, 60],
    alphaWeight: 0.9,
  },
];

function readIsDarkTheme(): boolean {
  if (typeof document === "undefined") {
    return false;
  }
  const root = document.documentElement;
  return (
    root.getAttribute("data-theme") === "dark" || root.classList.contains("dark")
  );
}

export function FluidAuroraCanvas({
  className = "",
  intensity = "hero",
}: FluidAuroraCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const isScrollingPauseRef = useRef<boolean>(false);

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) {
      return;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    let isDark = readIsDarkTheme();
    let isInViewport = true;
    isScrollingPauseRef.current = false;
    let rafId: number | null = null;
    let resumeRafId: number | null = null;
    let scrollResumeTimer: number | null = null;
    const FRAME_INTERVAL_MS = 1000 / 30;
    let lastDrawTime = 0;
    let lastFrameMs = performance.now();
    let lastWakeMs = 0;

    const pointer = {
      active: false,
      x: CANVAS_W * 0.5,
      y: CANVAS_H * 0.5,
      vx: 0,
      vy: 0,
      holdLife: 0,
    };

    const wakePoints: WakePoint[] = [];

    const activePresets = intensity === "auth" ? AUTH_BLOB_PRESETS : BLOB_PRESETS;
    const states: BlobMotionState[] = activePresets.map(() => ({
      dx: 0,
      dy: 0,
      vx: 0,
      vy: 0,
    }));

    const drawCutout = (x: number, y: number, radius: number, alpha: number) => {
      if (alpha <= 0.01 || radius <= 1) {
        return;
      }
      const softRadius = radius * 1.15;
      const grad = ctx.createRadialGradient(x, y, 0, x, y, softRadius);
      grad.addColorStop(0, `rgba(0, 0, 0, ${alpha.toFixed(3)})`);
      grad.addColorStop(0.32, `rgba(0, 0, 0, ${(alpha * 0.68).toFixed(3)})`);
      grad.addColorStop(0.65, `rgba(0, 0, 0, ${(alpha * 0.24).toFixed(3)})`);
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(x, y, softRadius, 0, Math.PI * 2);
      ctx.fill();
    };

    const drawFrame = (nowMs: number, animatePhysics: boolean) => {
      const dtMs = Math.min(40, Math.max(0, nowMs - lastFrameMs));
      lastFrameMs = nowMs;
      const dtSec = dtMs * 0.001;
      const dtScale = dtMs / 16.667;
      const t = nowMs * 0.001;

      ctx.globalCompositeOperation = "source-over";
      ctx.clearRect(0, 0, CANVAS_W, CANVAS_H);
      ctx.globalCompositeOperation = isDark ? "screen" : "source-over";

      const baseAlpha = isDark
        ? intensity === "hero"
          ? 0.66
          : intensity === "auth"
          ? 0.58
          : 0.54
        : intensity === "hero"
        ? 0.5
        : intensity === "auth"
        ? 0.46
        : 0.4;

      const interactionRadius = 92;
      const pointerSpeed = Math.hypot(pointer.vx, pointer.vy);

      for (let i = 0; i < activePresets.length; i += 1) {
        const blob = activePresets[i];
        const state = states[i];

        const orbitX = prefersReducedMotion
          ? 0
          : Math.sin(t * blob.freqX + blob.phaseX) * CANVAS_W * blob.ampX;
        const orbitY = prefersReducedMotion
          ? 0
          : Math.cos(t * blob.freqY + blob.phaseY) * CANVAS_H * blob.ampY;

        const nominalX = blob.baseX * CANVAS_W + orbitX;
        const nominalY = blob.baseY * CANVAS_H + orbitY;

        if (animatePhysics && !prefersReducedMotion) {
          if (pointer.active) {
            const curX = nominalX + state.dx;
            const curY = nominalY + state.dy;
            const diffX = curX - pointer.x;
            const diffY = curY - pointer.y;
            const dist = Math.hypot(diffX, diffY);

            if (dist < interactionRadius) {
              const safeDist = Math.max(1, dist);
              const nx = dist < 1 ? blob.swirlDir : diffX / safeDist;
              const ny = dist < 1 ? 0 : diffY / safeDist;
              const falloff = Math.pow(1 - dist / interactionRadius, 1.5);

              const radialForce = (9.5 + pointerSpeed * 0.42) * falloff;
              const swirlForce = (6.2 + pointerSpeed * 0.32) * falloff;

              const tx = -ny * blob.swirlDir;
              const ty = nx * blob.swirlDir;

              state.vx += (nx * radialForce + tx * swirlForce) * 0.2 * dtScale;
              state.vy += (ny * radialForce + ty * swirlForce) * 0.2 * dtScale;
            }
          }

          // Elastic liquid spring return + damping
          const springK = 0.032;
          const damping = Math.pow(0.86, dtScale);
          state.vx = (state.vx - state.dx * springK * dtScale) * damping;
          state.vy = (state.vy - state.dy * springK * dtScale) * damping;
          state.dx += state.vx * dtScale;
          state.dy += state.vy * dtScale;

          const maxDisp = interactionRadius * 0.92;
          const dispMag = Math.hypot(state.dx, state.dy);
          if (dispMag > maxDisp) {
            const clampScale = maxDisp / dispMag;
            state.dx *= clampScale;
            state.dy *= clampScale;
          }
        }

        const px = nominalX + state.dx;
        const py = nominalY + state.dy;
        const [r, g, b] = isDark ? blob.darkRgb : blob.lightRgb;
        const alpha = Math.min(0.68, baseAlpha * blob.alphaWeight);
        const softRadius = blob.radius * 1.22;

        const grad = ctx.createRadialGradient(px, py, 0, px, py, softRadius);
        grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`);
        grad.addColorStop(
          0.28,
          `rgba(${r}, ${g}, ${b}, ${(alpha * 0.72).toFixed(3)})`
        );
        grad.addColorStop(
          0.58,
          `rgba(${r}, ${g}, ${b}, ${(alpha * 0.28).toFixed(3)})`
        );
        grad.addColorStop(
          0.82,
          `rgba(${r}, ${g}, ${b}, ${(alpha * 0.07).toFixed(3)})`
        );
        grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);

        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(px, py, softRadius, 0, Math.PI * 2);
        ctx.fill();
      }

      // Soft Oil-Parting Channel: mengikis celah jernih persis di jalur kursor
      if (animatePhysics && !prefersReducedMotion) {
        if (pointer.active) {
          pointer.holdLife = Math.min(1, pointer.holdLife + dtSec * 6);
        } else {
          pointer.holdLife = Math.max(0, pointer.holdLife - dtSec / 0.6);
        }

        for (let i = wakePoints.length - 1; i >= 0; i -= 1) {
          wakePoints[i].life -= dtSec / 0.6;
          if (wakePoints[i].life <= 0) {
            wakePoints.splice(i, 1);
          }
        }

        if (pointer.holdLife > 0.01 || wakePoints.length > 0) {
          ctx.globalCompositeOperation = "destination-out";

          for (let i = 0; i < wakePoints.length; i += 1) {
            const pt = wakePoints[i];
            drawCutout(pt.x, pt.y, pt.radius, pt.life * 0.78);
          }

          if (pointer.holdLife > 0.01) {
            drawCutout(pointer.x, pointer.y, 44, pointer.holdLife * 0.88);
          }

          ctx.globalCompositeOperation = "source-over";
        }
      }

      pointer.vx *= 0.84;
      pointer.vy *= 0.84;
    };

    const tick = (nowMs: number) => {
      if (
        !isInViewport ||
        document.hidden ||
        prefersReducedMotion ||
        isScrollingPauseRef.current
      ) {
        rafId = null;
        return;
      }
      if (nowMs - lastDrawTime >= FRAME_INTERVAL_MS) {
        lastDrawTime = nowMs;
        drawFrame(nowMs, true);
      }
      rafId = window.requestAnimationFrame(tick);
    };

    const startLoop = () => {
      if (
        prefersReducedMotion ||
        rafId !== null ||
        !isInViewport ||
        document.hidden ||
        isScrollingPauseRef.current
      ) {
        return;
      }
      lastFrameMs = performance.now();
      lastDrawTime = 0;
      rafId = window.requestAnimationFrame(tick);
    };

    const stopLoop = () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (resumeRafId !== null) {
        window.cancelAnimationFrame(resumeRafId);
        resumeRafId = null;
      }
    };

    const clearScrollTimer = () => {
      if (scrollResumeTimer !== null) {
        window.clearTimeout(scrollResumeTimer);
        scrollResumeTimer = null;
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      if (prefersReducedMotion || !isInViewport) {
        return;
      }
      const rect = canvas.getBoundingClientRect();
      const inside =
        e.clientX >= rect.left - 30 &&
        e.clientX <= rect.right + 30 &&
        e.clientY >= rect.top - 30 &&
        e.clientY <= rect.bottom + 30;

      if (!inside) {
        pointer.active = false;
        return;
      }

      const nextX =
        ((e.clientX - rect.left) / Math.max(1, rect.width)) * CANVAS_W;
      const nextY =
        ((e.clientY - rect.top) / Math.max(1, rect.height)) * CANVAS_H;

      if (pointer.active) {
        const dx = nextX - pointer.x;
        const dy = nextY - pointer.y;
        pointer.vx = Math.max(-24, Math.min(24, pointer.vx * 0.5 + dx * 0.5));
        pointer.vy = Math.max(-24, Math.min(24, pointer.vy * 0.5 + dy * 0.5));
      } else {
        pointer.vx = 0;
        pointer.vy = 0;
      }

      pointer.x = nextX;
      pointer.y = nextY;
      pointer.active = true;

      if (isScrollingPauseRef.current) {
        clearScrollTimer();
        isScrollingPauseRef.current = false;
        lastFrameMs = performance.now();
        startLoop();
      }

      const now = performance.now();
      const lastPt = wakePoints[wakePoints.length - 1];
      const movedDist = lastPt
        ? Math.hypot(nextX - lastPt.x, nextY - lastPt.y)
        : 999;

      if (movedDist > 3.5 || now - lastWakeMs > 35) {
        const speed = Math.hypot(pointer.vx, pointer.vy);
        wakePoints.push({
          x: nextX,
          y: nextY,
          radius: 34 + Math.min(22, speed * 1.4),
          life: 1,
        });
        if (wakePoints.length > 8) {
          wakePoints.shift();
        }
        lastWakeMs = now;
      }
    };

    const handlePointerLeave = () => {
      pointer.active = false;
      pointer.vx = 0;
      pointer.vy = 0;
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState !== "visible") {
        clearScrollTimer();
        stopLoop();
        return;
      }
      lastFrameMs = performance.now();
      if (prefersReducedMotion) {
        drawFrame(lastFrameMs, false);
        return;
      }
      if (isInViewport && !isScrollingPauseRef.current) {
        stopLoop();
        resumeRafId = window.requestAnimationFrame(() => {
          resumeRafId = null;
          if (
            document.visibilityState === "visible" &&
            isInViewport &&
            !isScrollingPauseRef.current
          ) {
            lastFrameMs = performance.now();
            startLoop();
          }
        });
      }
    };

    const intersectionObserver = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) {
          return;
        }
        isInViewport = entry.isIntersecting;
        if (!isInViewport) {
          clearScrollTimer();
          stopLoop();
          isScrollingPauseRef.current = false;
        } else if (prefersReducedMotion) {
          drawFrame(performance.now(), false);
        } else if (!isScrollingPauseRef.current) {
          startLoop();
        }
      },
      { threshold: 0.01 }
    );

    const themeObserver = new MutationObserver(() => {
      const nextDark = readIsDarkTheme();
      if (nextDark !== isDark) {
        isDark = nextDark;
        drawFrame(performance.now(), false);
      }
    });

    const handleScroll = () => {
      if (prefersReducedMotion || !isInViewport) {
        return;
      }
      isScrollingPauseRef.current = true;
      stopLoop();
      clearScrollTimer();
      scrollResumeTimer = window.setTimeout(() => {
        scrollResumeTimer = null;
        isScrollingPauseRef.current = false;
        if (document.visibilityState === "visible" && isInViewport) {
          lastFrameMs = performance.now();
          startLoop();
        }
      }, 160);
    };

    intersectionObserver.observe(container);
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "class"],
    });

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    window.addEventListener("pointerleave", handlePointerLeave);
    window.addEventListener("blur", handlePointerLeave);
    window.addEventListener("scroll", handleScroll, { passive: true });
    document.addEventListener("visibilitychange", handleVisibilityChange);

    if (prefersReducedMotion) {
      drawFrame(performance.now(), false);
    } else {
      startLoop();
    }

    return () => {
      stopLoop();
      clearScrollTimer();
      intersectionObserver.disconnect();
      themeObserver.disconnect();
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerleave", handlePointerLeave);
      window.removeEventListener("blur", handlePointerLeave);
      window.removeEventListener("scroll", handleScroll);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [intensity]);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`}
    >
      <canvas
        ref={canvasRef}
        width={CANVAS_W}
        height={CANVAS_H}
        className="pointer-events-none absolute -inset-6 h-[calc(100%+3rem)] w-[calc(100%+3rem)]"
      />
    </div>
  );
}
