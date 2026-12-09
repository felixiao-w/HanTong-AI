"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useSearchParams } from "next/navigation";
import {
  type MouseEvent as ReactMouseEvent,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  BookOpenIcon,
  FilmIcon,
  LanguagesIcon,
  LogoutIcon,
  MenuIcon,
  PenToolIcon,
  PinIcon,
  ShoppingBagIcon,
  UtensilsIcon,
  XIcon,
} from "@/components/Icons";
import { ThemeToggle } from "@/components/ThemeProvider";
import { HanTongLogo } from "@/components/ui/hantong-logo";
import {
  TransitionLink,
  useMorphRouter,
} from "@/components/ui/transition-link";
import { CulinaryDeciderTab } from "@/components/studio/CulinaryDeciderTab";
import { DramaFinderTab } from "@/components/studio/DramaFinderTab";
import { HanziLabTab } from "@/components/studio/HanziLabTab";
import { HskArenaTab } from "@/components/studio/HskArenaTab";
import { SentenceStudioTab } from "@/components/studio/SentenceStudioTab";
import { ShoppingAdvisorTab } from "@/components/studio/ShoppingAdvisorTab";
import { extractCjkOnly, PinyinToggle } from "@/components/studio/StudioControls";
import { getMe, logoutUser } from "@/lib/api";
import {
  clearToken,
  getCachedUser,
  hasToken,
  setCachedUser,
} from "@/lib/auth";
import {
  PILL_SPRING,
  SIDEBAR_SPRING,
  stageManagerVariants,
} from "@/lib/motion";
import { pulseProgress } from "@/lib/progress";
import type { HskMode, StudioTabId, UserPublic } from "@/types/api";

const COLLAPSED_WIDTH = 76;
const EXPANDED_WIDTH = 264;
const HOVER_LEAVE_DELAY_MS = 160;

const STUDIO_MODULES: {
  id: StudioTabId;
  label: string;
  subtitle: string;
  hasPinyinToggle: boolean;
  icon: typeof BookOpenIcon;
}[] = [
  {
    id: "hsk",
    label: "HSK Quiz & Ujian",
    subtitle:
      "Latihan adaptif, mode ujian ber-timer, dan pelacakan kata lemah dari 11.000 entri HSK 3.0.",
    hasPinyinToggle: true,
    icon: BookOpenIcon,
  },
  {
    id: "hanzi",
    label: "Hanzi Stroke",
    subtitle:
      "Bedah radikal, dekomposisi IDS, urutan goresan, dan pembanding karakter mirip dari 9.512 aksara.",
    hasPinyinToggle: true,
    icon: PenToolIcon,
  },
  {
    id: "translator",
    label: "Sentence Translator",
    subtitle:
      "Terjemahan kontekstual sesuai lawan bicara dengan catatan kesopanan dan bedah tata bahasa.",
    hasPinyinToggle: true,
    icon: LanguagesIcon,
  },
  {
    id: "drama",
    label: "Drama & Film",
    subtitle: "Kurasi 3 tontonan terbaik sesuai mood dan waktu luang.",
    hasPinyinToggle: false,
    icon: FilmIcon,
  },
  {
    id: "culinary",
    label: "Kuliner Tiongkok",
    subtitle:
      "Pengambil keputusan menu harian dengan proteksi pantangan keras yang tidak pernah dilonggarkan.",
    hasPinyinToggle: false,
    icon: UtensilsIcon,
  },
  {
    id: "shopping",
    label: "Shopping Advisor",
    subtitle:
      "Pilihan produk terbaik dan paket sesuai anggaran dengan audit kualitas.",
    hasPinyinToggle: false,
    icon: ShoppingBagIcon,
  },
];

function getUserInitials(name?: string | null, email?: string | null): string {
  const raw = (name || email || "U").trim();
  const parts = raw.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return raw.slice(0, 2).toUpperCase() || "U";
}

function parseStudioTab(raw: string | null): StudioTabId {
  if (
    raw === "hsk" ||
    raw === "hanzi" ||
    raw === "translator" ||
    raw === "drama" ||
    raw === "culinary" ||
    raw === "shopping"
  ) {
    return raw;
  }
  return "hsk";
}

function StudioWorkspaceContent() {
  const morphRouter = useMorphRouter();
  const searchParams = useSearchParams();
  const rawTabParam = searchParams.get("tab");
  const lastTabParamRef = useRef<string | null>(rawTabParam);
  const [authRedirecting, setAuthRedirecting] = useState<boolean>(false);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [activeTab, setActiveTab] = useState<StudioTabId>(() =>
    parseStudioTab(rawTabParam)
  );
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);

  const [isPinned, setIsPinned] = useState<boolean>(false);
  const [isHovered, setIsHovered] = useState<boolean>(false);
  const leaveTimerRef = useRef<number | null>(null);

  const [hskPinyin, setHskPinyin] = useState<boolean>(true);
  const [hanziPinyin, setHanziPinyin] = useState<boolean>(true);
  const [translatorPinyin, setTranslatorPinyin] = useState<boolean>(true);
  const [hskMode, setHskMode] = useState<HskMode>("latihan");
  const [hskZenActive, setHskZenActive] = useState<boolean>(false);

  const [hanziRelay, setHanziRelay] = useState<{
    chars: string;
    nonce: number;
  } | null>(null);
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false);
  const activeTabRef = useRef<StudioTabId>(activeTab);
  activeTabRef.current = activeTab;

  const isExpanded = isPinned || isHovered;
  const sidebarWidth = isExpanded ? EXPANDED_WIDTH : COLLAPSED_WIDTH;

  const clearLeaveTimer = useCallback(() => {
    if (leaveTimerRef.current !== null) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      clearLeaveTimer();
    };
  }, [clearLeaveTimer]);

  const handleSidebarMouseEnter = useCallback(() => {
    clearLeaveTimer();
    setIsHovered(true);
  }, [clearLeaveTimer]);

  const handleSidebarMouseLeave = useCallback(() => {
    clearLeaveTimer();
    leaveTimerRef.current = window.setTimeout(() => {
      setIsHovered(false);
      leaveTimerRef.current = null;
    }, HOVER_LEAVE_DELAY_MS);
  }, [clearLeaveTimer]);

  const handleUnauthorized = useCallback(() => {
    clearToken();
    morphRouter.replace("/login");
  }, [morphRouter]);

  const switchTab = useCallback((nextTab: StudioTabId) => {
    if (activeTabRef.current !== nextTab) {
      pulseProgress();
    }
    setActiveTab(nextTab);
    if (nextTab !== "hsk") {
      setHskZenActive(false);
    }
    setDrawerOpen(false);
  }, []);

  useEffect(() => {
    if (rawTabParam !== lastTabParamRef.current) {
      lastTabParamRef.current = rawTabParam;
      if (rawTabParam !== null) {
        setActiveTab(parseStudioTab(rawTabParam));
      }
    }
  }, [rawTabParam]);

  useEffect(() => {
    let active = true;

    if (!hasToken()) {
      setAuthRedirecting(true);
      morphRouter.replace("/login");
      return;
    }

    const cachedUser = getCachedUser();
    if (cachedUser) {
      setUser(cachedUser);
    }

    getMe({ silent: true })
      .then((userProfile) => {
        if (!active) return;
        setUser(userProfile);
        setCachedUser(userProfile);
      })
      .catch(() => {
        if (!active) return;
        clearToken();
        setAuthRedirecting(true);
        morphRouter.replace("/login");
      });

    return () => {
      active = false;
    };
  }, [morphRouter]);

  const handleInspectHanzi = useCallback(
    (rawText: string) => {
      const cleanChars = extractCjkOnly(rawText) || rawText.trim();
      if (!cleanChars) return;
      setHanziRelay((prev) => ({
        chars: cleanChars,
        nonce: (prev?.nonce ?? 0) + 1,
      }));
      switchTab("hanzi");
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [switchTab]
  );

  const handleRelayConsumed = useCallback((nonce: number) => {
    setHanziRelay((prev) => (prev && prev.nonce === nonce ? null : prev));
  }, []);

  async function handleLogout(e?: ReactMouseEvent<HTMLButtonElement>) {
    const originEl = e?.currentTarget ?? null;
    setIsLoggingOut(true);
    try {
      await logoutUser();
    } catch {
      // Tetap lanjut bersihkan sesi lokal
    } finally {
      clearToken();
      morphRouter.replace("/login", originEl);
    }
  }

  if (authRedirecting) {
    return <div className="studio-workspace-bg min-h-screen" />;
  }

  const activeModule =
    STUDIO_MODULES.find((m) => m.id === activeTab) ?? STUDIO_MODULES[0];
  const hideModuleHeader = activeTab === "hsk" && hskZenActive;
  const userInitials = getUserInitials(user?.name, user?.email);

  function renderModulePinyinToggle() {
    if (activeTab === "hsk") {
      return (
        <PinyinToggle
          checked={hskMode === "ujian" ? false : hskPinyin}
          onChange={setHskPinyin}
          locked={hskMode === "ujian"}
          lockReason="Mode Ujian: Pinyin dinonaktifkan"
        />
      );
    }
    if (activeTab === "hanzi") {
      return <PinyinToggle checked={hanziPinyin} onChange={setHanziPinyin} />;
    }
    if (activeTab === "translator") {
      return (
        <PinyinToggle
          checked={translatorPinyin}
          onChange={setTranslatorPinyin}
        />
      );
    }
    return null;
  }

  return (
    <div className="studio-workspace-bg min-h-screen overflow-x-clip text-[var(--text-primary)]">
      {/* Desktop Auto-Hover Expandable Sidebar (76px -> 264px) */}
      <motion.aside
        initial={false}
        animate={{ width: sidebarWidth }}
        transition={SIDEBAR_SPRING}
        onMouseEnter={handleSidebarMouseEnter}
        onMouseLeave={handleSidebarMouseLeave}
        aria-label="Navigasi Studio"
        className={`fixed inset-y-0 left-0 z-30 hidden border-r border-[var(--border-soft)] bg-[var(--bg-shell)] transition-shadow duration-200 lg:block ${
          isExpanded && !isPinned
            ? "shadow-xl shadow-black/10 dark:shadow-black/45"
            : ""
        }`}
      >
        {/* Bayangan tepi halus saat sidebar auto-hover mengembang */}
        <motion.div
          aria-hidden="true"
          initial={false}
          animate={{ opacity: isExpanded && !isPinned ? 1 : 0 }}
          transition={SIDEBAR_SPRING}
          className="pointer-events-none absolute inset-y-0 -right-6 w-6 bg-gradient-to-r from-black/[0.09] to-transparent dark:from-black/40"
        />

        <div className="flex h-full w-full flex-col justify-between overflow-x-hidden px-3 py-5">
          <div className="space-y-6">
            {/* Atas: Brand Mark (terjangkar tepat di tengah rel 76px) + Tombol Pin/Auto-Hide */}
            <div className="flex h-9 items-center justify-between pl-[8px] pr-1">
              <TransitionLink
                href="/"
                className="flex min-w-0 items-center gap-3"
                title={!isExpanded ? "HanTong" : undefined}
              >
                <HanTongLogo size="sm" />
                <AnimatePresence initial={false}>
                  {isExpanded && (
                    <motion.span
                      key="brand-title"
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -8 }}
                      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                      className="truncate whitespace-nowrap text-base font-bold tracking-tight text-[var(--text-primary)]"
                    >
                      HanTong
                    </motion.span>
                  )}
                </AnimatePresence>
              </TransitionLink>

              <AnimatePresence initial={false}>
                {isExpanded && (
                  <motion.button
                    key="pin-toggle"
                    type="button"
                    initial={{ opacity: 0, scale: 0.85 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.85 }}
                    transition={{ duration: 0.15 }}
                    onClick={() => setIsPinned((prev) => !prev)}
                    aria-pressed={isPinned}
                    title={
                      isPinned
                        ? "Lepas kunci (aktifkan Auto-Hover)"
                        : "Kunci sidebar tetap terbuka"
                    }
                    aria-label={
                      isPinned
                        ? "Aktifkan mode Auto-Hover sidebar"
                        : "Kunci sidebar tetap terbuka"
                    }
                    className={`shrink-0 rounded-xl p-1.5 transition-colors ${
                      isPinned
                        ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                        : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <PinIcon className="h-4 w-4" />
                  </motion.button>
                )}
              </AnimatePresence>
            </div>

            {/* Tengah: 6 Menu Sejajar dengan Shared-Element Spring Pill Dock */}
            <nav aria-label="6 Modul Interactive Studio" className="space-y-1.5">
              {STUDIO_MODULES.map((item, idx) => {
                const Icon = item.icon;
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-current={isActive ? "page" : undefined}
                    title={!isExpanded ? item.label : undefined}
                    onClick={() => switchTab(item.id)}
                    className={`relative flex h-11 w-full items-center overflow-hidden rounded-xl pl-4 pr-3 text-left text-sm transition-colors ${
                      isActive
                        ? "font-semibold text-[var(--text-primary)]"
                        : "font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {isActive && (
                      <motion.div
                        layoutId="studio-sidebar-active-pill"
                        transition={PILL_SPRING}
                        className="pointer-events-none absolute inset-0 rounded-xl bg-[var(--bg-canvas)] shadow-sm ring-1 ring-[var(--border-soft)]"
                      >
                        <span
                          aria-hidden="true"
                          className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-[var(--accent)]"
                        />
                      </motion.div>
                    )}
                    <Icon
                      className={`relative z-10 h-5 w-5 shrink-0 transition-colors ${
                        isActive
                          ? "text-[var(--accent)]"
                          : "text-[var(--text-muted)]"
                      }`}
                    />
                    <AnimatePresence initial={false}>
                      {isExpanded && (
                        <motion.span
                          key={`nav-label-${item.id}`}
                          initial={{ opacity: 0, x: -8 }}
                          animate={{ opacity: 1, x: 0 }}
                          exit={{ opacity: 0, x: -8 }}
                          transition={{
                            duration: 0.18,
                            delay: idx * 0.022,
                            ease: [0.22, 1, 0.36, 1],
                          }}
                          className="relative z-10 ml-3.5 truncate whitespace-nowrap"
                        >
                          {item.label}
                        </motion.span>
                      )}
                    </AnimatePresence>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Bawah: Adaptif sempurna saat terlipat (76px) maupun terbuka (264px) */}
          <div className="border-t border-[var(--border-soft)] pt-4">
            {isExpanded ? (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ duration: 0.18 }}
                className="space-y-3"
              >
                <div className="flex items-center justify-end px-1.5">
                  <ThemeToggle compact />
                </div>

                <div className="flex items-center justify-between gap-2.5 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-3 py-2.5">
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <span className="font-mono-nums inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-xs font-bold text-[var(--accent)]">
                      {userInitials}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                        {user?.name || "Pengguna"}
                      </p>
                      <p className="truncate text-xs text-[var(--text-muted)]">
                        {user?.email || ""}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={isLoggingOut}
                    onClick={(e) => void handleLogout(e)}
                    title="Keluar dari akun"
                    aria-label="Keluar dari akun"
                    className="shrink-0 rounded-xl p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] disabled:opacity-40"
                  >
                    <LogoutIcon className="h-4 w-4" />
                  </button>
                </div>
              </motion.div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <ThemeToggle compact />
                <div
                  title={`${user?.name || "Pengguna"} (${user?.email || ""})`}
                  className="font-mono-nums inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] text-xs font-bold text-[var(--accent)]"
                >
                  {userInitials}
                </div>
                <button
                  type="button"
                  disabled={isLoggingOut}
                  onClick={(e) => void handleLogout(e)}
                  title="Keluar dari akun"
                  aria-label="Keluar dari akun"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] disabled:opacity-40"
                >
                  <LogoutIcon className="h-4 w-4" />
                </button>
              </div>
            )}
          </div>
        </div>
      </motion.aside>

      {/* Mobile Drawer Sidebar */}
      <AnimatePresence>
        {drawerOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="fixed inset-0 bg-black/45 backdrop-blur-[1px]"
              onClick={() => setDrawerOpen(false)}
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={SIDEBAR_SPRING}
              className="relative z-10 flex h-full w-[272px] flex-col justify-between border-r border-[var(--border-soft)] bg-[var(--bg-shell)] px-4 py-5 shadow-2xl"
            >
              <div className="space-y-6">
                <div className="flex items-center justify-between px-1">
                  <TransitionLink href="/" className="flex items-center">
                    <HanTongLogo size="sm" showWordmark />
                  </TransitionLink>
                  <button
                    type="button"
                    onClick={() => setDrawerOpen(false)}
                    className="rounded-xl p-1.5 text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)]"
                    aria-label="Tutup navigasi"
                  >
                    <XIcon className="h-5 w-5" />
                  </button>
                </div>

                <nav aria-label="Navigasi Mobile Studio" className="space-y-1.5">
                  {STUDIO_MODULES.map((item) => {
                    const Icon = item.icon;
                    const isActive = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        aria-current={isActive ? "page" : undefined}
                        onClick={() => switchTab(item.id)}
                        className={`relative flex h-11 w-full items-center gap-3 rounded-xl px-3.5 text-left text-sm transition-colors ${
                          isActive
                            ? "font-semibold text-[var(--text-primary)]"
                            : "font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {isActive && (
                          <motion.div
                            layoutId="studio-mobile-sidebar-active-pill"
                            transition={PILL_SPRING}
                            className="pointer-events-none absolute inset-0 rounded-xl bg-[var(--bg-canvas)] shadow-sm ring-1 ring-[var(--border-soft)]"
                          >
                            <span
                              aria-hidden="true"
                              className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-[var(--accent)]"
                            />
                          </motion.div>
                        )}
                        <Icon
                          className={`relative z-10 h-5 w-5 shrink-0 ${
                            isActive
                              ? "text-[var(--accent)]"
                              : "text-[var(--text-muted)]"
                          }`}
                        />
                        <span className="relative z-10 truncate">
                          {item.label}
                        </span>
                      </button>
                    );
                  })}
                </nav>
              </div>

              <div className="space-y-3 border-t border-[var(--border-soft)] pt-4">
                <div className="flex items-center justify-end px-1">
                  <ThemeToggle compact />
                </div>

                <div className="flex items-center justify-between gap-2.5 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-3 py-2.5">
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <span className="font-mono-nums inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-xs font-bold text-[var(--accent)]">
                      {userInitials}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-[var(--text-primary)]">
                        {user?.name || "Pengguna"}
                      </p>
                      <p className="truncate text-xs text-[var(--text-muted)]">
                        {user?.email || ""}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={isLoggingOut}
                    onClick={(e) => void handleLogout(e)}
                    title="Keluar dari akun"
                    aria-label="Keluar dari akun"
                    className="shrink-0 rounded-xl p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] disabled:opacity-40"
                  >
                    <LogoutIcon className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Workspace Canvas: Nol-Reflow Overlay saat Auto-Hover, Geser Hanya saat Pin */}
      <div
        className={`studio-workspace-bg flex min-h-screen min-w-0 flex-1 flex-col transition-[padding-left] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          isPinned ? "lg:pl-[264px]" : "lg:pl-[76px]"
        }`}
      >
        {/* Mobile Top Bar */}
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-[var(--border-soft)] bg-[var(--bg-shell)]/95 px-5 py-3 backdrop-blur-md lg:hidden">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Buka menu modul"
              className="rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] p-2 text-[var(--text-primary)]"
            >
              <MenuIcon className="h-5 w-5" />
            </button>
            <HanTongLogo size="sm" />
            <span className="text-base font-bold text-[var(--text-primary)]">
              {activeModule.label}
            </span>
          </div>
          <ThemeToggle compact />
        </header>

        <motion.main
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="mx-auto w-full max-w-[1440px] flex-1 px-6 py-8 sm:px-8 lg:px-12 lg:py-10 xl:px-14"
        >
          {/* Transisi bersih anti-flicker antar modul studio (Header + Konten satu kesatuan) */}
          <div className="relative">
            <AnimatePresence mode="wait" initial={false}>
              <motion.section
                key={activeTab}
                variants={stageManagerVariants}
                initial="enter"
                animate="center"
                exit="exit"
                className="w-full"
              >
                {/* Header Modul Full-Canvas (disembunyikan saat Zen Focus Mode HSK aktif) */}
                {!hideModuleHeader && (
                  <div className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-soft)] pb-6">
                    <div className="min-w-0 flex-1">
                      <h1 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] lg:text-[34px]">
                        {activeModule.label}
                      </h1>
                      <p className="mt-2 max-w-3xl text-[15px] leading-relaxed text-[var(--text-secondary)] lg:text-base">
                        {activeModule.subtitle}
                      </p>
                    </div>
                    {activeModule.hasPinyinToggle && renderModulePinyinToggle()}
                  </div>
                )}

                {activeTab === "hsk" && (
                  <HskArenaTab
                    showPinyin={hskPinyin}
                    onModeChange={setHskMode}
                    onZenModeChange={setHskZenActive}
                    onInspectHanzi={handleInspectHanzi}
                    onUnauthorized={handleUnauthorized}
                  />
                )}

                {activeTab === "hanzi" && (
                  <HanziLabTab
                    showPinyin={hanziPinyin}
                    relayRequest={hanziRelay}
                    onRelayConsumed={handleRelayConsumed}
                    onUnauthorized={handleUnauthorized}
                  />
                )}

                {activeTab === "translator" && (
                  <SentenceStudioTab
                    showPinyin={translatorPinyin}
                    onInspectHanzi={handleInspectHanzi}
                    onUnauthorized={handleUnauthorized}
                  />
                )}

                {activeTab === "drama" && (
                  <DramaFinderTab onUnauthorized={handleUnauthorized} />
                )}

                {activeTab === "culinary" && (
                  <CulinaryDeciderTab
                    onInspectHanzi={handleInspectHanzi}
                    onUnauthorized={handleUnauthorized}
                  />
                )}

                {activeTab === "shopping" && (
                  <ShoppingAdvisorTab onUnauthorized={handleUnauthorized} />
                )}
              </motion.section>
            </AnimatePresence>
          </div>
        </motion.main>
      </div>
    </div>
  );
}

export default function StudioPage() {
  return (
    <Suspense fallback={<div className="studio-workspace-bg min-h-screen" />}>
      <StudioWorkspaceContent />
    </Suspense>
  );
}
