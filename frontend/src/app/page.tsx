"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRightIcon,
  BookOpenIcon,
  BrandSeal,
  CheckCircleIcon,
  DatabaseIcon,
  FilmIcon,
  LanguagesIcon,
  PenToolIcon,
  ShieldIcon,
  ShoppingBagIcon,
  SparklesIcon,
  UtensilsIcon,
} from "@/components/Icons";
import { getHealth, getMe } from "@/lib/api";
import { clearToken, hasToken } from "@/lib/auth";
import type { HealthResponse, StudioTabId } from "@/types/api";

const STUDIO_MODULES: {
  id: StudioTabId;
  seal: string;
  domain: string;
  name: string;
  problemSolved: string;
  description: string;
  icon: typeof BookOpenIcon;
  accent: string;
}[] = [
  {
    id: "hsk",
    seal: "词",
    domain: "HSK 1–9 & Evaluasi",
    name: "HSK Quiz & Ujian Arena",
    problemSolved: "Anti-Lupa Kosakata & Diagnostik Kelemahan",
    description:
      "Bank soal acak dari 11.000 entri HSK 3.0 lengkap dengan mode Ujian ber-timer tanpa Pinyin, pelacakan kata salah, dan latihan ulang terarah.",
    icon: BookOpenIcon,
    accent: "bg-red-50 text-[#B91C1C] border-red-200/80",
  },
  {
    id: "hanzi",
    seal: "笔",
    domain: "Aksara & Disambiguator",
    name: "Hanzi Stroke Lab",
    problemSolved: "Anti-Tertukar Karakter Mirip (大 / 太 / 犬)",
    description:
      "Bedah 9.512 karakter pada grid kaligrafi Mi Zi Ge lengkap dengan radikal, IDS, urutan goresan bernomor, etimologi, dan matriks pembanding.",
    icon: PenToolIcon,
    accent: "bg-stone-100 text-zinc-800 border-stone-200",
  },
  {
    id: "translator",
    seal: "译",
    domain: "Konteks Sosial & Grammar",
    name: "Sentence Translator",
    problemSolved: "Anti-Canggung Beda Lawan Bicara",
    description:
      "Terjemahan Indonesia ↔ Mandarin adaptif untuk teman sebaya, dosen/atasan, atau umum dengan catatan kesopanan dan klik langsung bedah Hanzi.",
    icon: LanguagesIcon,
    accent: "bg-amber-50 text-amber-800 border-amber-200/80",
  },
  {
    id: "drama",
    seal: "剧",
    domain: "C-Drama & C-Movie",
    name: "Drama & Film Matchmaker",
    problemSolved: "Anti-Scroll & Choice Overload",
    description:
      "Matchmaker tontonan Tiongkok yang menyesuaikan sisa waktu luang dan mood Anda menjadi maksimal Top 3 kurasi tajam dengan auto filter-relaxation.",
    icon: FilmIcon,
    accent: "bg-indigo-50 text-indigo-800 border-indigo-200/80",
  },
  {
    id: "culinary",
    seal: "食",
    domain: "Kuliner & Pantangan",
    name: "Kuliner Tiongkok Decider",
    problemSolved: "Anti-Bingung & Proteksi Pantangan Keras",
    description:
      "Tombol keputusan instan yang mengunci keras pantangan (Tanpa Babi, Tanpa Seafood, Tidak Pedas, Vegetarian) agar menu berisiko tidak pernah bocor.",
    icon: UtensilsIcon,
    accent: "bg-emerald-50 text-emerald-800 border-emerald-200/80",
  },
  {
    id: "shopping",
    seal: "购",
    domain: "Belanja & Audit Produk",
    name: "Shopping Advisor",
    problemSolved: "Budget Bundler & Anti-Trap Deal Auditor",
    description:
      "Rakit paket terbaik di bawah budget maksimal dan audit kredibilitas produk secara deterministik berdasarkan rating, ulasan, dan kewajaran diskon.",
    icon: ShoppingBagIcon,
    accent: "bg-orange-50 text-orange-800 border-orange-200/80",
  },
];

export default function LandingPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthOffline, setHealthOffline] = useState<boolean>(false);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);

  useEffect(() => {
    let active = true;

    getHealth()
      .then((res) => {
        if (active) {
          setHealth(res);
          setHealthOffline(false);
        }
      })
      .catch(() => {
        if (active) {
          setHealthOffline(true);
        }
      });

    if (hasToken()) {
      getMe()
        .then(() => {
          if (active) setIsAuthenticated(true);
        })
        .catch(() => {
          clearToken();
          if (active) setIsAuthenticated(false);
        });
    }

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-[#FAFAF8] text-zinc-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-stone-200/80 bg-[#FAFAF8]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandSeal size="md" />
            <div>
              <span className="text-base font-bold tracking-tight text-zinc-900">
                HanTong AI
              </span>
              <span className="hidden text-xs text-stone-500 sm:block">
                Interactive Mandarin &amp; Decision Studio
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-2 sm:gap-3">
            {health ? (
              <span className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 md:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
                <span>
                  {health.llm?.provider || "llm"} &bull;{" "}
                  {health.database?.status === "connected" ? "SQLite siap" : "degraded"}
                </span>
              </span>
            ) : healthOffline ? (
              <span className="hidden items-center gap-1.5 rounded-full border border-stone-200 bg-white px-2.5 py-1 text-[11px] text-stone-500 md:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-stone-400" />
                <span>Server lokal standby</span>
              </span>
            ) : null}

            {isAuthenticated ? (
              <Link
                href="/studio"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#B91C1C] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800"
              >
                <span>Buka Studio</span>
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
            ) : (
              <>
                <Link
                  href="/login"
                  className="rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-xs font-semibold text-zinc-800 transition hover:bg-stone-100"
                >
                  Masuk
                </Link>
                <Link
                  href="/register"
                  className="rounded-xl bg-[#B91C1C] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800"
                >
                  Daftar Gratis
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        {/* Hero Section */}
        <section className="mx-auto max-w-6xl px-4 pt-12 pb-10 sm:px-6 sm:pt-16 sm:pb-14">
          <div className="grid items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 shadow-sm">
                <SparklesIcon className="h-3.5 w-3.5 text-[#B91C1C]" />
                <span>6-Module Interactive Problem-Solving Studio &bull; Zero-Chat UI</span>
              </div>

              <h1 className="text-3xl font-bold leading-[1.18] tracking-tight text-zinc-900 sm:text-4xl lg:text-[42px]">
                Studio Interaktif Mandarin &amp;{" "}
                <span className="text-[#B91C1C]">Pengambilan Keputusan Cerdas</span>
              </h1>

              <p className="mt-4 max-w-2xl text-base leading-relaxed text-stone-600">
                Bukan sekadar kotak chat generik. HanTong AI menghadirkan 6 alat kerja
                terstruktur berbasis SQLite FTS5 &amp; AI: ujian HSK terukur, pembanding
                aksara mirip, penerjemah konteks sosial, kurator drama, pengambil
                keputusan kuliner aman pantangan, dan auditor belanja sesuai budget.
              </p>

              <div className="mt-7 flex flex-wrap items-center gap-3">
                {isAuthenticated ? (
                  <Link
                    href="/studio"
                    className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800"
                  >
                    <span>Masuk ke Interactive Studio</span>
                    <ArrowRightIcon className="h-4 w-4" />
                  </Link>
                ) : (
                  <>
                    <Link
                      href="/login"
                      className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800"
                    >
                      <span>Buka Studio Sekarang</span>
                      <ArrowRightIcon className="h-4 w-4" />
                    </Link>
                    <Link
                      href="/register"
                      className="inline-flex items-center gap-2 rounded-xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-zinc-800 transition hover:bg-stone-100"
                    >
                      <span>Daftar Akun Baru</span>
                    </Link>
                  </>
                )}
              </div>

              <div className="mt-7 flex flex-wrap items-center gap-5 text-xs text-stone-500">
                <span className="inline-flex items-center gap-1.5">
                  <DatabaseIcon className="h-4 w-4 text-emerald-700" />
                  11.000 Kosakata HSK + 9.512 Hanzi Terverifikasi SQLite
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <ShieldIcon className="h-4 w-4 text-[#B91C1C]" />
                  Strict Domain Guardrail &amp; Progres Belajar Terproteksi JWT
                </span>
              </div>
            </div>

            {/* Structured Studio Preview Card (Zero-Chat Narrative) */}
            <div className="lg:col-span-5">
              <div className="space-y-3 rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm">
                <div className="flex items-center justify-between border-b border-stone-100 pb-3">
                  <span className="text-xs font-bold text-zinc-900">
                    Pratinjau Alur Studio Terstruktur
                  </span>
                  <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-800">
                    6 Modul Sejajar
                  </span>
                </div>

                {/* Widget Preview 1: Hanzi Compare */}
                <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-[#B91C1C]">
                      Hanzi Disambiguator
                    </span>
                    <span className="font-mono text-stone-500">大 vs 太 vs 犬</span>
                  </div>
                  <div className="mt-2 grid grid-cols-3 gap-2 text-center">
                    {[
                      { ch: "大", py: "dà", str: "3 goresan" },
                      { ch: "太", py: "tài", str: "4 goresan" },
                      { ch: "犬", py: "quǎn", str: "4 goresan" },
                    ].map((c) => (
                      <div
                        key={c.ch}
                        className="mizige-box rounded-lg border border-stone-200 py-2"
                      >
                        <p className="font-cjk text-xl font-bold text-zinc-900">
                          {c.ch}
                        </p>
                        <p className="font-mono text-[10px] text-[#B91C1C]">
                          {c.py}
                        </p>
                        <p className="text-[10px] text-stone-500">{c.str}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Widget Preview 2: Pantangan Guard + Shopping Audit */}
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3 text-[11px]">
                    <p className="inline-flex items-center gap-1 font-bold text-emerald-900">
                      <ShieldIcon className="h-3.5 w-3.5" />
                      <span>Pantangan Guard</span>
                    </p>
                    <p className="mt-1 text-stone-700">
                      Tanpa Babi &amp; Tidak Pedas terkunci keras 100% di server.
                    </p>
                  </div>

                  <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-[11px]">
                    <p className="inline-flex items-center gap-1 font-bold text-amber-950">
                      <CheckCircleIcon className="h-3.5 w-3.5 text-emerald-700" />
                      <span>Trust Audit 88/100</span>
                    </p>
                    <p className="mt-1 text-stone-700">
                      Bundle 2 produk ¥107 &le; ¥120 (Sisa ¥13).
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Bento Grid 6 Interactive Studio Modules */}
        <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
          <div className="mb-7 flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#B91C1C]">
                6 Modul Workspace
              </p>
              <h2 className="mt-1 text-2xl font-bold tracking-tight text-zinc-900">
                Pemecahan Masalah Spesifik di Setiap Tab
              </h2>
            </div>
            <p className="max-w-md text-xs leading-relaxed text-stone-500">
              Setiap modul bekerja sesuai fungsinya secara murni dan dapat melakukan
              estafet langsung ke <strong className="text-zinc-800">Hanzi Stroke Lab</strong>{" "}
              saat diperlukan.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {STUDIO_MODULES.map((mod) => {
              const Icon = mod.icon;
              const targetHref = isAuthenticated ? `/studio?tab=${mod.id}` : "/login";
              return (
                <Link
                  key={mod.id}
                  href={targetHref}
                  className="group relative flex flex-col justify-between rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-red-200 hover:shadow-md"
                >
                  <div>
                    <div className="mb-4 flex items-start justify-between">
                      <span
                        className={`inline-flex h-10 w-10 items-center justify-center rounded-xl border ${mod.accent}`}
                      >
                        <Icon className="h-5 w-5" />
                      </span>
                      <span className="font-cjk select-none text-2xl font-bold text-stone-200 transition group-hover:text-red-200">
                        {mod.seal}
                      </span>
                    </div>

                    <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                      {mod.domain}
                    </p>
                    <h3 className="mt-1 text-base font-bold text-zinc-900">
                      {mod.name}
                    </h3>
                    <p className="mt-1 text-[11px] font-semibold text-[#B91C1C]">
                      {mod.problemSolved}
                    </p>
                    <p className="mt-2 text-xs leading-relaxed text-stone-600">
                      {mod.description}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-stone-100 pt-3 text-xs font-semibold text-zinc-800 group-hover:text-[#B91C1C]">
                    <span>Buka Modul</span>
                    <ArrowRightIcon className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
      </main>

      {/* Minimalist Footer */}
      <footer className="mt-8 border-t border-stone-200/80 bg-white/70">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-6 text-xs text-stone-500 sm:flex-row sm:px-6">
          <p className="font-medium text-zinc-800">
            HanTong AI &mdash; Interactive Mandarin &amp; Decision Studio
          </p>
          <p>FastAPI &bull; SQLite FTS5 &bull; Strict Domain Guardrail &bull; Next.js 15</p>
        </div>
      </footer>
    </div>
  );
}
