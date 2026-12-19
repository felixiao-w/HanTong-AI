"use client";

import { motion } from "framer-motion";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ShieldIcon, ShoppingBagIcon, StarIcon } from "@/components/Icons";
import {
  containsCjk,
  extractCjkOnly,
  FormattedAiText,
  InspectHanziButton,
  RelaxedNoticeBanner,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
  StudioSegmentedControl,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  adviseShoppingStudio,
  ApiError,
  type ShoppingAdviseRequest,
  type ShoppingAdviseResponse,
  type ShoppingMode,
  type ShoppingPriority,
  type ShoppingProductItem,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  CARD_SPRING,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";

interface ShoppingAdvisorTabProps {
  onUnauthorized: () => void;
  showPinyin?: boolean;
  onInspectHanzi?: (chars: string) => void;
}

const BUDGET_PRESETS = [50, 100, 150, 250, 500];

const CATEGORY_OPTIONS = [
  { value: "Elektronik", label: "Elektronik" },
  { value: "Fashion", label: "Fashion" },
  { value: "Rumah Tangga", label: "Rumah Tangga" },
  { value: "Kecantikan", label: "Kecantikan" },
  { value: "Alat Tulis", label: "Alat Tulis" },
  { value: "Olahraga", label: "Olahraga" },
  { value: "Mainan", label: "Mainan" },
  { value: "Hewan Peliharaan", label: "Hewan Peliharaan" },
  { value: "Otomotif", label: "Otomotif" },
];

const CATEGORY_RESTORE_ALIASES: Record<string, string> = {
  elektronik: "Elektronik",
  electronics: "Elektronik",
  fashion: "Fashion",
  fesyen: "Fashion",
  aksesori: "Fashion",
  accessories: "Fashion",
  "rumah tangga": "Rumah Tangga",
  home: "Rumah Tangga",
  kecantikan: "Kecantikan",
  "kecantikan & perawatan diri": "Kecantikan",
  beauty: "Kecantikan",
  "alat tulis": "Alat Tulis",
  stationery: "Alat Tulis",
  buku: "Alat Tulis",
  olahraga: "Olahraga",
  "olahraga & outdoor": "Olahraga",
  sports: "Olahraga",
  mainan: "Mainan",
  toys: "Mainan",
  "hewan peliharaan": "Hewan Peliharaan",
  "perlengkapan hewan": "Hewan Peliharaan",
  "pet supplies": "Hewan Peliharaan",
  otomotif: "Otomotif",
  "aksesori otomotif": "Otomotif",
  automotive: "Otomotif",
};

function normalizeRestoredCategory(raw?: unknown): string {
  const cleaned = typeof raw === "string" ? raw.trim() : "";
  if (!cleaned || cleaned.toLowerCase() === "all") {
    return "";
  }
  const lower = cleaned.toLowerCase();
  if (CATEGORY_RESTORE_ALIASES[lower]) {
    return CATEGORY_RESTORE_ALIASES[lower];
  }
  const exact = CATEGORY_OPTIONS.find(
    (opt) => opt.value.toLowerCase() === lower
  );
  return exact ? exact.value : "";
}

function getStockStatusMeta(raw?: string): {
  label: string;
  textClass: string;
  dotColor: string;
} | null {
  const norm = (raw || "").trim().toLowerCase();
  if (!norm) {
    return null;
  }
  if (norm === "in stock" || norm === "tersedia") {
    return {
      label: "Tersedia",
      textClass: "text-[var(--ok-text)]",
      dotColor: "var(--ok-text)",
    };
  }
  if (norm.includes("low") || norm.includes("terbatas") || norm.includes("menipis")) {
    return {
      label: "Stok Terbatas",
      textClass: "text-[var(--warn-text)]",
      dotColor: "var(--warn-text)",
    };
  }
  if (norm.includes("out of stock") || norm === "habis" || norm === "sold out") {
    return {
      label: "Stok Habis",
      textClass: "text-[var(--danger-text)]",
      dotColor: "var(--danger-text)",
    };
  }
  return {
    label: raw!.trim(),
    textClass: "text-[var(--text-secondary)]",
    dotColor: "var(--text-muted)",
  };
}

function buildTransparentNotice(result: ShoppingAdviseResponse): string | null {
  if (result.relaxed_notice && result.relaxed_notice.trim()) {
    return result.relaxed_notice;
  }
  if (result.not_in_catalog_term && result.not_in_catalog_term.trim()) {
    return `Produk "${result.not_in_catalog_term.trim()}" belum tersedia di katalog — menampilkan alternatif yang tetap sesuai batas budget ¥${result.max_budget.toLocaleString("id-ID")}.`;
  }
  return null;
}

function getAuditBadgeClasses(badge: string): {
  textClass: string;
  fill: string;
} {
  const low = badge.toLowerCase();
  if (low.includes("teruji")) {
    return {
      textClass: "text-[var(--ok-text)]",
      fill: "#10B981",
    };
  }
  if (low.includes("layak")) {
    return {
      textClass: "text-[var(--warn-text)]",
      fill: "#F59E0B",
    };
  }
  return {
    textClass: "text-[var(--danger-text)]",
    fill: "rgb(var(--mod-rgb))",
  };
}

export function ShoppingAdvisorTab({
  onUnauthorized,
  showPinyin = true,
  onInspectHanzi,
}: ShoppingAdvisorTabProps) {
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
    setCategory(normalizeRestoredCategory(req.category));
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
  const noticeText = result ? buildTransparentNotice(result) : null;

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Mode & Budget */}
      <div className="hsk-glass-liquid p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="relative z-10 space-y-5">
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

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-[var(--text-muted)]">
                Budget cepat:
              </span>
              {BUDGET_PRESETS.map((val) => {
                const active = Number(maxBudget) === val;
                return (
                  <button
                    key={val}
                    type="button"
                    data-selected={active ? "true" : undefined}
                    onClick={() => setMaxBudget(String(val))}
                    style={active ? { color: "rgb(var(--mod-rgb))" } : undefined}
                    className="hsk-clear-tile font-mono-nums inline-flex h-8 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                  >
                    ¥{val}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-2">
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
                className="studio-input hsk-clear-select font-mono-nums tabular-nums h-11 px-3.5 text-base font-bold"
              />
            </div>

            <div className="lg:col-span-3">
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
                className="studio-select hsk-clear-select h-11 w-full"
              >
                <option value="">Semua Kategori</option>
                {CATEGORY_OPTIONS.map((cat) => (
                  <option key={cat.value} value={cat.value}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-3">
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
                placeholder="earbud, termos, tas..."
                className="studio-input hsk-clear-select h-11 px-3.5 text-sm"
              />
            </div>

            <div className="lg:col-span-2">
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
                className="studio-select hsk-clear-select h-11 w-full"
              >
                <option value="safe_trusted">Teruji &amp; Aman</option>
                <option value="max_savings">Hemat Maksimal</option>
              </select>
            </div>

            <div className="sm:col-span-2 lg:col-span-2">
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
          title="Mengaudit kualitas produk & menyusun rekomendasi sesuai budget..."
        />
      )}

      {/* Hasil Rekomendasi & Alokasi Budget */}
      {result && (
        <motion.div
          variants={resultContainerVariants}
          initial="hidden"
          animate="visible"
          className={`space-y-6 transition-opacity duration-200 ${
            isLoading ? "pointer-events-none opacity-60" : "opacity-100"
          }`}
        >
          <RelaxedNoticeBanner notice={noticeText} />

          {/* Alokasi Budget */}
          <motion.div
            variants={resultUnfoldVariants}
            className="hsk-glass-liquid p-6 lg:p-7"
          >
            <div className="relative z-10">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <span className="studio-micro-label">
                    {result.mode === "budget_bundle"
                      ? "Alokasi Budget Paket"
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
            </div>
          </motion.div>

          {result.items.length === 0 ? (
            <StudioEmptyState message="Tidak ada produk yang harganya masuk dalam budget tersebut." />
          ) : (
            <motion.div
              variants={resultUnfoldVariants}
              className="hsk-glass-liquid p-6 lg:p-7"
            >
              <div className="relative z-10 space-y-5">
                <div className="flex items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
                  <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                    {result.mode === "budget_bundle"
                      ? "Isi Paket Terpilih"
                      : "Rekomendasi Produk"}
                  </h3>
                  <span className="hsk-clear-tile font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-secondary)]">
                    {result.items.length} produk
                  </span>
                </div>

                <div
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
                      key={`${item.product_id || item.name}-${idx}`}
                      item={item}
                      isWinner={result.winner?.name === item.name && idx === 0}
                      rank={idx + 1}
                      showPinyin={showPinyin}
                      onInspectHanzi={onInspectHanzi}
                    />
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {/* Perbandingan & Trade-Off */}
          <motion.div
            variants={resultUnfoldVariants}
            className="hsk-glass-liquid hsk-glass-liquid-accent p-6"
          >
            <div className="relative z-10">
              <h3 className="text-base font-semibold text-[var(--text-primary)]">
                Perbandingan &amp; Trade-Off
              </h3>
              <FormattedAiText
                text={result.ai_tradeoff_summary}
                className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]"
              />
            </div>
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
  showPinyin,
  onInspectHanzi,
}: {
  item: ShoppingProductItem;
  isWinner: boolean;
  rank: number;
  showPinyin: boolean;
  onInspectHanzi?: (chars: string) => void;
}) {
  const badgeClasses = getAuditBadgeClasses(item.audit_badge);
  const safeTrustScore = Math.max(0, Math.min(100, item.trust_score));
  const stockMeta = getStockStatusMeta(item.stock_status);

  const primaryName = (item.product_name_id || item.name || "Produk").trim();
  const zhName = (item.product_name_zh || item.product_zh || "").trim();
  const storeName = (item.store_name || item.platform || "").trim();
  const displayPrice = item.discount_price_cny ?? item.price;
  const displayOrig = item.original_price_cny ?? item.original_price;
  const displayDisc = item.discount_pct ?? item.discount_percent;
  const displayRating = item.rating_5 ?? item.rating;
  const specText = (
    item.specifications ||
    item.specs ||
    item.product_description ||
    ""
  ).trim();
  const cjkTitle = extractCjkOnly(zhName || primaryName);

  return (
    <motion.article
      variants={resultUnfoldVariants}
      tabIndex={0}
      className="hsk-clear-tile flex h-full flex-col justify-between gap-4 rounded-2xl p-5 focus-visible:outline-none lg:p-6"
    >
      <div>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <span
            style={isWinner ? { color: "rgb(var(--mod-rgb))" } : undefined}
            className={`font-mono-nums tabular-nums pt-0.5 text-xs font-bold uppercase tracking-wide ${
              isWinner ? "" : "text-[var(--text-muted)]"
            }`}
          >
            {isWinner ? `Pilihan #${rank}` : `Item #${rank}`}
          </span>

          <div className="flex flex-wrap items-center justify-end gap-1.5">
            {stockMeta && (
              <span
                className={`hsk-clear-tile inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${stockMeta.textClass}`}
              >
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: stockMeta.dotColor }}
                />
                <span>{stockMeta.label}</span>
              </span>
            )}
            <span
              className={`hsk-clear-tile inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${badgeClasses.textClass}`}
            >
              <ShieldIcon className="h-3 w-3 shrink-0" />
              <span>{item.audit_badge}</span>
            </span>
          </div>
        </div>

        <h4 className="mt-3.5 text-base font-bold leading-snug text-[var(--text-primary)] lg:text-lg">
          {primaryName}
        </h4>

        {(zhName || (showPinyin && item.pinyin)) && (
          <div className="mt-1 flex flex-wrap items-baseline gap-2">
            {zhName && (
              <span className="font-hanzi-body text-sm font-medium text-[var(--text-secondary)]">
                {zhName}
              </span>
            )}
            {showPinyin && item.pinyin && (
              <span
                style={{ color: "rgb(var(--mod-rgb))" }}
                className="font-mono-nums text-xs font-semibold"
              >
                {item.pinyin}
              </span>
            )}
          </div>
        )}

        <div className="mt-3.5 flex flex-wrap items-baseline gap-2.5">
          <span
            style={{ color: "rgb(var(--mod-rgb))" }}
            className="font-mono-nums tabular-nums text-2xl font-bold"
          >
            ¥{displayPrice.toLocaleString("id-ID")}
          </span>
          {displayOrig != null && displayOrig > displayPrice && (
            <span className="font-mono-nums tabular-nums text-sm text-[var(--text-muted)] line-through">
              ¥{displayOrig.toLocaleString("id-ID")}
            </span>
          )}
          {displayDisc != null && displayDisc > 0 && (
            <span
              style={{ color: "rgb(var(--mod-rgb))" }}
              className="hsk-clear-tile font-mono-nums tabular-nums inline-flex items-center rounded-lg px-2 py-0.5 text-xs font-semibold"
            >
              -{displayDisc}%
            </span>
          )}
        </div>

        <div className="mt-2.5 space-y-1 text-xs text-[var(--text-secondary)] sm:text-sm">
          {(item.category || item.subcategory || storeName) && (
            <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              {item.category && <span>{item.category}</span>}
              {item.subcategory && (
                <>
                  <span>&bull;</span>
                  <span>{item.subcategory}</span>
                </>
              )}
              {storeName && (
                <>
                  <span>&bull;</span>
                  <span className="font-medium text-[var(--text-primary)]">
                    {storeName}
                  </span>
                </>
              )}
            </p>
          )}

          {(displayRating != null ||
            item.review_count != null ||
            (item.sales_volume != null && item.sales_volume > 0)) && (
            <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              {displayRating != null && (
                <span className="font-mono-nums tabular-nums inline-flex items-center gap-1 font-semibold text-[var(--warn-text)]">
                  <StarIcon className="h-3.5 w-3.5" />
                  <span>{displayRating.toFixed(1)}</span>
                </span>
              )}
              {item.review_count != null && (
                <span className="font-mono-nums tabular-nums">
                  ({item.review_count.toLocaleString("id-ID")} ulasan)
                </span>
              )}
              {item.sales_volume != null && item.sales_volume > 0 && (
                <span className="font-mono-nums tabular-nums text-[var(--text-muted)]">
                  &middot; {item.sales_volume.toLocaleString("id-ID")} terjual
                </span>
              )}
            </p>
          )}
        </div>

        {/* Evaluasi Kualitas */}
        <div className="hsk-clear-tile mt-4 space-y-2 rounded-xl p-3.5 text-sm">
          <div className="flex items-center justify-between font-semibold">
            <span className="text-[var(--text-primary)]">
              Evaluasi Kualitas
            </span>
            <span className="font-mono-nums tabular-nums text-[var(--text-primary)]">
              {safeTrustScore}/100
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
          <p className="text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
            {item.audit_reason}
          </p>
        </div>

        {specText && (
          <p
            title={specText}
            className="mt-3.5 line-clamp-2 text-xs leading-relaxed text-[var(--text-secondary)]"
          >
            {specText}
          </p>
        )}
      </div>

      {onInspectHanzi && containsCjk(cjkTitle) && (
        <div className="flex justify-end border-t border-[var(--border-soft)] pt-3">
          <InspectHanziButton
            label="Bedah Hanzi"
            compact
            onClick={() => onInspectHanzi(cjkTitle)}
          />
        </div>
      )}
    </motion.article>
  );
}
