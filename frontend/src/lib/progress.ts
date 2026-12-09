export type ProgressPhase =
  | "idle"
  | "nav-exiting"
  | "nav-trickle"
  | "api"
  | "completing"
  | "fading";

export interface ProgressSnapshot {
  visible: boolean;
  progress: number;
  isNavigating: boolean;
  phase: ProgressPhase;
}

type ProgressListener = (snapshot: ProgressSnapshot) => void;

const NAV_SAFETY_TIMEOUT_MS = 5000;
const API_SAFETY_TIMEOUT_MS = 15000;
const NAV_EXIT_TARGET = 72;
const NAV_TRICKLE_DELAY_MS = 190;
const NAV_TRICKLE_INTERVAL_MS = 160;
const NAV_TRICKLE_CAP = 90;
const API_INITIAL_PROGRESS = 18;
const API_TRICKLE_INTERVAL_MS = 140;
const API_TRICKLE_CAP = 86;
const COMPLETE_DURATION_MS = 160;
const FADE_DURATION_MS = 120;

let snapshot: ProgressSnapshot = {
  visible: false,
  progress: 0,
  isNavigating: false,
  phase: "idle",
};
let navActive = false;
let apiCount = 0;
let trickleTimer: number | null = null;
let navTrickleDelayTimer: number | null = null;
let startRafId: number | null = null;
let fadeTimer: number | null = null;
let resetTimer: number | null = null;
let pulseTimer: number | null = null;
let navSafetyTimer: number | null = null;
const apiSafetyTimers: number[] = [];

const listeners = new Set<ProgressListener>();

function isBusy(): boolean {
  return navActive || apiCount > 0;
}

function emit(): void {
  const current = snapshot;
  listeners.forEach((listener) => listener(current));
}

function clearStartRaf(): void {
  if (startRafId !== null) {
    window.cancelAnimationFrame(startRafId);
    startRafId = null;
  }
}

function clearFinishTimers(): void {
  if (fadeTimer !== null) {
    window.clearTimeout(fadeTimer);
    fadeTimer = null;
  }
  if (resetTimer !== null) {
    window.clearTimeout(resetTimer);
    resetTimer = null;
  }
  if (pulseTimer !== null) {
    window.clearTimeout(pulseTimer);
    pulseTimer = null;
  }
}

function clearTrickleTimer(): void {
  if (trickleTimer !== null) {
    window.clearInterval(trickleTimer);
    trickleTimer = null;
  }
}

function clearNavTrickleDelayTimer(): void {
  if (navTrickleDelayTimer !== null) {
    window.clearTimeout(navTrickleDelayTimer);
    navTrickleDelayTimer = null;
  }
}

function clearNavSafetyTimer(): void {
  if (navSafetyTimer !== null) {
    window.clearTimeout(navSafetyTimer);
    navSafetyTimer = null;
  }
}

function scheduleFadeOut(): void {
  clearFinishTimers();
  fadeTimer = window.setTimeout(() => {
    fadeTimer = null;
    if (isBusy()) {
      return;
    }
    snapshot = {
      visible: false,
      progress: 100,
      isNavigating: navActive,
      phase: "fading",
    };
    emit();

    resetTimer = window.setTimeout(() => {
      resetTimer = null;
      if (!isBusy() && !snapshot.visible) {
        snapshot = {
          visible: false,
          progress: 0,
          isNavigating: navActive,
          phase: "idle",
        };
        emit();
      }
    }, FADE_DURATION_MS);
  }, COMPLETE_DURATION_MS);
}

function startSlowNavTrickle(): void {
  clearTrickleTimer();
  trickleTimer = window.setInterval(() => {
    if (!navActive) {
      clearTrickleTimer();
      return;
    }
    const remaining = NAV_TRICKLE_CAP - snapshot.progress;
    if (remaining > 0.25) {
      const step = Math.max(0.4, remaining * 0.16);
      snapshot = {
        visible: true,
        progress: Math.min(NAV_TRICKLE_CAP, snapshot.progress + step),
        isNavigating: true,
        phase: "nav-trickle",
      };
      emit();
    }
  }, NAV_TRICKLE_INTERVAL_MS);
}

function beginApiBar(): void {
  clearFinishTimers();

  if (navActive) {
    if (snapshot.visible) {
      return;
    }
  }

  const initialProgress = snapshot.visible
    ? Math.max(snapshot.progress, API_INITIAL_PROGRESS)
    : API_INITIAL_PROGRESS;
  snapshot = {
    visible: true,
    progress: initialProgress,
    isNavigating: navActive,
    phase: navActive ? "nav-trickle" : "api",
  };
  emit();

  if (trickleTimer === null) {
    trickleTimer = window.setInterval(() => {
      if (!isBusy()) {
        clearTrickleTimer();
        return;
      }
      const cap = navActive ? NAV_TRICKLE_CAP : API_TRICKLE_CAP;
      const remaining = cap - snapshot.progress;
      if (remaining > 0.2) {
        const step = Math.max(0.35, remaining * 0.14);
        snapshot = {
          visible: true,
          progress: Math.min(cap, snapshot.progress + step),
          isNavigating: navActive,
          phase: navActive ? "nav-trickle" : "api",
        };
        emit();
      }
    }, API_TRICKLE_INTERVAL_MS);
  }
}

function finishIfIdle(): void {
  if (isBusy()) {
    if (snapshot.isNavigating !== navActive) {
      snapshot = { ...snapshot, isNavigating: navActive };
      emit();
    }
    return;
  }

  clearTrickleTimer();
  clearNavTrickleDelayTimer();
  clearStartRaf();

  if (!snapshot.visible) {
    snapshot = {
      visible: false,
      progress: 0,
      isNavigating: false,
      phase: "idle",
    };
    emit();
    return;
  }

  snapshot = {
    visible: true,
    progress: 100,
    isNavigating: false,
    phase: "completing",
  };
  emit();
  scheduleFadeOut();
}

export function getProgressSnapshot(): ProgressSnapshot {
  return snapshot;
}

export function subscribeProgress(listener: ProgressListener): () => void {
  listeners.add(listener);
  listener(snapshot);
  return () => {
    listeners.delete(listener);
  };
}

export function startNavigation(): void {
  if (typeof window === "undefined") {
    return;
  }

  navActive = true;
  clearFinishTimers();
  clearTrickleTimer();
  clearNavTrickleDelayTimer();
  clearStartRaf();
  clearNavSafetyTimer();

  navSafetyTimer = window.setTimeout(() => {
    navSafetyTimer = null;
    clearNavigation();
  }, NAV_SAFETY_TIMEOUT_MS);

  const shouldResetFromFinish =
    snapshot.progress >= NAV_EXIT_TARGET &&
    (snapshot.phase === "completing" || snapshot.phase === "fading");

  if (shouldResetFromFinish) {
    snapshot = {
      visible: false,
      progress: 0,
      isNavigating: true,
      phase: "idle",
    };
    emit();

    startRafId = window.requestAnimationFrame(() => {
      startRafId = null;
      if (!navActive) {
        return;
      }
      snapshot = {
        visible: true,
        progress: NAV_EXIT_TARGET,
        isNavigating: true,
        phase: "nav-exiting",
      };
      emit();
    });
  } else {
    const startVal = snapshot.visible
      ? Math.max(snapshot.progress, NAV_EXIT_TARGET)
      : NAV_EXIT_TARGET;
    snapshot = {
      visible: true,
      progress: startVal,
      isNavigating: true,
      phase: "nav-exiting",
    };
    emit();
  }

  navTrickleDelayTimer = window.setTimeout(() => {
    navTrickleDelayTimer = null;
    if (navActive) {
      startSlowNavTrickle();
    }
  }, NAV_TRICKLE_DELAY_MS);
}

export function clearNavigation(): void {
  if (typeof window === "undefined") {
    return;
  }

  clearNavSafetyTimer();
  clearNavTrickleDelayTimer();
  clearStartRaf();

  if (!navActive) {
    if (snapshot.isNavigating) {
      snapshot = { ...snapshot, isNavigating: false };
      emit();
    }
    return;
  }

  navActive = false;
  finishIfIdle();
}

export function doneNavigation(): void {
  clearNavigation();
}

export function startProgress(): void {
  if (typeof window === "undefined") {
    return;
  }

  apiCount += 1;
  const safetyTimerId = window.setTimeout(() => {
    const idx = apiSafetyTimers.indexOf(safetyTimerId);
    if (idx !== -1) {
      apiSafetyTimers.splice(idx, 1);
      apiCount = Math.max(0, apiCount - 1);
      finishIfIdle();
    }
  }, API_SAFETY_TIMEOUT_MS);
  apiSafetyTimers.push(safetyTimerId);

  beginApiBar();
}

export function doneProgress(): void {
  if (typeof window === "undefined") {
    return;
  }

  const timerId = apiSafetyTimers.shift();
  if (timerId !== undefined) {
    window.clearTimeout(timerId);
  }

  if (apiCount === 0) {
    return;
  }

  apiCount = Math.max(0, apiCount - 1);
  finishIfIdle();
}

export function pulseProgress(): void {
  if (typeof window === "undefined" || navActive || apiCount > 0) {
    return;
  }

  clearTrickleTimer();
  clearNavTrickleDelayTimer();
  clearStartRaf();
  clearFinishTimers();

  snapshot = {
    visible: true,
    progress: 35,
    isNavigating: false,
    phase: "api",
  };
  emit();

  pulseTimer = window.setTimeout(() => {
    pulseTimer = null;
    if (navActive || apiCount > 0) {
      return;
    }
    snapshot = {
      visible: true,
      progress: 100,
      isNavigating: false,
      phase: "completing",
    };
    emit();
    scheduleFadeOut();
  }, 24);
}
