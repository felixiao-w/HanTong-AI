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
import { SpotlightCard } from "@/components/ui/spotlight-card";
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
      {/* Decision Bar Ringkas */}
      <div>
        <SpotlightCard variant="elevated" className="p-6 lg:p-7">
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
                className={`h-9 rounded-xl border px-3.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45 ${
                  active
                    ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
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
        </SpotlightCard>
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

          {/* 1 Hero Verdict Card (Paket Keputusan Final + Keamanan + Alasan Agen) */}
          <motion.div variants={resultUnfoldVariants}>
            <SpotlightCard variant="elevated" className="p-6 lg:p-7">
            <div className="flex flex-wrap items-center gap-2.5 border-b border-[var(--border-soft)] pb-4">
              <span className="studio-micro-label text-[var(--accent)]">
                Paket Keputusan Final
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--ok-border)] bg-[var(--ok-bg)] px-3 py-1 text-xs font-medium text-[var(--ok-text)]">
                <ShieldIcon className="h-3.5 w-3.5" />
                <span>{result.safety_note}</span>
              </span>
            </div>

            {result.primary_dish ? (
              <div
                className={`studio-bento-grid mt-5 ${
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
                    label="Hidangan Pendamping"
                    dish={result.companion_dish}
                    isPrimary={false}
                    onInspectHanzi={onInspectHanzi}
                  />
                )}
              </div>
            ) : (
              <p className="mt-5 text-sm text-[var(--text-muted)]">
                Tidak ada menu yang memenuhi seluruh pantangan keras Anda.
              </p>
            )}

            {/* Blok Alasan Pilihan */}
            <div className="mt-5 rounded-xl bg-[var(--bg-subtle)]/65 p-5">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                Alasan Pilihan
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]">
                {result.ai_decision_reason}
              </p>
            </div>
            </SpotlightCard>
          </motion.div>

          {/* Daftar Kandidat Aman */}
          {result.items.length > 0 && (
            <motion.div variants={resultUnfoldVariants}>
              <SpotlightCard variant="surface" className="p-6 lg:p-7">
              <div className="border-b border-[var(--border-soft)] pb-4">
                <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                  Kandidat Aman Lainnya (
                  <span className="font-mono-nums">{result.items.length}</span>)
                </h3>
              </div>

              <div className="divide-y divide-[var(--border-soft)]">
                {result.items.map((item, idx) => (
                  <div
                    key={`${item.dish_id}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-4 py-4 text-sm"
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
              </SpotlightCard>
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
    <div className="bg-[var(--bg-canvas)]">
      <div
        className={`flex h-full flex-col justify-between p-5 lg:p-6 ${
          isPrimary ? "bg-[var(--accent-soft)]/55" : "bg-[var(--bg-subtle)]/35"
        }`}
      >
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="studio-micro-label text-[var(--accent)]">
            {label}
          </span>
          {dish.region && (
            <span className="text-xs font-medium text-[var(--text-muted)]">
              {dish.region}
            </span>
          )}
        </div>

        <div className="mt-2.5 flex flex-wrap items-baseline justify-between gap-2">
          <h4 className="text-lg font-bold text-[var(--text-primary)] lg:text-xl">
            {dish.dish_id}
          </h4>
          {dish.dish_zh && (
            <span className="font-hanzi-display text-2xl font-bold text-[var(--accent)]">
              {dish.dish_zh}
            </span>
          )}
        </div>

        <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
          {dish.description_id || dish.flavor_profile}
        </p>

        <div className="mt-3.5 space-y-1 text-sm text-[var(--text-secondary)]">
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
        <div className="mt-4 flex justify-end">
          <InspectHanziButton onClick={() => onInspectHanzi(dish.dish_zh)} />
        </div>
      )}
      </div>
    </div>
  );
}
