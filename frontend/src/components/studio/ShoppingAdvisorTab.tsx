"use client";

import { motion } from "framer-motion";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ShieldIcon, ShoppingBagIcon, StarIcon } from "@/components/Icons";
import {
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import { adviseShoppingStudio, ApiError } from "@/lib/api";
import {
  CARD_SPRING,
  PILL_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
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
  "Elektronik",
  "Rumah Tangga",
  "Alat Tulis",
  "Makanan",
  "Aksesori",
  "Buku",
];

function getAuditBadgeClasses(badge: string): {
  pill: string;
  bar: string;
} {
  const low = badge.toLowerCase();
  if (low.includes("teruji")) {
    return {
      pill: "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]",
      bar: "bg-[var(--ok-bg)]",
    };
  }
  if (low.includes("layak")) {
    return {
      pill: "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-text)]",
      bar: "bg-[var(--warn-bg)]",
    };
  }
  return {
    pill: "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]",
    bar: "bg-[var(--danger-bg)]",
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
  const [justSucceeded, setJustSucceeded] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const successTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        window.clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  async function runAdvise() {
    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);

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
      setJustSucceeded(true);
      successTimerRef.current = window.setTimeout(() => {
        setJustSucceeded(false);
        successTimerRef.current = null;
      }, 1200);
    } catch (err) {
      setJustSucceeded(false);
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
      {/* Budget Command Strip ala Rtings dengan Spring Slider */}
      <div>
        <SpotlightCard variant="elevated" className="p-6 lg:p-7">
          <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
          <div className="studio-segmented">
            {(
              [
                { id: "single_best", label: "1 Terbaik" },
                { id: "budget_bundle", label: "Paket Budget" },
              ] as { id: ShoppingMode; label: string }[]
            ).map((tab) => {
              const active = mode === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setMode(tab.id)}
                  className={`relative h-10 rounded-xl px-4 text-sm font-semibold transition-colors ${
                    active
                      ? "text-[var(--text-primary)]"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {active && (
                    <motion.div
                      layoutId="shopping-mode-pill"
                      transition={PILL_SPRING}
                      className="pointer-events-none absolute inset-0 rounded-xl bg-[var(--bg-canvas)] shadow-sm ring-1 ring-[var(--border-soft)]"
                    />
                  )}
                  <span className="relative z-10">{tab.label}</span>
                </button>
              );
            })}
          </div>

          <p className="text-sm text-[var(--text-muted)]">
            Budget cepat:{" "}
            {BUDGET_PRESETS.map((val, idx) => (
              <span key={val}>
                <button
                  type="button"
                  onClick={() => setMaxBudget(String(val))}
                  className={`font-mono-nums transition-colors hover:text-[var(--accent)] ${
                    maxBudget === String(val)
                      ? "font-bold text-[var(--accent)] underline underline-offset-4"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  &le;{val}
                </button>
                {idx < BUDGET_PRESETS.length - 1 && (
                  <span className="mx-2 text-[var(--text-muted)]">&middot;</span>
                )}
              </span>
            ))}
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-12">
          <div className="sm:col-span-2">
            <label
              htmlFor="shopping-budget"
              className="studio-micro-label mb-1.5 block"
            >
              Budget Maks
            </label>
            <input
              id="shopping-budget"
              type="number"
              min={1}
              step="any"
              required
              value={maxBudget}
              onChange={(e) => setMaxBudget(e.target.value)}
              className="studio-input font-mono-nums h-12 px-3.5 text-base font-bold"
            />
          </div>

          <div className="sm:col-span-3">
            <label
              htmlFor="shopping-category"
              className="studio-micro-label mb-1.5 block"
            >
              Kategori
            </label>
            <select
              id="shopping-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="studio-select h-12 w-full"
            >
              <option value="">Semua Kategori</option>
              {CATEGORY_OPTIONS.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div className="sm:col-span-2">
            <label
              htmlFor="shopping-keyword"
              className="studio-micro-label mb-1.5 block"
            >
              Kata Kunci
            </label>
            <input
              id="shopping-keyword"
              type="text"
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="wireless, termos, teh..."
              className="studio-input h-12 px-3.5 text-sm"
            />
          </div>

          <div className="sm:col-span-2">
            <label
              htmlFor="shopping-priority"
              className="studio-micro-label mb-1.5 block"
            >
              Prioritas
            </label>
            <select
              id="shopping-priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value as ShoppingPriority)}
              className="studio-select h-12 w-full"
            >
              <option value="safe_trusted">Teruji &amp; Aman</option>
              <option value="max_savings">Hemat Maksimal</option>
            </select>
          </div>

          <div className="flex items-end sm:col-span-3">
            <StatefulActionButton
              type="submit"
              variant="primary"
              size="lg"
              fullWidth
              isLoading={isLoading}
              isSuccess={justSucceeded}
              loadingText="Mengaudit..."
              successText="Selesai"
              icon={<ShoppingBagIcon className="h-4 w-4" />}
            >
              Audit
            </StatefulActionButton>
          </div>
        </div>
          </form>
        </SpotlightCard>
      </div>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard
          variant="grid-3"
          title="Memeriksa kualitas produk & menyesuaikan anggaran..."
        />
      )}

      {/* Hasil Audit & Bundle (Nol Kuis, Nol Pinyin) */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Bar Alokasi Budget */}
          <motion.div variants={resultUnfoldVariants}>
            <SpotlightCard variant="elevated" className="p-6 lg:p-7">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <span className="studio-micro-label">
                  {result.mode === "budget_bundle"
                    ? "Alokasi Budget Paket"
                    : "Alokasi Budget Pilihan Terbaik"}
                </span>
                <div className="mt-1.5 flex flex-wrap items-baseline gap-3">
                  <span className="font-mono-nums text-3xl font-bold text-[var(--text-primary)]">
                    ¥{result.bundle_total.toLocaleString("id-ID")}
                  </span>
                  <span className="font-mono-nums text-sm text-[var(--text-muted)]">
                    dari batas ¥{result.max_budget.toLocaleString("id-ID")} (
                    {budgetUsedPercent}%)
                  </span>
                </div>
              </div>

              <div className="text-right">
                <span className="studio-micro-label text-[var(--ok-text)]">
                  Sisa Budget
                </span>
                <p className="font-mono-nums mt-1 text-xl font-bold text-[var(--ok-text)]">
                  ¥{result.remaining_budget.toLocaleString("id-ID")}
                </p>
              </div>
            </div>

            <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${budgetUsedPercent}%` }}
                transition={CARD_SPRING}
                className="h-full rounded-full bg-emerald-500"
              />
            </div>
            </SpotlightCard>
          </motion.div>

          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
              {result.mode === "budget_bundle" ? (
                <>
                  Paket Rekomendasi (
                  <span className="font-mono-nums">{result.items.length}</span>{" "}
                  Produk)
                </>
              ) : (
                "Pemenang & Pembanding"
              )}
            </h3>
          </div>

          {result.items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-canvas)] p-10 text-center text-sm text-[var(--text-muted)]">
              Tidak ada produk yang harganya masuk dalam budget tersebut.
            </div>
          ) : (
            <motion.div
              variants={resultContainerVariants}
              className={`grid gap-px overflow-hidden rounded-2xl border border-[var(--border-soft)] bg-[var(--border-soft)] ${
                result.items.length === 1
                  ? "md:grid-cols-1"
                  : result.items.length === 2
                  ? "md:grid-cols-2"
                  : "md:grid-cols-3"
              }`}
            >
              {result.items.map((item, idx) => (
                <ProductVerdictCard
                  key={`${item.name}-${idx}`}
                  item={item}
                  isWinner={result.winner?.name === item.name && idx === 0}
                  rank={idx + 1}
                />
              ))}
            </motion.div>
          )}

          {/* Perbandingan Pilihan */}
          <motion.div variants={resultUnfoldVariants}>
            <SpotlightCard variant="inset" className="p-6 lg:p-7">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                Perbandingan Pilihan
              </h3>
              <p className="mt-2.5 whitespace-pre-line text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]">
                {result.ai_tradeoff_summary}
              </p>
            </SpotlightCard>
          </motion.div>
        </motion.div>
      )}
    </div>
  );
}

function ProductVerdictCard({
  item,
  isWinner,
  rank,
}: {
  item: ShoppingProductItem;
  isWinner: boolean;
  rank: number;
}) {
  const badgeClasses = getAuditBadgeClasses(item.audit_badge);

  return (
    <div className="bg-[var(--bg-canvas)]">
      <motion.div variants={resultUnfoldVariants} className="h-full">
        <SpotlightCard
          as="article"
          variant="flush"
          className={`flex h-full flex-col justify-between p-6 transition-colors hover:bg-[var(--bg-subtle)]/30 lg:p-7 ${
            isWinner
              ? "border-t-2 border-t-[var(--accent)] bg-[var(--accent-soft)]/[0.14]"
              : ""
          }`}
        >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono-nums text-xs font-bold text-[var(--text-muted)]">
            {isWinner ? `PILIHAN #${rank}` : `ITEM #${rank}`}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-0.5 text-xs font-semibold ${badgeClasses.pill}`}
          >
            <ShieldIcon className="h-3.5 w-3.5" />
            <span>{item.audit_badge}</span>
          </span>
        </div>

        <h4 className="mt-3.5 text-base font-bold leading-snug text-[var(--text-primary)] lg:text-lg">
          {item.name}
        </h4>
        {item.product_zh && (
          <p className="font-hanzi-body mt-1 text-sm text-[var(--text-muted)]">
            {item.product_zh}
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-baseline gap-2.5">
          <span className="font-mono-nums text-2xl font-bold text-[var(--accent)]">
            ¥{item.price.toLocaleString("id-ID")}
          </span>
          {item.original_price !== null && item.original_price > item.price && (
            <span className="font-mono-nums text-sm text-[var(--text-muted)] line-through">
              ¥{item.original_price.toLocaleString("id-ID")}
            </span>
          )}
          {item.discount_percent !== null && (
            <span className="font-mono-nums text-xs font-semibold text-[var(--accent)]">
              -{item.discount_percent}%
            </span>
          )}
        </div>

        <p className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-[var(--text-secondary)]">
          {item.category && <span>{item.category}</span>}
          {item.platform && (
            <>
              <span>&bull;</span>
              <span>{item.platform}</span>
            </>
          )}
          {item.rating !== null && (
            <>
              <span>&bull;</span>
              <span className="font-mono-nums inline-flex items-center gap-1 font-semibold text-[var(--warn-text)]">
                <StarIcon className="h-3.5 w-3.5" />
                {item.rating.toFixed(1)}
              </span>
            </>
          )}
          {item.review_count !== null && (
            <span className="font-mono-nums">
              ({item.review_count.toLocaleString("id-ID")} ulasan)
            </span>
          )}
        </p>

        {/* Audit Trust Score Bar (Tonal Inset bebas nested border) */}
        <div className={`mt-4 rounded-xl p-4 text-sm ${badgeClasses.bar}`}>
          <div className="flex items-center justify-between font-semibold">
            <span className="text-[var(--text-primary)]">Trust Audit</span>
            <span className="font-mono-nums text-[var(--text-primary)]">
              {item.trust_score}/100
            </span>
          </div>
          <p className="mt-1.5 text-sm leading-relaxed text-[var(--text-secondary)]">
            {item.audit_reason}
          </p>
        </div>

        {item.specs && (
          <p className="mt-3.5 text-sm leading-relaxed text-[var(--text-muted)]">
            {item.specs}
          </p>
        )}
      </div>
        </SpotlightCard>
      </motion.div>
    </div>
  );
}
