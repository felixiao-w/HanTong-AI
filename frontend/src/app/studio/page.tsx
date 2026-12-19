"use client";

import { AnimatePresence, motion } from "framer-motion";
import { LayoutGrid, Sparkles } from "lucide-react";
import { useSearchParams } from "next/navigation";
import {
  type CSSProperties,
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
  MoonIcon,
  PenToolIcon,
  PinIcon,
  ShoppingBagIcon,
  SunIcon,
  UtensilsIcon,
  XIcon,
} from "@/components/Icons";
import { ThemeToggle, useTheme } from "@/components/ThemeProvider";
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
import { StudioDashboardTab } from "@/components/studio/StudioDashboardTab";
import { extractCjkOnly, PinyinToggle } from "@/components/studio/StudioControls";
import {
  type AssistantActionHandoff,
  getMe,
  type HskMode,
  type HskSessionResponse,
  logoutUser,
  type SentenceAudience,
  type SentenceDirection,
  type SentenceStudioHandoffPayload,
  type SentenceTranslateResponse,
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
  StudioTabId,
  UserPublic,
} from "@/types/api";

const HOVER_LEAVE_DELAY_MS = 160;

type StudioViewTabId = "dashboard" | StudioTabId;

const DASHBOARD_META = {
  id: "dashboard" as const,
  label: "Beranda Studio",
  subtitle: "Ringkasan belajar dan akses cepat keenam modul Mandarin.",
  hasPinyinToggle: false,
};

const TAB_TO_BACKEND_MODULE: Record<StudioViewTabId, string | undefined> = {
  dashboard: undefined,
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
  translator: "translator",
  drama: "drama",
  culinary: "culinary",
  shopping: "shopping",
};

function mapHandoffTabToStudioTab(
  targetTab: AssistantActionHandoff["target_tab"]
): StudioTabId {
  return HANDOFF_TAB_TO_STUDIO_TAB[targetTab] ?? "hsk";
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
      "Bedah bagian kunci, susunan huruf, urutan goresan, dan pembanding karakter mirip dari 9.512 aksara.",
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
      "Rekomendasi menu harian dengan perlindungan pantangan makan yang selalu dijaga.",
    hasPinyinToggle: true,
    icon: UtensilsIcon,
  },
  {
    id: "shopping",
    label: "Shopping Advisor",
    subtitle:
      "Pilihan produk terbaik dan paket sesuai anggaran dengan evaluasi kualitas.",
    hasPinyinToggle: true,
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

function parseStudioTab(raw: string | null): StudioViewTabId {
  if (
    raw === "dashboard" ||
    raw === "hsk" ||
    raw === "hanzi" ||
    raw === "translator" ||
    raw === "drama" ||
    raw === "culinary" ||
    raw === "shopping"
  ) {
    return raw;
  }
  return "dashboard";
}

function StudioWorkspaceContent() {
  const { theme, toggleTheme } = useTheme();
  const [themeMounted, setThemeMounted] = useState<boolean>(false);
  const morphRouter = useMorphRouter();
  const searchParams = useSearchParams();
  const rawTabParam = searchParams.get("tab");
  const lastTabParamRef = useRef<string | null>(rawTabParam);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [authRedirecting, setAuthRedirecting] = useState<boolean>(false);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [activeTab, setActiveTab] = useState<StudioViewTabId>(() =>
    parseStudioTab(rawTabParam)
  );
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);

  useEffect(() => {
    setThemeMounted(true);
  }, []);

  const isDarkTheme = themeMounted && theme === "dark";
  const themeLabel = !themeMounted
    ? "Tema"
    : isDarkTheme
    ? "Mode Terang"
    : "Mode Gelap";

  const [isPinned, setIsPinned] = useState<boolean>(false);
  const [isHovered, setIsHovered] = useState<boolean>(false);
  const leaveTimerRef = useRef<number | null>(null);
  const suppressHoverUntilLeaveRef = useRef<boolean>(false);

  const [hskPinyin, setHskPinyin] = useState<boolean>(true);
  const [hanziPinyin, setHanziPinyin] = useState<boolean>(true);
  const [translatorPinyin, setTranslatorPinyin] = useState<boolean>(true);
  const [culinaryPinyin, setCulinaryPinyin] = useState<boolean>(true);
  const [shoppingPinyin, setShoppingPinyin] = useState<boolean>(true);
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
  const [pendingSentenceHandoff, setPendingSentenceHandoff] = useState<
    (SentenceStudioHandoffPayload & { id: number }) | null
  >(null);
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false);
  const activeTabRef = useRef<StudioViewTabId>(activeTab);
  activeTabRef.current = activeTab;

  const isExpanded = isPinned || isHovered;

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

  const switchTab = useCallback((nextTab: StudioViewTabId) => {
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

  const handleConsumeSentenceHandoff = useCallback(() => {
    setPendingSentenceHandoff(null);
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

      if (handoff.type === "open_sentence_studio") {
        const rawPayload = (handoff.payload ?? {}) as SentenceStudioHandoffPayload;
        const candidateResult = rawPayload.result;
        const hasValidResult = Boolean(
          candidateResult &&
            typeof candidateResult === "object" &&
            typeof candidateResult.translated_text === "string" &&
            candidateResult.translated_text.trim().length > 0
        );

        const hydratedResult: SentenceTranslateResponse | null = hasValidResult
          ? {
              source_text:
                typeof candidateResult?.source_text === "string"
                  ? candidateResult.source_text
                  : "",
              direction:
                candidateResult?.direction === "id_to_zh" ||
                candidateResult?.direction === "zh_to_id"
                  ? candidateResult.direction
                  : "id_to_zh",
              audience:
                candidateResult?.audience === "teman" ||
                candidateResult?.audience === "dosen_atasan" ||
                candidateResult?.audience === "umum"
                  ? candidateResult.audience
                  : "umum",
              show_pinyin:
                typeof candidateResult?.show_pinyin === "boolean"
                  ? candidateResult.show_pinyin
                  : translatorPinyin,
              translated_text: candidateResult!.translated_text.trim(),
              pinyin:
                typeof candidateResult?.pinyin === "string"
                  ? candidateResult.pinyin
                  : "",
              hanzi_tokens: Array.isArray(candidateResult?.hanzi_tokens)
                ? candidateResult.hanzi_tokens
                : [],
              politeness_note:
                typeof candidateResult?.politeness_note === "string"
                  ? candidateResult.politeness_note
                  : "",
              grammar_breakdown: Array.isArray(candidateResult?.grammar_breakdown)
                ? candidateResult.grammar_breakdown
                : [],
              corpus_examples: Array.isArray(candidateResult?.corpus_examples)
                ? candidateResult.corpus_examples
                : [],
              relaxed_notice:
                typeof candidateResult?.relaxed_notice === "string"
                  ? candidateResult.relaxed_notice
                  : null,
            }
          : null;

        const resolvedSource =
          (typeof rawPayload.source_text === "string" && rawPayload.source_text.trim()) ||
          (typeof rawPayload.text === "string" && rawPayload.text.trim()) ||
          hydratedResult?.source_text ||
          "";

        const rawDir = rawPayload.direction ?? hydratedResult?.direction;
        const resolvedDirection: SentenceDirection =
          rawDir === "id_to_zh" || rawDir === "zh_to_id" || rawDir === "auto"
            ? rawDir
            : "auto";

        const rawAud = rawPayload.audience ?? hydratedResult?.audience;
        const resolvedAudience: SentenceAudience =
          rawAud === "teman" || rawAud === "dosen_atasan" || rawAud === "umum"
            ? rawAud
            : "umum";

        const resolvedCategory =
          typeof rawPayload.category === "string" ? rawPayload.category : null;

        setPendingSentenceHandoff({
          id: nextHandoffNonce(),
          source_text: resolvedSource,
          direction: resolvedDirection,
          audience: resolvedAudience,
          category: resolvedCategory,
          result: hydratedResult,
        });
        switchTab("translator");
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }

      switchTab(mapHandoffTabToStudioTab(handoff.target_tab));
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    [nextHandoffNonce, switchTab, translatorPinyin]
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
    activeTab === "dashboard"
      ? DASHBOARD_META
      : STUDIO_MODULES.find((m) => m.id === activeTab) ?? STUDIO_MODULES[0];
  const dashboardThemeStyle = (
    activeTab === "dashboard"
      ? { "--mod-rgb": isDarkTheme ? "214, 158, 92" : "180, 92, 54" }
      : undefined
  ) as CSSProperties | undefined;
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
      : activeTab === "culinary"
      ? culinaryPinyin
      : activeTab === "shopping"
      ? shoppingPinyin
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
    if (activeTab === "culinary") {
      return (
        <PinyinToggle
          checked={culinaryPinyin}
          onChange={setCulinaryPinyin}
        />
      );
    }
    if (activeTab === "shopping") {
      return (
        <PinyinToggle
          checked={shoppingPinyin}
          onChange={setShoppingPinyin}
        />
      );
    }
    return null;
  }

  return (
    <div
      data-module={activeTab}
      style={dashboardThemeStyle}
      className="studio-workspace-bg min-h-screen overflow-x-clip text-[var(--text-primary)]"
    >
      <StudioHeroBackdrop />

      {/* Invisible Left-Edge Hit Zone agar kursor mentok kiri langsung memicu kapsul */}
      <div
        aria-hidden="true"
        onMouseEnter={handleSidebarMouseEnter}
        onMouseMove={handleSidebarMouseMove}
        onMouseLeave={handleSidebarMouseLeave}
        className="fixed inset-y-0 left-0 z-30 hidden w-3 lg:block"
      />

      {/* Desktop Gaya A: Floating Capsule (64px) -> Full-Edge Docked Panel (256px) */}
      <aside
        data-expanded={isExpanded ? "true" : "false"}
        onMouseEnter={handleSidebarMouseEnter}
        onMouseMove={handleSidebarMouseMove}
        onMouseLeave={handleSidebarMouseLeave}
        aria-label="Navigasi Studio"
        className={`studio-floating-sidebar fixed z-30 hidden overflow-hidden transition-[width,top,bottom,left,border-radius,padding,box-shadow,border-color] duration-[240ms] ease-[cubic-bezier(0.22,1,0.36,1)] lg:flex lg:flex-col ${
          isExpanded
            ? "top-0 bottom-0 left-0 w-[256px] rounded-[0_24px_24px_0] py-[23px] pl-[21px] pr-3"
            : "top-3 bottom-3 left-3 w-[64px] rounded-[32px] py-[11px] px-[9px]"
        }`}
      >
        <div className="flex h-full w-full flex-col justify-between overflow-x-hidden">
          <div className="space-y-5">
            {/* Atas: Brand Mark terkunci presisi di tengah kapsul 64px + Judul & Pin saat expanded */}
            <div className="flex h-11 items-center justify-between">
              <TransitionLink
                href="/"
                className="flex min-w-0 items-center"
                title={!isExpanded ? "HanTong" : undefined}
              >
                <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center">
                  <HanTongLogo size="sm" />
                </span>
                <AnimatePresence initial={false}>
                  {isExpanded && (
                    <motion.span
                      key="brand-title"
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -8 }}
                      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                      className="ml-1.5 truncate whitespace-nowrap text-base font-bold tracking-tight text-[var(--sb-text)]"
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
                    className={`mr-1 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                      isPinned
                        ? "bg-[var(--sb-active-bg)]"
                        : "text-[var(--sb-text-muted)] hover:bg-[var(--sb-hover-bg)] hover:text-[var(--sb-text)]"
                    }`}
                    style={
                      isPinned ? { color: "rgb(var(--mod-rgb))" } : undefined
                    }
                  >
                    <PinIcon className="h-4 w-4" />
                  </motion.button>
                )}
              </AnimatePresence>
            </div>

            {/* Tengah: Beranda + 6 Menu dengan Sumbu Ikon Tetap (0 Lompatan Vertikal) & Active Dot Minimalis */}
            <nav aria-label="Navigasi Studio" className="space-y-1.5">
              {(() => {
                const isHomeActive = activeTab === "dashboard";
                return (
                  <button
                    type="button"
                    aria-current={isHomeActive ? "page" : undefined}
                    title={!isExpanded ? "Beranda" : undefined}
                    onClick={() => switchTab("dashboard")}
                    className={`group relative flex h-11 w-full items-center overflow-hidden text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                      isExpanded ? "rounded-xl" : "rounded-full"
                    } ${
                      isHomeActive
                        ? "font-semibold text-[var(--sb-text)]"
                        : "font-medium text-[var(--sb-text-muted)] hover:bg-[var(--sb-hover-bg)] hover:text-[var(--sb-text)]"
                    }`}
                  >
                    {isHomeActive && (
                      <motion.div
                        layoutId="studio-sidebar-active-pill"
                        transition={PILL_SPRING}
                        className={`pointer-events-none absolute inset-0 bg-[var(--sb-active-bg)] ${
                          isExpanded ? "rounded-xl" : "rounded-full"
                        }`}
                      />
                    )}
                    <span className="relative z-10 inline-flex h-11 w-11 shrink-0 items-center justify-center">
                      <LayoutGrid
                        style={
                          isHomeActive
                            ? { color: "rgb(var(--mod-rgb))" }
                            : undefined
                        }
                        className={`h-5 w-5 transition-colors ${
                          isHomeActive
                            ? ""
                            : "text-[var(--sb-text-muted)] group-hover:text-[var(--sb-text)]"
                        }`}
                      />
                      {isHomeActive && !isExpanded && (
                        <span
                          aria-hidden="true"
                          style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                          className="absolute bottom-1 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full"
                        />
                      )}
                    </span>
                    <AnimatePresence initial={false}>
                      {isExpanded && (
                        <motion.span
                          key="nav-label-dashboard"
                          initial={{ opacity: 0, x: -8 }}
                          animate={{ opacity: 1, x: 0 }}
                          exit={{ opacity: 0, x: -8 }}
                          transition={{
                            duration: 0.18,
                            ease: [0.22, 1, 0.36, 1],
                          }}
                          className="relative z-10 ml-1 flex-1 truncate whitespace-nowrap"
                        >
                          Beranda
                        </motion.span>
                      )}
                    </AnimatePresence>
                    {isHomeActive && isExpanded && (
                      <span
                        aria-hidden="true"
                        style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                        className="relative z-10 mr-3.5 h-1.5 w-1.5 shrink-0 rounded-full"
                      />
                    )}
                  </button>
                );
              })()}

              <div
                aria-hidden="true"
                className="my-1.5 h-px bg-[var(--border-soft)]"
              />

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
                    className={`group relative flex h-11 w-full items-center overflow-hidden text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                      isExpanded ? "rounded-xl" : "rounded-full"
                    } ${
                      isActive
                        ? "font-semibold text-[var(--sb-text)]"
                        : "font-medium text-[var(--sb-text-muted)] hover:bg-[var(--sb-hover-bg)] hover:text-[var(--sb-text)]"
                    }`}
                  >
                    {isActive && (
                      <motion.div
                        layoutId="studio-sidebar-active-pill"
                        transition={PILL_SPRING}
                        className={`pointer-events-none absolute inset-0 bg-[var(--sb-active-bg)] ${
                          isExpanded ? "rounded-xl" : "rounded-full"
                        }`}
                      />
                    )}
                    <span className="relative z-10 inline-flex h-11 w-11 shrink-0 items-center justify-center">
                      <Icon
                        style={
                          isActive ? { color: "rgb(var(--mod-rgb))" } : undefined
                        }
                        className={`h-5 w-5 transition-colors ${
                          isActive
                            ? ""
                            : "text-[var(--sb-text-muted)] group-hover:text-[var(--sb-text)]"
                        }`}
                      />
                      {isActive && !isExpanded && (
                        <span
                          aria-hidden="true"
                          style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                          className="absolute bottom-1 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full"
                        />
                      )}
                    </span>
                    <AnimatePresence initial={false}>
                      {isExpanded && (
                        <motion.span
                          key={`nav-label-${item.id}`}
                          initial={{ opacity: 0, x: -8 }}
                          animate={{ opacity: 1, x: 0 }}
                          exit={{ opacity: 0, x: -8 }}
                          transition={{
                            duration: 0.18,
                            delay: idx * 0.02,
                            ease: [0.22, 1, 0.36, 1],
                          }}
                          className="relative z-10 ml-1 flex-1 truncate whitespace-nowrap"
                        >
                          {item.label}
                        </motion.span>
                      )}
                    </AnimatePresence>
                    {isActive && isExpanded && (
                      <span
                        aria-hidden="true"
                        style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                        className="relative z-10 mr-3.5 h-1.5 w-1.5 shrink-0 rounded-full"
                      />
                    )}
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Bawah: Footer 3 baris identik di collapsed (64px) & expanded (256px) tanpa overlap */}
          <div className="space-y-1.5 border-t border-[var(--sb-divider)] pt-3 pl-[2px]">
            {/* Baris 1: Mode Gelap / Mode Terang */}
            <button
              type="button"
              onClick={(e) => toggleTheme(e)}
              title={
                isDarkTheme
                  ? "Beralih ke Mode Terang"
                  : "Beralih ke Mode Gelap"
              }
              aria-label={themeLabel}
              aria-pressed={isDarkTheme}
              className="flex h-10 w-full items-center overflow-hidden rounded-xl text-left text-xs font-medium text-[var(--sb-text-muted)] transition-colors hover:bg-[var(--sb-hover-bg)] hover:text-[var(--sb-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center">
                {isDarkTheme ? (
                  <SunIcon className="h-4 w-4 text-amber-400" />
                ) : (
                  <MoonIcon className="h-4 w-4" />
                )}
              </span>
              <span
                aria-hidden={!isExpanded}
                className={`flex min-w-0 flex-1 items-center justify-between gap-2 overflow-hidden whitespace-nowrap pr-2.5 transition-opacity duration-200 ${
                  isExpanded
                    ? "opacity-100"
                    : "pointer-events-none opacity-0"
                }`}
              >
                <span className="truncate">{themeLabel}</span>
                <span
                  aria-hidden="true"
                  className="flex h-4 w-7 shrink-0 items-center rounded-full border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-0.5 transition-colors duration-150"
                >
                  <span
                    className={`h-2.5 w-2.5 rounded-full transition-transform duration-150 ${
                      isDarkTheme
                        ? "translate-x-3 bg-[var(--accent)]"
                        : "translate-x-0 bg-[var(--text-muted)]"
                    }`}
                  />
                </span>
              </span>
            </button>

            {/* Baris 2: Profil Pengguna */}
            <div
              title={`${user?.name || "Pengguna"}${
                user?.email ? ` (${user.email})` : ""
              }`}
              className="flex h-10 w-full items-center overflow-hidden rounded-xl"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center">
                <span className="font-mono-nums inline-flex h-8 w-8 items-center justify-center rounded-full border border-[var(--sb-divider)] bg-[var(--sb-active-bg)] text-xs font-bold text-[var(--sb-text)]">
                  {userInitials}
                </span>
              </span>
              <div
                aria-hidden={!isExpanded}
                className={`min-w-0 flex-1 overflow-hidden whitespace-nowrap pr-2 transition-opacity duration-200 ${
                  isExpanded
                    ? "opacity-100"
                    : "pointer-events-none opacity-0"
                }`}
              >
                <p className="truncate text-xs font-semibold leading-tight text-[var(--sb-text)]">
                  {user?.name || "Pengguna"}
                </p>
                <p className="truncate text-[11px] leading-tight text-[var(--sb-text-muted)]">
                  {user?.email || ""}
                </p>
              </div>
            </div>

            {/* Baris 3: Keluar (Logout) */}
            <button
              type="button"
              disabled={isLoggingOut}
              onClick={(e) => void handleLogout(e)}
              title="Keluar dari akun"
              aria-label="Keluar dari akun"
              className="flex h-10 w-full items-center overflow-hidden rounded-xl text-left text-xs font-medium text-[var(--sb-text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center">
                <LogoutIcon className="h-4 w-4" />
              </span>
              <span
                aria-hidden={!isExpanded}
                className={`min-w-0 flex-1 overflow-hidden whitespace-nowrap pr-2.5 transition-opacity duration-200 ${
                  isExpanded
                    ? "opacity-100"
                    : "pointer-events-none opacity-0"
                }`}
              >
                <span className="truncate">Keluar</span>
              </span>
            </button>
          </div>
        </div>
      </aside>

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
                  {(() => {
                    const isHomeActive = activeTab === "dashboard";
                    return (
                      <button
                        type="button"
                        aria-current={isHomeActive ? "page" : undefined}
                        onClick={() => switchTab("dashboard")}
                        className={`group relative flex h-11 w-full items-center gap-3 rounded-xl px-3.5 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                          isHomeActive
                            ? "font-semibold text-[var(--text-primary)]"
                            : "font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {isHomeActive && (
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
                        <LayoutGrid
                          style={
                            isHomeActive
                              ? { color: "rgb(var(--mod-rgb))" }
                              : undefined
                          }
                          className={`relative z-10 h-5 w-5 shrink-0 transition-colors ${
                            isHomeActive
                              ? ""
                              : "text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]"
                          }`}
                        />
                        <span className="relative z-10 truncate">Beranda</span>
                      </button>
                    );
                  })()}

                  <div
                    aria-hidden="true"
                    className="my-1.5 h-px bg-[var(--border-soft)]"
                  />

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

      {/* Main Workspace Canvas: Synchronized Push-Layout mengikuti isExpanded (88px kapsul 12+64+12 <-> 256px full-edge docked) */}
      <div
        className={`relative z-10 flex min-h-screen min-w-0 flex-1 flex-col transition-[padding-left] duration-[240ms] ease-[cubic-bezier(0.22,1,0.36,1)] ${
          isExpanded ? "lg:pl-[256px]" : "lg:pl-[88px]"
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
          className="[contain:layout_style] mx-auto w-full max-w-[1440px] flex-1 px-6 py-7 sm:px-8 lg:px-12 lg:py-9 xl:px-14"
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
                {/* Header Modul Editorial (disembunyikan saat Zen Focus Mode HSK aktif) */}
                {!hideModuleHeader && (
                  <header className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-soft)] pb-6 lg:mb-9">
                    <div className="min-w-0 flex-1">
                      <h1 className="text-[28px] font-semibold leading-[1.15] tracking-[-0.03em] text-[var(--text-primary)] sm:text-[32px]">
                        {activeModule.label}
                      </h1>
                      <p className="mt-2 max-w-3xl text-sm leading-relaxed text-[var(--text-secondary)] sm:text-[15px]">
                        {activeModule.subtitle}
                      </p>
                    </div>
                    {(activeModule.hasPinyinToggle || !isAssistantLocked) && (
                      <div className="flex flex-wrap items-center gap-2.5">
                        {activeModule.hasPinyinToggle && renderModulePinyinToggle()}
                        {!isAssistantLocked && (
                          <button
                            type="button"
                            onClick={() => setAssistantOpen(true)}
                            aria-label="Buka Asisten HanTong (Ctrl+K)"
                            className="studio-liquid-pill hidden h-11 items-center gap-2 rounded-full px-4 text-sm font-medium text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] focus-visible:ring-offset-2 focus-visible:ring-offset-[var(--bg-canvas)] lg:inline-flex"
                          >
                            <Sparkles
                              aria-hidden="true"
                              className="h-4 w-4 shrink-0"
                              style={{ color: "rgb(var(--mod-rgb))" }}
                            />
                            <span>Asisten</span>
                            <kbd className="font-mono-nums rounded-full border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                              Ctrl K
                            </kbd>
                          </button>
                        )}
                      </div>
                    )}
                  </header>
                )}

                {!authChecked || !user ? (
                  <div className="space-y-4">
                    <div className="studio-shimmer h-40 rounded-2xl" />
                    <div className="studio-shimmer h-28 rounded-2xl" />
                  </div>
                ) : (
                  <>
                    {activeTab === "dashboard" && (
                      <StudioDashboardTab
                        userName={user.name}
                        onNavigateTab={switchTab}
                        onOpenAssistant={() => setAssistantOpen(true)}
                      />
                    )}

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
                        externalHandoff={pendingSentenceHandoff}
                        onConsumeExternalHandoff={handleConsumeSentenceHandoff}
                      />
                    )}

                    {activeTab === "drama" && (
                      <DramaFinderTab
                        onInspectHanzi={handleInspectHanzi}
                        onUnauthorized={handleUnauthorized}
                      />
                    )}

                    {activeTab === "culinary" && (
                      <CulinaryDeciderTab
                        showPinyin={culinaryPinyin}
                        onInspectHanzi={handleInspectHanzi}
                        onUnauthorized={handleUnauthorized}
                      />
                    )}

                    {activeTab === "shopping" && (
                      <ShoppingAdvisorTab
                        showPinyin={shoppingPinyin}
                        onInspectHanzi={handleInspectHanzi}
                        onUnauthorized={handleUnauthorized}
                      />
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
        activeModule={TAB_TO_BACKEND_MODULE[activeTab] ?? ""}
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

function StudioHeroBackdrop() {
  return (
    <div aria-hidden="true" className="studio-hero-backdrop fixed inset-0 z-0">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/images/chuangling-light.jpeg"
        alt=""
        decoding="async"
        fetchPriority="high"
        className="studio-hero-photo studio-hero-photo-light"
      />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/images/chuangling-dark.jpeg"
        alt=""
        decoding="async"
        fetchPriority="high"
        className="studio-hero-photo studio-hero-photo-dark"
      />
      <div className="studio-hero-veil" />
    </div>
  );
}
