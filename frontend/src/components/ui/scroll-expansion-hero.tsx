"use client";

import { ArrowDown } from "lucide-react";
import Image from "next/image";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { SharedAxisText } from "@/components/ui/shared-axis-text";

export interface ScrollExpandMediaProps {
  mediaType?: "video" | "image" | "custom";
  mediaSrc?: string;
  posterSrc?: string;
  bgImageSrc?: string;
  title?: string;
  eyebrow?: string;
  date?: string;
  subtitle?: string;
  scrollToExpand?: string;
  textBlend?: boolean;
  rotatingPhrases?: string[];
  rotatingIntervalMs?: number;
  customMedia?: ReactNode | ((progress: number) => ReactNode);
  customBackground?: ReactNode;
  children?: ReactNode;
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

function easeOutCubic(t: number): number {
  const clamped = clamp01(t);
  return 1 - Math.pow(1 - clamped, 3);
}

const LIQUID_GLASS_BUTTON_CLASS = [
  "group inline-flex h-10 items-center justify-center gap-2 rounded-xl px-4 text-sm font-medium backdrop-blur-md",
  "bg-white/45 text-neutral-900 border border-black/[0.08] shadow-[inset_0_1px_0_0_rgba(255,255,255,0.72),0_4px_16px_rgba(0,0,0,0.06)]",
  "dark:bg-white/[0.07] dark:text-[#FAF9F6] dark:border-white/[0.12] dark:shadow-[inset_0_1px_0_0_rgba(255,255,255,0.18),0_4px_18px_rgba(0,0,0,0.28)]",
  "transition-[transform,background-color,border-color,box-shadow] duration-200 ease-out",
  "hover:-translate-y-0.5 hover:bg-white/65 hover:border-black/[0.14] dark:hover:bg-white/[0.13] dark:hover:border-white/[0.22]",
  "active:translate-y-0",
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-shell)]",
].join(" ");

function measureOffsetWithin(
  el: HTMLElement,
  ancestor: HTMLElement
): { left: number; top: number; width: number; height: number } {
  let left = 0;
  let top = 0;
  let cur: HTMLElement | null = el;

  while (cur && cur !== ancestor) {
    left += cur.offsetLeft;
    top += cur.offsetTop;
    cur = cur.offsetParent as HTMLElement | null;
  }

  if (cur !== ancestor) {
    const elRect = el.getBoundingClientRect();
    const ancRect = ancestor.getBoundingClientRect();
    return {
      left: elRect.left - ancRect.left,
      top: elRect.top - ancRect.top,
      width: el.offsetWidth,
      height: el.offsetHeight,
    };
  }

  return {
    left,
    top,
    width: el.offsetWidth,
    height: el.offsetHeight,
  };
}

export function ScrollExpandMedia({
  mediaType = "custom",
  mediaSrc,
  posterSrc,
  bgImageSrc,
  title = "HanTong Interactive Studio",
  subtitle,
  scrollToExpand = "Scroll untuk membuka Studio ↓",
  textBlend = false,
  rotatingPhrases,
  rotatingIntervalMs = 2100,
  customMedia,
  customBackground,
  children,
}: ScrollExpandMediaProps) {
  const [isTitleHovered, setIsTitleHovered] = useState<boolean>(false);
  const [isScrolled, setIsScrolled] = useState<boolean>(false);

  const isMobileRef = useRef<boolean>(false);
  const reducedMotionRef = useRef<boolean>(false);
  const isScrolledRef = useRef<boolean>(false);
  const lastAnimPRef = useRef<number>(-1);
  const lastExitFadeRef = useRef<number>(-1);
  const trackTravelRef = useRef<number>(1);
  const card1OffsetRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  const stageRef = useRef<HTMLDivElement | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const innerStageRef = useRef<HTMLDivElement | null>(null);
  const backdropRef = useRef<HTMLDivElement | null>(null);
  const headerRef = useRef<HTMLDivElement | null>(null);
  const titleLeftRef = useRef<HTMLSpanElement | null>(null);
  const titleRightRef = useRef<HTMLSpanElement | null>(null);
  const cardFrameRef = useRef<HTMLDivElement | null>(null);
  const hintBarRef = useRef<HTMLDivElement | null>(null);
  const exploreBarRef = useRef<HTMLDivElement | null>(null);
  const mediaOverlayRef = useRef<HTMLDivElement | null>(null);
  const contentSectionRef = useRef<HTMLElement | null>(null);

  const applyVisualProgress = useCallback(
    (rawAnimProgress: number, rawExitFade: number) => {
      const p = clamp01(rawAnimProgress);
      const exitFade = clamp01(rawExitFade);

      const exitFadeChanged = Math.abs(exitFade - lastExitFadeRef.current) > 0.0002;
      if (exitFadeChanged && stageRef.current) {
        lastExitFadeRef.current = exitFade;
        stageRef.current.style.setProperty(
          "--hero-exit-fade",
          exitFade.toFixed(4)
        );
      }

      if (Math.abs(p - lastAnimPRef.current) <= 0.0002) {
        return;
      }
      lastAnimPRef.current = p;

      const nextScrolled = p > 0.02;
      if (nextScrolled !== isScrolledRef.current) {
        isScrolledRef.current = nextScrolled;
        setIsScrolled(nextScrolled);
        if (nextScrolled) {
          setIsTitleHovered(false);
        }
      }

      const mobile = isMobileRef.current;
      const backdropOpacity = Math.max(0.25, 1 - p * 0.65);

      const headerFade = easeOutCubic(clamp01((p - 0.02) / 0.33));
      const headerOpacity = 1 - headerFade;
      const headerTranslateY = -headerFade * 32;
      const titleShiftPx = headerFade * (mobile ? 40 : 88);

      const moveP = easeOutCubic(clamp01((p - 0.05) / 0.65));
      const startScale = mobile ? 0.96 : 0.92;
      const c1X = card1OffsetRef.current.x * (1 - moveP);
      const c1Y = card1OffsetRef.current.y * (1 - moveP);
      const c1Scale = startScale + (1 - startScale) * moveP;

      const shellP = easeOutCubic(clamp01((p - 0.18) / 0.45));
      const c2P = easeOutCubic(clamp01((p - 0.28) / 0.54));
      const c3P = easeOutCubic(clamp01((p - 0.4) / 0.52));

      const cardOffsetY = (mobile ? 50 : 64) * (1 - p);
      const minScale = mobile ? 0.9 : 0.76;
      const cardScale = minScale + (1 - minScale) * p;

      const hintOpacity = Math.max(0, 1 - p / 0.55);
      const exploreOpacity =
        p <= 0.55 ? 0 : Math.min(1, (p - 0.55) / 0.35);

      if (stageRef.current) {
        const s = stageRef.current.style;
        s.setProperty("--hero-p", p.toFixed(4));
        s.setProperty("--hero-y", `${cardOffsetY.toFixed(2)}px`);
        s.setProperty("--hero-scale", cardScale.toFixed(4));
        s.setProperty("--hero-shell-p", shellP.toFixed(4));
        s.setProperty("--hero-c1-x", `${c1X.toFixed(2)}px`);
        s.setProperty("--hero-c1-y", `${c1Y.toFixed(2)}px`);
        s.setProperty("--hero-c1-s", c1Scale.toFixed(4));
        s.setProperty("--hero-c2-p", c2P.toFixed(4));
        s.setProperty("--hero-c2-pe", c2P > 0.15 ? "auto" : "none");
        s.setProperty("--hero-c3-p", c3P.toFixed(4));
        s.setProperty("--hero-c3-pe", c3P > 0.15 ? "auto" : "none");
      }

      if (backdropRef.current) {
        backdropRef.current.style.opacity = backdropOpacity.toFixed(4);
      }

      if (headerRef.current) {
        headerRef.current.style.opacity = headerOpacity.toFixed(4);
        headerRef.current.style.zIndex = p < 0.35 ? "20" : "5";
        headerRef.current.style.transform = `translate3d(0, ${headerTranslateY.toFixed(
          2
        )}px, 0)`;
      }

      if (titleLeftRef.current) {
        titleLeftRef.current.style.transform = `translate3d(${(-titleShiftPx).toFixed(
          2
        )}px, 0, 0)`;
      }

      if (titleRightRef.current) {
        titleRightRef.current.style.transform = `translate3d(${titleShiftPx.toFixed(
          2
        )}px, 0, 0)`;
      }

      if (mediaType !== "custom" && cardFrameRef.current) {
        cardFrameRef.current.style.transform = `translate3d(0, ${cardOffsetY.toFixed(
          2
        )}px, 0) scale3d(${cardScale.toFixed(4)}, ${cardScale.toFixed(4)}, 1)`;
      }

      if (hintBarRef.current) {
        hintBarRef.current.style.opacity = hintOpacity.toFixed(4);
        hintBarRef.current.style.pointerEvents =
          hintOpacity > 0.08 ? "auto" : "none";
      }

      if (exploreBarRef.current) {
        exploreBarRef.current.style.opacity = exploreOpacity.toFixed(4);
        exploreBarRef.current.style.pointerEvents =
          exploreOpacity > 0.2 ? "auto" : "none";
      }

      if (mediaOverlayRef.current) {
        mediaOverlayRef.current.style.opacity = Math.max(
          0,
          0.85 - p
        ).toFixed(4);
      }
    },
    [mediaType]
  );

  const scrollToHeroExpanded = useCallback(() => {
    const track = trackRef.current;
    if (!track) {
      return;
    }
    const targetTop = Math.max(
      0,
      track.offsetTop + Math.round((track.offsetHeight - window.innerHeight) * 0.78)
    );
    window.scrollTo({
      top: targetTop,
      behavior: reducedMotionRef.current ? "auto" : "smooth",
    });
  }, []);

  const scrollToContentSection = useCallback(() => {
    contentSectionRef.current?.scrollIntoView({
      behavior: reducedMotionRef.current ? "auto" : "smooth",
      block: "start",
    });
  }, []);

  useEffect(() => {
    let rafId: number | null = null;

    const measureLayout = () => {
      const mobile = window.innerWidth < 768;
      isMobileRef.current = mobile;

      const track = trackRef.current;
      if (track) {
        trackTravelRef.current = Math.max(
          1,
          track.offsetHeight - window.innerHeight
        );
      }

      const frameEl = cardFrameRef.current;
      if (!frameEl || mediaType !== "custom") {
        card1OffsetRef.current = { x: 0, y: 0 };
        return;
      }

      const card1 = frameEl.querySelector<HTMLElement>('[data-hero-card="1"]');
      if (!card1) {
        card1OffsetRef.current = { x: 0, y: 0 };
        return;
      }

      const frameWidth = frameEl.offsetWidth;
      const frameHeight = frameEl.offsetHeight;
      const card1Box = measureOffsetWithin(card1, frameEl);
      const startScale = mobile ? 0.96 : 0.92;

      const centerOffsetX = mobile
        ? 0
        : frameWidth / 2 - (card1Box.left + card1Box.width / 2);

      const headerTop = headerRef.current?.offsetTop ?? (mobile ? 24 : 32);
      const headerHeight = headerRef.current?.offsetHeight ?? 118;
      const headerBottomInStage = headerTop + headerHeight;
      const innerHeight = innerStageRef.current?.offsetHeight ?? frameHeight;
      const frameTopInStage = (innerHeight - frameHeight) / 2;
      const card1ScaledHalfH = (card1Box.height * startScale) / 2;

      const targetGap = mobile ? 24 : 30;
      const bottomBarReserve = mobile ? 62 : 68;
      const maxCenterYInStage =
        innerHeight - bottomBarReserve - card1ScaledHalfH;
      const idealCenterYInStage =
        headerBottomInStage + targetGap + card1ScaledHalfH;
      const minCenterYInStage =
        headerBottomInStage + 18 + card1ScaledHalfH;

      const clampedCenterYInStage = Math.max(
        minCenterYInStage,
        Math.min(idealCenterYInStage, maxCenterYInStage)
      );
      const safeCenterYInFrame = clampedCenterYInStage - frameTopInStage;
      const centerOffsetY =
        safeCenterYInFrame - (card1Box.top + card1Box.height / 2);

      card1OffsetRef.current = { x: centerOffsetX, y: centerOffsetY };
    };

    const computeTrackProgress = (): number => {
      const track = trackRef.current;
      if (!track) {
        return 0;
      }
      const raw = -track.getBoundingClientRect().top / trackTravelRef.current;
      return clamp01(raw);
    };

    const syncFromScroll = () => {
      rafId = null;
      const trackP = computeTrackProgress();
      const animP = reducedMotionRef.current ? 1 : clamp01(trackP / 0.76);
      const exitFade = reducedMotionRef.current
        ? 0
        : clamp01((trackP - 0.78) / 0.22);
      applyVisualProgress(animP, exitFade);
    };

    const scheduleUpdate = () => {
      if (rafId !== null) {
        return;
      }
      rafId = window.requestAnimationFrame(syncFromScroll);
    };

    const handleResize = () => {
      measureLayout();
      lastAnimPRef.current = -1;
      lastExitFadeRef.current = -1;
      scheduleUpdate();
    };

    reducedMotionRef.current = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    measureLayout();
    const initialTrackP = computeTrackProgress();
    const initialAnimP = reducedMotionRef.current
      ? 1
      : clamp01(initialTrackP / 0.76);
    const initialExitFade = reducedMotionRef.current
      ? 0
      : clamp01((initialTrackP - 0.78) / 0.22);
    applyVisualProgress(initialAnimP, initialExitFade);

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver === "function") {
      resizeObserver = new ResizeObserver(() => {
        measureLayout();
        lastAnimPRef.current = -1;
        lastExitFadeRef.current = -1;
        const trackP = computeTrackProgress();
        const animP = reducedMotionRef.current ? 1 : clamp01(trackP / 0.76);
        const exitFade = reducedMotionRef.current
          ? 0
          : clamp01((trackP - 0.78) / 0.22);
        applyVisualProgress(animP, exitFade);
      });
      if (innerStageRef.current) {
        resizeObserver.observe(innerStageRef.current);
      }
      if (cardFrameRef.current) {
        resizeObserver.observe(cardFrameRef.current);
      }
      if (headerRef.current) {
        resizeObserver.observe(headerRef.current);
      }
    }

    window.addEventListener("scroll", scheduleUpdate, { passive: true });
    window.addEventListener("resize", handleResize, { passive: true });

    return () => {
      window.removeEventListener("scroll", scheduleUpdate);
      window.removeEventListener("resize", handleResize);
      resizeObserver?.disconnect();
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [applyVisualProgress, mediaType]);

  const words = title ? title.trim().split(/\s+/) : [];
  const firstWord = words[0] ?? "";
  const restOfTitle = words.slice(1).join(" ");
  const hasRotatingPhrases = Boolean(
    rotatingPhrases && rotatingPhrases.length > 0
  );
  const scrollToExpandLabel = scrollToExpand
    ? scrollToExpand.replace(/\s*↓\s*$/, "")
    : "";

  const renderedCustomMedia =
    typeof customMedia === "function" ? customMedia(0) : customMedia;

  return (
    <div
      ref={stageRef}
      className="overflow-x-clip bg-[var(--bg-shell)] text-[var(--text-primary)]"
    >
      {/* Native Sticky Scroll Track: 0->76% animasi penuh, 76->100% hold zone tenang */}
      <div
        ref={trackRef}
        className="relative h-[155vh] w-full md:h-[195vh]"
      >
        <section className="sticky top-0 flex h-[100dvh] w-full flex-col items-center justify-center overflow-hidden px-4 pt-16 pb-6 sm:px-6">
          {/* Atmospheric Backdrop Full-Window */}
          <div
            ref={backdropRef}
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 overflow-hidden"
          >
            {customBackground ? (
              customBackground
            ) : bgImageSrc ? (
              <div className="relative h-full w-full">
                <Image
                  src={bgImageSrc}
                  alt=""
                  fill
                  priority
                  className="object-cover object-center"
                />
                <div className="absolute inset-0 bg-[var(--bg-shell)]/65" />
              </div>
            ) : (
              <div className="h-full w-full bg-[var(--bg-shell)]" />
            )}
          </div>

          {/* Peluruhan batas bawah Hero (0 saat awal agar aurora full-window, muncul 0->1 saat 78%->100% keluar layar) */}
          <div
            aria-hidden="true"
            style={{ opacity: "var(--hero-exit-fade, 0)" }}
            className="pointer-events-none absolute inset-x-0 bottom-0 z-[1] h-[180px] bg-gradient-to-b from-transparent to-[var(--bg-shell)]"
          />

          {/* Stage Terpusat: Header (Atas) -> 4-Layer Studio Showcase (Tengah) -> Bar Aksi (Bawah) */}
          <div
            ref={innerStageRef}
            className="relative z-10 flex h-full min-h-[calc(100dvh-6rem)] max-h-[760px] w-full flex-col items-center justify-center"
          >
            {/* 1. Blok Header Hero (Atas, z-20 di depan kartu, memudar mulus via GPU saat scroll) */}
            <div
              ref={headerRef}
              className="pointer-events-none absolute inset-x-0 top-6 z-20 flex flex-col items-center text-center will-change-transform md:top-8 lg:top-9"
            >
              {title &&
                (hasRotatingPhrases ? (
                  <h1
                    onMouseEnter={() => setIsTitleHovered(true)}
                    onMouseLeave={() => setIsTitleHovered(false)}
                    className={`flex flex-col items-center justify-center gap-y-1 font-sans text-[clamp(1.125rem,4.9vw,1.875rem)] font-extrabold leading-[1.15] tracking-tight md:flex-row md:items-center md:gap-x-3.5 md:text-[clamp(1.5rem,2.85vw,2.95rem)] ${
                      isScrolled ? "pointer-events-none" : "pointer-events-auto"
                    } ${textBlend ? "mix-blend-difference" : ""}`}
                  >
                    {firstWord && (
                      <span
                        ref={titleLeftRef}
                        className="inline-flex items-center gap-x-3 py-[0.08em] will-change-transform md:gap-x-3.5 md:whitespace-nowrap"
                      >
                        <span className="text-[var(--accent)]">
                          {firstWord}
                        </span>
                        <span
                          aria-hidden="true"
                          className="hidden font-light text-[var(--text-muted)] opacity-60 md:inline"
                        >
                          &mdash;
                        </span>
                      </span>
                    )}
                    <span
                      ref={titleRightRef}
                      className="inline-flex items-center text-[var(--text-primary)] will-change-transform md:whitespace-nowrap"
                    >
                      <SharedAxisText
                        phrases={rotatingPhrases!}
                        intervalMs={rotatingIntervalMs}
                        paused={isTitleHovered || isScrolled}
                      />
                    </span>
                  </h1>
                ) : (
                  <h1
                    className={`flex flex-wrap items-baseline justify-center gap-x-3 gap-y-0.5 font-sans text-4xl font-extrabold leading-[1.08] tracking-tight md:flex-nowrap md:text-5xl lg:text-6xl ${
                      textBlend ? "mix-blend-difference" : ""
                    }`}
                  >
                    <span
                      ref={titleLeftRef}
                      className="inline-block text-[var(--accent)] will-change-transform md:whitespace-nowrap"
                    >
                      {firstWord}
                    </span>
                    {restOfTitle && (
                      <span
                        ref={titleRightRef}
                        className="inline-block text-[var(--text-primary)] will-change-transform md:whitespace-nowrap"
                      >
                        {restOfTitle}
                      </span>
                    )}
                  </h1>
                ))}

              {subtitle && (
                <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-[var(--text-secondary)] md:text-base">
                  {subtitle}
                </p>
              )}
            </div>

            {/* 2. Stage 4-Lapisan Showcase (Ukuran statis agar 0 layout reflow; lapisan bergerak via GPU) */}
            <div
              ref={cardFrameRef}
              className={
                mediaType === "custom"
                  ? "relative z-10 h-[min(480px,64dvh)] w-[94vw] overflow-visible md:h-[min(560px,70vh)] md:w-[min(1120px,92vw)]"
                  : "hero-card-frame relative z-10 h-[min(500px,66dvh)] w-[94vw] overflow-hidden rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] shadow-2xl md:h-[min(600px,74vh)] md:w-[min(1220px,92vw)]"
              }
            >
              {mediaType === "custom" && renderedCustomMedia ? (
                <div className="h-full w-full">{renderedCustomMedia}</div>
              ) : mediaType === "video" && mediaSrc ? (
                mediaSrc.includes("youtube.com") ||
                mediaSrc.includes("youtu.be") ? (
                  <iframe
                    src={mediaSrc}
                    title={title}
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                    className="h-full w-full border-0"
                  />
                ) : (
                  <video
                    src={mediaSrc}
                    poster={posterSrc}
                    autoPlay
                    muted
                    loop
                    playsInline
                    className="h-full w-full object-cover"
                  />
                )
              ) : mediaSrc ? (
                <div className="relative h-full w-full">
                  <Image
                    src={mediaSrc}
                    alt={title}
                    fill
                    className="object-cover"
                  />
                </div>
              ) : (
                <div className="flex h-full w-full items-center justify-center bg-[var(--bg-subtle)] text-sm text-[var(--text-muted)]">
                  HanTong Studio Showcase
                </div>
              )}

              {mediaType !== "custom" && (
                <div
                  ref={mediaOverlayRef}
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 rounded-2xl bg-gradient-to-t from-[var(--bg-shell)]/45 via-transparent to-transparent"
                />
              )}
            </div>

            {/* 3. Bar Aksi Scroll (Cross-fade DOM refs tanpa React re-render) */}
            <div className="pointer-events-none absolute inset-x-0 bottom-1 z-20 flex min-h-[40px] items-center justify-center sm:bottom-2">
              <div
                ref={hintBarRef}
                className="pointer-events-auto flex flex-wrap items-center justify-center gap-3"
              >
                {scrollToExpandLabel && (
                  <button
                    type="button"
                    onClick={scrollToHeroExpanded}
                    className={LIQUID_GLASS_BUTTON_CLASS}
                  >
                    <span>{scrollToExpandLabel}</span>
                    <ArrowDown className="h-4 w-4 shrink-0 transition-transform duration-200 ease-out group-hover:translate-y-0.5" />
                  </button>
                )}

                <button
                  type="button"
                  onClick={scrollToContentSection}
                  className={LIQUID_GLASS_BUTTON_CLASS}
                >
                  <span>Lewati Animasi</span>
                  <ArrowDown className="h-4 w-4 shrink-0 transition-transform duration-200 ease-out group-hover:translate-y-0.5" />
                </button>
              </div>

              <div
                ref={exploreBarRef}
                style={{ opacity: 0, pointerEvents: "none" }}
                className="absolute inset-0 flex items-center justify-center"
              >
                <button
                  type="button"
                  onClick={scrollToContentSection}
                  className={LIQUID_GLASS_BUTTON_CLASS}
                >
                  <span>Jelajahi 6 Modul di Bawah</span>
                  <ArrowDown className="h-4 w-4 shrink-0 transition-transform duration-200 ease-out group-hover:translate-y-0.5" />
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Section 2: Konten Editorial Bawah Hero */}
      <section
        ref={contentSectionRef}
        className="relative z-10 scroll-mt-16 bg-[var(--bg-shell)]"
      >
        {children}
      </section>
    </div>
  );
}
