import { clearNavigation, startNavigation } from "@/lib/progress";

export type PageMorphPhase = "idle" | "exiting" | "entering";

export interface PageMorphSnapshot {
  phase: PageMorphPhase;
  originX: number;
  originY: number;
  exitScrollY: number;
  enterNonce: number;
}

const EXIT_DURATION_MS = 180;
const ENTER_DURATION_MS = 280;
const SAFETY_TIMEOUT_MS = 5000;

const SERVER_SNAPSHOT: PageMorphSnapshot = {
  phase: "idle",
  originX: 0,
  originY: 0,
  exitScrollY: 0,
  enterNonce: 0,
};

let snapshot: PageMorphSnapshot = { ...SERVER_SNAPSHOT };
let exitTimer: number | null = null;
let enterTimer: number | null = null;
let safetyTimer: number | null = null;

const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

function clearMorphTimers(): void {
  if (exitTimer !== null) {
    window.clearTimeout(exitTimer);
    exitTimer = null;
  }
  if (enterTimer !== null) {
    window.clearTimeout(enterTimer);
    enterTimer = null;
  }
  if (safetyTimer !== null) {
    window.clearTimeout(safetyTimer);
    safetyTimer = null;
  }
}

function resolveViewportOrigin(origin?: { x: number; y: number }): {
  x: number;
  y: number;
} {
  const defaultX = Math.round(window.innerWidth / 2);
  const defaultY = Math.round(window.innerHeight / 2);
  if (!origin) {
    return { x: defaultX, y: defaultY };
  }
  const x = Number.isFinite(origin.x)
    ? Math.min(window.innerWidth, Math.max(0, Math.round(origin.x)))
    : defaultX;
  const y = Number.isFinite(origin.y)
    ? Math.min(window.innerHeight, Math.max(0, Math.round(origin.y)))
    : defaultY;
  return { x, y };
}

export function subscribePageMorph(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getPageMorphSnapshot(): PageMorphSnapshot {
  return snapshot;
}

export function getServerPageMorphSnapshot(): PageMorphSnapshot {
  return SERVER_SNAPSHOT;
}

export function triggerPageMorph(
  _href: string,
  navigateFn: () => void,
  origin?: { x: number; y: number }
): void {
  if (typeof window === "undefined") {
    navigateFn();
    return;
  }

  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  if (prefersReducedMotion) {
    clearMorphTimers();
    startNavigation();
    navigateFn();
    return;
  }

  clearMorphTimers();

  const { x, y } = resolveViewportOrigin(origin);
  snapshot = {
    phase: "exiting",
    originX: x,
    originY: y,
    exitScrollY: window.scrollY,
    enterNonce: snapshot.enterNonce,
  };
  emit();
  startNavigation();

  exitTimer = window.setTimeout(() => {
    exitTimer = null;
    navigateFn();
  }, EXIT_DURATION_MS);

  safetyTimer = window.setTimeout(() => {
    safetyTimer = null;
    if (snapshot.phase === "exiting") {
      snapshot = {
        ...snapshot,
        phase: "idle",
        exitScrollY: 0,
      };
      emit();
      clearNavigation();
    }
  }, SAFETY_TIMEOUT_MS);
}

export function completePageMorphEnter(): void {
  if (typeof window === "undefined") {
    return;
  }

  clearMorphTimers();
  clearNavigation();

  const prefersReducedMotion = window.matchMedia(
    "(prefers-reduced-motion: reduce)"
  ).matches;

  if (prefersReducedMotion) {
    if (snapshot.phase !== "idle" || snapshot.exitScrollY !== 0) {
      snapshot = {
        ...snapshot,
        phase: "idle",
        exitScrollY: 0,
      };
      emit();
    }
    return;
  }

  const fromExit = snapshot.phase === "exiting";
  const originX = fromExit ? snapshot.originX : Math.round(window.innerWidth / 2);
  const originY = fromExit
    ? snapshot.originY
    : Math.round(window.innerHeight / 2);

  snapshot = {
    phase: "entering",
    originX,
    originY,
    exitScrollY: 0,
    enterNonce: snapshot.enterNonce + 1,
  };
  emit();

  enterTimer = window.setTimeout(() => {
    enterTimer = null;
    if (snapshot.phase === "entering") {
      snapshot = {
        ...snapshot,
        phase: "idle",
      };
      emit();
    }
  }, ENTER_DURATION_MS);
}
