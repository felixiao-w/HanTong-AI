"use client";

import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { usePathname } from "next/navigation";
import {
  createContext,
  type MouseEvent as ReactMouseEvent,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { flushSync } from "react-dom";
import { MoonIcon, SunIcon } from "@/components/Icons";
import { TopProgressBar } from "@/components/ui/top-progress-bar";
import {
  completePageMorphEnter,
  getPageMorphSnapshot,
  getServerPageMorphSnapshot,
  subscribePageMorph,
} from "@/lib/route-morph";

export type ThemeMode = "light" | "dark";

const STORAGE_KEY = "hantong-theme";

interface ThemeContextValue {
  theme: ThemeMode;
  setTheme: (next: ThemeMode) => void;
  toggleTheme: (event?: ReactMouseEvent<HTMLElement>) => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "light",
  setTheme: () => undefined,
  toggleTheme: () => undefined,
});

function applyThemeToDocument(theme: ThemeMode): void {
  if (typeof document === "undefined") {
    return;
  }
  const root = document.documentElement;
  root.setAttribute("data-theme", theme);
  root.classList.toggle("dark", theme === "dark");
}

interface ViewTransitionHandle {
  ready: Promise<void>;
  finished: Promise<void>;
}

type DocumentWithThemeVT = Document & {
  startViewTransition?: (cb: () => void) => ViewTransitionHandle;
};

function PageMorphStage({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const prevPathnameRef = useRef<string>(pathname);
  const morph = useSyncExternalStore(
    subscribePageMorph,
    getPageMorphSnapshot,
    getServerPageMorphSnapshot
  );

  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname;
      completePageMorphEnter();
    }
  }, [pathname]);

  let stageClassName = "min-h-screen";
  let stageStyle: { transformOrigin: string } | undefined;

  if (morph.phase === "exiting") {
    stageClassName = "min-h-screen page-morph-exiting";
    stageStyle = {
      transformOrigin: `${morph.originX}px ${morph.originY + morph.exitScrollY}px`,
    };
  } else if (morph.phase === "entering") {
    stageClassName = "min-h-screen page-morph-entering";
    stageStyle = {
      transformOrigin: `${morph.originX}px ${morph.originY}px`,
    };
  }

  return (
    <div className={stageClassName} style={stageStyle}>
      {children}
    </div>
  );
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>("light");
  const themeRef = useRef<ThemeMode>("light");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      const docTheme = document.documentElement.getAttribute("data-theme");
      const resolved: ThemeMode =
        saved === "dark" || docTheme === "dark" ? "dark" : "light";
      themeRef.current = resolved;
      setThemeState(resolved);
      applyThemeToDocument(resolved);
    } catch {
      themeRef.current = "light";
      applyThemeToDocument("light");
    }
  }, []);

  const setTheme = useCallback((next: ThemeMode) => {
    themeRef.current = next;
    setThemeState(next);
    applyThemeToDocument(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage failures cleanly
    }
  }, []);

  const toggleTheme = useCallback((event?: ReactMouseEvent<HTMLElement>) => {
    const next: ThemeMode = themeRef.current === "dark" ? "light" : "dark";
    const commitTheme = () => {
      themeRef.current = next;
      setThemeState(next);
      applyThemeToDocument(next);
      try {
        window.localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // Ignore storage failures cleanly
      }
    };

    const doc = document as DocumentWithThemeVT;
    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (typeof doc.startViewTransition !== "function" || prefersReducedMotion) {
      commitTheme();
      return;
    }

    let x = window.innerWidth - 40;
    let y = 28;
    if (event) {
      if (event.clientX > 0 || event.clientY > 0) {
        x = event.clientX;
        y = event.clientY;
      } else {
        const rect = event.currentTarget?.getBoundingClientRect?.();
        if (rect) {
          x = rect.left + rect.width / 2;
          y = rect.top + rect.height / 2;
        }
      }
    }

    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const rootEl = document.documentElement;
    rootEl.dataset.vt = "theme";

    try {
      const transition = doc.startViewTransition(() => {
        flushSync(() => {
          commitTheme();
        });
      });

      transition.ready
        .then(() => {
          rootEl.animate(
            {
              clipPath: [
                `circle(0px at ${x}px ${y}px)`,
                `circle(${endRadius}px at ${x}px ${y}px)`,
              ],
            },
            {
              duration: 480,
              easing: "cubic-bezier(0.22, 1, 0.36, 1)",
              pseudoElement: "::view-transition-new(root)",
            }
          );
        })
        .catch(() => undefined);

      transition.finished.finally(() => {
        if (rootEl.dataset.vt === "theme") {
          delete rootEl.dataset.vt;
        }
      });
    } catch {
      if (rootEl.dataset.vt === "theme") {
        delete rootEl.dataset.vt;
      }
      commitTheme();
    }
  }, []);

  return (
    <MotionConfig reducedMotion="user">
      <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>
        <TopProgressBar />
        <PageMorphStage>{children}</PageMorphStage>
      </ThemeContext.Provider>
    </MotionConfig>
  );
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}

export function ThemeToggle({
  compact = false,
  showLabel = false,
  fullWidth = false,
}: {
  compact?: boolean;
  showLabel?: boolean;
  fullWidth?: boolean;
}) {
  const { theme, toggleTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (fullWidth) {
    const isDark = mounted && theme === "dark";
    const label = !mounted ? "Tema" : isDark ? "Mode Terang" : "Mode Gelap";

    return (
      <button
        type="button"
        onClick={(e) => toggleTheme(e)}
        title={isDark ? "Beralih ke Mode Terang" : "Beralih ke Mode Gelap"}
        aria-label={label}
        aria-pressed={isDark}
        className="flex h-9 w-full items-center justify-between gap-2 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)]/70 px-3 text-xs font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
      >
        <span className="inline-flex min-w-0 items-center gap-2">
          {isDark ? (
            <SunIcon className="h-4 w-4 shrink-0 text-amber-400" />
          ) : (
            <MoonIcon className="h-4 w-4 shrink-0 text-[var(--text-secondary)]" />
          )}
          <span className="truncate whitespace-nowrap">{label}</span>
        </span>
        <span
          aria-hidden="true"
          className="flex h-4 w-7 shrink-0 items-center rounded-full border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-0.5 transition-colors duration-150"
        >
          <span
            className={`h-2.5 w-2.5 rounded-full transition-transform duration-150 ${
              isDark
                ? "translate-x-3 bg-[var(--accent)]"
                : "translate-x-0 bg-[var(--text-muted)]"
            }`}
          />
        </span>
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={(e) => toggleTheme(e)}
      title={theme === "dark" ? "Beralih ke Tema Terang" : "Beralih ke Tema Gelap"}
      aria-label="Ganti tema tampilan"
      className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)]/85 text-sm font-medium text-[var(--text-secondary)] backdrop-blur-sm transition-[background-color,border-color,color] duration-200 hover:border-[var(--border-strong)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] ${
        compact ? "h-9 w-9 p-0" : "h-9 px-3.5"
      }`}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={theme}
          initial={{ rotate: -45, scale: 0.7, opacity: 0 }}
          animate={{ rotate: 0, scale: 1, opacity: 1 }}
          exit={{ rotate: 45, scale: 0.7, opacity: 0 }}
          transition={{ type: "spring", stiffness: 420, damping: 24 }}
          className="inline-flex items-center justify-center"
        >
          {theme === "dark" ? (
            <SunIcon className="h-4 w-4 text-amber-400" />
          ) : (
            <MoonIcon className="h-4 w-4 text-[var(--text-secondary)]" />
          )}
        </motion.span>
      </AnimatePresence>
      {showLabel && (
        <>
          <span className="hidden dark:inline">Gelap</span>
          <span className="inline dark:hidden">Terang</span>
        </>
      )}
    </button>
  );
}
