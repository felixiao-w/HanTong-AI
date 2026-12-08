"use client";

import { FormEvent, useState } from "react";
import {
  CheckCircleIcon,
  ShieldIcon,
  ShoppingBagIcon,
  SparklesIcon,
  StarIcon,
} from "@/components/Icons";
import {
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { adviseShoppingStudio, ApiError } from "@/lib/api";
import type {
  ShoppingAdviseResponse,
  ShoppingMode,
  ShoppingPriority,
  ShoppingProductItem,
} from "@/types/api";

interface ShoppingAdvisorTabProps {
  onUnauthorized: () => void;
}

const BUDGET_PRESETS = [50, 100, 150, 250, 500];

const CATEGORY_OPTIONS = [
  "",
  "Elektronik",
  "Rumah Tangga",
  "Alat Tulis",
  "Makanan",
  "Aksesori",
  "Buku",
];

function getAuditBadgeStyle(badge: string): {
  container: string;
  pill: string;
} {
  const low = badge.toLowerCase();
  if (low.includes("teruji")) {
    return {
      container: "border-emerald-200 bg-emerald-50/40",
      pill: "border-emerald-300 bg-emerald-100 text-emerald-900",
    };
  }
  if (low.includes("layak")) {
    return {
      container: "border-amber-200 bg-amber-50/40",
      pill: "border-amber-300 bg-amber-100 text-amber-950",
    };
  }
  return {
    container: "border-red-200 bg-red-50/40",
    pill: "border-red-300 bg-red-100 text-[#B91C1C]",
  };
}

export function ShoppingAdvisorTab({ onUnauthorized }: ShoppingAdvisorTabProps) {
  const [mode, setMode] = useState<ShoppingMode>("budget_bundle");
  const [category, setCategory] = useState<string>("");
  const [keyword, setKeyword] = useState<string>("");
  const [maxBudget, setMaxBudget] = useState<string>("150");
  const [priority, setPriority] = useState<ShoppingPriority>("safe_trusted");

  const [result, setResult] = useState<ShoppingAdviseResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  async function runAdvise() {
    const parsedBudget = Number(maxBudget);
    if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
      setErrorMsg("Masukkan total budget maksimal lebih besar dari 0.");
      return;
    }

    setErrorMsg("");
    setIsLoading(true);
    try {
      const res = await adviseShoppingStudio({
        mode,
        category: category.trim() || null,
        keyword: keyword.trim() || null,
        max_budget: parsedBudget,
        priority,
      });
      setResult(res);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          onUnauthorized();
          return;
        }
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Gagal menganalisis produk dan budget belanja.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runAdvise();
  }

  const budgetUsedPercent =
    result && result.max_budget > 0
      ? Math.min(100, Math.round((result.bundle_total / result.max_budget) * 100))
      : 0;

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="border-b border-stone-100 pb-4">
          <h2 className="text-lg font-bold tracking-tight text-zinc-900">
            Budget Bundler &amp; Anti-Trap Deal Auditor
          </h2>
          <p className="mt-0.5 text-xs text-stone-500">
            Audit kualitas produk secara deterministik (rating, jumlah ulasan, dan kewajaran diskon) lalu rakit kombinasi terbaik di bawah budget Anda.
          </p>
        </div>

        {/* Mode & Prioritas */}
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              1. Mode Keputusan Belanja
            </label>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setMode("single_best")}
                className={`rounded-xl border p-3 text-left transition ${
                  mode === "single_best"
                    ? "border-[#B91C1C] bg-red-50/80 text-zinc-900 shadow-sm"
                    : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                }`}
              >
                <p className="text-xs font-bold">Cari 1 Produk Terbaik</p>
                <p className="mt-0.5 text-[11px] text-stone-500">
                  1 pemenang + 2 pembanding
                </p>
              </button>

              <button
                type="button"
                onClick={() => setMode("budget_bundle")}
                className={`rounded-xl border p-3 text-left transition ${
                  mode === "budget_bundle"
                    ? "border-[#B91C1C] bg-red-50/80 text-zinc-900 shadow-sm"
                    : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                }`}
              >
                <p className="text-xs font-bold">Rakit Paket di Bawah Budget</p>
                <p className="mt-0.5 text-[11px] text-stone-500">
                  Bundling optimal 2–3 produk
                </p>
              </button>
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              2. Prioritas Audit
            </label>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setPriority("safe_trusted")}
                className={`rounded-xl border p-3 text-left transition ${
                  priority === "safe_trusted"
                    ? "border-emerald-500 bg-emerald-50/80 text-emerald-950 shadow-sm"
                    : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                }`}
              >
                <p className="text-xs font-bold">Paling Aman &amp; Teruji</p>
                <p className="mt-0.5 text-[11px] opacity-75">
                  Skor kepercayaan &amp; rating tertinggi
                </p>
              </button>

              <button
                type="button"
                onClick={() => setPriority("max_savings")}
                className={`rounded-xl border p-3 text-left transition ${
                  priority === "max_savings"
                    ? "border-amber-500 bg-amber-50/80 text-amber-950 shadow-sm"
                    : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                }`}
              >
                <p className="text-xs font-bold">Hemat Maksimal</p>
                <p className="mt-0.5 text-[11px] opacity-75">
                  Harga ekonomis &amp; diskon wajar
                </p>
              </button>
            </div>
          </div>
        </div>

        {/* Budget, Kategori, Keyword */}
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label
              htmlFor="shopping-budget"
              className="mb-1 block text-xs font-semibold text-zinc-800"
            >
              Total Budget Maksimal (CNY / Unit)
            </label>
            <input
              id="shopping-budget"
              type="number"
              min={1}
              step="any"
              required
              value={maxBudget}
              onChange={(e) => setMaxBudget(e.target.value)}
              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm font-bold text-zinc-900 outline-none focus:border-[#B91C1C]"
            />
            <div className="mt-1.5 flex flex-wrap gap-1">
              {BUDGET_PRESETS.map((val) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setMaxBudget(String(val))}
                  className="rounded-md border border-stone-200 bg-stone-50 px-2 py-0.5 text-[10px] font-semibold text-stone-700 hover:bg-white"
                >
                  &le; {val}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label
              htmlFor="shopping-category"
              className="mb-1 block text-xs font-semibold text-zinc-800"
            >
              Kategori Barang (Opsional)
            </label>
            <select
              id="shopping-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            >
              <option value="">Semua Kategori</option>
              {CATEGORY_OPTIONS.filter(Boolean).map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="shopping-keyword"
              className="mb-1 block text-xs font-semibold text-zinc-800"
            >
              Kata Kunci (Opsional)
            </label>
            <input
              id="shopping-keyword"
              type="text"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="Misal: wireless, termos, teh"
              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            />
          </div>
        </div>

        <div className="flex justify-end pt-1">
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
          >
            <ShoppingBagIcon className="h-4 w-4" />
            <span>
              {isLoading
                ? "Mengaudit Produk..."
                : mode === "budget_bundle"
                ? "Audit & Rakit Paket"
                : "Audit & Cari Pemenang"}
            </span>
          </button>
        </div>
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && (
        <StudioLoadingCard title="Menjalankan Anti-Trap Audit & optimasi budget..." />
      )}

      {!isLoading && result && (
        <div className="space-y-5">
          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Bar Ringkasan Total Harga Paket vs Sisa Budget */}
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                  {result.mode === "budget_bundle"
                    ? "Total Harga Paket vs Sisa Budget"
                    : "Harga Produk Terpilih vs Budget"}
                </p>
                <div className="mt-1 flex flex-wrap items-baseline gap-3">
                  <span className="text-2xl font-extrabold text-zinc-900">
                    ¥{result.bundle_total.toLocaleString("id-ID")}
                  </span>
                  <span className="text-xs text-stone-500">
                    dari batas maksimal ¥{result.max_budget.toLocaleString("id-ID")}
                  </span>
                </div>
              </div>

              <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-right">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                  Sisa Budget Aman
                </p>
                <p className="text-base font-extrabold text-emerald-900">
                  ¥{result.remaining_budget.toLocaleString("id-ID")}
                </p>
              </div>
            </div>

            <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-stone-100">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                style={{ width: `${budgetUsedPercent}%` }}
              />
            </div>
          </div>

          {/* Matriks Perbandingan Trade-Off AI */}
          <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 shadow-sm">
            <div className="flex items-start gap-2.5">
              <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#B91C1C]" />
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-zinc-900">
                  Matriks Perbandingan Trade-Off AI
                </p>
                <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-zinc-800">
                  {result.ai_tradeoff_summary}
                </p>
              </div>
            </div>
          </div>

          {/* Daftar Kartu Produk + Badge Audit Risiko (Tanpa kuis & tanpa Pinyin) */}
          {result.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center text-xs text-stone-500">
              Tidak ada produk yang harganya masuk dalam budget tersebut.
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              {result.items.map((item, idx) => (
                <ProductAuditCard
                  key={`${item.name}-${idx}`}
                  item={item}
                  isWinner={result.winner?.name === item.name && idx === 0}
                  rank={idx + 1}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ProductAuditCard({
  item,
  isWinner,
  rank,
}: {
  item: ShoppingProductItem;
  isWinner: boolean;
  rank: number;
}) {
  const style = getAuditBadgeStyle(item.audit_badge);

  return (
    <article
      className={`flex flex-col justify-between rounded-2xl border bg-white p-5 shadow-sm ${
        isWinner ? "ring-2 ring-[#B91C1C]/25 border-[#B91C1C]/40" : "border-stone-200"
      }`}
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="rounded-lg bg-zinc-900 px-2.5 py-0.5 text-[11px] font-bold text-white">
            {isWinner ? `Pemenang #${rank}` : `Item #${rank}`}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px] font-bold ${style.pill}`}
          >
            <ShieldIcon className="h-3 w-3" />
            <span>{item.audit_badge}</span>
          </span>
        </div>

        <h3 className="mt-3 text-sm font-bold leading-snug text-zinc-900">
          {item.name}
        </h3>
        {item.product_zh && (
          <p className="font-cjk mt-0.5 text-xs text-stone-500">
            {item.product_zh}
          </p>
        )}

        <div className="mt-3 flex flex-wrap items-baseline gap-2">
          <span className="text-xl font-extrabold text-[#B91C1C]">
            ¥{item.price.toLocaleString("id-ID")}
          </span>
          {item.original_price !== null && item.original_price > item.price && (
            <span className="text-xs text-stone-400 line-through">
              ¥{item.original_price.toLocaleString("id-ID")}
            </span>
          )}
          {item.discount_percent !== null && (
            <span className="rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-bold text-[#B91C1C]">
              -{item.discount_percent}%
            </span>
          )}
        </div>

        <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-stone-600">
          {item.category && (
            <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium">
              {item.category}
            </span>
          )}
          {item.platform && (
            <span className="rounded-md bg-stone-100 px-2 py-0.5 font-medium">
              {item.platform}
            </span>
          )}
          {item.rating !== null && (
            <span className="inline-flex items-center gap-1 font-semibold text-amber-800">
              <StarIcon className="h-3.5 w-3.5 text-amber-500" />
              <span>{item.rating.toFixed(1)}</span>
            </span>
          )}
          {item.review_count !== null && (
            <span>({item.review_count.toLocaleString("id-ID")} ulasan)</span>
          )}
        </div>

        {/* Blok Skor & Alasan Audit */}
        <div className={`mt-3 rounded-xl border p-3 text-xs ${style.container}`}>
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1 font-bold text-zinc-900">
              <CheckCircleIcon className="h-3.5 w-3.5" />
              <span>Trust Score</span>
            </span>
            <span className="font-mono text-xs font-extrabold text-zinc-900">
              {item.trust_score}/100
            </span>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-stone-700">
            {item.audit_reason}
          </p>
        </div>

        {item.specs && (
          <p className="mt-3 text-[11px] leading-relaxed text-stone-500">
            {item.specs}
          </p>
        )}
      </div>
    </article>
  );
}
