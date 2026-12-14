"use client";

import { motion } from "framer-motion";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ShieldIcon, ShoppingBagIcon, StarIcon } from "@/components/Icons";
import {
  RelaxedNoticeBanner,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioPresetStrip,
  StudioSegmentedControl,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  adviseShoppingStudio,
  ApiError,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  CARD_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type {
  ShoppingAdviseRequest,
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
  fill: string;
} {
  const low = badge.toLowerCase();
  if (low.includes("teruji")) {
    return {
      pill: "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]",
      fill: "#10B981",
    };
  }
  if (low.includes("layak")) {
    return {
      pill: "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-text)]",
      fill: "#F59E0B",
    };
  }
  return {
    pill: "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]",
    fill: "rgb(var(--mod-rgb))",
  };
}

export function ShoppingAdvisorTab({ onUnauthorized }: ShoppingAdvisorTabProps) {
  const [mode, setMode] = useState<ShoppingMode>("budget_bundle");
  const [category, setCategory] = useState<string>("");
  const [keyword, setKeyword] = useState<string>("");
  const [maxBudget, setMaxBudget] = useState<string>("150");
  const [priority, setPriority] = useState<ShoppingPriority>("safe_trusted");

  const [result, setResult] = useState<ShoppingAdviseResponse | null>(null);
  const [historyRefreshKey, setHistoryRefreshKey] = useState<number>(0);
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
      setHistoryRefreshKey((k) => k + 1);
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

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<
      ShoppingAdviseRequest,
      ShoppingAdviseResponse
    >
  ) {
    const req = detail.request || {};
    if (req.mode === "single_best" || req.mode === "budget_bundle") {
      setMode(req.mode);
    }
    setMaxBudget(
      req.max_budget != null && Number.isFinite(Number(req.max_budget))
        ? String(req.max_budget)
        : "150"
    );
    setCategory(typeof req.category === "string" ? req.category : "");
    setKeyword(typeof req.keyword === "string" ? req.keyword : "");
    if (req.priority === "safe_trusted" || req.priority === "max_savings") {
      setPriority(req.priority);
    }
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  const budgetUsedPercent =
    result && result.max_budget > 0
      ? Math.min(100, Math.round((result.bundle_total / result.max_budget) * 100))
      : 0;

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Mode & Budget */}
      <div className="studio-sheet p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
            <StudioSegmentedControl
              ariaLabel="Mode Belanja"
              layoutId="shopping-mode-pill"
              value={mode}
              onChange={setMode}
              options={[
                { value: "single_best", label: "1 Terbaik" },
                { value: "budget_bundle", label: "Paket Budget" },
              ]}
            />

            <StudioPresetStrip
              label="Budget cepat"
              activeValue={maxBudget}
              className="font-mono-nums"
              items={BUDGET_PRESETS.map((val) => ({
                label: `≤${val}`,
                value: String(val),
                onClick: () => setMaxBudget(String(val)),
              }))}
            />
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
                className="studio-input font-mono-nums tabular-nums h-11 px-3.5 text-base font-bold"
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
                className="studio-select h-11 w-full"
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
                className="studio-input h-11 px-3.5 text-sm"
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
                onChange={(e) =>
                  setPriority(e.target.value as ShoppingPriority)
                }
                className="studio-select h-11 w-full"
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
      </div>

      <StudioHistoryBar<ShoppingAdviseRequest, ShoppingAdviseResponse>
        module="shopping"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard
          variant="grid-3"
          title="Mengaudit kualitas produk & menyusun pilihan sesuai budget..."
        />
      )}

      {/* Hasil Audit & Paket Budget */}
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

          {/* Budget Allocation Ribbon */}
          <motion.div
            variants={resultUnfoldVariants}
            className="studio-glass-accent-ribbon p-6 lg:p-7"
          >
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <span className="studio-micro-label">
                  {result.mode === "budget_bundle"
                    ? "Total Harga Paket"
                    : "Alokasi Budget Pilihan Terbaik"}
                </span>
                <div className="mt-1.5 flex flex-wrap items-baseline gap-3">
                  <span className="font-mono-nums tabular-nums text-3xl font-bold text-[var(--text-primary)]">
                    ¥{result.bundle_total.toLocaleString("id-ID")}
                  </span>
                  <span className="font-mono-nums tabular-nums text-sm text-[var(--text-secondary)]">
                    dari batas ¥{result.max_budget.toLocaleString("id-ID")} (
                    {budgetUsedPercent}%)
                  </span>
                </div>
              </div>

              <div className="text-right">
                <span className="studio-micro-label text-[var(--ok-text)]">
                  Sisa Budget
                </span>
                <p className="font-mono-nums tabular-nums mt-1 text-2xl font-bold text-[var(--ok-text)]">
                  ¥{result.remaining_budget.toLocaleString("id-ID")}
                </p>
              </div>
            </div>

            <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-[var(--border-soft)]">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${budgetUsedPercent}%` }}
                transition={CARD_SPRING}
                style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                className="h-full rounded-full"
              />
            </div>
          </motion.div>

          <div className="flex items-center justify-between gap-3">
            <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
              {result.mode === "budget_bundle"
                ? "Isi Paket Terpilih"
                : "Rekomendasi Produk"}
            </h3>
            {result.items.length > 0 && (
              <span className="font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2.5 text-xs font-semibold text-[var(--text-secondary)]">
                {result.items.length} produk
              </span>
            )}
          </div>

          {result.items.length === 0 ? (
            <StudioEmptyState message="Tidak ada produk yang harganya masuk dalam budget tersebut." />
          ) : (
            <motion.div
              variants={resultContainerVariants}
              className={`grid gap-4 ${
                result.items.length === 1
                  ? "md:grid-cols-1"
                  : result.items.length === 2
                  ? "md:grid-cols-2"
                  : "md:grid-cols-2 lg:grid-cols-3"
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

          {/* Perbandingan & Trade-Off */}
          <motion.div
            variants={resultUnfoldVariants}
            className="studio-pastel-card p-6"
          >
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              Perbandingan &amp; Trade-Off
            </h3>
            <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-[var(--text-secondary)] lg:text-[15px]">
              {result.ai_tradeoff_summary}
            </p>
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
  const safeTrustScore = Math.max(0, Math.min(100, item.trust_score));

  return (
    <motion.article
      variants={resultUnfoldVariants}
      tabIndex={0}
      className="studio-interactive-card flex h-full flex-col justify-between p-6 focus-visible:outline-none"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            style={isWinner ? { color: "rgb(var(--mod-rgb))" } : undefined}
            className={`font-mono-nums tabular-nums text-xs font-bold uppercase tracking-wide ${
              isWinner ? "" : "text-[var(--text-muted)]"
            }`}
          >
            {isWinner ? `Pilihan #${rank}` : `Item #${rank}`}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeClasses.pill}`}
          >
            <ShieldIcon className="h-3.5 w-3.5 shrink-0" />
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
          <span
            style={{ color: "rgb(var(--mod-rgb))" }}
            className="font-mono-nums tabular-nums text-2xl font-bold"
          >
            ¥{item.price.toLocaleString("id-ID")}
          </span>
          {item.original_price !== null && item.original_price > item.price && (
            <span className="font-mono-nums tabular-nums text-sm text-[var(--text-muted)] line-through">
              ¥{item.original_price.toLocaleString("id-ID")}
            </span>
          )}
          {item.discount_percent !== null && (
            <span
              style={{ color: "rgb(var(--mod-rgb))" }}
              className="font-mono-nums tabular-nums text-xs font-semibold"
            >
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
              <span className="font-mono-nums tabular-nums inline-flex items-center gap-1 font-semibold text-[var(--warn-text)]">
                <StarIcon className="h-3.5 w-3.5" />
                {item.rating.toFixed(1)}
              </span>
            </>
          )}
          {item.review_count !== null && (
            <span className="font-mono-nums tabular-nums">
              ({item.review_count.toLocaleString("id-ID")} ulasan)
            </span>
          )}
        </p>

        {/* Audit Kepercayaan */}
        <div className="mt-4 space-y-2 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-subtle)] p-4 text-sm">
          <div className="flex items-center justify-between font-semibold">
            <span className="text-[var(--text-primary)]">
              Audit Kepercayaan
            </span>
            <span className="font-mono-nums tabular-nums text-[var(--text-primary)]">
              {item.trust_score}/100
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--border-soft)]">
            <div
              className="h-full rounded-full"
              style={{
                width: `${safeTrustScore}%`,
                backgroundColor: badgeClasses.fill,
              }}
            />
          </div>
          <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
            {item.audit_reason}
          </p>
        </div>

        {item.specs && (
          <p className="mt-3.5 text-sm leading-relaxed text-[var(--text-muted)]">
            {item.specs}
          </p>
        )}
      </div>
    </motion.article>
  );
}
