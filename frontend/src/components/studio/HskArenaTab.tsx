"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpenIcon,
  CheckCircleIcon,
  ClockIcon,
  PenToolIcon,
  RefreshIcon,
  SparklesIcon,
  TargetIcon,
  XIcon,
} from "@/components/Icons";
import {
  PinyinToggle,
  StudioErrorBanner,
  StudioLoadingCard,
} from "@/components/studio/StudioControls";
import {
  ApiError,
  createHskSession,
  evaluateHskSession,
  getHskProgress,
} from "@/lib/api";
import type {
  HskAnswerItem,
  HskEvaluateResponse,
  HskLevel,
  HskMode,
  HskPosFilter,
  HskProgressResponse,
  HskSessionResponse,
} from "@/types/api";

interface HskArenaTabProps {
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
}

const HSK_LEVEL_OPTIONS: { value: HskLevel; label: string; sub: string }[] = [
  { value: "1", label: "HSK 1", sub: "Dasar" },
  { value: "2", label: "HSK 2", sub: "Pemula" },
  { value: "3", label: "HSK 3", sub: "Menengah" },
  { value: "4", label: "HSK 4", sub: "Mandiri" },
  { value: "5", label: "HSK 5", sub: "Mahir" },
  { value: "6", label: "HSK 6", sub: "Lanjut" },
  { value: "7-9", label: "HSK 7–9", sub: "Akademik" },
];

const MODE_OPTIONS: { value: HskMode; label: string; desc: string }[] = [
  { value: "latihan", label: "Latihan", desc: "Cek jawaban langsung + Hint" },
  { value: "kuis", label: "Kuis", desc: "Evaluasi ringkas akhir sesi" },
  { value: "ujian", label: "Ujian", desc: "Timer aktif & Pinyin terkunci OFF" },
];

const POS_OPTIONS: { value: HskPosFilter; label: string }[] = [
  { value: "all", label: "Semua" },
  { value: "verb", label: "Kata Kerja" },
  { value: "noun", label: "Kata Benda" },
  { value: "adj", label: "Kata Sifat" },
  { value: "idiom", label: "Frasa & Idiom" },
];

const COUNT_OPTIONS = [5, 10, 15];

function formatTimer(seconds: number): string {
  const safe = Math.max(0, seconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function HskArenaTab({ onInspectHanzi, onUnauthorized }: HskArenaTabProps) {
  const [level, setLevel] = useState<HskLevel>("1");
  const [mode, setMode] = useState<HskMode>("latihan");
  const [posFilter, setPosFilter] = useState<HskPosFilter>("all");
  const [questionCount, setQuestionCount] = useState<number>(5);
  const [showPinyinPref, setShowPinyinPref] = useState<boolean>(true);

  const [phase, setPhase] = useState<"config" | "playing" | "result">("config");
  const [session, setSession] = useState<HskSessionResponse | null>(null);
  const [currentIdx, setCurrentIdx] = useState<number>(0);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<number, string>>({});
  const [revealedHints, setRevealedHints] = useState<Record<number, boolean>>({});
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const [evaluation, setEvaluation] = useState<HskEvaluateResponse | null>(null);
  const [progress, setProgress] = useState<HskProgressResponse | null>(null);
  const [isLoadingProgress, setIsLoadingProgress] = useState<boolean>(true);
  const [isStarting, setIsStarting] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  const startedAtRef = useRef<number>(Date.now());
  const submitLockRef = useRef<boolean>(false);
  const answersRef = useRef<Record<number, string>>({});
  answersRef.current = selectedAnswers;

  const loadProgress = useCallback(async () => {
    setIsLoadingProgress(true);
    try {
      const data = await getHskProgress();
      setProgress(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
      }
    } finally {
      setIsLoadingProgress(false);
    }
  }, [onUnauthorized]);

  useEffect(() => {
    void loadProgress();
  }, [loadProgress]);

  const submitSessionEvaluation = useCallback(
    async (activeSession: HskSessionResponse, chosenMap: Record<number, string>) => {
      if (submitLockRef.current) {
        return;
      }
      submitLockRef.current = true;
      setIsSubmitting(true);
      setErrorMsg("");

      const elapsedSeconds = Math.max(
        1,
        Math.round((Date.now() - startedAtRef.current) / 1000)
      );

      const answersPayload: HskAnswerItem[] = activeSession.questions.map((q) => {
        const userAns = chosenMap[q.id] || "";
        return {
          hanzi: q.hanzi,
          pinyin: q.pinyin,
          level: q.level,
          part_of_speech: q.part_of_speech,
          definition: q.definition,
          user_answer: userAns,
          correct_answer: q.correct_answer,
          is_correct: userAns === q.correct_answer,
        };
      });

      try {
        const res = await evaluateHskSession({
          level: activeSession.session_meta.level,
          mode: activeSession.session_meta.mode,
          show_pinyin: activeSession.session_meta.show_pinyin,
          duration_seconds: elapsedSeconds,
          answers: answersPayload,
        });
        setEvaluation(res);
        setPhase("result");
        setSecondsLeft(null);
        await loadProgress();
      } catch (err) {
        if (err instanceof ApiError) {
          if (err.status === 401) {
            onUnauthorized();
            return;
          }
          setErrorMsg(err.message);
        } else {
          setErrorMsg("Gagal mengevaluasi hasil kuis HSK.");
        }
        submitLockRef.current = false;
      } finally {
        setIsSubmitting(false);
      }
    },
    [loadProgress, onUnauthorized]
  );

  // Countdown Timer aktif khusus mode Ujian
  useEffect(() => {
    if (
      phase !== "playing" ||
      !session ||
      session.session_meta.mode !== "ujian" ||
      secondsLeft === null
    ) {
      return;
    }

    if (secondsLeft <= 0) {
      void submitSessionEvaluation(session, answersRef.current);
      return;
    }

    const timerId = window.setTimeout(() => {
      setSecondsLeft((prev) => (prev !== null ? Math.max(0, prev - 1) : null));
    }, 1000);

    return () => {
      window.clearTimeout(timerId);
    };
  }, [phase, session, secondsLeft, submitSessionEvaluation]);

  async function handleStartSession(focusWeakWords: boolean) {
    setErrorMsg("");
    setIsStarting(true);
    submitLockRef.current = false;
    setEvaluation(null);

    try {
      const effectiveShowPinyin = mode === "ujian" ? false : showPinyinPref;
      const created = await createHskSession({
        level,
        mode,
        pos_filter: posFilter,
        question_count: questionCount,
        show_pinyin: effectiveShowPinyin,
        focus_weak_words: focusWeakWords,
      });

      setSession(created);
      setCurrentIdx(0);
      setSelectedAnswers({});
      setRevealedHints({});
      startedAtRef.current = Date.now();
      setSecondsLeft(
        created.session_meta.mode === "ujian" && created.session_meta.time_limit_seconds
          ? created.session_meta.time_limit_seconds
          : null
      );
      setPhase("playing");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 401) {
          onUnauthorized();
          return;
        }
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Gagal membuat sesi HSK.");
      }
    } finally {
      setIsStarting(false);
    }
  }

  const weakWordsCount = progress?.stats.total_weak_words ?? 0;
  const activeQuestion =
    phase === "playing" && session ? session.questions[currentIdx] : null;
  const answeredCount = session
    ? session.questions.filter((q) => Boolean(selectedAnswers[q.id])).length
    : 0;

  return (
    <div className="space-y-6">
      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      {phase === "config" && (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Panel Konfigurasi Sesi */}
          <div className="space-y-5 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 pb-4">
              <div>
                <h2 className="text-lg font-bold tracking-tight text-zinc-900">
                  HSK Quiz &amp; Ujian Arena
                </h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  Soal acak dari 11.000 kosakata resmi HSK 3.0 lengkap dengan diagnostik kelemahan.
                </p>
              </div>
              <PinyinToggle
                checked={mode === "ujian" ? false : showPinyinPref}
                onChange={setShowPinyinPref}
                locked={mode === "ujian"}
                lockReason="Mode Ujian: Pinyin dinonaktifkan"
              />
            </div>

            {/* Pilih Level */}
            <div>
              <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
                1. Pilih Level HSK
              </label>
              <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
                {HSK_LEVEL_OPTIONS.map((opt) => {
                  const active = level === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setLevel(opt.value)}
                      className={`rounded-xl border px-2.5 py-2 text-center transition ${
                        active
                          ? "border-[#B91C1C] bg-red-50 text-[#B91C1C] shadow-sm"
                          : "border-stone-200 bg-stone-50/70 text-zinc-700 hover:border-stone-300 hover:bg-white"
                      }`}
                    >
                      <span className="block text-xs font-bold">{opt.label}</span>
                      <span className="block text-[10px] opacity-75">{opt.sub}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Pilih Mode */}
            <div>
              <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
                2. Mode Sesi
              </label>
              <div className="grid gap-2.5 sm:grid-cols-3">
                {MODE_OPTIONS.map((opt) => {
                  const active = mode === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setMode(opt.value)}
                      className={`rounded-xl border p-3 text-left transition ${
                        active
                          ? "border-[#B91C1C] bg-red-50/80 text-zinc-900 shadow-sm"
                          : "border-stone-200 bg-white text-zinc-700 hover:border-stone-300 hover:bg-stone-50"
                      }`}
                    >
                      <p className="text-xs font-bold text-zinc-900">{opt.label}</p>
                      <p className="mt-0.5 text-[11px] leading-snug text-stone-500">
                        {opt.desc}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Fokus Materi & Jumlah Soal */}
            <div className="grid gap-4 sm:grid-cols-12">
              <div className="sm:col-span-8">
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
                  3. Fokus Kelas Kata
                </label>
                <div className="flex flex-wrap gap-2">
                  {POS_OPTIONS.map((opt) => {
                    const active = posFilter === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setPosFilter(opt.value)}
                        className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                          active
                            ? "border-zinc-900 bg-zinc-900 text-white"
                            : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                        }`}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="sm:col-span-4">
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stone-500">
                  4. Jumlah Soal
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {COUNT_OPTIONS.map((cnt) => {
                    const active = questionCount === cnt;
                    return (
                      <button
                        key={cnt}
                        type="button"
                        onClick={() => setQuestionCount(cnt)}
                        className={`rounded-xl border py-1.5 text-xs font-bold transition ${
                          active
                            ? "border-[#B91C1C] bg-[#B91C1C] text-white"
                            : "border-stone-200 bg-white text-zinc-700 hover:bg-stone-50"
                        }`}
                      >
                        {cnt}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Aksi Mulai */}
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                disabled={isStarting}
                onClick={() => void handleStartSession(false)}
                className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <BookOpenIcon className="h-4 w-4" />
                <span>{isStarting ? "Menyiapkan Soal..." : "Mulai Sesi"}</span>
              </button>

              {weakWordsCount > 0 && (
                <button
                  type="button"
                  disabled={isStarting}
                  onClick={() => void handleStartSession(true)}
                  className="inline-flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs font-semibold text-amber-950 transition hover:bg-amber-100 disabled:opacity-60"
                >
                  <TargetIcon className="h-4 w-4 text-amber-700" />
                  <span>Latih Ulang Kata Salah Saya</span>
                  <span className="rounded-full bg-[#B91C1C] px-2 py-0.5 text-[10px] font-bold text-white">
                    {weakWordsCount}
                  </span>
                </button>
              )}
            </div>
          </div>

          {/* Panel Ringkasan Progres & Kata Lemah */}
          <div className="lg:col-span-5">
            <HskProgressSidebar
              progress={progress}
              isLoading={isLoadingProgress}
              onInspectHanzi={onInspectHanzi}
            />
          </div>
        </div>
      )}

      {isStarting && phase === "config" && (
        <StudioLoadingCard title="Mengambil soal acak dari database HSK 3.0..." />
      )}

      {/* ARENA SOAL AKTIF */}
      {phase === "playing" && session && activeQuestion && (
        <div className="mx-auto max-w-3xl space-y-5 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
          {/* Header Arena */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 pb-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-lg bg-red-50 px-2.5 py-1 text-xs font-bold text-[#B91C1C]">
                HSK {session.session_meta.level}
              </span>
              <span className="rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 text-xs font-semibold capitalize text-zinc-700">
                Mode {session.session_meta.mode}
              </span>
              <span className="text-xs text-stone-500">
                Terjawab {answeredCount}/{session.questions.length}
              </span>
            </div>

            {session.session_meta.mode === "ujian" && secondsLeft !== null && (
              <div
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 font-mono text-xs font-bold ${
                  secondsLeft <= 30
                    ? "animate-pulse border-red-300 bg-red-50 text-[#B91C1C]"
                    : "border-amber-200 bg-amber-50 text-amber-900"
                }`}
              >
                <ClockIcon className="h-4 w-4" />
                <span>Sisa Waktu: {formatTimer(secondsLeft)}</span>
              </div>
            )}
          </div>

          {/* Progress Bar */}
          <div>
            <div className="mb-2 flex items-center justify-between text-xs text-stone-500">
              <span className="font-semibold text-zinc-800">
                Soal {currentIdx + 1} dari {session.questions.length}
              </span>
              <span>
                {Math.round(((currentIdx + 1) / session.questions.length) * 100)}%
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-stone-100">
              <div
                className="h-full rounded-full bg-[#B91C1C] transition-all duration-300"
                style={{
                  width: `${((currentIdx + 1) / session.questions.length) * 100}%`,
                }}
              />
            </div>

            <div className="mt-3 flex flex-wrap gap-1.5">
              {session.questions.map((q, idx) => {
                const chosen = selectedAnswers[q.id];
                const isCurrent = idx === currentIdx;
                let pillClass = "border-stone-200 bg-white text-stone-600";
                if (chosen) {
                  if (session.session_meta.mode === "latihan") {
                    pillClass =
                      chosen === q.correct_answer
                        ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                        : "border-red-300 bg-red-50 text-red-800";
                  } else {
                    pillClass = "border-zinc-800 bg-zinc-900 text-white";
                  }
                }
                if (isCurrent) {
                  pillClass += " ring-2 ring-[#B91C1C]/35";
                }
                return (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => setCurrentIdx(idx)}
                    className={`h-7 w-7 rounded-lg border text-[11px] font-bold transition ${pillClass}`}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Kartu Pertanyaan */}
          <div className="rounded-2xl border border-stone-200/90 bg-stone-50/70 p-5">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                {activeQuestion.question_type === "hanzi_to_def"
                  ? "Tebak Arti dari Hanzi"
                  : activeQuestion.question_type === "def_to_hanzi"
                  ? "Pilih Hanzi yang Tepat"
                  : "Identifikasi Kelas Kata"}
              </span>
              <span className="text-[11px] text-stone-400">
                Sumber: {session.session_meta.source_row_count.toLocaleString("id-ID")} kata
              </span>
            </div>

            <p className="font-cjk text-lg font-bold leading-relaxed text-zinc-900 sm:text-xl">
              {activeQuestion.prompt}
            </p>

            {/* Hint khusus Mode Latihan */}
            {session.session_meta.mode === "latihan" && (
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() =>
                    setRevealedHints((prev) => ({
                      ...prev,
                      [activeQuestion.id]: !prev[activeQuestion.id],
                    }))
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1 text-[11px] font-semibold text-zinc-700 transition hover:bg-stone-100"
                >
                  <SparklesIcon className="h-3.5 w-3.5 text-amber-600" />
                  <span>
                    {revealedHints[activeQuestion.id]
                      ? "Sembunyikan Hint / Pinyin"
                      : "Intip Hint / Pinyin"}
                  </span>
                </button>

                {revealedHints[activeQuestion.id] && (
                  <div className="mt-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-950">
                    <span className="font-semibold">Pinyin:</span>{" "}
                    <span className="font-mono">{activeQuestion.pinyin || "-"}</span>
                    {activeQuestion.hint && (
                      <span className="ml-3 text-stone-700">
                        &bull; {activeQuestion.hint}
                      </span>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 4 Pilihan Ganda */}
          <div className="grid gap-3 sm:grid-cols-2">
            {activeQuestion.options.map((opt, optIdx) => {
              const userChoice = selectedAnswers[activeQuestion.id];
              const isSelected = userChoice === opt;
              const isLatihan = session.session_meta.mode === "latihan";
              const isAnswered = Boolean(userChoice);
              const isCorrectOption = opt === activeQuestion.correct_answer;

              let btnStyle =
                "border-stone-200 bg-white text-zinc-800 hover:border-stone-400 hover:bg-stone-50";

              if (isLatihan && isAnswered) {
                if (isCorrectOption) {
                  btnStyle =
                    "border-emerald-400 bg-emerald-50 text-emerald-950 ring-1 ring-emerald-300";
                } else if (isSelected) {
                  btnStyle =
                    "border-red-400 bg-red-50 text-red-950 ring-1 ring-red-300";
                } else {
                  btnStyle = "border-stone-200 bg-stone-50/50 text-stone-400";
                }
              } else if (isSelected) {
                btnStyle =
                  "border-[#B91C1C] bg-red-50 text-[#B91C1C] ring-1 ring-red-300";
              }

              return (
                <button
                  key={`${activeQuestion.id}-${optIdx}`}
                  type="button"
                  disabled={isSubmitting || (isLatihan && isAnswered)}
                  onClick={() =>
                    setSelectedAnswers((prev) => ({
                      ...prev,
                      [activeQuestion.id]: opt,
                    }))
                  }
                  className={`flex items-start gap-3 rounded-xl border p-3.5 text-left text-sm transition ${btnStyle}`}
                >
                  <span className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border border-current/20 text-xs font-bold">
                    {String.fromCharCode(65 + optIdx)}
                  </span>
                  <span className="font-cjk font-medium leading-snug">{opt}</span>
                </button>
              );
            })}
          </div>

          {/* Umpan balik langsung khusus Mode Latihan */}
          {session.session_meta.mode === "latihan" &&
            selectedAnswers[activeQuestion.id] && (
              <div
                className={`rounded-xl border px-4 py-3 text-xs ${
                  selectedAnswers[activeQuestion.id] === activeQuestion.correct_answer
                    ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                    : "border-red-200 bg-red-50 text-red-900"
                }`}
              >
                <p className="font-bold">
                  {selectedAnswers[activeQuestion.id] === activeQuestion.correct_answer
                    ? "Benar!"
                    : `Belum tepat. Jawaban benar: ${activeQuestion.correct_answer}`}
                </p>
                <p className="font-cjk mt-1 text-stone-700">
                  {activeQuestion.hanzi} ({activeQuestion.pinyin}) — {activeQuestion.definition}
                </p>
              </div>
            )}

          {/* Navigasi Soal & Kumpulkan */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-100 pt-4">
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={currentIdx === 0 || isSubmitting}
                onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                className="rounded-xl border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-zinc-800 transition hover:bg-stone-50 disabled:opacity-40"
              >
                Sebelumnya
              </button>
              <button
                type="button"
                disabled={currentIdx >= session.questions.length - 1 || isSubmitting}
                onClick={() =>
                  setCurrentIdx((i) => Math.min(session.questions.length - 1, i + 1))
                }
                className="rounded-xl border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-zinc-800 transition hover:bg-stone-50 disabled:opacity-40"
              >
                Berikutnya
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => {
                  setPhase("config");
                  setSession(null);
                  setSecondsLeft(null);
                }}
                className="rounded-xl border border-stone-200 px-3.5 py-2 text-xs font-medium text-stone-500 transition hover:bg-stone-100"
              >
                Batal
              </button>
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => void submitSessionEvaluation(session, selectedAnswers)}
                className="inline-flex items-center gap-2 rounded-xl bg-[#B91C1C] px-5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-60"
              >
                <CheckCircleIcon className="h-4 w-4" />
                <span>
                  {isSubmitting
                    ? "Menilai..."
                    : session.session_meta.mode === "ujian"
                    ? "Kumpulkan Ujian"
                    : "Selesai & Lihat Nilai"}
                </span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* LAYAR HASIL & DIAGNOSTIK */}
      {phase === "result" && evaluation && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-7">
            {/* Ringkasan Skor */}
            <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-stone-500">
                    Hasil Evaluasi Sesi
                  </p>
                  <p className="mt-1 text-4xl font-extrabold tracking-tight text-zinc-900">
                    {evaluation.score_percent.toFixed(1)}%
                  </p>
                  <p className="mt-1 text-xs text-stone-600">
                    <span className="font-semibold text-emerald-700">
                      {evaluation.correct_count} benar
                    </span>{" "}
                    &bull;{" "}
                    <span className="font-semibold text-[#B91C1C]">
                      {evaluation.wrong_count} salah
                    </span>{" "}
                    dari {evaluation.total_questions} soal
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setPhase("config")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#B91C1C] px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800"
                  >
                    <RefreshIcon className="h-3.5 w-3.5" />
                    <span>Buat Sesi Baru</span>
                  </button>
                </div>
              </div>
            </div>

            {/* AI Diagnostic Weakness Analysis */}
            <div className="rounded-2xl border border-amber-200/90 bg-amber-50/70 p-5 shadow-sm">
              <div className="flex items-center gap-2">
                <SparklesIcon className="h-4 w-4 text-[#B91C1C]" />
                <h3 className="text-sm font-bold text-zinc-900">
                  AI Diagnostic Weakness Analysis
                </h3>
              </div>
              <p className="mt-2 whitespace-pre-line text-xs leading-relaxed text-zinc-800">
                {evaluation.ai_feedback}
              </p>

              {evaluation.weakness_summary.dominant_weak_pos && (
                <p className="mt-3 text-xs text-stone-700">
                  <span className="font-semibold">Kelemahan Dominan:</span>{" "}
                  {evaluation.weakness_summary.dominant_weak_pos}
                </p>
              )}

              {evaluation.weakness_summary.homograph_notes.length > 0 && (
                <div className="mt-3 rounded-xl border border-amber-200 bg-white/80 p-3">
                  <p className="text-[11px] font-bold text-zinc-900">
                    Catatan Kata Bermakna Ganda (Homograf):
                  </p>
                  <ul className="mt-1.5 space-y-1 text-xs text-stone-700">
                    {evaluation.weakness_summary.homograph_notes.map((note) => (
                      <li key={note.hanzi} className="font-cjk">
                        <strong className="text-[#B91C1C]">{note.hanzi}</strong>:{" "}
                        {note.readings.join(" | ")}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {evaluation.weakness_summary.recommended_hanzi_drill.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-semibold text-stone-600">
                    Bedah Karakter Disarankan:
                  </span>
                  {evaluation.weakness_summary.recommended_hanzi_drill.map((ch) => (
                    <button
                      key={ch}
                      type="button"
                      onClick={() => onInspectHanzi(ch)}
                      className="font-cjk inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-xs font-bold text-[#B91C1C] transition hover:bg-red-50"
                    >
                      <span>{ch}</span>
                      <PenToolIcon className="h-3 w-3" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Review Jawaban Salah */}
            <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
              <h3 className="text-sm font-bold text-zinc-900">
                Review Jawaban Salah ({evaluation.wrong_items.length})
              </h3>
              {evaluation.wrong_items.length === 0 ? (
                <p className="mt-3 rounded-xl bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
                  Sempurna! Tidak ada jawaban salah pada sesi ini.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {evaluation.wrong_items.map((item, idx) => (
                    <div
                      key={`${item.hanzi}-${idx}`}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-stone-200 bg-stone-50/70 p-3.5"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-baseline gap-2">
                          <span className="font-cjk text-lg font-bold text-zinc-900">
                            {item.hanzi}
                          </span>
                          {item.pinyin && (
                            <span className="font-mono text-xs text-stone-600">
                              {item.pinyin}
                            </span>
                          )}
                          {item.part_of_speech && (
                            <span className="rounded bg-stone-200/80 px-1.5 py-0.5 text-[10px] font-medium text-stone-700">
                              {item.part_of_speech}
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-stone-700">{item.definition}</p>
                        <div className="mt-1.5 flex flex-wrap gap-3 text-[11px]">
                          <span className="inline-flex items-center gap-1 text-[#B91C1C]">
                            <XIcon className="h-3 w-3" />
                            <span>Jawaban Anda: {item.user_answer || "(Kosong)"}</span>
                          </span>
                          <span className="font-semibold text-emerald-700">
                            Benar: {item.correct_answer}
                          </span>
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => onInspectHanzi(item.hanzi)}
                        className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-red-200 bg-white px-3 py-2 text-xs font-semibold text-[#B91C1C] transition hover:bg-red-50"
                      >
                        <PenToolIcon className="h-3.5 w-3.5" />
                        <span>Bedah Goresan</span>
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="lg:col-span-5">
            <HskProgressSidebar
              progress={progress}
              isLoading={isLoadingProgress}
              onInspectHanzi={onInspectHanzi}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function HskProgressSidebar({
  progress,
  isLoading,
  onInspectHanzi,
}: {
  progress: HskProgressResponse | null;
  isLoading: boolean;
  onInspectHanzi: (chars: string) => void;
}) {
  if (isLoading && !progress) {
    return <StudioLoadingCard title="Memuat progres belajar HSK Anda..." />;
  }

  const stats = progress?.stats ?? {
    total_attempts: 0,
    avg_score: 0,
    best_score: 0,
    total_weak_words: 0,
  };
  const weakWords = progress?.weak_words ?? [];
  const recentAttempts = progress?.recent_attempts ?? [];

  return (
    <div className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between border-b border-stone-100 pb-3">
        <h3 className="text-sm font-bold text-zinc-900">
          Riwayat Skor &amp; Kata Lemah
        </h3>
        <span className="text-[11px] font-medium text-stone-400">
          Tersimpan per akun
        </span>
      </div>

      {/* Stat Grid */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-2">
        <div className="rounded-xl border border-stone-100 bg-stone-50 p-3">
          <p className="text-[11px] text-stone-500">Total Sesi</p>
          <p className="mt-0.5 text-lg font-extrabold text-zinc-900">
            {stats.total_attempts}
          </p>
        </div>
        <div className="rounded-xl border border-stone-100 bg-stone-50 p-3">
          <p className="text-[11px] text-stone-500">Rata-Rata</p>
          <p className="mt-0.5 text-lg font-extrabold text-zinc-900">
            {stats.avg_score.toFixed(1)}%
          </p>
        </div>
        <div className="rounded-xl border border-emerald-100 bg-emerald-50/70 p-3">
          <p className="text-[11px] text-emerald-700">Skor Terbaik</p>
          <p className="mt-0.5 text-lg font-extrabold text-emerald-900">
            {stats.best_score.toFixed(1)}%
          </p>
        </div>
        <div className="rounded-xl border border-red-100 bg-red-50/70 p-3">
          <p className="text-[11px] text-[#B91C1C]">Kata Lemah</p>
          <p className="mt-0.5 text-lg font-extrabold text-[#B91C1C]">
            {stats.total_weak_words}
          </p>
        </div>
      </div>

      {/* Top Kata Lemah */}
      <div>
        <p className="mb-2 text-xs font-semibold text-zinc-800">
          Daftar Kata Lemah ({weakWords.length})
        </p>
        {weakWords.length === 0 ? (
          <p className="rounded-xl border border-dashed border-stone-200 px-3 py-3 text-xs text-stone-400">
            Belum ada kata salah. Selesaikan kuis untuk melacak kosakata yang perlu diulang.
          </p>
        ) : (
          <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
            {weakWords.map((w) => (
              <div
                key={w.id}
                className="flex items-center justify-between gap-2 rounded-xl border border-stone-100 bg-stone-50/70 px-3 py-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-cjk text-sm font-bold text-zinc-900">
                      {w.hanzi}
                    </span>
                    <span className="font-mono text-[11px] text-stone-500">
                      {w.pinyin}
                    </span>
                    <span className="rounded bg-red-100 px-1.5 py-0.5 text-[10px] font-bold text-[#B91C1C]">
                      {w.wrong_count}x salah
                    </span>
                  </div>
                  <p className="truncate text-[11px] text-stone-500">
                    {w.definition}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onInspectHanzi(w.hanzi)}
                  className="shrink-0 rounded-lg border border-stone-200 bg-white px-2 py-1 text-[11px] font-semibold text-[#B91C1C] transition hover:bg-red-50"
                >
                  Bedah
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Riwayat Sesi Terbaru */}
      <div>
        <p className="mb-2 text-xs font-semibold text-zinc-800">
          Riwayat Skor Terbaru
        </p>
        {recentAttempts.length === 0 ? (
          <p className="text-xs text-stone-400">Belum ada riwayat percobaan.</p>
        ) : (
          <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
            {recentAttempts.map((att) => (
              <div
                key={att.id}
                className="flex items-center justify-between rounded-xl border border-stone-100 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-bold text-zinc-800">
                    HSK {att.level}
                  </span>{" "}
                  <span className="capitalize text-stone-500">
                    &bull; {att.mode}
                  </span>
                  <span className="ml-2 text-[11px] text-stone-400">
                    ({att.correct_count}/{att.total_questions})
                  </span>
                </div>
                <span
                  className={`font-bold ${
                    att.score_percent >= 70
                      ? "text-emerald-700"
                      : "text-[#B91C1C]"
                  }`}
                >
                  {att.score_percent.toFixed(0)}%
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
