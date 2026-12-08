"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  BookOpenIcon,
  BrandSeal,
  DatabaseIcon,
  FilmIcon,
  LanguagesIcon,
  LogoutIcon,
  PenToolIcon,
  ShoppingBagIcon,
  UtensilsIcon,
} from "@/components/Icons";
import { CulinaryDeciderTab } from "@/components/studio/CulinaryDeciderTab";
import { DramaFinderTab } from "@/components/studio/DramaFinderTab";
import { HanziLabTab } from "@/components/studio/HanziLabTab";
import { HskArenaTab } from "@/components/studio/HskArenaTab";
import { SentenceStudioTab } from "@/components/studio/SentenceStudioTab";
import { ShoppingAdvisorTab } from "@/components/studio/ShoppingAdvisorTab";
import { extractCjkOnly } from "@/components/studio/StudioControls";
import { getHealth, getMe, logoutUser } from "@/lib/api";
import { clearToken, hasToken } from "@/lib/auth";
import type { HealthResponse, StudioTabId, UserPublic } from "@/types/api";

const STUDIO_TABS: {
  id: StudioTabId;
  label: string;
  seal: string;
  icon: typeof BookOpenIcon;
}[] = [
  { id: "hsk", label: "HSK Quiz & Ujian", seal: "词", icon: BookOpenIcon },
  { id: "hanzi", label: "Hanzi Stroke", seal: "笔", icon: PenToolIcon },
  {
    id: "translator",
    label: "Sentence Translator",
    seal: "译",
    icon: LanguagesIcon,
  },
  { id: "drama", label: "Drama & Film", seal: "剧", icon: FilmIcon },
  { id: "culinary", label: "Kuliner Tiongkok", seal: "食", icon: UtensilsIcon },
  { id: "shopping", label: "Shopping Advisor", seal: "购", icon: ShoppingBagIcon },
];

export default function StudioPage() {
  const router = useRouter();
  const [isCheckingAuth, setIsCheckingAuth] = useState<boolean>(true);
  const [user, setUser] = useState<UserPublic | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [activeTab, setActiveTab] = useState<StudioTabId>("hsk");
  const [hanziRelay, setHanziRelay] = useState<{
    chars: string;
    nonce: number;
  } | null>(null);
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false);

  const handleUnauthorized = useCallback(() => {
    clearToken();
    router.replace("/login");
  }, [router]);

  useEffect(() => {
    let active = true;

    const params = new URLSearchParams(window.location.search);
    const tabParam = params.get("tab");
    if (
      tabParam === "hsk" ||
      tabParam === "hanzi" ||
      tabParam === "translator" ||
      tabParam === "drama" ||
      tabParam === "culinary" ||
      tabParam === "shopping"
    ) {
      setActiveTab(tabParam);
    }

    if (!hasToken()) {
      router.replace("/login");
      return;
    }

    Promise.all([getMe(), getHealth().catch(() => null)])
      .then(([userProfile, healthData]) => {
        if (!active) return;
        setUser(userProfile);
        setHealth(healthData);
        setIsCheckingAuth(false);
      })
      .catch(() => {
        if (!active) return;
        clearToken();
        router.replace("/login");
      });

    return () => {
      active = false;
    };
  }, [router]);

  const handleInspectHanzi = useCallback((rawText: string) => {
    const cleanChars = extractCjkOnly(rawText) || rawText.trim();
    if (!cleanChars) return;
    setHanziRelay((prev) => ({
      chars: cleanChars,
      nonce: (prev?.nonce ?? 0) + 1,
    }));
    setActiveTab("hanzi");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  async function handleLogout() {
    setIsLoggingOut(true);
    try {
      await logoutUser();
    } catch {
      // Tetap lanjut hapus token lokal bila token sudah expired
    } finally {
      clearToken();
      router.replace("/login");
    }
  }

  if (isCheckingAuth) {
    return (
      <div className="min-h-screen bg-[#FAFAF8] px-4 py-10">
        <div className="mx-auto max-w-6xl space-y-5">
          <div className="h-14 animate-pulse rounded-2xl bg-white shadow-sm" />
          <div className="h-12 animate-pulse rounded-2xl bg-white shadow-sm" />
          <div className="h-96 animate-pulse rounded-2xl bg-white shadow-sm" />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#FAFAF8] text-zinc-900">
      {/* Studio Top Bar */}
      <header className="sticky top-0 z-30 border-b border-stone-200/90 bg-[#FAFAF8]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandSeal size="md" />
            <div>
              <span className="block text-sm font-bold tracking-tight text-zinc-900 sm:text-base">
                HanTong AI
              </span>
              <span className="hidden text-[11px] font-medium text-stone-500 sm:block">
                Interactive Mandarin &amp; Decision Studio
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-2.5 sm:gap-3">
            {health && (
              <span className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 md:inline-flex">
                <DatabaseIcon className="h-3.5 w-3.5 text-emerald-700" />
                <span>
                  SQLite {health.database?.status === "connected" ? "aktif" : "degraded"}
                </span>
              </span>
            )}

            {user && (
              <div className="hidden text-right sm:block">
                <p className="text-xs font-bold text-zinc-900">{user.name}</p>
                <p className="text-[11px] text-stone-500">{user.email}</p>
              </div>
            )}

            <button
              type="button"
              disabled={isLoggingOut}
              onClick={() => void handleLogout()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-white px-3 py-2 text-xs font-semibold text-zinc-800 transition hover:border-red-200 hover:bg-red-50 hover:text-[#B91C1C] disabled:opacity-50"
            >
              <LogoutIcon className="h-3.5 w-3.5" />
              <span>{isLoggingOut ? "Keluar..." : "Keluar"}</span>
            </button>
          </div>
        </div>

        {/* 6 Menu Navigasi Sejajar (Flat Equal Tabs, Zero-Chat UI) */}
        <nav
          aria-label="6 Modul Interactive Studio"
          className="border-t border-stone-200/70 bg-white/90"
        >
          <div className="mx-auto flex max-w-6xl items-center gap-1.5 overflow-x-auto px-4 py-2.5 sm:px-6">
            {STUDIO_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  aria-current={isActive ? "page" : undefined}
                  className={`inline-flex shrink-0 items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold whitespace-nowrap transition ${
                    isActive
                      ? "border-[#B91C1C] bg-[#B91C1C] text-white shadow-sm"
                      : "border-stone-200 bg-stone-50/70 text-zinc-700 hover:border-stone-300 hover:bg-white"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{tab.label}</span>
                  <span
                    className={`font-cjk rounded px-1 text-[10px] font-bold ${
                      isActive
                        ? "bg-white/20 text-white"
                        : "bg-stone-200/80 text-stone-600"
                    }`}
                  >
                    {tab.seal}
                  </span>
                </button>
              );
            })}
          </div>
        </nav>
      </header>

      {/* Workspace Content (Semua 6 tab mounted agar state & estafet terjaga) */}
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <section className={activeTab === "hsk" ? "block" : "hidden"}>
          <HskArenaTab
            onInspectHanzi={handleInspectHanzi}
            onUnauthorized={handleUnauthorized}
          />
        </section>

        <section className={activeTab === "hanzi" ? "block" : "hidden"}>
          <HanziLabTab
            relayRequest={hanziRelay}
            onUnauthorized={handleUnauthorized}
          />
        </section>

        <section className={activeTab === "translator" ? "block" : "hidden"}>
          <SentenceStudioTab
            onInspectHanzi={handleInspectHanzi}
            onUnauthorized={handleUnauthorized}
          />
        </section>

        <section className={activeTab === "drama" ? "block" : "hidden"}>
          <DramaFinderTab onUnauthorized={handleUnauthorized} />
        </section>

        <section className={activeTab === "culinary" ? "block" : "hidden"}>
          <CulinaryDeciderTab
            onInspectHanzi={handleInspectHanzi}
            onUnauthorized={handleUnauthorized}
          />
        </section>

        <section className={activeTab === "shopping" ? "block" : "hidden"}>
          <ShoppingAdvisorTab onUnauthorized={handleUnauthorized} />
        </section>
      </main>
    </div>
  );
}
