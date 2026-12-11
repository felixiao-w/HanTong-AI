"use client";

import {
  ArrowRight,
  ArrowUp,
  BookOpen,
  Database,
  Film,
  Languages,
  PenTool,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  UtensilsCrossed,
} from "lucide-react";
import { memo, useEffect, useRef, useState, type ReactNode } from "react";
import { ThemeToggle } from "@/components/ThemeProvider";
import { FluidAuroraCanvas } from "@/components/ui/fluid-aurora-canvas";
import { HanTongLogo } from "@/components/ui/hantong-logo";
import { InteractiveHoverButton } from "@/components/ui/interactive-hover-button";
import { ScrollExpandMedia } from "@/components/ui/scroll-expansion-hero";
import { ScrollLinkedReveal } from "@/components/ui/scroll-linked-reveal";
import {
  SpotlightBentoGrid,
  SpotlightCard,
} from "@/components/ui/spotlight-card";
import { TransitionLink } from "@/components/ui/transition-link";
import { getMe } from "@/lib/api";
import { clearCachedUser, setCachedUser } from "@/lib/auth";
import type { StudioTabId } from "@/types/api";

const HERO_ROTATING_PHRASES = [
  "Uji Ingatan, Taklukkan HSK",
  "Segores Tinta, Seutuh Makna",
  "Jernih Kata, Tenang Nada",
  "Belajar Lewat Layar & Cerita",
  "Mengenal Bahasa dari Rasa",
  "Cermat Memilih, Bijak Belanja",
];

const DIFFERENTIATORS = [
  {
    icon: ShieldCheck,
    title: "Fokus & Terarah",
    description:
      "Langsung menuju tujuan tanpa distraksi. Setiap modul dan asisten tetap berada di jalur sesuai kebutuhan Anda.",
  },
  {
    icon: Database,
    title: "Referensi Terkurasi",
    description:
      "Kosakata HSK, urutan goresan Hanzi, dan kurasi pilihan disusun dari data terstruktur yang akurat.",
  },
  {
    icon: Sparkles,
    title: "Siap Dipakai Sehari-hari",
    description:
      "Dari latihan ujian dan bedah karakter hingga memilih tontonan, kuliner sesuai pantangan, dan belanja sesuai anggaran.",
  },
];

const CAPABILITIES: {
  id: StudioTabId;
  title: string;
  problem: string;
  icon: typeof BookOpen;
}[] = [
  {
    id: "hsk",
    title: "HSK Quiz & Ujian",
    problem:
      "Sesi Latihan, Kuis, dan Ujian ber-timer dengan Pinyin terkunci OFF serta pelacakan kata lemah per akun.",
    icon: BookOpen,
  },
  {
    id: "hanzi",
    title: "Hanzi Stroke",
    problem:
      "Bedah radikal, dekomposisi IDS, kotak kaligrafi Mi Zi Ge, serta matriks pembanding karakter mirip.",
    icon: PenTool,
  },
  {
    id: "translator",
    title: "Sentence Translator",
    problem:
      "Terjemahan dua kolom sesuai lawan bicara (teman, dosen/atasan, umum) beserta catatan kesopanan dan tata bahasa.",
    icon: Languages,
  },
  {
    id: "drama",
    title: "Drama & Film",
    problem:
      "Matchmaker anti-scroll berdasarkan sisa waktu luang dan mood dengan relaksasi filter otomatis.",
    icon: Film,
  },
  {
    id: "culinary",
    title: "Kuliner Tiongkok",
    problem:
      "Pengambil keputusan menu harian yang mengunci keras pantangan Tanpa Babi, Seafood, Tidak Pedas, atau Vegetarian.",
    icon: UtensilsCrossed,
  },
  {
    id: "shopping",
    title: "Shopping Advisor",
    problem:
      "Perakit paket di bawah budget maksimal dengan audit keaslian diskon dan kualitas produk.",
    icon: ShoppingBag,
  },
];

const HSK_DEMO_OPTIONS = [
  { key: "1", label: "Bagaimana ini?", selected: true },
  { key: "2", label: "Sangat cepat", selected: false },
  { key: "3", label: "Terlalu mahal", selected: false },
  { key: "4", label: "Sudah selesai", selected: false },
] as const;

const SHOWCASE_FEATURES: {
  title: string;
  icon: typeof PenTool;
  description: ReactNode;
}[] = [
  {
    title: "Hanzi Mi Zi Ge",
    icon: PenTool,
    description: (
      <>
        Bandingkan{" "}
        <span className="font-hanzi-body font-semibold text-[var(--text-primary)]">
          大 · 太 · 犬
        </span>{" "}
        &amp; urutan goresan.
      </>
    ),
  },
  {
    title: "Meal Decider",
    icon: UtensilsCrossed,
    description: "Pantangan keras terkunci (No Pork / No Spicy).",
  },
  {
    title: "Deal Auditor",
    icon: ShoppingBag,
    description: "Rakit paket pas budget & deteksi diskon semu.",
  },
];

function HeroEditorialBackdrop() {
  return (
    <div className="relative h-full w-full overflow-hidden bg-[var(--bg-shell)]">
      {/* Grid garis kaligrafi samar membentang penuh 100% */}
      <div className="hero-editorial-grid absolute inset-0 opacity-35 dark:opacity-30" />

      {/* Lapisan warna cair interaktif oil-on-water (30 FPS + auto-pause) */}
      <FluidAuroraCanvas intensity="hero" />

      {/* Watermark aksara besar hanzi sebagai aksen tipografi arsitektural */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-[2] flex select-none items-center justify-center overflow-hidden"
      >
        <span className="font-hanzi-display select-none whitespace-nowrap text-[clamp(240px,36vw,560px)] font-bold leading-none tracking-[0.06em] text-[#141413]/[0.11] dark:text-[#FAF9F6]/[0.12]">
          汉通
        </span>
      </div>
    </div>
  );
}

const StudioShowcaseMockup = memo(function StudioShowcaseMockup() {
  return (
    <div className="relative flex h-full w-full flex-col text-[var(--text-primary)]">
      {/* Lapisan 1: Bingkai Window Luar macOS (muncul mulus saat progress 0.18 -> 0.62) */}
      <div
        aria-hidden="true"
        className="hero-shell-layer pointer-events-none absolute inset-0 z-0 overflow-hidden rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] shadow-2xl"
      >
        <div className="flex h-11 items-center gap-2.5 border-b border-[var(--border-soft)] bg-[var(--bg-shell)]/90 px-4 lg:px-5">
          <div className="flex shrink-0 items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-400/85" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400/85" />
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/85" />
          </div>
          <span className="truncate whitespace-nowrap text-xs font-semibold text-[var(--text-secondary)]">
            HanTong
          </span>
        </div>
      </div>

      {/* Stage Grid 3 Kotak Mandiri (ukuran statis untuk 0 reflow) */}
      <div className="relative z-10 flex min-h-0 flex-1 flex-col pt-11">
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 p-4 md:grid-cols-12 lg:p-5">
          {/* Kolom Kiri (7 Kolom): Kotak 1 (Atas) + Kotak 3 (Bawah) */}
          <div className="flex min-h-0 flex-col gap-3.5 md:col-span-7">
            {/* Lapisan 2 — Kotak 1: Fokus Tunggal Awal HSK 3.0 */}
            <div
              data-hero-card="1"
              className="hero-card-1 relative z-20 flex min-h-0 flex-1 flex-col justify-between rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] p-4 lg:p-5"
            >
              {/* Bayangan mengambang saat progress=0 yang memudar ketika bingkai shell muncul */}
              <div
                aria-hidden="true"
                className="hero-card-1-shadow pointer-events-none absolute inset-0 -z-10 rounded-2xl shadow-[0_24px_54px_-16px_rgba(24,24,27,0.22),0_4px_16px_-4px_rgba(24,24,27,0.08)] dark:shadow-[0_28px_60px_-14px_rgba(0,0,0,0.72)]"
              />

              <div className="flex flex-1 flex-col items-center justify-center py-3 text-center">
                <p className="font-hanzi-display text-4xl font-bold leading-none tracking-tight text-[var(--text-primary)] lg:text-5xl">
                  怎么办
                </p>
                <p className="mt-2.5 text-xs font-medium text-[var(--text-muted)]">
                  Pilih arti yang paling tepat
                </p>
              </div>

              <div className="grid shrink-0 grid-cols-2 gap-2">
                {HSK_DEMO_OPTIONS.map((opt) => (
                  <div
                    key={opt.key}
                    className={`flex items-center gap-1.5 rounded-xl border px-2.5 py-2 text-[11px] sm:gap-2 sm:px-3 sm:text-xs ${
                      opt.selected
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] font-semibold text-[var(--text-primary)]"
                        : "border-[var(--border-soft)] bg-[var(--bg-subtle)]/55 font-medium text-[var(--text-secondary)]"
                    }`}
                  >
                    <kbd className="font-mono-nums shrink-0 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--text-primary)]">
                      {opt.key}
                    </kbd>
                    <span className="whitespace-nowrap">{opt.label}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Lapisan 4 — Kotak 3: Bedah Hanzi Mi Zi Ge (muncul di bawah Kotak 1) */}
            <div className="hero-card-3 relative z-10 shrink-0 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-4 py-3">
              <div className="flex items-center gap-3.5">
                <div className="mizige-box flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-[var(--border-strong)] lg:h-14 lg:w-14">
                  <span className="font-hanzi-display text-2xl font-bold leading-none text-[var(--text-primary)]">
                    怎
                  </span>
                </div>
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[var(--text-primary)]">
                      Bedah Hanzi Mi Zi Ge
                    </span>
                    <span className="font-mono-nums whitespace-nowrap text-[11px] font-semibold text-[var(--accent)]">
                      9 goresan
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--text-secondary)]">
                    Radikal:{" "}
                    <strong className="font-hanzi-body text-[var(--text-primary)]">
                      心
                    </strong>{" "}
                    &bull; IDS: ⿱乍心
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {["1. 丿", "2. 一", "3. 丨", "4. 一"].map((stroke) => (
                      <span
                        key={stroke}
                        className="font-mono-nums font-hanzi-body whitespace-nowrap rounded-lg bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-primary)]"
                      >
                        {stroke}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Kolom Kanan (5 Kolom): Lapisan 3 — Kotak 2 Pratinjau Modul Studio */}
          <div className="hidden min-h-0 flex-col md:col-span-5 md:flex">
            <div className="hero-card-2 relative z-10 flex h-full min-h-0 flex-col rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] p-4">
              <div className="grid min-h-0 flex-1 grid-rows-3 gap-2.5">
                {SHOWCASE_FEATURES.map((item) => {
                  const Icon = item.icon;
                  return (
                    <div
                      key={item.title}
                      className="flex items-center gap-3 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-subtle)]/45 px-3 py-2.5 lg:px-3.5"
                    >
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-canvas)] text-[var(--accent)]">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <h4 className="text-[13px] font-bold leading-snug text-[var(--text-primary)]">
                          {item.title}
                        </h4>
                        <p className="mt-0.5 text-xs leading-snug text-[var(--text-secondary)]">
                          {item.description}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
});

export default function LandingPage() {
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [isScrolled, setIsScrolled] = useState<boolean>(false);
  const scrolledRef = useRef<boolean>(false);

  useEffect(() => {
    const onScroll = () => {
      const next = window.scrollY >= 24;
      if (next !== scrolledRef.current) {
        scrolledRef.current = next;
        setIsScrolled(next);
      }
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
    };
  }, []);

  useEffect(() => {
    let active = true;

    getMe({ silent: true })
      .then((user) => {
        if (active) {
          setCachedUser(user);
          setIsAuthenticated(true);
        }
      })
      .catch(() => {
        clearCachedUser();
        if (active) {
          setIsAuthenticated(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const primaryHref = isAuthenticated ? "/studio" : "/login";

  function scrollToTop() {
    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({
      top: 0,
      behavior: prefersReducedMotion ? "auto" : "smooth",
    });
  }

  return (
    <div className="min-h-screen bg-[var(--bg-shell)] text-[var(--text-primary)]">
      {/* Floating Glass Navbar tanpa garis pemisah (transparan penuh di puncak layar) */}
      <header
        className={`fixed inset-x-0 top-0 z-50 transition-[background-color] duration-200 ${
          isScrolled
            ? "bg-white/85 backdrop-blur-md dark:bg-[#17171A]/85"
            : "bg-transparent"
        }`}
      >
        {isScrolled && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 -bottom-4 h-4 bg-gradient-to-b from-white/25 to-transparent dark:from-[#17171A]/30"
          />
        )}
        <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between gap-4 px-6 lg:px-10">
          <TransitionLink href="/" className="flex items-center">
            <HanTongLogo size="sm" showWordmark />
          </TransitionLink>

          <div className="flex items-center gap-2">
            <ThemeToggle compact />

            {!isAuthenticated && (
              <TransitionLink
                href="/login"
                className="inline-flex h-9 items-center justify-center rounded-xl border border-transparent px-3.5 text-sm font-medium text-[var(--text-secondary)] transition-[background-color,border-color,color] duration-200 hover:border-[var(--border-soft)] hover:bg-[var(--bg-canvas)]/80 hover:text-[var(--text-primary)]"
              >
                Masuk
              </TransitionLink>
            )}

            <InteractiveHoverButton
              text="Buka Studio"
              href={primaryHref}
              size="sm"
            />
          </div>
        </div>
      </header>

      {/* Section 1: Cinematic Scroll-Expansion Hero + Section 2 Children */}
      <ScrollExpandMedia
        mediaType="custom"
        title="HanTong Interactive Studio"
        rotatingPhrases={HERO_ROTATING_PHRASES}
        rotatingIntervalMs={2100}
        subtitle="Ruang kerja pintar untuk belajar Mandarin, bedah aksara, dan keputusan harian."
        scrollToExpand="Scroll untuk membuka Studio ↓"
        customBackground={<HeroEditorialBackdrop />}
        customMedia={<StudioShowcaseMockup />}
      >
        <div className="relative">
          {/* Lanjutan grid garis kaligrafi sangat samar yang memudar halus sebelum footer */}
          <div
            aria-hidden="true"
            className="hero-editorial-grid pointer-events-none absolute inset-0 opacity-[0.12] dark:opacity-[0.10]"
            style={{
              maskImage:
                "linear-gradient(to bottom, transparent 0%, black 8%, black 85%, transparent 100%)",
              WebkitMaskImage:
                "linear-gradient(to bottom, transparent 0%, black 8%, black 85%, transparent 100%)",
            }}
          />

          <div className="relative z-10 mx-auto max-w-[1280px] space-y-20 px-5 pt-28 pb-20 sm:px-8 md:pt-40">
            {/* Blok 3 Pilar Utama */}
            <section className="space-y-8">
              <ScrollLinkedReveal index={0} className="max-w-2xl">
                <h2 className="text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                  Dirancang untuk Fokus &amp; Keputusan Nyata
                </h2>
                <p className="mt-2.5 text-[15px] leading-relaxed text-[var(--text-secondary)] lg:text-base">
                  Setiap alat dibangun untuk memberi jawaban yang jelas, cepat,
                  dan langsung bisa dipakai.
                </p>
              </ScrollLinkedReveal>

              <ScrollLinkedReveal index={1}>
                <div className="relative">
                  <SpotlightBentoGrid columnsClassName="lg:grid-cols-3">
                    {DIFFERENTIATORS.map((diff) => {
                      const Icon = diff.icon;
                      return (
                        <div
                          key={diff.title}
                          className="relative bg-[var(--bg-canvas)]"
                        >
                          <div className="h-full p-7 lg:p-8">
                            <Icon className="h-5 w-5 text-[var(--accent)]" />
                            <h3 className="mt-4 text-lg font-bold text-[var(--text-primary)]">
                              {diff.title}
                            </h3>
                            <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                              {diff.description}
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </SpotlightBentoGrid>
                  {["left-1/3", "left-2/3"].map((posClass) => (
                    <svg
                      key={posClass}
                      aria-hidden="true"
                      viewBox="0 0 9 9"
                      className={`pointer-events-none absolute top-0 z-20 hidden h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 text-[var(--border-strong)] lg:block ${posClass}`}
                    >
                      <path
                        d="M4.5 0V9M0 4.5H9"
                        stroke="currentColor"
                        strokeWidth="1.2"
                      />
                    </svg>
                  ))}
                </div>
              </ScrollLinkedReveal>
            </section>

            {/* Grid 6 Modul Sejajar — Unified Hairline Bento */}
            <section id="kapabilitas" className="space-y-8">
              <ScrollLinkedReveal index={0}>
                <h2 className="text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                  Satu Workspace Presisi untuk Bahasa &amp; Keputusan Harian
                </h2>
              </ScrollLinkedReveal>

              <ScrollLinkedReveal index={1}>
                <div className="relative">
                  <SpotlightBentoGrid columnsClassName="sm:grid-cols-2 lg:grid-cols-3">
                    {CAPABILITIES.map((cap) => {
                      const Icon = cap.icon;
                      return (
                        <div
                          key={cap.id}
                          className="relative bg-[var(--bg-canvas)]"
                        >
                          <TransitionLink
                            href={
                              isAuthenticated
                                ? `/studio?tab=${cap.id}`
                                : "/login"
                            }
                            className="group flex h-full flex-col justify-between p-7 lg:p-8"
                          >
                            <div>
                              <Icon className="h-5 w-5 text-[var(--accent)] transition-transform duration-200 group-hover:scale-105" />
                              <h3 className="mt-4 text-lg font-bold text-[var(--text-primary)] transition-colors duration-200 group-hover:text-[var(--accent)]">
                                {cap.title}
                              </h3>
                              <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                                {cap.problem}
                              </p>
                            </div>

                            <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--text-muted)] transition-colors duration-200 group-hover:text-[var(--accent)]">
                              <span>Buka modul</span>
                              <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5" />
                            </span>
                          </TransitionLink>
                        </div>
                      );
                    })}
                  </SpotlightBentoGrid>
                  {["left-1/3", "left-2/3"].map((posClass) => (
                    <svg
                      key={posClass}
                      aria-hidden="true"
                      viewBox="0 0 9 9"
                      className={`pointer-events-none absolute top-1/2 z-20 hidden h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 text-[var(--text-muted)] lg:block ${posClass}`}
                    >
                      <path
                        d="M4.5 0V9M0 4.5H9"
                        stroke="currentColor"
                        strokeWidth="1.2"
                      />
                    </svg>
                  ))}
                </div>
              </ScrollLinkedReveal>
            </section>

            {/* Final CTA Banner */}
            <section>
              <ScrollLinkedReveal index={0} isBottomEdge bottomMargin="-12%">
                <SpotlightCard variant="elevated" className="p-8 lg:p-10">
                  <div className="flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-center">
                    <div className="max-w-2xl">
                      <h2 className="text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
                        Coba Langsung dengan Akun Demo
                      </h2>
                      <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
                        Masuk menggunakan akun{" "}
                        <span className="font-mono-nums font-semibold text-[var(--text-primary)]">
                          demo@hantong.ai
                        </span>{" "}
                        atau buat akun baru untuk menyimpan riwayat sesi ujian
                        HSK dan daftar kata lemah secara persisten.
                      </p>
                    </div>

                    <InteractiveHoverButton
                      text="Masuk ke HanTong Studio"
                      href={primaryHref}
                      size="lg"
                      className="shrink-0"
                    />
                  </div>
                </SpotlightCard>
              </ScrollLinkedReveal>
            </section>
          </div>
        </div>

        {/* Minimalist 1-Line Footer + Penanda Akhir Halaman */}
        <footer className="border-t border-[var(--border-soft)] bg-[var(--bg-canvas)]">
          <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-3 px-5 py-6 text-sm text-[var(--text-muted)] sm:px-8">
            <div className="flex items-center gap-3">
              <HanTongLogo size="sm" showWordmark />
              <span
                aria-hidden="true"
                className="hidden text-[var(--border-strong)] sm:inline"
              >
                &mdash;
              </span>
              <p className="font-medium text-[var(--text-secondary)]">
                Interactive Mandarin &amp; Decision Studio
              </p>
            </div>
          </div>

          <ScrollLinkedReveal index={0} isBottomEdge bottomMargin="-4%">
            <div className="mx-auto flex max-w-[1280px] flex-col items-center gap-3.5 px-5 pt-2 pb-10 text-center sm:px-8">
              <div
                aria-hidden="true"
                className="h-px w-full max-w-xs bg-gradient-to-r from-transparent via-[var(--border-strong)] to-transparent"
              />
              <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-2 text-xs text-[var(--text-muted)]">
                <span
                  aria-hidden="true"
                  className="font-hanzi-display inline-flex h-7 items-center justify-center rounded-lg border border-[#C23B2B]/30 bg-[var(--accent-soft)] px-2 text-xs font-bold leading-none text-[var(--accent)] dark:border-[#E05242]/35"
                >
                  汉通
                </span>
                <span>Akhir halaman &middot; Mulai berlatih di Studio</span>
                <button
                  type="button"
                  onClick={scrollToTop}
                  className="group inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium text-[var(--text-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#C23B2B]/40 dark:focus-visible:ring-[#E05242]/40"
                >
                  <span>Kembali ke atas</span>
                  <ArrowUp
                    aria-hidden="true"
                    className="h-3.5 w-3.5 transition-transform duration-150 group-hover:-translate-y-0.5"
                  />
                </button>
              </div>
            </div>
          </ScrollLinkedReveal>
        </footer>
      </ScrollExpandMedia>
    </div>
  );
}
