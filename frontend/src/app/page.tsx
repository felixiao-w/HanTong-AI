"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRightIcon,
  BookOpenIcon,
  BrandSeal,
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
import type { HealthResponse } from "@/types/api";

const SUB_AGENTS = [
  {
    id: "hsk_quiz",
    seal: "词",
    domain: "Kosakata & Ujian",
    name: "HSK Quiz",
    description:
      "Latihan kosakata dan soal kuis interaktif HSK 1–6 lengkap dengan Hanzi, Pinyin bernada, dan statistik per level.",
    icon: BookOpenIcon,
    accent: "bg-red-50 text-red-800 border-red-200/80",
  },
  {
    id: "sentence_translator",
    seal: "译",
    domain: "Kalimat & Tata Bahasa",
    name: "Sentence Translator",
    description:
      "Contoh kalimat kontekstual Bahasa Indonesia ↔ Mandarin beserta catatan partikel dan cara berbicara yang sopan.",
    icon: LanguagesIcon,
    accent: "bg-amber-50 text-amber-800 border-amber-200/80",
  },
  {
    id: "hanzi_stroke",
    seal: "笔",
    domain: "Aksara & Radikal",
    name: "Hanzi Stroke",
    description:
      "Bedah radikal (bushou), jumlah goresan, urutan penulisan, komponen aksara, dan tips mnemonik per karakter.",
    icon: PenToolIcon,
    accent: "bg-stone-100 text-zinc-800 border-stone-200",
  },
  {
    id: "drama_recommender",
    seal: "剧",
    domain: "C-Drama & Film",
    name: "Drama Recommender",
    description:
      "Rekomendasi drama dan film Tiongkok berdasarkan genre, tahun rilis, rating, dan kosakata dari sinopsisnya.",
    icon: FilmIcon,
    accent: "bg-indigo-50 text-indigo-800 border-indigo-200/80",
  },
  {
    id: "culinary_menu",
    seal: "食",
    domain: "Kuliner Tiongkok",
    name: "Culinary Menu",
    description:
      "Eksplorasi hidangan khas daerah Tiongkok, profil rasa, bahan utama, catatan halal, hingga kalimat memesan makan.",
    icon: UtensilsIcon,
    accent: "bg-emerald-50 text-emerald-800 border-emerald-200/80",
  },
  {
    id: "shopping_assistant",
    seal: "购",
    domain: "E-Commerce Mandarin",
    name: "Shopping Assistant",
    description:
      "Cari produk Taobao/Tmall/JD sesuai anggaran harga beserta spesifikasi dan frasa menawar ke penjual.",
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
                Smart Multi-Agent Mandarin Assistant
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
                href="/chat"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#B91C1C] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800"
              >
                <span>Buka Workspace</span>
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
                <span>LangGraph Multi-Agent &bull; SQLite FTS5 Precision Retrieval</span>
              </div>

              <h1 className="text-3xl font-bold leading-[1.18] tracking-tight text-zinc-900 sm:text-4xl lg:text-[42px]">
                Belajar Bahasa Mandarin Lebih Terarah dengan{" "}
                <span className="text-[#B91C1C]">6 AI Agent Spesialis</span>
              </h1>

              <p className="mt-4 max-w-2xl text-base leading-relaxed text-stone-600">
                Satu percakapan di HanTong AI dapat memicu kuis HSK, terjemahan
                kontekstual, pembedahan goresan Hanzi, rekomendasi drama, kuliner
                Tiongkok, hingga simulasi belanja secara berurutan dan terverifikasi
                dari database lokal.
              </p>

              <div className="mt-7 flex flex-wrap items-center gap-3">
                {isAuthenticated ? (
                  <Link
                    href="/chat"
                    className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800"
                  >
                    <span>Buka Workspace</span>
                    <ArrowRightIcon className="h-4 w-4" />
                  </Link>
                ) : (
                  <>
                    <Link
                      href="/register"
                      className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800"
                    >
                      <span>Mulai Belajar Sekarang</span>
                      <ArrowRightIcon className="h-4 w-4" />
                    </Link>
                    <Link
                      href="/login"
                      className="inline-flex items-center gap-2 rounded-xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-zinc-800 transition hover:bg-stone-100"
                    >
                      <span>Masuk ke Akun</span>
                    </Link>
                  </>
                )}
              </div>

              <div className="mt-7 flex flex-wrap items-center gap-5 text-xs text-stone-500">
                <span className="inline-flex items-center gap-1.5">
                  <DatabaseIcon className="h-4 w-4 text-emerald-700" />
                  Query SQLite FTS5 BM25 Anti-Halusinasi
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <ShieldIcon className="h-4 w-4 text-[#B91C1C]" />
                  Riwayat Chat Persisten & Terproteksi JWT
                </span>
              </div>
            </div>

            {/* Editorial Preview Card */}
            <div className="lg:col-span-5">
              <div className="rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between border-b border-stone-100 pb-3">
                  <span className="text-xs font-semibold text-zinc-900">
                    Contoh Estafet Multi-Agent
                  </span>
                  <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                    llm_router
                  </span>
                </div>

                <div className="space-y-3 text-xs">
                  <div className="ml-auto max-w-[90%] rounded-2xl rounded-tr-sm bg-zinc-900 px-3.5 py-2.5 text-white">
                    &ldquo;Rekomendasikan makanan pedas khas Sichuan, bedah goresan
                    Hanzi-nya, lalu beri contoh kalimat memesannya!&rdquo;
                  </div>

                  <div className="rounded-2xl rounded-tl-sm border border-stone-200 bg-stone-50/70 p-3.5">
                    <div className="mb-2 flex flex-wrap gap-1.5">
                      <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-800">
                        1. Culinary Menu
                      </span>
                      <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800">
                        2. Hanzi Stroke
                      </span>
                      <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[10px] font-medium text-indigo-800">
                        3. Translator
                      </span>
                    </div>
                    <p className="font-cjk leading-relaxed text-zinc-800">
                      <strong className="text-zinc-900">麻婆豆腐</strong>{" "}
                      <span className="text-stone-600">(Mápó Dòufu)</span> &rarr;
                      bedah karakter{" "}
                      <span className="font-semibold text-[#B91C1C]">麻</span> (11
                      goresan),{" "}
                      <span className="font-semibold text-[#B91C1C]">豆</span> (7
                      goresan),{" "}
                      <span className="font-semibold text-[#B91C1C]">腐</span> (14
                      goresan) &rarr; kalimat pesan:{" "}
                      <em>&ldquo;请给我一份麻婆豆腐，少辣。&rdquo;</em>
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Bento Grid 6 Sub-Agents */}
        <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
          <div className="mb-7 flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-[#B91C1C]">
                Arsitektur Spesialis
              </p>
              <h2 className="mt-1 text-2xl font-bold tracking-tight text-zinc-900">
                6 Sub-Agent Terintegrasi
              </h2>
            </div>
            <p className="max-w-md text-xs leading-relaxed text-stone-500">
              Supervisor Hybrid mengarahkan pertanyaan tunggal lewat aturan cepat
              (<code className="font-mono text-emerald-800">python_rule</code>)
              dan pertanyaan lintas-bidang lewat{" "}
              <code className="font-mono text-indigo-700">llm_router</code>.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {SUB_AGENTS.map((agent) => {
              const Icon = agent.icon;
              return (
                <div
                  key={agent.id}
                  className="group relative flex flex-col justify-between rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-stone-300 hover:shadow-md"
                >
                  <div>
                    <div className="mb-4 flex items-start justify-between">
                      <span
                        className={`inline-flex h-10 w-10 items-center justify-center rounded-xl border ${agent.accent}`}
                      >
                        <Icon className="h-5 w-5" />
                      </span>
                      <span className="font-cjk select-none text-2xl font-bold text-stone-200 transition group-hover:text-red-200">
                        {agent.seal}
                      </span>
                    </div>

                    <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                      {agent.domain}
                    </p>
                    <h3 className="mt-1 text-base font-bold text-zinc-900">
                      {agent.name}
                    </h3>
                    <p className="mt-2 text-xs leading-relaxed text-stone-600">
                      {agent.description}
                    </p>
                  </div>

                  <div className="mt-4 border-t border-stone-100 pt-3">
                    <span className="font-mono text-[11px] text-stone-400">
                      agent: {agent.id}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      {/* Minimalist Footer */}
      <footer className="mt-8 border-t border-stone-200/80 bg-white/70">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-6 text-xs text-stone-500 sm:flex-row sm:px-6">
          <p className="font-medium text-zinc-800">
            HanTong AI &mdash; Smart Multi-Agent Mandarin Assistant
          </p>
          <p>LangGraph StateGraph &bull; FastAPI &bull; SQLite FTS5 &bull; Next.js</p>
        </div>
      </footer>
    </div>
  );
}
