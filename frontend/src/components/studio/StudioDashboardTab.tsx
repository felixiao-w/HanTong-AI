"use client";

import { ArrowRight } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  HairlineRiffleTray,
  type RiffleCardItem,
} from "@/components/ui/hairline-riffle-tray";
import { getHskProgress, type HskProgressResponse } from "@/lib/api";

export type CoreStudioModuleTabId =
  | "hsk"
  | "hanzi"
  | "translator"
  | "drama"
  | "culinary"
  | "shopping";

export interface StudioDashboardTabProps {
  userName?: string | null;
  onNavigateTab: (tabId: CoreStudioModuleTabId) => void;
  onOpenAssistant?: () => void;
}

interface DashboardModuleMeta {
  id: CoreStudioModuleTabId;
  code: string;
  title: string;
  subtitle: string;
  statLabel: string;
  accentRgb: string;
}

const DASHBOARD_MODULES: DashboardModuleMeta[] = [
  {
    id: "hsk",
    code: "01",
    title: "HSK Quiz & Ujian",
    subtitle: "Latihan adaptif & ujian ber-timer",
    statLabel: "11.000 entri HSK 3.0",
    accentRgb: "225, 62, 52",
  },
  {
    id: "hanzi",
    code: "02",
    title: "Hanzi Stroke",
    subtitle: "Bedah radikal & urutan goresan",
    statLabel: "9.512 karakter",
    accentRgb: "37, 99, 235",
  },
  {
    id: "translator",
    code: "03",
    title: "Sentence Translator",
    subtitle: "Terjemahan sesuai lawan bicara",
    statLabel: "72.617 contoh kalimat",
    accentRgb: "16, 163, 127",
  },
  {
    id: "drama",
    code: "04",
    title: "Drama & Film",
    subtitle: "Kurasi 3 tontonan sesuai mood",
    statLabel: "2.216 judul kurasi",
    accentRgb: "139, 92, 246",
  },
  {
    id: "culinary",
    code: "05",
    title: "Kuliner Tiongkok",
    subtitle: "Rekomendasi menu & jaga pantangan",
    statLabel: "3.000 resep kuliner",
    accentRgb: "234, 88, 12",
  },
  {
    id: "shopping",
    code: "06",
    title: "Shopping Advisor",
    subtitle: "Rekomendasi belanja sesuai anggaran",
    statLabel: "1.000 produk katalog",
    accentRgb: "13, 148, 136",
  },
];

function getFirstName(fullName?: string | null): string {
  const cleaned = (fullName || "").trim();
  if (!cleaned) {
    return "Pembelajar";
  }
  return cleaned.split(/\s+/)[0] || "Pembelajar";
}

export function StudioDashboardTab({
  userName,
  onNavigateTab,
}: StudioDashboardTabProps) {
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const [progress, setProgress] = useState<HskProgressResponse | null>(null);
  const [isLoadingStats, setIsLoadingStats] = useState<boolean>(true);

  useEffect(() => {
    let active = true;
    setIsLoadingStats(true);
    getHskProgress({ silent: true })
      .then((res) => {
        if (!active) {
          return;
        }
        setProgress(res);
      })
      .catch(() => {
        // Pengguna baru atau gangguan jaringan ringan tidak boleh memutus Beranda
      })
      .finally(() => {
        if (active) {
          setIsLoadingStats(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const totalSessions = progress?.stats.total_attempts ?? 0;
  const avgScore = progress?.stats.avg_score ?? 0;
  const weakWordsCount =
    progress?.weak_words?.length ?? progress?.stats.total_weak_words ?? 0;

  const riffleItems = useMemo<RiffleCardItem[]>(
    () =>
      DASHBOARD_MODULES.map((mod) => ({
        id: mod.id,
        code: mod.code,
        title: mod.title,
        subtitle: mod.subtitle,
        statLabel: mod.statLabel,
        accentRgb: mod.accentRgb,
        badgeText:
          mod.id === "hsk" && weakWordsCount > 0
            ? `${weakWordsCount} ulang`
            : undefined,
      })),
    [weakWordsCount]
  );

  const firstName = getFirstName(userName);

  function handleSelectModule(id: string) {
    const matched = DASHBOARD_MODULES.find((mod) => mod.id === id);
    if (matched) {
      onNavigateTab(matched.id);
    }
  }

  return (
    <div className="space-y-6">
      {/* Bagian 1: Kata Sambutan & 3 Metrik Nyata */}
      <div className="hsk-glass-liquid p-5 lg:p-6">
        <div className="relative z-10 flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
          <div className="min-w-0">
            <h2 className="text-xl font-semibold tracking-tight text-[var(--text-primary)] sm:text-2xl">
              Selamat datang, {firstName}
            </h2>
            <p className="mt-1 max-w-xl text-sm leading-relaxed text-[var(--text-secondary)]">
              Pilih modul belajar di bawah atau tekan{" "}
              <kbd className="font-mono-nums rounded-md border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--text-primary)]">
                Ctrl K
              </kbd>{" "}
              untuk menggabungkan beberapa modul sekaligus.
            </p>
          </div>

          <div className="grid shrink-0 grid-cols-3 gap-2.5 sm:gap-3">
            <div className="hsk-clear-tile flex min-w-[96px] flex-col justify-between rounded-2xl px-3.5 py-3 sm:min-w-[116px]">
              <span className="text-[11px] font-medium text-[var(--text-muted)]">
                Sesi HSK
              </span>
              <span className="font-mono-nums tabular-nums mt-1 text-xl font-bold text-[var(--text-primary)] sm:text-2xl">
                {isLoadingStats ? "—" : totalSessions}
              </span>
            </div>

            <div className="hsk-clear-tile flex min-w-[96px] flex-col justify-between rounded-2xl px-3.5 py-3 sm:min-w-[116px]">
              <span className="text-[11px] font-medium text-[var(--text-muted)]">
                Akurasi HSK
              </span>
              <span className="font-mono-nums tabular-nums mt-1 text-xl font-bold text-[var(--text-primary)] sm:text-2xl">
                {isLoadingStats
                  ? "—"
                  : totalSessions > 0
                  ? `${avgScore.toFixed(0)}%`
                  : "—"}
              </span>
            </div>

            {weakWordsCount > 0 ? (
              <button
                type="button"
                onClick={() => onNavigateTab("hsk")}
                className="hsk-clear-tile flex min-w-[96px] flex-col justify-between rounded-2xl px-3.5 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] sm:min-w-[116px]"
              >
                <span className="text-[11px] font-medium text-[var(--text-muted)]">
                  Kata Diulang
                </span>
                <span className="font-mono-nums tabular-nums mt-1 inline-flex items-baseline gap-1 text-xl font-bold text-[var(--accent)] sm:text-2xl">
                  <span>{weakWordsCount}</span>
                  <ArrowRight
                    aria-hidden="true"
                    className="h-3.5 w-3.5 shrink-0"
                  />
                </span>
              </button>
            ) : (
              <div className="hsk-clear-tile flex min-w-[96px] flex-col justify-between rounded-2xl px-3.5 py-3 sm:min-w-[116px]">
                <span className="text-[11px] font-medium text-[var(--text-muted)]">
                  Kata Diulang
                </span>
                <span className="font-mono-nums tabular-nums mt-1 text-xl font-bold text-[var(--text-primary)] sm:text-2xl">
                  {isLoadingStats ? "—" : 0}
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Bagian 2: Baki Folder Hairline Riffle Murni (Lebar Penuh & Terpusat) */}
      <div className="hsk-glass-liquid p-6 lg:p-8">
        <div className="relative z-10">
          <HairlineRiffleTray
            items={riffleItems}
            activeId={highlightedId}
            onHighlight={setHighlightedId}
            onSelect={handleSelectModule}
            className="mx-auto w-full max-w-2xl"
          />
        </div>
      </div>
    </div>
  );
}
