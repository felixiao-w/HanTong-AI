"use client";

import { FormEvent, useState } from "react";
import {
  LockIcon,
  PenToolIcon,
  ShieldIcon,
  SparklesIcon,
  UtensilsIcon,
} from "@/components/Icons";
import {
  containsCjk,
  RelaxedNoticeBanner,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import { ApiError, decideCulinaryStudio } from "@/lib/api";
import type {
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
  { value: "bingung_pilihkan", label: "Bebas / Pilihkan" },
  { value: "makan_cepat", label: "Makan Cepat" },
  { value: "rombongan", label: "Bareng Rombongan" },
];

const TASTE_OPTIONS: { value: CulinaryTaste; label: string }[] = [
  { value: "any", label: "Bebas" },
  { value: "pedas", label: "Pedas" },
  { value: "gurih", label: "Gurih" },
  { value: "manis", label: "Manis" },
  { value: "asam", label: "Asam" },
  { value: "berkuah", label: "Berkuah" },
];

const RESTRICTION_OPTIONS: {
  value: CulinaryRestriction;
  label: string;
  desc: string;
}[] = [
  { value: "no_pork", label: "Tanpa Babi", desc: "Bebas babi / lard / bacon" },
  { value: "no_seafood", label: "Tanpa Seafood", desc: "Bebas udang / ikan / kepiting" },
  { value: "not_spicy", label: "Tidak Pedas", desc: "Bebas cabai & mala" },
  { value: "vegetarian", label: "Vegetarian", desc: "Bebas daging & unggas" },
];

export function CulinaryDeciderTab({
  onInspectHanzi,
  onUnauthorized,
}: CulinaryDeciderTabProps) {
  const [situation, setSituation] = useState<CulinarySituation>("bingung_pilihkan");
  const [taste, setTaste] = useState<CulinaryTaste>("any");
  const [mainIngredient, setMainIngredient] = useState<string>("");
  const [restrictions, setRestrictions] = useState<CulinaryRestriction[]>(["no_pork"]);

  const [result, setResult] = useState<CulinaryDecideResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  function toggleRestriction(val: CulinaryRestriction) {
    setRestrictions((prev) =>
      prev.includes(val) ? prev.filter((item) => item !== val) : [...prev, val]
    );
  }

  async function runDecide(overrideSituation?: CulinarySituation) {
    setErrorMsg("");
    setIsLoading(true);
    try {
      const res = await decideCulinaryStudio({
        situation: overrideSituation ?? situation,
        taste,
        restrictions,
        main_ingredient: mainIngredient.trim() || null,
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
        setErrorMsg("Gagal menentukan rekomendasi kuliner.");
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void runDecide();
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleSubmit}
        className="space-y-5 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-stone-100 pb-4">
          <div>
            <h2 className="text-lg font-bold tracking-tight text-zinc-900">
              Anti-Bingung Meal Decider &amp; Pantangan Guard
            </h2>
            <p className="mt-0.5 text-xs text-stone-500">
              Dapatkan 1 paket keputusan makan final yang dijamin 100% aman dari pantangan keras Anda.
            </p>
          </div>

          <button
            type="button"
            disabled={isLoading}
            onClick={() => {
              setSituation("bingung_pilihkan");
              void runDecide("bingung_pilihkan");
            }}
            className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-4 py-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
          >
            <SparklesIcon className="h-4 w-4" />
            <span>Saya Bingung, Pilihkan Saja!</span>
          </button>
        </div>

        {/* Pantangan Keras (Hard Filter) */}
        <div>
          <div className="mb-2 flex items-center gap-1.5">
            <LockIcon className="h-3.5 w-3.5 text-[#B91C1C]" />
            <label className="text-xs font-semibold uppercase tracking-wider text-stone-600">
              Pantangan Keras (Tidak Pernah Dilonggarkan)
            </label>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {RESTRICTION_OPTIONS.map((opt) => {
              const checked = restrictions.includes(opt.value);
              return (
                <label
                  key={opt.value}
                  className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 transition ${
                    checked
                      ? "border-emerald-400 bg-emerald-50/80 text-emerald-950 shadow-sm"
                      : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleRestriction(opt.value)}
                    className="mt-0.5 h-4 w-4 rounded border-stone-300 text-emerald-700 focus:ring-emerald-500"
                  />
                  <div>
                    <p className="text-xs font-bold">{opt.label}</p>
                    <p className="text-[11px] opacity-80">{opt.desc}</p>
                  </div>
                </label>
              );
            })}
          </div>
        </div>

        {/* Situasi, Rasa, Bahan Utama */}
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              Situasi Makan
            </label>
            <div className="flex flex-wrap gap-2">
              {SITUATION_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setSituation(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                    situation === opt.value
                      ? "border-zinc-900 bg-zinc-900 text-white"
                      : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5">
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
              Profil Rasa
            </label>
            <div className="flex flex-wrap gap-1.5">
              {TASTE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setTaste(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                    taste === opt.value
                      ? "border-[#B91C1C] bg-red-50 text-[#B91C1C]"
                      : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-3">
            <label
              htmlFor="culinary-ingredient"
              className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500"
            >
              Bahan Utama (Opsional)
            </label>
            <input
              id="culinary-ingredient"
              type="text"
              value={mainIngredient}
              onChange={(e) => setMainIngredient(e.target.value)}
              placeholder="Misal: ayam, tahu, sapi"
              className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-[#B91C1C]"
            />
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center gap-2 rounded-xl border border-zinc-900 bg-zinc-900 px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-zinc-800 disabled:opacity-60"
          >
            <UtensilsIcon className="h-4 w-4" />
            <span>{isLoading ? "Memilih Menu Aman..." : "Putuskan Menu"}</span>
          </button>
        </div>
      </form>

      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {isLoading && (
        <StudioLoadingCard title="Menyaring pantangan keras dan menyusun paket menu..." />
      )}

      {!isLoading && result && (
        <div className="space-y-5">
          {/* Badge Keamanan Pantangan */}
          <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 text-xs text-emerald-950">
            <ShieldIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <div>
              <span className="font-bold">Proteksi Pantangan Aktif: </span>
              <span>{result.safety_note}</span>
            </div>
          </div>

          <RelaxedNoticeBanner notice={result.relaxed_notice} />

          {/* Alasan Keputusan AI */}
          <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
            <div className="flex items-start gap-2.5">
              <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-[#B91C1C]" />
              <p className="text-xs leading-relaxed text-zinc-800">
                {result.ai_decision_reason}
              </p>
            </div>
          </div>

          {/* Paket Keputusan Final */}
          {result.primary_dish && (
            <div className="grid gap-4 md:grid-cols-2">
              <DishHighlightCard
                badge="Hidangan Utama (Final Pick)"
                dish={result.primary_dish}
                accent="primary"
                onInspectHanzi={onInspectHanzi}
              />
              {result.companion_dish && (
                <DishHighlightCard
                  badge="Hidangan Pendamping"
                  dish={result.companion_dish}
                  accent="companion"
                  onInspectHanzi={onInspectHanzi}
                />
              )}
            </div>
          )}

          {/* Kandidat Aman Lainnya di SQLite */}
          {result.items.length > 0 && (
            <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">
                Daftar Kandidat Aman dari SQLite ({result.items.length})
              </h3>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {result.items.map((item, idx) => (
                  <div
                    key={`${item.dish_id}-${idx}`}
                    className="flex flex-col justify-between rounded-xl border border-stone-100 bg-stone-50/70 p-3.5 text-xs"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-bold text-zinc-900">
                            {item.dish_id}
                          </p>
                          {item.dish_zh && (
                            <p className="font-cjk text-xs text-stone-600">
                              {item.dish_zh}
                            </p>
                          )}
                        </div>
                        {item.region && (
                          <span className="rounded bg-white px-2 py-0.5 text-[10px] font-semibold text-stone-600 ring-1 ring-stone-200">
                            {item.region}
                          </span>
                        )}
                      </div>
                      <p className="mt-1.5 text-[11px] text-stone-600">
                        <span className="font-semibold">Rasa:</span>{" "}
                        {item.flavor_profile || "-"} &bull;{" "}
                        <span className="font-semibold">Pedas:</span>{" "}
                        {item.spicy_level || "-"}
                      </p>
                      {item.halal_note && (
                        <p className="mt-1 text-[11px] text-stone-500">
                          {item.halal_note}
                        </p>
                      )}
                    </div>

                    {containsCjk(item.dish_zh) && (
                      <div className="mt-2.5 flex justify-end">
                        <button
                          type="button"
                          onClick={() => onInspectHanzi(item.dish_zh)}
                          className="inline-flex items-center gap-1 rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-[#B91C1C] transition hover:bg-red-50"
                        >
                          <PenToolIcon className="h-3 w-3" />
                          <span>Bedah Hanzi</span>
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function DishHighlightCard({
  badge,
  dish,
  accent,
  onInspectHanzi,
}: {
  badge: string;
  dish: CulinaryDishItem;
  accent: "primary" | "companion";
  onInspectHanzi: (chars: string) => void;
}) {
  return (
    <div
      className={`flex flex-col justify-between rounded-2xl border p-5 shadow-sm ${
        accent === "primary"
          ? "border-[#B91C1C]/35 bg-gradient-to-br from-white to-red-50/40"
          : "border-stone-200 bg-white"
      }`}
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`rounded-lg px-2.5 py-1 text-[11px] font-bold ${
              accent === "primary"
                ? "bg-[#B91C1C] text-white"
                : "bg-zinc-900 text-white"
            }`}
          >
            {badge}
          </span>
          {dish.region && (
            <span className="rounded-md bg-stone-100 px-2 py-0.5 text-[11px] font-semibold text-stone-700">
              {dish.region}
            </span>
          )}
        </div>

        <div className="mt-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-lg font-bold text-zinc-900">{dish.dish_id}</h3>
          {dish.dish_zh && (
            <span className="font-cjk text-xl font-bold text-[#B91C1C]">
              {dish.dish_zh}
            </span>
          )}
        </div>

        <p className="mt-2 text-xs leading-relaxed text-stone-700">
          {dish.description_id || dish.flavor_profile}
        </p>

        <div className="mt-3 space-y-1 rounded-xl border border-stone-100 bg-white/80 p-3 text-[11px] text-stone-600">
          <p>
            <strong className="text-zinc-800">Profil Rasa:</strong>{" "}
            {dish.flavor_profile || "-"} ({dish.spicy_level || "-"})
          </p>
          <p>
            <strong className="text-zinc-800">Bahan Utama:</strong>{" "}
            {dish.main_ingredients || "-"}
          </p>
          {dish.halal_note && (
            <p>
              <strong className="text-zinc-800">Catatan Diet/Halal:</strong>{" "}
              {dish.halal_note}
            </p>
          )}
        </div>
      </div>

      {containsCjk(dish.dish_zh) && (
        <div className="mt-3 flex justify-end">
          <button
            type="button"
            onClick={() => onInspectHanzi(dish.dish_zh)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-[11px] font-semibold text-[#B91C1C] transition hover:bg-red-50"
          >
            <PenToolIcon className="h-3 w-3" />
            <span>Bedah Hanzi ({dish.dish_zh})</span>
          </button>
        </div>
      )}
    </div>
  );
}
