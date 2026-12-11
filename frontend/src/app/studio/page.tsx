"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Sparkles } from "lucide-react";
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
import { StudioAssistantDrawer } from "@/components/studio/StudioAssistantDrawer";
import { extractCjkOnly, PinyinToggle } from "@/components/studio/StudioControls";
import {
  type AssistantActionHandoff,
  getMe,
  logoutUser,
} from "@/lib/api";
import {
  clearCachedUser,
  getCachedUser,
  setCachedUser,
} from "@/lib/auth";
import {
  PILL_SPRING,
  SIDEBAR_SPRING,
  stageManagerVariants,
} from "@/lib/motion";
import { pulseProgress } from "@/lib/progress";
import type {
  HskMode,
  HskSessionResponse,
  StudioTabId,
  UserPublic,
} from "@/types/api";

const COLLAPSED_WIDTH = 76;
const EXPANDED_WIDTH = 264;
const HOVER_LEAVE_DELAY_MS = 160;
const SIDEBAR_SYNC_TRANSITION = {
  duration: 0.26,
  ease: [0.22, 1, 0.36, 1] as const,
};

const TAB_TO_BACKEND_MODULE: Record<StudioTabId, string> = {
  hsk: "hsk_quiz",
  hanzi: "hanzi_stroke",
  translator: "sentence_translator",
  drama: "drama_recommender",
  culinary: "culinary_menu",
  shopping: "shopping_assistant",
};

const HANDOFF_TAB_TO_STUDIO_TAB: Record<
  AssistantActionHandoff["target_tab"],
  StudioTabId
> = {
  hsk: "hsk",
  hanzi: "hanzi",
  sentence: "translator",
  drama: "drama",
  culinary: "culinary",
  shopping: "shopping",
};

function mapHandoffTabToStudioTab(
  targetTab: AssistantActionHandoff["target_tab"]
): StudioTabId {
  return HANDOFF_TAB_TO_STUDIO_TAB[targetTab];
}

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
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [authRedirecting, setAuthRedirecting] = useState<boolean>(false);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [activeTab, setActiveTab] = useState<StudioTabId>(() =>
    parseStudioTab(rawTabParam)
  );
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);

  const [isPinned, setIsPinned] = useState<boolean>(false);
  const [isHovered, setIsHovered] = useState<boolean>(false);
  const leaveTimerRef = useRef<number | null>(null);
  const suppressHoverUntilLeaveRef = useRef<boolean>(false);

  const [hskPinyin, setHskPinyin] = useState<boolean>(true);
  const [hanziPinyin, setHanziPinyin] = useState<boolean>(true);
  const [translatorPinyin, setTranslatorPinyin] = useState<boolean>(true);
  const [hskMode, setHskMode] = useState<HskMode>("latihan");
  const [hskZenActive, setHskZenActive] = useState<boolean>(false);

  const [hanziRelay, setHanziRelay] = useState<{
    chars: string;
    nonce: number;
    mode?: "inspect" | "compare";
  } | null>(null);
  const [assistantOpen, setAssistantOpen] = useState<boolean>(false);
  const [pendingHskHandoff, setPendingHskHandoff] = useState<{
    id: number;
    session: HskSessionResponse;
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
    if (suppressHoverUntilLeaveRef.current) {
      return;
    }
    clearLeaveTimer();
    setIsHovered(true);
  }, [clearLeaveTimer]);

  const handleSidebarMouseLeave = useCallback(() => {
    suppressHoverUntilLeaveRef.current = false;
    clearLeaveTimer();
    leaveTimerRef.current = window.setTimeout(() => {
      setIsHovered(false);
      leaveTimerRef.current = null;
    }, HOVER_LEAVE_DELAY_MS);
  }, [clearLeaveTimer]);

  const handleTogglePin = useCallback(() => {
    setIsPinned((prev) => {
      if (prev) {
        clearLeaveTimer();
        suppressHoverUntilLeaveRef.current = true;
        setIsHovered(false);
        return false;
      }
      suppressHoverUntilLeaveRef.current = false;
      return true;
    });
  }, [clearLeaveTimer]);

  const handleUnauthorized = useCallback(() => {
    clearCachedUser();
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

    const cachedUser = getCachedUser();
    if (cachedUser) {
      setUser(cachedUser);
    }

    getMe({ silent: true })
      .then((userProfile) => {
        if (!active) return;
        setUser(userProfile);
        setCachedUser(userProfile);
        setAuthChecked(true);
      })
      .catch(() => {
        if (!active) return;
        clearCachedUser();
        setAuthRedirecting(true);
        morphRouter.replace("/login");
      });

    return () => {
      active = false;
    };
  }, [morphRouter]);

  const handoffNonceRef = useRef<number>(0);
  const nextHandoffNonce = useCallback(() => {
    handoffNonceRef.current += 1;
    return Date.now() * 1000 + (handoffNonceRef.current % 1000);
  }, []);

  const handleInspectHanzi = useCallback(
    (rawText: string) => {
      const cleanChars = extractCjkOnly(rawText) || rawText.trim();
      if (!cleanChars) return;
      setHanziRelay({
        chars: cleanChars,
        nonce: nextHandoffNonce(),
      });
      switchTab("hanzi");
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [nextHandoffNonce, switchTab]
  );

  const handleRelayConsumed = useCallback((nonce: number) => {
    setHanziRelay((prev) => (prev && prev.nonce === nonce ? null : prev));
  }, []);

  const handleConsumeHskHandoff = useCallback(() => {
    setPendingHskHandoff(null);
  }, []);

  const handleExecuteAssistantHandoff = useCallback(
    (handoff: AssistantActionHandoff) => {
      setAssistantOpen(false);

      if (handoff.type === "launch_hsk_quiz") {
        const rawPayload = handoff.payload as
          | Partial<HskSessionResponse>
          | undefined;
        if (
          rawPayload &&
          rawPayload.session_meta &&
          Array.isArray(rawPayload.questions) &&
          rawPayload.questions.length > 0
        ) {
          setPendingHskHandoff({
            id: nextHandoffNonce(),
            session: rawPayload as HskSessionResponse,
          });
        }
        switchTab("hsk");
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }

      if (handoff.type === "open_hanzi_lab") {
        const rawChars =
          typeof handoff.payload?.characters === "string"
            ? handoff.payload.characters
            : "";
        const cleanChars = extractCjkOnly(rawChars) || rawChars.trim();
        const requestedMode: "inspect" | "compare" =
          handoff.payload?.mode === "compare" &&
          Array.from(cleanChars).length >= 2
            ? "compare"
            : "inspect";
        if (cleanChars) {
          setHanziRelay({
            chars: cleanChars,
            nonce: nextHandoffNonce(),
            mode: requestedMode,
          });
        }
        switchTab("hanzi");
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }

      switchTab(mapHandoffTabToStudioTab(handoff.target_tab));
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [nextHandoffNonce, switchTab]
  );

  const isAssistantLocked = activeTab === "hsk" && hskZenActive;
  const hideModuleHeader = isAssistantLocked;

  useEffect(() => {
    if (!assistantOpen) {
      suppressHoverUntilLeaveRef.current = false;
      clearLeaveTimer();
    }
  }, [assistantOpen, clearLeaveTimer]);

  const handleSidebarMouseMove = useCallback(() => {
    if (
      !isPinned &&
      !isHovered &&
      !assistantOpen &&
      !suppressHoverUntilLeaveRef.current
    ) {
      clearLeaveTimer();
      setIsHovered(true);
    }
  }, [isPinned, isHovered, assistantOpen, clearLeaveTimer]);

  useEffect(() => {
    if (isAssistantLocked) {
      setAssistantOpen(false);
    }
  }, [isAssistantLocked]);

  useEffect(() => {
    function handleGlobalShortcut(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
        if (isAssistantLocked) {
          return;
        }
        e.preventDefault();
        setAssistantOpen((prev) => !prev);
      }
    }

    window.addEventListener("keydown", handleGlobalShortcut);
    return () => {
      window.removeEventListener("keydown", handleGlobalShortcut);
    };
  }, [isAssistantLocked]);

  async function handleLogout(e?: ReactMouseEvent<HTMLButtonElement>) {
    const originEl = e?.currentTarget ?? null;
    setIsLoggingOut(true);
    try {
      await logoutUser();
    } catch {
      // Tetap lanjut bersihkan sesi lokal
    } finally {
      clearCachedUser();
      morphRouter.replace("/login", originEl);
    }
  }

  if (authRedirecting) {
    return <div className="studio-workspace-bg min-h-screen" />;
  }

  const activeModule =
    STUDIO_MODULES.find((m) => m.id === activeTab) ?? STUDIO_MODULES[0];
  const userInitials = getUserInitials(user?.name, user?.email);
  const activeShowPinyin =
    activeTab === "hsk"
      ? hskMode === "ujian"
        ? false
        : hskPinyin
      : activeTab === "hanzi"
      ? hanziPinyin
      : activeTab === "translator"
      ? translatorPinyin
      : true;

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
    <div
      data-module={activeTab}
      className="studio-workspace-bg min-h-screen overflow-x-clip text-[var(--text-primary)]"
    >
      {/* Desktop Auto-Hover & Pin Expandable Sidebar (76px -> 264px, Synchronized Push-Layout) */}
      <motion.aside
        initial={false}
        animate={{ width: sidebarWidth }}
        transition={SIDEBAR_SYNC_TRANSITION}
        onMouseEnter={handleSidebarMouseEnter}
        onMouseMove={handleSidebarMouseMove}
        onMouseLeave={handleSidebarMouseLeave}
        aria-label="Navigasi Studio"
        className="fixed inset-y-0 left-0 z-30 hidden border-r border-[var(--border-soft)] bg-[var(--bg-shell)] text-[var(--text-primary)] lg:block"
      >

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
                    onClick={handleTogglePin}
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
                    className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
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
                    className={`group relative flex h-11 w-full items-center overflow-hidden rounded-xl pl-4 pr-3 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                      isActive
                        ? "font-semibold text-[var(--text-primary)]"
                        : "font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {isActive && (
                      <motion.div
                        layoutId="studio-sidebar-active-pill"
                        transition={PILL_SPRING}
                        className="studio-sidebar-active-pill pointer-events-none absolute inset-0 rounded-xl"
                      >
                        <span
                          aria-hidden="true"
                          style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                          className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full"
                        />
                      </motion.div>
                    )}
                    <Icon
                      style={
                        isActive ? { color: "rgb(var(--mod-rgb))" } : undefined
                      }
                      className={`relative z-10 h-5 w-5 shrink-0 transition-colors ${
                        isActive
                          ? ""
                          : "text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]"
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
                className="space-y-2"
              >
                <ThemeToggle fullWidth />

                <div className="flex items-center justify-between gap-2.5 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-3 py-2.5">
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <span className="font-mono-nums inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-xs font-bold text-[var(--accent)]">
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
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
                  >
                    <LogoutIcon className="h-4 w-4" />
                  </button>
                </div>
              </motion.div>
            ) : (
              <div className="flex flex-col items-center gap-2">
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
                  className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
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
              className="relative z-10 flex h-full w-[272px] flex-col justify-between border-r border-[var(--border-soft)] bg-[var(--bg-shell)] px-4 py-5 text-[var(--text-primary)] shadow-2xl"
            >
              <div className="space-y-6">
                <div className="flex items-center justify-between px-1">
                  <TransitionLink href="/" className="flex items-center">
                    <HanTongLogo size="sm" showWordmark />
                  </TransitionLink>
                  <button
                    type="button"
                    onClick={() => setDrawerOpen(false)}
                    className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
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
                        className={`group relative flex h-11 w-full items-center gap-3 rounded-xl px-3.5 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                          isActive
                            ? "font-semibold text-[var(--text-primary)]"
                            : "font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {isActive && (
                          <motion.div
                            layoutId="studio-mobile-sidebar-active-pill"
                            transition={PILL_SPRING}
                            className="studio-sidebar-active-pill pointer-events-none absolute inset-0 rounded-xl"
                          >
                            <span
                              aria-hidden="true"
                              style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                              className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full"
                            />
                          </motion.div>
                        )}
                        <Icon
                          style={
                            isActive ? { color: "rgb(var(--mod-rgb))" } : undefined
                          }
                          className={`relative z-10 h-5 w-5 shrink-0 transition-colors ${
                            isActive
                              ? ""
                              : "text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]"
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

              <div className="space-y-2 border-t border-[var(--border-soft)] pt-4">
                <ThemeToggle fullWidth />

                <div className="flex items-center justify-between gap-2.5 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] px-3 py-2.5">
                  <div className="flex min-w-0 flex-1 items-center gap-2.5">
                    <span className="font-mono-nums inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-xs font-bold text-[var(--accent)]">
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
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
                  >
                    <LogoutIcon className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Workspace Canvas: Synchronized Push-Layout serempak mengikuti isExpanded */}
      <div
        className={`flex min-h-screen min-w-0 flex-1 flex-col transition-[padding-left] duration-[260ms] ease-[cubic-bezier(0.22,1,0.36,1)] ${
          isExpanded ? "lg:pl-[264px]" : "lg:pl-[76px]"
        }`}
      >
        {/* Mobile Top Bar */}
        <header className="studio-glass-thead sticky top-0 z-30 flex items-center justify-between px-5 py-3 lg:hidden">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Buka menu modul"
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--border-soft)] bg-[var(--bg-canvas)] text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
            >
              <MenuIcon className="h-5 w-5" />
            </button>
            <HanTongLogo size="sm" />
            <span className="text-base font-bold text-[var(--text-primary)]">
              {activeModule.label}
            </span>
          </div>
          <div className="flex items-center gap-2">
            {!isAssistantLocked && (
              <button
                type="button"
                onClick={() => setAssistantOpen(true)}
                aria-label="Buka Asisten HanTong"
                className="studio-liquid-pill inline-flex h-9 items-center gap-1.5 rounded-xl px-3 text-sm font-medium text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
              >
                <Sparkles
                  className="h-4 w-4 shrink-0"
                  style={{ color: "rgb(var(--mod-rgb))" }}
                />
                <span>Asisten</span>
              </button>
            )}
            <ThemeToggle compact />
          </div>
        </header>

        <motion.main
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="[contain:layout_style] mx-auto w-full max-w-[1440px] flex-1 px-6 py-8 sm:px-8 lg:px-12 lg:py-10 xl:px-14"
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
                    <div className="flex flex-wrap items-center gap-2.5">
                      {activeModule.hasPinyinToggle && renderModulePinyinToggle()}
                      <button
                        type="button"
                        onClick={() => setAssistantOpen(true)}
                        aria-label="Buka Asisten HanTong (Ctrl+K)"
                        className="studio-liquid-pill inline-flex h-9 items-center gap-2 rounded-xl px-3.5 text-sm font-medium text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
                      >
                        <Sparkles
                          className="h-4 w-4 shrink-0"
                          style={{ color: "rgb(var(--mod-rgb))" }}
                        />
                        <span>Asisten</span>
                        <kbd className="font-mono-nums hidden rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)] sm:inline-flex">
                          Ctrl K
                        </kbd>
                      </button>
                    </div>
                  </div>
                )}

                {!authChecked || !user ? (
                  <div className="space-y-4">
                    <div className="studio-shimmer h-40 rounded-2xl" />
                    <div className="studio-shimmer h-28 rounded-2xl" />
                  </div>
                ) : (
                  <>
                    {activeTab === "hsk" && (
                      <HskArenaTab
                        showPinyin={hskPinyin}
                        onModeChange={setHskMode}
                        onZenModeChange={setHskZenActive}
                        onInspectHanzi={handleInspectHanzi}
                        onUnauthorized={handleUnauthorized}
                        externalSessionHandoff={pendingHskHandoff}
                        onConsumeExternalSession={handleConsumeHskHandoff}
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
                  </>
                )}
              </motion.section>
            </AnimatePresence>
          </div>
        </motion.main>
      </div>

      <StudioAssistantDrawer
        open={authChecked && Boolean(user) && assistantOpen && !isAssistantLocked}
        activeModule={TAB_TO_BACKEND_MODULE[activeTab]}
        showPinyin={activeShowPinyin}
        onClose={() => setAssistantOpen(false)}
        onExecuteHandoff={handleExecuteAssistantHandoff}
        onUnauthorized={handleUnauthorized}
      />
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
