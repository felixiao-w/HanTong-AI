"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  PenTool,
  ShieldCheck,
  ShoppingBag,
  UtensilsCrossed,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ThemeToggle } from "@/components/ThemeProvider";
import { FluidAuroraCanvas } from "@/components/ui/fluid-aurora-canvas";
import { HanTongLogo } from "@/components/ui/hantong-logo";
import { TransitionLink } from "@/components/ui/transition-link";

interface AuthShellProps {
  mode: "login" | "register";
  heading: string;
  subheading: string;
  children: ReactNode;
}

const SLIDE_DURATION_MS = 6500;

const SLIDE_META = [
  { id: "hanzi", label: "Hanzi Lab" },
  { id: "hsk", label: "HSK Zen" },
  { id: "decision", label: "Decision AI" },
] as const;

type HanziKey = "大" | "太" | "犬";

const HANZI_SLIDE_DATA: Record<
  HanziKey,
  {
    pinyin: string;
    meaning: string;
    radical: string;
    strokes: number;
    ids: string;
    order: string[];
  }
> = {
  大: {
    pinyin: "dà",
    meaning: "Besar / Luas",
    radical: "大",
    strokes: 3,
    ids: "⿻一人",
    order: ["1. 一", "2. 丿", "3. ㇏"],
  },
  太: {
    pinyin: "tài",
    meaning: "Terlalu / Sangat",
    radical: "大",
    strokes: 4,
    ids: "⿱大丶",
    order: ["1. 一", "2. 丿", "3. ㇏", "4. 丶"],
  },
  犬: {
    pinyin: "quǎn",
    meaning: "Anjing",
    radical: "犬",
    strokes: 4,
    ids: "⿻大丶",
    order: ["1. 一", "2. 丿", "3. ㇏", "4. 丶"],
  },
};

export function AuthShell({
  mode,
  heading,
  subheading,
  children,
}: AuthShellProps) {
  const [activeSlide, setActiveSlide] = useState<number>(0);
  const [prefersReducedMotion, setPrefersReducedMotion] =
    useState<boolean>(false);

  // Interactive slide states
  const [selectedHanzi, setSelectedHanzi] = useState<HanziKey>("大");
  const [selectedHskOption, setSelectedHskOption] = useState<
    "correct" | "wrong" | null
  >(null);
  const [decisionMode, setDecisionMode] = useState<"meal" | "budget">("meal");

  // Delta-time rAF timer refs (anti-error & freeze-in-place saat hover)
  const elapsedMsRef = useRef<number>(0);
  const lastTickRef = useRef<number | null>(null);
  const isPausedRef = useRef<boolean>(false);
  const activeSlideRef = useRef<number>(0);
  const progressFillRef = useRef<HTMLSpanElement | null>(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setPrefersReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => {
      setPrefersReducedMotion(e.matches);
    };
    mq.addEventListener("change", onChange);
    return () => {
      mq.removeEventListener("change", onChange);
    };
  }, []);

  useEffect(() => {
    if (progressFillRef.current) {
      progressFillRef.current.style.transform = prefersReducedMotion
        ? "scaleX(1)"
        : `scaleX(${Math.min(1, elapsedMsRef.current / SLIDE_DURATION_MS).toFixed(4)})`;
    }
  }, [activeSlide, prefersReducedMotion]);

  useEffect(() => {
    if (prefersReducedMotion) {
      return;
    }

    let rafId: number | null = null;
    let resumeRafId: number | null = null;

    const tick = (now: number) => {
      if (document.visibilityState !== "visible") {
        lastTickRef.current = null;
        rafId = null;
        return;
      }

      if (isPausedRef.current) {
        lastTickRef.current = null;
        rafId = window.requestAnimationFrame(tick);
        return;
      }

      if (lastTickRef.current === null) {
        lastTickRef.current = now;
      }

      const dt = Math.min(32, Math.max(0, now - lastTickRef.current));
      lastTickRef.current = now;
      elapsedMsRef.current += dt;

      if (elapsedMsRef.current >= SLIDE_DURATION_MS) {
        elapsedMsRef.current = 0;
        const next = (activeSlideRef.current + 1) % SLIDE_META.length;
        activeSlideRef.current = next;
        setActiveSlide(next);
      }

      if (progressFillRef.current) {
        const ratio = Math.min(1, elapsedMsRef.current / SLIDE_DURATION_MS);
        progressFillRef.current.style.transform = `scaleX(${ratio.toFixed(4)})`;
      }

      rafId = window.requestAnimationFrame(tick);
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState !== "visible") {
        lastTickRef.current = null;
        if (rafId !== null) {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
        if (resumeRafId !== null) {
          window.cancelAnimationFrame(resumeRafId);
          resumeRafId = null;
        }
        return;
      }

      lastTickRef.current = performance.now();
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (resumeRafId !== null) {
        window.cancelAnimationFrame(resumeRafId);
        resumeRafId = null;
      }
      resumeRafId = window.requestAnimationFrame(() => {
        resumeRafId = null;
        if (document.visibilityState === "visible") {
          lastTickRef.current = performance.now();
          rafId = window.requestAnimationFrame(tick);
        }
      });
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    lastTickRef.current = performance.now();
    rafId = window.requestAnimationFrame(tick);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
      if (resumeRafId !== null) {
        window.cancelAnimationFrame(resumeRafId);
      }
    };
  }, [prefersReducedMotion]);

  const goToSlide = useCallback(
    (index: number) => {
      const normalized =
        ((index % SLIDE_META.length) + SLIDE_META.length) % SLIDE_META.length;
      elapsedMsRef.current = 0;
      lastTickRef.current = null;
      activeSlideRef.current = normalized;
      setActiveSlide(normalized);
      if (progressFillRef.current) {
        progressFillRef.current.style.transform = prefersReducedMotion
          ? "scaleX(1)"
          : "scaleX(0)";
      }
    },
    [prefersReducedMotion]
  );

  const handleMouseEnter = useCallback(() => {
    isPausedRef.current = true;
    lastTickRef.current = null;
  }, []);

  const handleMouseLeave = useCallback(() => {
    isPausedRef.current = false;
    lastTickRef.current = null;
  }, []);

  const activeHanziInfo = HANZI_SLIDE_DATA[selectedHanzi];

  return (
    <div className="studio-workspace-bg relative min-h-[100dvh] overflow-hidden text-[var(--text-primary)]">
      {/* Latar Living Full-Bleed: Fluid Aurora Canvas + Watermark 汉通 */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 h-full w-full overflow-hidden"
      >
        <FluidAuroraCanvas intensity="auth" />

        <div className="flex h-full w-full items-center justify-center">
          <span className="font-hanzi-display select-none whitespace-nowrap text-[clamp(220px,32vw,480px)] font-bold leading-none tracking-[0.06em] text-[var(--accent)] opacity-[0.04]">
            汉通
          </span>
        </div>
      </div>

      {/* Desktop Split-Screen (7:5) & Mobile Full-Bleed Aurora */}
      <div className="relative z-10 grid min-h-[100dvh] lg:grid-cols-12">
        {/* Kolom Kiri: Living Hero Showcase */}
        <aside className="hidden p-10 lg:col-span-7 lg:flex lg:flex-col lg:justify-between xl:p-14">
          <div className="flex items-center justify-between gap-4">
            <TransitionLink href="/" className="inline-flex items-center">
              <HanTongLogo size="sm" showWordmark />
            </TransitionLink>

            <TransitionLink
              href="/"
              className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--accent)]"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Kembali ke Beranda</span>
            </TransitionLink>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="my-auto max-w-xl space-y-7 py-8"
          >
            <div>
              <h2 className="text-3xl font-extrabold leading-[1.14] tracking-tight text-[var(--text-primary)] xl:text-4xl">
                Satu Studio Presisi untuk Bahasa Mandarin &amp; Keputusan
                Harian.
              </h2>
            </div>

            {/* Interactive 3-Slide Showcase Card */}
            <div
              onMouseEnter={handleMouseEnter}
              onMouseLeave={handleMouseLeave}
            >
              <div className="studio-sheet overflow-hidden p-6 lg:p-7">
                <div className="min-h-[245px]">
                  <AnimatePresence mode="wait" initial={false}>
                    {/* SLIDE 1: Hanzi Mi Zi Ge & Etimologi (Interaktif) */}
                    {activeSlide === 0 && (
                      <motion.div
                        key="slide-hanzi"
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -8 }}
                        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                        className="space-y-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
                            <PenTool
                              aria-hidden="true"
                              style={{ color: "rgb(var(--mod-rgb))" }}
                              className="h-3.5 w-3.5"
                            />
                            <span>Hanzi Mi Zi Ge &amp; Etimologi</span>
                          </span>
                        </div>

                        <div className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-surface)] px-3.5 py-2.5">
                          <span className="text-xs font-medium text-[var(--text-muted)]">
                            Klik karakter mirip:
                          </span>
                          <div className="flex items-center gap-1.5">
                            {(["大", "太", "犬"] as const).map((char) => {
                              const active = selectedHanzi === char;
                              return (
                                <button
                                  key={char}
                                  type="button"
                                  onClick={() => setSelectedHanzi(char)}
                                  className={`font-hanzi-display h-8 w-8 rounded-xl text-sm font-bold transition-[background-color,border-color,color,box-shadow,transform] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                                    active
                                      ? "studio-cta-primary"
                                      : "studio-glass-row text-[var(--text-primary)]"
                                  }`}
                                >
                                  {char}
                                </button>
                              );
                            })}
                          </div>
                        </div>

                        <div className="flex items-center gap-5 pt-1">
                          <div className="mizige-box flex h-24 w-24 shrink-0 items-center justify-center rounded-2xl border border-[var(--border-strong)]">
                            <span className="font-hanzi-display text-5xl font-bold leading-none text-[var(--text-primary)]">
                              {selectedHanzi}
                            </span>
                          </div>

                          <div className="min-w-0 flex-1 space-y-2">
                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                              <div>
                                <span
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="font-mono-nums text-sm font-bold"
                                >
                                  {activeHanziInfo.pinyin}
                                </span>
                                <span className="ml-2 text-xs font-semibold text-[var(--text-primary)]">
                                  {activeHanziInfo.meaning}
                                </span>
                              </div>
                              <span
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="font-mono-nums tabular-nums text-xs font-semibold"
                              >
                                {activeHanziInfo.strokes} goresan
                              </span>
                            </div>

                            <p className="text-xs text-[var(--text-secondary)]">
                              Radikal:{" "}
                              <strong className="font-hanzi-body text-[var(--text-primary)]">
                                {activeHanziInfo.radical}
                              </strong>{" "}
                              &bull; IDS: {activeHanziInfo.ids}
                            </p>

                            <div className="flex flex-wrap gap-1.5">
                              {activeHanziInfo.order.map((stroke) => (
                                <span
                                  key={stroke}
                                  className="font-mono-nums font-hanzi-body rounded-lg border border-[var(--border-soft)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-primary)]"
                                >
                                  {stroke}
                                </span>
                              ))}
                            </div>
                          </div>
                        </div>
                      </motion.div>
                    )}

                    {/* SLIDE 2: Latihan HSK (Interaktif) */}
                    {activeSlide === 1 && (
                      <motion.div
                        key="slide-hsk"
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -8 }}
                        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                        className="space-y-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
                            <BookOpen
                              aria-hidden="true"
                              style={{ color: "rgb(var(--mod-rgb))" }}
                              className="h-3.5 w-3.5"
                            />
                            <span>Latihan HSK</span>
                          </span>
                        </div>

                        <div className="py-1 text-center">
                          <p className="font-hanzi-display text-4xl font-bold tracking-tight text-[var(--text-primary)]">
                            怎么办
                          </p>
                          <p className="mt-1.5 text-xs font-medium text-[var(--text-muted)]">
                            Klik salah satu arti yang paling tepat
                          </p>
                        </div>

                        <div className="grid grid-cols-2 gap-2.5 text-xs">
                          <button
                            type="button"
                            onClick={() => setSelectedHskOption("correct")}
                            className={`flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                              selectedHskOption === "correct"
                                ? "border border-[var(--ok-border)] bg-[var(--ok-bg)] font-semibold text-[var(--ok-text)]"
                                : "studio-glass-row font-medium text-[var(--text-primary)]"
                            }`}
                          >
                            <span className="flex items-center gap-2">
                              <kbd className="font-mono-nums rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[10px] text-[var(--text-primary)]">
                                1
                              </kbd>
                              <span>Bagaimana ini?</span>
                            </span>
                            {selectedHskOption === "correct" && (
                              <CheckCircle2 className="h-4 w-4 shrink-0" />
                            )}
                          </button>

                          <button
                            type="button"
                            onClick={() => setSelectedHskOption("wrong")}
                            className={`flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                              selectedHskOption === "wrong"
                                ? "border border-[var(--danger-border)] bg-[var(--danger-bg)] font-semibold text-[var(--danger-text)]"
                                : "studio-glass-row font-medium text-[var(--text-secondary)]"
                            }`}
                          >
                            <span className="flex items-center gap-2">
                              <kbd className="font-mono-nums rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[10px] text-[var(--text-primary)]">
                                2
                              </kbd>
                              <span>Terlalu mahal</span>
                            </span>
                            {selectedHskOption === "wrong" && (
                              <XCircle className="h-4 w-4 shrink-0" />
                            )}
                          </button>
                        </div>

                        <div className="min-h-[28px] text-center text-xs">
                          {selectedHskOption === "correct" ? (
                            <span className="font-medium text-[var(--ok-text)]">
                              Benar!{" "}
                              <span className="font-mono-nums font-semibold">
                                怎么办 (zěnmebàn)
                              </span>{" "}
                              berarti &ldquo;Bagaimana ini?&rdquo;.
                            </span>
                          ) : selectedHskOption === "wrong" ? (
                            <span className="font-medium text-[var(--danger-text)]">
                              Kurang tepat &mdash; jawaban benar adalah{" "}
                              <strong>Bagaimana ini?</strong>.
                            </span>
                          ) : (
                            <span className="text-[var(--text-muted)]">
                              Mode ujian mengunci Pinyin otomatis tanpa celah.
                            </span>
                          )}
                        </div>
                      </motion.div>
                    )}

                    {/* SLIDE 3: Keputusan Harian (Interaktif) */}
                    {activeSlide === 2 && (
                      <motion.div
                        key="slide-decision"
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -8 }}
                        transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                        className="space-y-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
                            <ShieldCheck
                              aria-hidden="true"
                              className="h-3.5 w-3.5 text-[var(--ok-text)]"
                            />
                            <span>Keputusan Harian</span>
                          </span>
                        </div>

                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => setDecisionMode("meal")}
                            className={`inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition-[background-color,border-color,color,box-shadow,transform] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                              decisionMode === "meal"
                                ? "studio-cta-primary"
                                : "studio-glass-row text-[var(--text-secondary)]"
                            }`}
                          >
                            <UtensilsCrossed className="h-3.5 w-3.5" />
                            <span>No Pork &middot; Tidak Pedas</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => setDecisionMode("budget")}
                            className={`inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-xs font-semibold transition-[background-color,border-color,color,box-shadow,transform] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                              decisionMode === "budget"
                                ? "studio-cta-primary"
                                : "studio-glass-row text-[var(--text-secondary)]"
                            }`}
                          >
                            <ShoppingBag className="h-3.5 w-3.5" />
                            <span>Budget &lt; Rp150k</span>
                          </button>
                        </div>

                        {decisionMode === "meal" ? (
                          <div className="studio-pastel-card space-y-2.5 p-4">
                            <div className="flex items-center justify-between gap-2">
                              <p className="font-hanzi-body text-sm font-bold text-[var(--text-primary)]">
                                Ayam Kung Pao (宫保鸡丁)
                              </p>
                              <span className="whitespace-nowrap rounded-lg border border-[var(--ok-border)] bg-[var(--ok-bg)] px-2 py-0.5 text-[10px] font-semibold text-[var(--ok-text)]">
                                Pantangan Aman
                              </span>
                            </div>
                            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                              Menu utama aman tanpa babi &amp; tidak pedas
                              sesuai pantangan makan Anda. Pendamping: Sup Tomat
                              Telur hangat.
                            </p>
                          </div>
                        ) : (
                          <div className="studio-pastel-card space-y-2.5 p-4">
                            <div className="flex items-center justify-between gap-2">
                              <p className="font-mono-nums tabular-nums text-sm font-bold text-[var(--text-primary)]">
                                Paket Bundling Rp138.000
                              </p>
                              <span className="font-mono-nums tabular-nums whitespace-nowrap rounded-lg border border-[var(--ok-border)] bg-[var(--ok-bg)] px-2 py-0.5 text-[10px] font-semibold text-[var(--ok-text)]">
                                Skor 94/100
                              </span>
                            </div>
                            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                              Terakit pas di bawah batas Rp150.000 (sisa
                              Rp12.000) dengan pemeriksaan kualitas produk dan
                              keaslian diskon.
                            </p>
                          </div>
                        )}
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>

                {/* Footer Kartu: 3 Segmented Progress Pill + Prev/Next */}
                <div className="mt-4 space-y-3 border-t border-[var(--border-soft)] pt-4">
                  <div className="grid grid-cols-3 gap-2">
                    {SLIDE_META.map((slide, idx) => {
                      const isActive = idx === activeSlide;
                      const isPassed = idx < activeSlide;
                      return (
                        <button
                          key={slide.id}
                          type="button"
                          onClick={() => goToSlide(idx)}
                          className="group rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                        >
                          <span
                            style={
                              isActive
                                ? { color: "rgb(var(--mod-rgb))" }
                                : undefined
                            }
                            className={`block text-[11px] font-semibold transition-colors ${
                              isActive
                                ? ""
                                : "text-[var(--text-muted)] group-hover:text-[var(--text-primary)]"
                            }`}
                          >
                            {slide.label}
                          </span>
                          <span className="mt-1.5 block h-1.5 w-full overflow-hidden rounded-full bg-[var(--border-strong)]">
                            {isPassed ? (
                              <span
                                style={{
                                  backgroundColor: "rgb(var(--mod-rgb))",
                                }}
                                className="block h-full w-full rounded-full opacity-55"
                              />
                            ) : isActive ? (
                              <span
                                key={`fill-${activeSlide}`}
                                ref={progressFillRef}
                                style={{
                                  transformOrigin: "left center",
                                  backgroundColor: "rgb(var(--mod-rgb))",
                                }}
                                className="block h-full w-full rounded-full"
                              />
                            ) : (
                              <span className="block h-full w-0 rounded-full" />
                            )}
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <span className="font-mono-nums tabular-nums text-xs font-semibold text-[var(--text-secondary)]">
                      {activeSlide + 1} / {SLIDE_META.length}
                    </span>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => goToSlide(activeSlide - 1)}
                        aria-label="Slide sebelumnya"
                        className="studio-glass-row inline-flex h-8 w-8 items-center justify-center rounded-xl text-[var(--text-secondary)] hover:text-[var(--text-primary)] focus-visible:outline-none"
                      >
                        <ChevronLeft className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => goToSlide(activeSlide + 1)}
                        aria-label="Slide berikutnya"
                        className="studio-glass-row inline-flex h-8 w-8 items-center justify-center rounded-xl text-[var(--text-secondary)] hover:text-[var(--text-primary)] focus-visible:outline-none"
                      >
                        <ChevronRight className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>

          <div aria-hidden="true" className="hidden lg:block" />
        </aside>

        {/* Kolom Kanan: Floating Form Stage (Gamified Clean Card) */}
        <main className="relative flex flex-col justify-between bg-transparent p-5 sm:p-8 lg:col-span-5 lg:p-10">
          <div className="flex items-center justify-between gap-3">
            <TransitionLink href="/" className="inline-flex items-center lg:hidden">
              <HanTongLogo size="sm" showWordmark />
            </TransitionLink>

            <div className="hidden lg:block" />

            <div className="flex items-center gap-3">
              <ThemeToggle showLabel />
              <TransitionLink
                href={mode === "login" ? "/register" : "/login"}
                className="studio-glass-row inline-flex h-9 items-center rounded-xl px-3.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none"
              >
                {mode === "login" ? "Daftar" : "Masuk"}
              </TransitionLink>
            </div>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="my-auto flex w-full justify-center py-6"
          >
            <div className="studio-sheet w-full max-w-[440px] p-7 sm:p-9">
              <div>
                <h1 className="text-2xl font-semibold tracking-[-0.025em] text-[var(--text-primary)]">
                  {heading}
                </h1>
                <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                  {subheading}
                </p>
              </div>

              <div className="mt-6">{children}</div>
            </div>
          </motion.div>

          <div className="flex items-center text-xs text-[var(--text-muted)] lg:hidden">
            <TransitionLink
              href="/"
              className="inline-flex items-center gap-1 font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--accent)]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Beranda</span>
            </TransitionLink>
          </div>
        </main>
      </div>
    </div>
  );
}
