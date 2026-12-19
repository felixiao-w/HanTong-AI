"use client";

import { motion } from "framer-motion";
import { Check, Clock } from "lucide-react";
import { FormEvent, useEffect, useRef, useState } from "react";
import { AlertTriangleIcon, ShieldIcon, UtensilsIcon } from "@/components/Icons";
import {
  containsCjk,
  FormattedAiText,
  InspectHanziButton,
  RelaxedNoticeBanner,
  StudioEmptyState,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  decideCulinaryStudio,
  type CulinaryDecideRequest,
  type CulinaryDecideResponse,
  type CulinaryDishItem,
  type CulinaryRestriction,
  type CulinarySituation,
  type CulinaryTaste,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";

interface CulinaryDeciderTabProps {
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
  showPinyin?: boolean;
}

const SITUATION_OPTIONS: { value: CulinarySituation; label: string }[] = [
  { value: "bingung_pilihkan", label: "Situasi: Bebas / Pilihkan" },
  { value: "makan_cepat", label: "Makan Cepat" },
  { value: "rombongan", label: "Bareng Rombongan" },
];

const TASTE_OPTIONS: { value: CulinaryTaste; label: string }[] = [
  { value: "any", label: "Rasa: Bebas" },
  { value: "pedas", label: "Pedas" },
  { value: "gurih", label: "Gurih" },
  { value: "manis", label: "Manis" },
  { value: "asam", label: "Asam" },
  { value: "berkuah", label: "Berkuah" },
];

const RESTRICTION_OPTIONS: { value: CulinaryRestriction; label: string }[] = [
  { value: "no_pork", label: "Tanpa Babi" },
  { value: "no_alcohol", label: "Tanpa Alkohol (料酒)" },
  { value: "no_seafood", label: "Tanpa Seafood" },
  { value: "not_spicy", label: "Tidak Pedas" },
  { value: "vegetarian", label: "Vegetarian" },
];

const VALID_RESTRICTIONS = new Set<CulinaryRestriction>(
  RESTRICTION_OPTIONS.map((opt) => opt.value)
);

const RESTRICTION_LABEL_MAP: Record<CulinaryRestriction, string> = {
  no_pork: "Tanpa Babi",
  no_alcohol: "Tanpa Alkohol (料酒)",
  no_seafood: "Tanpa Seafood",
  not_spicy: "Tidak Pedas",
  vegetarian: "Vegetarian",
};

function normalizeRestoredRestrictions(raw: unknown): CulinaryRestriction[] {
  if (!Array.isArray(raw)) {
    return [];
  }
  const seen = new Set<CulinaryRestriction>();
  const out: CulinaryRestriction[] = [];
  for (const entry of raw) {
    const norm = (typeof entry === "string" ? entry : "")
      .trim()
      .toLowerCase() as CulinaryRestriction;
    if (VALID_RESTRICTIONS.has(norm) && !seen.has(norm)) {
      seen.add(norm);
      out.push(norm);
    }
  }
  return out;
}

function formatSafetyNote(raw?: string): string {
  if (!raw) {
    return "";
  }
  return raw.replace(
    /\b(no_pork|no_alcohol|no_seafood|not_spicy|vegetarian)\b/g,
    (match) => RESTRICTION_LABEL_MAP[match as CulinaryRestriction] ?? match
  );
}

function splitPipeItems(raw?: string, maxItems = 3): string[] {
  if (!raw) {
    return [];
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.split("|")) {
    const trimmed = part.trim();
    if (!trimmed) {
      continue;
    }
    const key = trimmed.toLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    out.push(trimmed);
    if (out.length >= maxItems) {
      break;
    }
  }
  return out;
}

function formatCookingMethod(method?: string): string {
  const trimmed = (method || "").trim();
  if (!trimmed) {
    return "";
  }
  return trimmed.charAt(0).toUpperCase() + trimmed.slice(1);
}

function getHalalTone(dish: CulinaryDishItem): "ok" | "warn" | "danger" {
  const noteLow = (dish.halal_note || "").toLowerCase();
  if (
    dish.contains_pork === true ||
    noteLow.includes("mengandung babi") ||
    noteLow.includes("non-halal")
  ) {
    return "danger";
  }
  if (
    dish.contains_alcohol === true ||
    noteLow.includes("alkohol") ||
    noteLow.includes("arak") ||
    noteLow.includes("料酒")
  ) {
    return "warn";
  }
  return "ok";
}

function getHalalBadgeStyle(tone: "ok" | "warn" | "danger"): {
  label: string;
  dotColor: string;
} {
  if (tone === "danger") {
    return {
      label: "Non-Halal (Babi)",
      dotColor: "var(--danger-text)",
    };
  }
  if (tone === "warn") {
    return {
      label: "Ada Arak Masak (料酒)",
      dotColor: "var(--warn-text)",
    };
  }
  return {
    label: "Bebas Babi & Alkohol",
    dotColor: "var(--ok-text)",
  };
}

export function CulinaryDeciderTab({
  onInspectHanzi,
  onUnauthorized,
  showPinyin = true,
}: CulinaryDeciderTabProps) {
  const [situation, setSituation] =
    useState<CulinarySituation>("bingung_pilihkan");
  const [taste, setTaste] = useState<CulinaryTaste>("any");
  const [mainIngredient, setMainIngredient] = useState<string>("");
  const [restrictions, setRestrictions] = useState<CulinaryRestriction[]>([
    "no_pork",
  ]);

  const [result, setResult] = useState<CulinaryDecideResponse | null>(null);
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

  function toggleRestriction(val: CulinaryRestriction) {
    setRestrictions((prev) =>
      prev.includes(val) ? prev.filter((item) => item !== val) : [...prev, val]
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (successTimerRef.current !== null) {
      window.clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }
    setJustSucceeded(false);
    setErrorMsg("");
    setIsLoading(true);
    try {
      const res = await decideCulinaryStudio({
        situation,
        taste,
        restrictions,
        main_ingredient: mainIngredient.trim() || null,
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
        setErrorMsg("Gagal menentukan rekomendasi kuliner.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleRestoreHistory(
    detail: StudioModuleHistoryDetail<
      CulinaryDecideRequest,
      CulinaryDecideResponse
    >
  ) {
    const req = detail.request || {};
    if (
      req.situation === "bingung_pilihkan" ||
      req.situation === "makan_cepat" ||
      req.situation === "rombongan"
    ) {
      setSituation(req.situation);
    }
    if (
      req.taste === "any" ||
      req.taste === "pedas" ||
      req.taste === "gurih" ||
      req.taste === "manis" ||
      req.taste === "asam" ||
      req.taste === "berkuah"
    ) {
      setTaste(req.taste);
    }
    setRestrictions(normalizeRestoredRestrictions(req.restrictions));
    setMainIngredient(
      typeof req.main_ingredient === "string" ? req.main_ingredient : ""
    );
    setErrorMsg("");
    setJustSucceeded(false);
    setResult(detail.response);
  }

  return (
    <div className="space-y-6">
      {/* Panel Kontrol Keputusan & Pantangan Keras */}
      <div className="hsk-glass-liquid p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="relative z-10 space-y-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <select
                aria-label="Situasi Makan"
                value={situation}
                onChange={(e) =>
                  setSituation(e.target.value as CulinarySituation)
                }
                className="studio-select hsk-clear-select h-11 w-full"
              >
                {SITUATION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-3">
              <select
                aria-label="Profil Rasa"
                value={taste}
                onChange={(e) => setTaste(e.target.value as CulinaryTaste)}
                className="studio-select hsk-clear-select h-11 w-full"
              >
                {TASTE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="lg:col-span-3">
              <input
                type="text"
                aria-label="Bahan utama opsional"
                value={mainIngredient}
                onChange={(e) => setMainIngredient(e.target.value)}
                placeholder="Bahan opsional (ayam, tahu...)"
                className="studio-input hsk-clear-select h-11 px-3.5 text-sm"
              />
            </div>

            <div className="lg:col-span-3">
              <StatefulActionButton
                type="submit"
                variant="primary"
                size="lg"
                fullWidth
                isLoading={isLoading}
                isSuccess={justSucceeded}
                loadingText="Memilihkan..."
                successText="Selesai"
                icon={<UtensilsIcon className="h-4 w-4" />}
              >
                Pilihkan Untuk Saya
              </StatefulActionButton>
            </div>
          </div>

          {/* Baris Tenang Pantangan Keras Terkunci (5 Chip) */}
          <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border-soft)] pt-4">
            <span className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--text-secondary)]">
              <ShieldIcon className="h-4 w-4 text-[var(--ok-text)]" />
              <span>Pantangan Keras:</span>
            </span>

            {RESTRICTION_OPTIONS.map((opt) => {
              const active = restrictions.includes(opt.value);
              return (
                <motion.button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  data-selected={active ? "true" : undefined}
                  whileTap={{ scale: 0.97 }}
                  onClick={() => toggleRestriction(opt.value)}
                  style={active ? { color: "rgb(var(--mod-rgb))" } : undefined}
                  className="hsk-clear-tile inline-flex h-10 items-center gap-1.5 rounded-xl px-3.5 text-xs font-medium text-[var(--text-secondary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-45"
                >
                  {active && (
                    <Check aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                  )}
                  <span className={active ? "font-semibold" : undefined}>
                    {opt.label}
                  </span>
                </motion.button>
              );
            })}

            {restrictions.length > 0 && (
              <button
                type="button"
                onClick={() => setRestrictions([])}
                className="hsk-clear-tile inline-flex h-10 items-center rounded-xl px-3 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
              >
                Reset
              </button>
            )}
          </div>
        </form>
      </div>

      <StudioHistoryBar<CulinaryDecideRequest, CulinaryDecideResponse>
        module="culinary"
        refreshKey={historyRefreshKey}
        onSelect={handleRestoreHistory}
        onUnauthorized={onUnauthorized}
      />

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && !result && (
        <StudioLoadingCard title="Mengunci pantangan keras & menyiapkan paket rekomendasi..." />
      )}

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

          {!result.primary_dish && result.items.length === 0 ? (
            <StudioEmptyState
              title="Belum Ada Menu Cocok"
              message={
                formatSafetyNote(result.safety_note) ||
                "Tidak ada menu yang memenuhi seluruh pantangan keras Anda."
              }
            />
          ) : (
            <>
              {/* Paket Rekomendasi (Hidangan Utama & Pendamping) */}
              <motion.div
                variants={resultUnfoldVariants}
                className="hsk-glass-liquid p-6 lg:p-7"
              >
                <div className="relative z-10 space-y-5">
                  <div className="border-b border-[var(--border-soft)] pb-4">
                    <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                      Paket Rekomendasi
                    </h3>
                  </div>

                  {result.primary_dish && (
                    <div
                      className={`grid gap-4 ${
                        result.companion_dish
                          ? "md:grid-cols-2"
                          : "md:grid-cols-1"
                      }`}
                    >
                      <VerdictDishBlock
                        label="Hidangan Utama"
                        dish={result.primary_dish}
                        isPrimary
                        showPinyin={showPinyin}
                        onInspectHanzi={onInspectHanzi}
                      />
                      {result.companion_dish && (
                        <VerdictDishBlock
                          label="Pendamping"
                          dish={result.companion_dish}
                          isPrimary={false}
                          showPinyin={showPinyin}
                          onInspectHanzi={onInspectHanzi}
                        />
                      )}
                    </div>
                  )}
                </div>
              </motion.div>

              {/* Alasan Rekomendasi */}
              <motion.div
                variants={resultUnfoldVariants}
                className="hsk-glass-liquid hsk-glass-liquid-accent p-6"
              >
                <div className="relative z-10">
                  <h3 className="text-base font-semibold text-[var(--text-primary)]">
                    Alasan Rekomendasi
                  </h3>
                  <FormattedAiText
                    text={result.ai_decision_reason}
                    className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]"
                  />
                </div>
              </motion.div>

              {/* Alternatif Menu Lainnya */}
              {result.items.length > 0 && (
                <motion.div
                  variants={resultUnfoldVariants}
                  className="hsk-glass-liquid p-6 lg:p-7"
                >
                  <div className="relative z-10 space-y-4">
                    <div className="flex items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
                      <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                        Alternatif Menu Lainnya
                      </h3>
                      <span className="hsk-clear-tile font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg px-2.5 text-xs font-semibold text-[var(--text-secondary)]">
                        {result.items.length} menu
                      </span>
                    </div>

                    <div className="space-y-3">
                      {result.items.map((item, idx) => {
                        const halalTone = getHalalTone(item);
                        const halalStyle = getHalalBadgeStyle(halalTone);
                        const methodLabel = formatCookingMethod(
                          item.cooking_method
                        );
                        const hasPrepTime =
                          item.prep_time_min != null &&
                          Number.isFinite(item.prep_time_min) &&
                          item.prep_time_min > 0;
                        const cautionItems = splitPipeItems(
                          item.not_suitable_for,
                          2
                        );
                        const nutritionItems = splitPipeItems(
                          item.nutrition_highlights,
                          2
                        );

                        return (
                          <div
                            key={`${item.dish_id}-${idx}`}
                            tabIndex={0}
                            className="hsk-clear-tile rounded-2xl px-4 py-4 text-sm focus-visible:outline-none sm:px-5"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-4">
                              <div className="min-w-0 flex-1 space-y-2">
                                <div className="flex flex-wrap items-baseline gap-2.5">
                                  <span className="text-base font-semibold text-[var(--text-primary)]">
                                    {item.dish_id}
                                  </span>
                                  {item.dish_zh && (
                                    <span className="font-hanzi-body text-xl font-semibold text-[var(--text-primary)]">
                                      {item.dish_zh}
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
                                  {item.region && (
                                    <span className="text-xs font-medium text-[var(--text-muted)]">
                                      &bull; {item.region}
                                    </span>
                                  )}
                                </div>

                                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                                  {(item.halal_note ||
                                    item.contains_pork != null ||
                                    item.contains_alcohol != null) && (
                                    <span className="hsk-clear-tile inline-flex items-center gap-1.5 rounded-lg px-2.5 py-0.5 font-medium text-[var(--text-secondary)]">
                                      <span
                                        aria-hidden="true"
                                        className="h-1.5 w-1.5 shrink-0 rounded-full opacity-80"
                                        style={{
                                          backgroundColor: halalStyle.dotColor,
                                        }}
                                      />
                                      <span>{halalStyle.label}</span>
                                    </span>
                                  )}
                                  {methodLabel && (
                                    <span className="hsk-clear-tile inline-flex items-center rounded-lg px-2 py-0.5 font-medium text-[var(--text-secondary)]">
                                      {methodLabel}
                                    </span>
                                  )}
                                  {hasPrepTime && item.prep_time_min != null && (
                                    <span className="hsk-clear-tile font-mono-nums inline-flex items-center gap-1 rounded-lg px-2 py-0.5 font-medium text-[var(--text-secondary)]">
                                      <Clock
                                        aria-hidden="true"
                                        className="h-3 w-3 shrink-0"
                                      />
                                      <span>
                                        {Math.round(item.prep_time_min)} mnt
                                      </span>
                                    </span>
                                  )}
                                  <span className="text-[var(--text-secondary)]">
                                    {item.flavor_profile || "-"} (
                                    {item.spicy_level || "-"})
                                  </span>
                                </div>

                                {cautionItems.length > 0 && (
                                  <p className="flex items-start gap-1.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                                    <AlertTriangleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--warn-text)]" />
                                    <span>
                                      <strong className="font-semibold text-[var(--text-primary)]">
                                        Perhatian Kesehatan:{" "}
                                      </strong>
                                      <span>{cautionItems.join(" · ")}</span>
                                    </span>
                                  </p>
                                )}

                                {nutritionItems.length > 0 && (
                                  <div className="flex flex-wrap gap-1.5">
                                    {nutritionItems.map((nut) => (
                                      <span
                                        key={nut}
                                        className="hsk-clear-tile inline-flex items-center rounded-lg px-2.5 py-1 text-[11px] font-medium tabular-nums text-[var(--text-secondary)]"
                                      >
                                        {nut}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </div>

                              {containsCjk(item.dish_zh) && (
                                <InspectHanziButton
                                  onClick={() => onInspectHanzi(item.dish_zh)}
                                />
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </motion.div>
              )}
            </>
          )}
        </motion.div>
      )}
    </div>
  );
}

function VerdictDishBlock({
  label,
  dish,
  isPrimary,
  showPinyin,
  onInspectHanzi,
}: {
  label: string;
  dish: CulinaryDishItem;
  isPrimary: boolean;
  showPinyin: boolean;
  onInspectHanzi: (chars: string) => void;
}) {
  const halalTone = getHalalTone(dish);
  const halalStyle = getHalalBadgeStyle(halalTone);
  const methodLabel = formatCookingMethod(dish.cooking_method);
  const hasPrepTime =
    dish.prep_time_min != null &&
    Number.isFinite(dish.prep_time_min) &&
    dish.prep_time_min > 0;
  const cautionItems = splitPipeItems(dish.not_suitable_for, 3);
  const suitableItems = splitPipeItems(dish.suitable_for, 2);
  const nutritionItems = splitPipeItems(dish.nutrition_highlights, 3);

  return (
    <div
      tabIndex={0}
      className="hsk-clear-tile flex h-full flex-col justify-between rounded-2xl p-5 focus-visible:outline-none lg:p-6"
    >
      <div>
        <div className="flex items-center justify-between gap-2">
          <span
            style={isPrimary ? { color: "rgb(var(--mod-rgb))" } : undefined}
            className={`studio-micro-label ${
              isPrimary ? "" : "text-[var(--text-muted)]"
            }`}
          >
            {label}
          </span>
          {dish.region && (
            <span className="text-xs font-medium text-[var(--text-muted)]">
              {dish.region}
            </span>
          )}
        </div>

        <div className="mt-3 flex flex-wrap items-baseline justify-between gap-2">
          <div className="min-w-0">
            <h4 className="text-lg font-bold text-[var(--text-primary)] lg:text-xl">
              {dish.dish_id}
            </h4>
            {showPinyin && dish.pinyin && (
              <p
                style={{ color: "rgb(var(--mod-rgb))" }}
                className="font-mono-nums mt-0.5 text-xs font-semibold"
              >
                {dish.pinyin}
              </p>
            )}
          </div>
          {dish.dish_zh && (
            <span
              style={isPrimary ? { color: "rgb(var(--mod-rgb))" } : undefined}
              className={`font-hanzi-display text-2xl font-bold ${
                isPrimary ? "" : "text-[var(--text-secondary)]"
              }`}
            >
              {dish.dish_zh}
            </span>
          )}
        </div>

        {(dish.halal_note ||
          dish.contains_pork != null ||
          dish.contains_alcohol != null ||
          methodLabel ||
          hasPrepTime) && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
            {(dish.halal_note ||
              dish.contains_pork != null ||
              dish.contains_alcohol != null) && (
              <span className="hsk-clear-tile inline-flex items-center gap-1.5 rounded-lg px-2.5 py-0.5 font-medium text-[var(--text-secondary)]">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 shrink-0 rounded-full opacity-80"
                  style={{ backgroundColor: halalStyle.dotColor }}
                />
                <span>{halalStyle.label}</span>
              </span>
            )}
            {methodLabel && (
              <span className="hsk-clear-tile inline-flex items-center rounded-lg px-2.5 py-0.5 font-medium text-[var(--text-secondary)]">
                {methodLabel}
              </span>
            )}
            {hasPrepTime && dish.prep_time_min != null && (
              <span className="hsk-clear-tile font-mono-nums inline-flex items-center gap-1 rounded-lg px-2.5 py-0.5 font-medium text-[var(--text-secondary)]">
                <Clock aria-hidden="true" className="h-3 w-3 shrink-0" />
                <span>{Math.round(dish.prep_time_min)} mnt</span>
              </span>
            )}
          </div>
        )}

        <p className="mt-3 text-sm leading-relaxed text-[var(--text-secondary)]">
          {dish.description_id || dish.flavor_profile}
        </p>

        <div className="mt-4 space-y-1.5 border-t border-[var(--border-soft)] pt-3.5 text-sm text-[var(--text-secondary)]">
          <p>
            <strong className="text-[var(--text-primary)]">Rasa:</strong>{" "}
            {dish.flavor_profile || "-"} ({dish.spicy_level || "-"})
          </p>
          <p>
            <strong className="text-[var(--text-primary)]">Bahan:</strong>{" "}
            {dish.main_ingredients || "-"}
          </p>
          {suitableItems.length > 0 && (
            <p className="text-xs leading-relaxed">
              <strong className="text-[var(--text-primary)]">
                Cocok untuk:
              </strong>{" "}
              {suitableItems.join(" · ")}
            </p>
          )}
        </div>

        {cautionItems.length > 0 && (
          <div className="mt-3.5 flex items-start gap-2 border-t border-[var(--border-soft)] pt-3 text-xs leading-relaxed text-[var(--text-secondary)]">
            <AlertTriangleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--warn-text)]" />
            <p className="min-w-0">
              <span className="font-semibold text-[var(--text-primary)]">
                Perhatian Kesehatan:{" "}
              </span>
              <span>{cautionItems.join(" · ")}</span>
            </p>
          </div>
        )}

        {nutritionItems.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {nutritionItems.map((nut) => (
              <span
                key={nut}
                className="hsk-clear-tile inline-flex items-center rounded-lg px-2.5 py-1 text-[11px] font-medium tabular-nums text-[var(--text-secondary)]"
              >
                {nut}
              </span>
            ))}
          </div>
        )}
      </div>

      {containsCjk(dish.dish_zh) && (
        <div className="mt-4 flex justify-end border-t border-[var(--border-soft)] pt-3">
          <InspectHanziButton onClick={() => onInspectHanzi(dish.dish_zh)} />
        </div>
      )}
    </div>
  );
}
