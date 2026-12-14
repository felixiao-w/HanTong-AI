"use client";

import { motion } from "framer-motion";
import { FormEvent, useEffect, useRef, useState } from "react";
import { ShieldIcon, UtensilsIcon } from "@/components/Icons";
import {
  containsCjk,
  InspectHanziButton,
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioHistoryBar,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  decideCulinaryStudio,
  type StudioModuleHistoryDetail,
} from "@/lib/api";
import {
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
import type {
  CulinaryDecideRequest,
  CulinaryDecideResponse,
  CulinaryDishItem,
  CulinaryRestriction,
  CulinarySituation,
  CulinaryTaste,
} from "@/types/api";

interface CulinaryDeciderTabProps {
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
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
  { value: "no_seafood", label: "Tanpa Seafood" },
  { value: "not_spicy", label: "Tidak Pedas" },
  { value: "vegetarian", label: "Vegetarian" },
];

export function CulinaryDeciderTab({
  onInspectHanzi,
  onUnauthorized,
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
    setRestrictions(
      Array.isArray(req.restrictions)
        ? req.restrictions.filter(
            (r): r is CulinaryRestriction =>
              r === "no_pork" ||
              r === "no_seafood" ||
              r === "not_spicy" ||
              r === "vegetarian"
          )
        : []
    );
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
      <div className="studio-sheet p-6 lg:p-7">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-12">
            <div className="sm:col-span-3">
              <select
                aria-label="Situasi Makan"
                value={situation}
                onChange={(e) =>
                  setSituation(e.target.value as CulinarySituation)
                }
                className="studio-select h-11 w-full"
              >
                {SITUATION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-3">
              <select
                aria-label="Profil Rasa"
                value={taste}
                onChange={(e) => setTaste(e.target.value as CulinaryTaste)}
                className="studio-select h-11 w-full"
              >
                {TASTE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-3">
              <input
                type="text"
                value={mainIngredient}
                onChange={(e) => setMainIngredient(e.target.value)}
                placeholder="Bahan opsional (ayam, tahu...)"
                className="studio-input h-11 px-3.5 text-sm"
              />
            </div>

            <div className="sm:col-span-3">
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

          {/* Baris Tenang Pantangan Keras Terkunci */}
          <div className="flex flex-wrap items-center gap-2.5 border-t border-[var(--border-soft)] pt-4">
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
                  whileTap={{ scale: 0.96 }}
                  onClick={() => toggleRestriction(opt.value)}
                  style={active ? { color: "rgb(var(--mod-rgb))" } : undefined}
                  className={`h-9 rounded-full border px-3.5 text-xs font-medium transition-[border-color,background-color,color,box-shadow] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-45 ${
                    active
                      ? "border-[rgba(var(--mod-rgb),0.55)] bg-[rgba(var(--mod-rgb),0.12)] font-semibold"
                      : "border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {active ? "✓ " : ""}
                  {opt.label}
                </motion.button>
              );
            })}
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
        <StudioLoadingCard title="Mengunci pantangan keras & meracik paket keputusan..." />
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

          {/* Paket Keputusan (Hidangan Utama & Pendamping) */}
          <motion.div
            variants={resultUnfoldVariants}
            className="studio-sheet space-y-5 p-6 lg:p-7"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
              <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                Paket Keputusan
              </h3>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ok-border)] bg-[var(--ok-bg)] px-3.5 py-1 text-xs font-medium text-[var(--ok-text)]">
                <ShieldIcon className="h-3.5 w-3.5 shrink-0" />
                <span>{result.safety_note}</span>
              </span>
            </div>

            {result.primary_dish ? (
              <div
                className={`grid gap-4 ${
                  result.companion_dish ? "md:grid-cols-2" : "md:grid-cols-1"
                }`}
              >
                <VerdictDishBlock
                  label="Hidangan Utama"
                  dish={result.primary_dish}
                  isPrimary
                  onInspectHanzi={onInspectHanzi}
                />
                {result.companion_dish && (
                  <VerdictDishBlock
                    label="Pendamping"
                    dish={result.companion_dish}
                    isPrimary={false}
                    onInspectHanzi={onInspectHanzi}
                  />
                )}
              </div>
            ) : (
              <p className="text-sm text-[var(--text-muted)]">
                Tidak ada menu yang memenuhi seluruh pantangan keras Anda.
              </p>
            )}
          </motion.div>

          {/* Alasan Rekomendasi */}
          <motion.div
            variants={resultUnfoldVariants}
            className="studio-pastel-card p-6"
          >
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              Alasan Rekomendasi
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)] lg:text-[15px]">
              {result.ai_decision_reason}
            </p>
          </motion.div>

          {/* Kandidat Lainnya */}
          {result.items.length > 0 && (
            <motion.div
              variants={resultUnfoldVariants}
              className="studio-sheet space-y-4 p-6 lg:p-7"
            >
              <div className="flex items-center justify-between gap-3 border-b border-[var(--border-soft)] pb-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                  Kandidat Lainnya
                </h3>
                <span className="font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2.5 text-xs font-semibold text-[var(--text-secondary)]">
                  {result.items.length} menu
                </span>
              </div>

              <div className="space-y-2.5">
                {result.items.map((item, idx) => (
                  <div
                    key={`${item.dish_id}-${idx}`}
                    tabIndex={0}
                    className="studio-glass-row flex flex-wrap items-center justify-between gap-4 px-4 py-3.5 text-sm focus-visible:outline-none sm:px-5"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-2.5">
                        <span className="text-base font-semibold text-[var(--text-primary)]">
                          {item.dish_id}
                        </span>
                        {item.dish_zh && (
                          <span className="font-hanzi-body text-xl font-medium text-[var(--text-secondary)]">
                            {item.dish_zh}
                          </span>
                        )}
                        {item.region && (
                          <span className="text-sm text-[var(--text-muted)]">
                            &bull; {item.region}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-sm text-[var(--text-secondary)]">
                        {item.flavor_profile || "-"} ({item.spicy_level || "-"})
                        {item.halal_note ? ` · ${item.halal_note}` : ""}
                      </p>
                    </div>

                    {containsCjk(item.dish_zh) && (
                      <InspectHanziButton
                        onClick={() => onInspectHanzi(item.dish_zh)}
                      />
                    )}
                  </div>
                ))}
              </div>
            </motion.div>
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
  onInspectHanzi,
}: {
  label: string;
  dish: CulinaryDishItem;
  isPrimary: boolean;
  onInspectHanzi: (chars: string) => void;
}) {
  return (
    <div
      tabIndex={0}
      className="studio-interactive-card flex h-full flex-col justify-between p-6 focus-visible:outline-none"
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
          <h4 className="text-lg font-bold text-[var(--text-primary)] lg:text-xl">
            {dish.dish_id}
          </h4>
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

        <p className="mt-2.5 text-sm leading-relaxed text-[var(--text-secondary)]">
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
          {dish.halal_note && (
            <p>
              <strong className="text-[var(--text-primary)]">Catatan:</strong>{" "}
              {dish.halal_note}
            </p>
          )}
        </div>
      </div>

      {containsCjk(dish.dish_zh) && (
        <div className="mt-4 flex justify-end border-t border-[var(--border-soft)] pt-3">
          <InspectHanziButton onClick={() => onInspectHanzi(dish.dish_zh)} />
        </div>
      )}
    </div>
  );
}
