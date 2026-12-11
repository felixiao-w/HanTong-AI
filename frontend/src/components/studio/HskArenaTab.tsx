"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircleIcon,
  ClockIcon,
  RefreshIcon,
  TargetIcon,
} from "@/components/Icons";
import {
  InspectHanziButton,
  StudioErrorBanner,
  StudioSegmentedControl,
} from "@/components/studio/StudioControls";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  ApiError,
  createHskSession,
  evaluateHskSession,
  getHskProgress,
} from "@/lib/api";
import {
  CARD_SPRING,
  PILL_SPRING,
  phaseVariants,
  questionSlideVariants,
  resultContainerVariants,
  resultUnfoldVariants,
} from "@/lib/motion";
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
  showPinyin: boolean;
  onModeChange: (mode: HskMode) => void;
  onZenModeChange: (active: boolean) => void;
  onInspectHanzi: (chars: string) => void;
  onUnauthorized: () => void;
  externalSessionHandoff?: { id: number; session: HskSessionResponse } | null;
  onConsumeExternalSession?: () => void;
}

const HSK_LEVEL_OPTIONS: { value: HskLevel; label: string }[] = [
  { value: "1", label: "1" },
  { value: "2", label: "2" },
  { value: "3", label: "3" },
  { value: "4", label: "4" },
  { value: "5", label: "5" },
  { value: "6", label: "6" },
  { value: "7-9", label: "7–9" },
];

const MODE_OPTIONS: { value: HskMode; label: string; desc: string }[] = [
  { value: "latihan", label: "Latihan", desc: "Cek langsung & intip hint" },
  { value: "kuis", label: "Kuis", desc: "Evaluasi ringkas di akhir" },
  { value: "ujian", label: "Ujian", desc: "Timer aktif, Pinyin OFF" },
];

const POS_OPTIONS: { value: HskPosFilter; label: string }[] = [
  { value: "all", label: "Semua Kelas Kata" },
  { value: "verb", label: "Kata Kerja (动)" },
  { value: "noun", label: "Kata Benda (名)" },
  { value: "adj", label: "Kata Sifat (形)" },
  { value: "idiom", label: "Frasa & Idiom" },
];

const COUNT_OPTIONS = [5, 10, 15];

type HskDataTab = "weak" | "history";
type HskHistoryModeFilter = "all" | "latihan" | "kuis" | "ujian";

const HISTORY_FILTER_OPTIONS: { value: HskHistoryModeFilter; label: string }[] = [
  { value: "all", label: "Semua" },
  { value: "latihan", label: "Latihan" },
  { value: "kuis", label: "Kuis" },
  { value: "ujian", label: "Ujian" },
];

const MONTHS_SHORT_ID = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "Mei",
  "Jun",
  "Jul",
  "Agu",
  "Sep",
  "Okt",
  "Nov",
  "Des",
];

function formatAttemptTime(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  const now = new Date();
  const isSameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate();
  if (isSameDay) {
    const hh = String(date.getHours()).padStart(2, "0");
    const mm = String(date.getMinutes()).padStart(2, "0");
    return `${hh}:${mm}`;
  }
  const dd = String(date.getDate()).padStart(2, "0");
  const mmm = MONTHS_SHORT_ID[date.getMonth()] ?? "Jan";
  return `${dd} ${mmm}`;
}

function getScoreTone(scorePercent: number): {
  dotClass: string;
  pillClass: string;
  strokeColor: string;
  textClass: string;
  label: string;
} {
  if (scorePercent >= 80) {
    return {
      dotClass: "bg-emerald-500",
      pillClass:
        "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]",
      strokeColor: "#10B981",
      textClass: "text-[var(--ok-text)]",
      label: "Kuat",
    };
  }
  if (scorePercent >= 60) {
    return {
      dotClass: "bg-amber-500",
      pillClass:
        "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-text)]",
      strokeColor: "#F59E0B",
      textClass: "text-[var(--warn-text)]",
      label: "Cukup",
    };
  }
  return {
    dotClass: "bg-[var(--accent)]",
    pillClass:
      "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]",
    strokeColor: "rgb(var(--mod-rgb))",
    textClass: "text-[var(--danger-text)]",
    label: "Perlu Latihan",
  };
}

function getWrongBadgeClass(wrongCount: number): string {
  if (wrongCount >= 3) {
    return "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]";
  }
  return "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-text)]";
}

function AccuracyRingSvg({
  percent,
  hasData = true,
  size = 68,
}: {
  percent: number;
  hasData?: boolean;
  size?: 68 | 80;
}) {
  const safePercent = hasData ? Math.max(0, Math.min(100, percent)) : 0;
  const strokeWidth = size === 80 ? 6 : 5.5;
  const radius = size === 80 ? 32 : 27;
  const center = size / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (safePercent / 100) * circumference;
  const tone = getScoreTone(safePercent);

  return (
    <div
      className="relative flex shrink-0 items-center justify-center"
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        aria-hidden="true"
        style={{ width: size, height: size }}
      >
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--border-soft)"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke={hasData ? tone.strokeColor : "var(--border-strong)"}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          transform={`rotate(-90 ${center} ${center})`}
          className="transition-[stroke-dashoffset] duration-500 ease-out"
        />
      </svg>
      <span
        className={`font-mono-nums tabular-nums absolute font-bold text-[var(--text-primary)] ${
          size === 80 ? "text-base" : "text-sm"
        }`}
      >
        {hasData ? `${safePercent.toFixed(0)}%` : "—"}
      </span>
    </div>
  );
}

function formatTimer(seconds: number): string {
  const safe = Math.max(0, seconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function HskArenaTab({
  showPinyin,
  onModeChange,
  onZenModeChange,
  onInspectHanzi,
  onUnauthorized,
  externalSessionHandoff = null,
  onConsumeExternalSession,
}: HskArenaTabProps) {
  const [level, setLevel] = useState<HskLevel>("1");
  const [mode, setMode] = useState<HskMode>("latihan");
  const [posFilter, setPosFilter] = useState<HskPosFilter>("all");
  const [questionCount, setQuestionCount] = useState<number>(5);

  const [dataTab, setDataTab] = useState<HskDataTab>("weak");
  const [weakSearch, setWeakSearch] = useState<string>("");
  const [historyModeFilter, setHistoryModeFilter] =
    useState<HskHistoryModeFilter>("all");

  const [phase, setPhase] = useState<"config" | "playing" | "result">("config");
  const [session, setSession] = useState<HskSessionResponse | null>(null);
  const [currentIdx, setCurrentIdx] = useState<number>(0);
  const [questionDir, setQuestionDir] = useState<number>(1);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<number, string>>({});
  const [revealedHints, setRevealedHints] = useState<Record<number, boolean>>({});
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const [evaluation, setEvaluation] = useState<HskEvaluateResponse | null>(null);
  const [progress, setProgress] = useState<HskProgressResponse | null>(null);
  const [isLoadingProgress, setIsLoadingProgress] = useState<boolean>(true);
  const [isStarting, setIsStarting] = useState<boolean>(false);
  const [startingTarget, setStartingTarget] = useState<"normal" | "weak" | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  const startedAtRef = useRef<number>(Date.now());
  const submitLockRef = useRef<boolean>(false);
  const lastConsumedHandoffIdRef = useRef<number | null>(null);
  const answersRef = useRef<Record<number, string>>({});
  answersRef.current = selectedAnswers;

  useEffect(() => {
    onZenModeChange(phase === "playing");
  }, [phase, onZenModeChange]);

  useEffect(() => {
    if (!externalSessionHandoff) {
      return;
    }
    if (lastConsumedHandoffIdRef.current === externalSessionHandoff.id) {
      return;
    }
    lastConsumedHandoffIdRef.current = externalSessionHandoff.id;

    const handoffSession = externalSessionHandoff.session;
    if (
      !handoffSession ||
      !Array.isArray(handoffSession.questions) ||
      handoffSession.questions.length === 0
    ) {
      onConsumeExternalSession?.();
      return;
    }

    const clonedSession: HskSessionResponse = {
      session_meta: { ...handoffSession.session_meta },
      questions: handoffSession.questions.map((q) => ({
        ...q,
        options: Array.isArray(q.options) ? [...q.options] : [],
      })),
    };

    const metaLevel = clonedSession.session_meta?.level;
    if (
      metaLevel === "1" ||
      metaLevel === "2" ||
      metaLevel === "3" ||
      metaLevel === "4" ||
      metaLevel === "5" ||
      metaLevel === "6" ||
      metaLevel === "7-9"
    ) {
      setLevel(metaLevel);
    }

    const metaMode = clonedSession.session_meta?.mode;
    if (metaMode === "latihan" || metaMode === "kuis" || metaMode === "ujian") {
      setMode(metaMode);
      onModeChange(metaMode);
    }

    submitLockRef.current = false;
    setIsStarting(false);
    setStartingTarget(null);
    setIsSubmitting(false);
    setErrorMsg("");
    setEvaluation(null);
    setSession(clonedSession);
    setQuestionDir(1);
    setCurrentIdx(0);
    setSelectedAnswers({});
    setRevealedHints({});
    startedAtRef.current = Date.now();
    setSecondsLeft(
      metaMode === "ujian" && clonedSession.session_meta?.time_limit_seconds
        ? clonedSession.session_meta.time_limit_seconds
        : null
    );
    setPhase("playing");
    onConsumeExternalSession?.();
  }, [externalSessionHandoff, onModeChange, onConsumeExternalSession]);

  const loadProgress = useCallback(async (silent = false) => {
    setIsLoadingProgress(true);
    try {
      const data = await getHskProgress({ silent });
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
    void loadProgress(true);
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

  // Pintasan keyboard (1-4 untuk pilih opsi, Enter untuk soal berikutnya / submit)
  useEffect(() => {
    if (phase !== "playing" || !session || isSubmitting) {
      return;
    }
    const question = session.questions[currentIdx];
    if (!question) {
      return;
    }

    function handleKeyDown(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) {
        return;
      }
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }

      if (e.key >= "1" && e.key <= "4") {
        const idx = Number(e.key) - 1;
        const option = question.options[idx];
        const isLatihan = session?.session_meta.mode === "latihan";
        const alreadyAnswered = Boolean(answersRef.current[question.id]);
        if (option && !(isLatihan && alreadyAnswered)) {
          e.preventDefault();
          setSelectedAnswers((prev) => ({
            ...prev,
            [question.id]: option,
          }));
        }
        return;
      }

      if (e.key === "Enter") {
        e.preventDefault();
        if (currentIdx < (session?.questions.length ?? 0) - 1) {
          setQuestionDir(1);
          setCurrentIdx((i) => i + 1);
        } else if (session && !isSubmitting && !submitLockRef.current) {
          void submitSessionEvaluation(session, answersRef.current);
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [phase, session, currentIdx, isSubmitting, submitSessionEvaluation]);

  async function handleStartSession(focusWeakWords: boolean) {
    setErrorMsg("");
    setIsStarting(true);
    setStartingTarget(focusWeakWords ? "weak" : "normal");
    submitLockRef.current = false;
    setEvaluation(null);

    try {
      const effectiveShowPinyin = mode === "ujian" ? false : showPinyin;
      const created = await createHskSession({
        level,
        mode,
        pos_filter: posFilter,
        question_count: questionCount,
        show_pinyin: effectiveShowPinyin,
        focus_weak_words: focusWeakWords,
      });

      setSession(created);
      setQuestionDir(1);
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
      setStartingTarget(null);
    }
  }

  function handleSelectMode(nextMode: HskMode) {
    setMode(nextMode);
    onModeChange(nextMode);
  }

  const stats = progress?.stats ?? {
    total_attempts: 0,
    avg_score: 0,
    best_score: 0,
    total_weak_words: 0,
  };
  const weakWords = progress?.weak_words ?? [];
  const recentAttempts = progress?.recent_attempts ?? [];
  const weakWordsCount = stats.total_weak_words;
  const showPlaceholder = isLoadingProgress && !progress;
  const hasAttempts = stats.total_attempts > 0;
  const activeModeLabel =
    MODE_OPTIONS.find((opt) => opt.value === mode)?.label ?? mode;
  const activeModeDescription =
    MODE_OPTIONS.find((opt) => opt.value === mode)?.desc ?? "";

  const filteredWeakWords = useMemo(() => {
    const q = weakSearch.trim().toLowerCase();
    if (!q) {
      return weakWords;
    }
    return weakWords.filter((w) => {
      return (
        w.hanzi.toLowerCase().includes(q) ||
        (w.pinyin || "").toLowerCase().includes(q) ||
        (w.definition || "").toLowerCase().includes(q)
      );
    });
  }, [weakWords, weakSearch]);

  const filteredAttempts = useMemo(() => {
    if (historyModeFilter === "all") {
      return recentAttempts;
    }
    return recentAttempts.filter(
      (att) => att.mode.toLowerCase() === historyModeFilter
    );
  }, [recentAttempts, historyModeFilter]);

  const deckSummaryText = hasAttempts
    ? weakWordsCount > 0
      ? `${weakWordsCount} kosakata siap dilatihkan ulang kapan saja.`
      : "Semua kosakata pada sesi sebelumnya terjawab rapi."
    : "Mulai sesi pertama untuk melacak akurasi & kata lemah.";

  const activeQuestion =
    phase === "playing" && session ? session.questions[currentIdx] : null;
  const isLastQuestion = Boolean(
    session && currentIdx >= session.questions.length - 1
  );
  const answeredCount = session
    ? session.questions.filter((q) => Boolean(selectedAnswers[q.id])).length
    : 0;

  return (
    <div className="space-y-6">
      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      <AnimatePresence mode="wait" initial={false}>
        {/* FASE 1: SETUP — CALLIGRAPHIC LIQUID DECK */}
        {phase === "config" && (
          <motion.div
            key="hsk-phase-config"
            variants={phaseVariants}
            initial="enter"
            animate="center"
            exit="exit"
            className="space-y-6"
          >
            {/* Panggung Atas: Refraksi Diagonal + Watermark 试 */}
            <div className="hsk-fusion-stage p-5 sm:p-7 lg:p-8">
              <span
                aria-hidden="true"
                className="hsk-fusion-watermark font-hanzi-display pointer-events-none absolute -top-6 right-4 z-0 select-none text-[210px] font-bold leading-none sm:right-8 sm:text-[270px]"
              >
                试
              </span>

              <div className="relative z-10 grid grid-cols-1 items-stretch gap-6 lg:grid-cols-12 lg:gap-7">
                {/* Kiri (5 Kolom): Physical Stacked Glass Deck */}
                <div className="flex flex-col justify-end pt-5 lg:col-span-5">
                  <div className="relative flex flex-1 flex-col">
                    <div
                      aria-hidden="true"
                      className="hsk-deck-layer-back-2 pointer-events-none absolute -top-[18px] left-1/2 h-14 w-[86%] -translate-x-1/2 rounded-3xl"
                    />
                    <div
                      aria-hidden="true"
                      className="hsk-deck-layer-back-1 pointer-events-none absolute -top-[9px] left-1/2 h-14 w-[93%] -translate-x-1/2 rounded-3xl"
                    />

                    <div className="hsk-deck-card relative z-10 flex flex-1 flex-col justify-between gap-6 p-6">
                      {showPlaceholder ? (
                        <div className="flex flex-1 flex-col justify-between gap-6">
                          <div className="flex items-center justify-between gap-2">
                            <div className="studio-shimmer h-7 w-28 rounded-lg" />
                            <div className="studio-shimmer h-5 w-20 rounded-md" />
                          </div>
                          <div className="flex items-center gap-4">
                            <div className="studio-shimmer h-20 w-20 shrink-0 rounded-full" />
                            <div className="flex-1 space-y-2">
                              <div className="studio-shimmer h-5 w-36 rounded-lg" />
                              <div className="studio-shimmer h-4 w-full rounded-lg" />
                            </div>
                          </div>
                          <div className="grid grid-cols-3 gap-4 border-t border-[var(--border-soft)] pt-4">
                            <div className="studio-shimmer h-11 rounded-xl" />
                            <div className="studio-shimmer h-11 rounded-xl" />
                            <div className="studio-shimmer h-11 rounded-xl" />
                          </div>
                        </div>
                      ) : (
                        <>
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono-nums inline-flex h-7 items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2.5 text-xs font-semibold text-[var(--text-primary)]">
                              HSK {level} &middot; {activeModeLabel}
                            </span>
                            <span className="font-mono-nums text-xs font-medium text-[var(--text-muted)]">
                              {questionCount} soal siap
                            </span>
                          </div>

                          <div className="flex items-center gap-4">
                            <AccuracyRingSvg
                              size={80}
                              percent={stats.avg_score}
                              hasData={hasAttempts}
                            />
                            <div className="min-w-0">
                              <p className="text-base font-semibold tracking-tight text-[var(--text-primary)]">
                                Progres HSK Anda
                              </p>
                              <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">
                                {deckSummaryText}
                              </p>
                            </div>
                          </div>

                          <div className="grid grid-cols-3 divide-x divide-[var(--border-soft)] border-t border-[var(--border-soft)] pt-4">
                            <div className="pr-3">
                              <p className="text-[11px] font-medium text-[var(--text-muted)]">
                                Total Sesi
                              </p>
                              <p className="font-mono-nums tabular-nums mt-0.5 text-2xl font-bold tracking-tight text-[var(--text-primary)]">
                                {stats.total_attempts}
                              </p>
                            </div>

                            <div className="px-3">
                              <p className="text-[11px] font-medium text-[var(--text-muted)]">
                                Skor Terbaik
                              </p>
                              <p
                                className={`font-mono-nums tabular-nums mt-0.5 text-2xl font-bold tracking-tight ${
                                  stats.best_score >= 80
                                    ? "text-[var(--ok-text)]"
                                    : "text-[var(--text-primary)]"
                                }`}
                              >
                                {hasAttempts
                                  ? `${stats.best_score.toFixed(0)}%`
                                  : "—"}
                              </p>
                            </div>

                            <div className="pl-3">
                              <p className="text-[11px] font-medium text-[var(--text-muted)]">
                                Kata Lemah
                              </p>
                              <p
                                className={`font-mono-nums tabular-nums mt-0.5 text-2xl font-bold tracking-tight ${
                                  weakWordsCount > 0
                                    ? "text-[var(--accent)]"
                                    : "text-[var(--text-primary)]"
                                }`}
                              >
                                {weakWordsCount}
                              </p>
                            </div>
                          </div>
                        </>
                      )}
                    </div>
                  </div>
                </div>

                {/* Kanan (7 Kolom): Floating Liquid Glass Command Dock */}
                <div className="flex items-center lg:col-span-7">
                  <div className="hsk-liquid-dock w-full p-5 sm:p-6">
                    <div className="space-y-4">
                      <div>
                        <label className="studio-micro-label mb-2 block">
                          Level HSK
                        </label>
                        <StudioSegmentedControl
                          ariaLabel="Level HSK"
                          layoutId="hsk-level-active-pill"
                          value={level}
                          onChange={setLevel}
                          className="grid w-full grid-cols-7"
                          buttonClassName="font-mono-nums"
                          options={HSK_LEVEL_OPTIONS.map((opt) => ({
                            value: opt.value,
                            label: opt.label,
                          }))}
                        />
                      </div>

                      <div>
                        <label className="studio-micro-label mb-2 block">
                          Mode Sesi
                        </label>
                        <StudioSegmentedControl
                          ariaLabel="Mode Sesi"
                          layoutId="hsk-mode-active-pill"
                          value={mode}
                          onChange={handleSelectMode}
                          className="grid w-full grid-cols-3"
                          options={MODE_OPTIONS.map((opt) => ({
                            value: opt.value,
                            label: opt.label,
                          }))}
                        />
                        <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                          {activeModeDescription}
                        </p>
                      </div>

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div>
                          <label
                            htmlFor="hsk-pos-select"
                            className="studio-micro-label mb-2 block"
                          >
                            Fokus Materi
                          </label>
                          <select
                            id="hsk-pos-select"
                            value={posFilter}
                            onChange={(e) =>
                              setPosFilter(e.target.value as HskPosFilter)
                            }
                            className="studio-select h-11 w-full"
                          >
                            {POS_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div>
                          <label
                            htmlFor="hsk-count-select"
                            className="studio-micro-label mb-2 block"
                          >
                            Jumlah Soal
                          </label>
                          <select
                            id="hsk-count-select"
                            value={questionCount}
                            onChange={(e) =>
                              setQuestionCount(Number(e.target.value))
                            }
                            className="studio-select font-mono-nums h-11 w-full"
                          >
                            {COUNT_OPTIONS.map((cnt) => (
                              <option key={cnt} value={cnt}>
                                {cnt} Pertanyaan
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-[var(--border-soft)] pt-4">
                      <StatefulActionButton
                        type="button"
                        variant="primary"
                        size="lg"
                        disabled={isStarting}
                        isLoading={isStarting && startingTarget === "normal"}
                        loadingText="Menyiapkan..."
                        onClick={() => void handleStartSession(false)}
                      >
                        Mulai Sesi
                      </StatefulActionButton>

                      {weakWordsCount > 0 && (
                        <StatefulActionButton
                          type="button"
                          variant="secondary"
                          size="lg"
                          disabled={isStarting}
                          isLoading={isStarting && startingTarget === "weak"}
                          loadingText="Menyiapkan..."
                          icon={
                            <TargetIcon className="h-4 w-4 text-[var(--accent)]" />
                          }
                          onClick={() => void handleStartSession(true)}
                        >
                          Latih Ulang Kata Salah (
                          <span className="font-mono-nums">
                            {weakWordsCount}
                          </span>
                          )
                        </StatefulActionButton>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Area Data Bawah Terbuka (Tanpa Kotak Tabel CRUD) */}
            <div className="space-y-4">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <div
                  role="tablist"
                  aria-label="Data HSK"
                  className="studio-liquid-pill inline-flex items-center gap-1 rounded-xl p-1"
                >
                  {(
                    [
                      {
                        id: "weak" as const,
                        label: "Perlu Diulang",
                        count: weakWords.length,
                      },
                      {
                        id: "history" as const,
                        label: "Riwayat Sesi",
                        count: recentAttempts.length,
                      },
                    ] as const
                  ).map((tab) => {
                    const active = dataTab === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => setDataTab(tab.id)}
                        className={`relative flex h-9 items-center gap-2 rounded-[9px] px-3.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                          active
                            ? "text-[var(--text-primary)]"
                            : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {active && (
                          <motion.div
                            layoutId="hsk-data-tab-pill"
                            transition={PILL_SPRING}
                            className="studio-segmented-active pointer-events-none absolute inset-0 rounded-[9px]"
                          />
                        )}
                        <span className="relative z-10">{tab.label}</span>
                        <span className="font-mono-nums tabular-nums relative z-10 text-xs text-[var(--text-muted)]">
                          {showPlaceholder ? "—" : tab.count}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {dataTab === "weak" ? (
                  <div className="flex h-9 w-full items-center gap-2 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-3 transition-colors focus-within:border-[var(--accent)] focus-within:bg-[var(--bg-canvas)] sm:w-72">
                    <Search
                      aria-hidden="true"
                      className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]"
                    />
                    <input
                      type="text"
                      value={weakSearch}
                      onChange={(e) => setWeakSearch(e.target.value)}
                      placeholder="Cari Hanzi, pinyin, atau arti..."
                      aria-label="Cari kata lemah"
                      className="h-full min-w-0 flex-1 bg-transparent text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
                    />
                    {weakSearch && (
                      <button
                        type="button"
                        onClick={() => setWeakSearch("")}
                        aria-label="Hapus pencarian"
                        className="inline-flex h-5 w-5 items-center justify-center rounded-md text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)]"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ) : (
                  <div
                    role="group"
                    aria-label="Filter mode riwayat"
                    className="flex flex-wrap items-center gap-1.5"
                  >
                    {HISTORY_FILTER_OPTIONS.map((opt) => {
                      const activeFilter = historyModeFilter === opt.value;
                      return (
                        <button
                          key={opt.value}
                          type="button"
                          onClick={() => setHistoryModeFilter(opt.value)}
                          className={`inline-flex h-9 items-center rounded-xl px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 ${
                            activeFilter
                              ? "studio-liquid-pill-inline font-semibold text-[var(--text-primary)]"
                              : "text-[var(--text-secondary)] hover:bg-[var(--glass-row-hover)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              {showPlaceholder ? (
                <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                  <div className="studio-shimmer h-36 rounded-2xl" />
                  <div className="studio-shimmer h-36 rounded-2xl" />
                  <div className="studio-shimmer h-36 rounded-2xl" />
                  <div className="studio-shimmer h-36 rounded-2xl" />
                </div>
              ) : dataTab === "weak" ? (
                weakWords.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-[var(--border-strong)] px-6 py-10 text-center text-sm text-[var(--text-secondary)]">
                    Belum ada kata salah tercatat. Mulai sesi untuk
                    mengumpulkan ubin kosakata yang perlu diulang.
                  </div>
                ) : filteredWeakWords.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-[var(--border-strong)] px-6 py-10 text-center text-sm text-[var(--text-secondary)]">
                    <p>
                      Tidak ada kosakata yang cocok dengan &ldquo;{weakSearch}
                      &rdquo;.
                    </p>
                    <button
                      type="button"
                      onClick={() => setWeakSearch("")}
                      className="studio-liquid-pill-inline mt-3 inline-flex h-8 items-center rounded-lg px-3 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
                    >
                      Reset Pencarian
                    </button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                    {filteredWeakWords.map((w) => (
                      <div
                        key={w.id}
                        className="hsk-flash-tile perf-list-item flex flex-col justify-between gap-3 rounded-2xl p-4"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-hanzi-display text-2xl font-semibold leading-tight text-[var(--text-primary)]">
                              {w.hanzi}
                            </span>
                            <span
                              className={`font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg border px-2 text-xs font-semibold ${getWrongBadgeClass(
                                w.wrong_count
                              )}`}
                            >
                              {w.wrong_count}&times;
                            </span>
                          </div>

                          {(showPinyin && w.pinyin) || w.level ? (
                            <div className="mt-1.5 flex flex-wrap items-center gap-2">
                              {showPinyin && w.pinyin && (
                                <span className="font-mono-nums text-xs font-medium text-[var(--text-primary)]">
                                  {w.pinyin}
                                </span>
                              )}
                              {w.level && (
                                <span className="font-mono-nums inline-flex items-center rounded-md border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-muted)]">
                                  HSK {w.level}
                                </span>
                              )}
                            </div>
                          ) : null}

                          <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {w.definition}
                          </p>
                        </div>

                        <div className="flex items-center justify-end border-t border-[var(--border-soft)] pt-2.5">
                          <InspectHanziButton
                            label="Bedah"
                            compact
                            onClick={() => onInspectHanzi(w.hanzi)}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )
              ) : recentAttempts.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[var(--border-strong)] px-6 py-10 text-center text-sm text-[var(--text-secondary)]">
                  Belum ada riwayat percobaan tersimpan.
                </div>
              ) : filteredAttempts.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[var(--border-strong)] px-6 py-10 text-center text-sm text-[var(--text-secondary)]">
                  Belum ada sesi untuk filter mode ini.
                </div>
              ) : (
                <div className="space-y-2">
                  {filteredAttempts.map((att) => {
                    const tone = getScoreTone(att.score_percent);
                    const barWidth = Math.max(
                      4,
                      Math.min(100, att.score_percent)
                    );
                    return (
                      <div
                        key={att.id}
                        className="hsk-history-strip perf-list-item flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3.5 sm:flex-nowrap"
                      >
                        <div className="flex min-w-[160px] items-center gap-2.5">
                          <span
                            aria-hidden="true"
                            className={`h-2 w-2 shrink-0 rounded-full ${tone.dotClass}`}
                          />
                          <span className="font-mono-nums inline-flex h-6 items-center rounded-md border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2 text-xs font-bold text-[var(--text-primary)]">
                            HSK {att.level}
                          </span>
                          <span className="text-sm font-medium capitalize text-[var(--text-secondary)]">
                            {att.mode}
                          </span>
                        </div>

                        <div className="flex flex-1 items-center gap-3 sm:justify-center">
                          <span className="font-mono-nums tabular-nums text-xs font-medium text-[var(--text-muted)]">
                            {att.correct_count}/{att.total_questions}
                          </span>
                          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-[var(--border-soft)] sm:w-32">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${barWidth}%`,
                                backgroundColor: tone.strokeColor,
                              }}
                            />
                          </div>
                          <span
                            className={`font-mono-nums tabular-nums min-w-[38px] text-xs font-bold ${tone.textClass}`}
                          >
                            {att.score_percent.toFixed(0)}%
                          </span>
                        </div>

                        <span className="font-mono-nums tabular-nums text-right text-xs text-[var(--text-muted)] sm:min-w-[54px]">
                          {formatAttemptTime(att.created_at)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </motion.div>
        )}

        {/* FASE 2: ZEN FOCUS MODE */}
        {phase === "playing" && session && activeQuestion && (
          <motion.div
            key="hsk-phase-playing"
            variants={phaseVariants}
            initial="enter"
            animate="center"
            exit="exit"
            className="mx-auto max-w-3xl space-y-6 py-2"
          >
            {/* Baris Atas Zen Focus Mode */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
                <div className="flex items-center gap-2.5">
                  <span className="font-mono-nums font-bold text-[var(--text-primary)]">
                    HSK {session.session_meta.level}
                  </span>
                  <span className="text-[var(--text-muted)]">&bull;</span>
                  <span className="capitalize text-[var(--text-secondary)]">
                    {session.session_meta.mode}
                  </span>
                  <span className="text-[var(--text-muted)]">&bull;</span>
                  <span className="font-mono-nums text-[var(--text-secondary)]">
                    Soal {currentIdx + 1} / {session.questions.length}
                  </span>
                </div>

                <div className="flex items-center gap-4">
                  {session.session_meta.mode === "ujian" &&
                    secondsLeft !== null && (
                      <span
                        className={`font-mono-nums inline-flex items-center gap-1.5 text-base font-bold ${
                          secondsLeft <= 30
                            ? "animate-pulse text-[var(--danger-text)]"
                            : "text-[var(--warn-text)]"
                        }`}
                      >
                        <ClockIcon className="h-4 w-4" />
                        <span>{formatTimer(secondsLeft)}</span>
                      </span>
                    )}

                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={() => {
                      setPhase("config");
                      setSession(null);
                      setSecondsLeft(null);
                    }}
                    className="rounded-lg px-2 py-1 text-sm font-medium text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:opacity-45"
                  >
                    Akhiri Sesi
                  </button>
                </div>
              </div>

              {/* Spring Progress Bar */}
              <div className="h-1 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                <motion.div
                  initial={false}
                  animate={{
                    width: `${
                      ((currentIdx + 1) / session.questions.length) * 100
                    }%`,
                  }}
                  transition={CARD_SPRING}
                  className="h-full rounded-full bg-[var(--accent)]"
                />
              </div>
            </div>

            {/* Kartu Tengah Lapang dengan Transisi Soal Horizontal */}
            <SpotlightCard
              variant="elevated"
              className="overflow-hidden p-6 lg:p-8"
            >
              <AnimatePresence mode="wait" custom={questionDir} initial={false}>
                <motion.div
                  key={activeQuestion.id}
                  custom={questionDir}
                  variants={questionSlideVariants}
                  initial="enter"
                  animate="center"
                  exit="exit"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="studio-micro-label">
                      {activeQuestion.question_type === "hanzi_to_def"
                        ? "Tebak Arti dari Hanzi"
                        : activeQuestion.question_type === "def_to_hanzi"
                        ? "Pilih Hanzi yang Tepat"
                        : "Identifikasi Kelas Kata"}
                    </span>
                    <span className="font-mono-nums text-xs font-medium text-[var(--text-muted)]">
                      {answeredCount}/{session.questions.length} dijawab
                    </span>
                  </div>

                  {/* Hanzi Hero Serif */}
                  {activeQuestion.question_type !== "def_to_hanzi" && (
                    <div className="my-7 text-center">
                      <p className="font-hanzi-display text-6xl font-bold tracking-tight text-[var(--text-primary)] lg:text-7xl">
                        {activeQuestion.hanzi}
                      </p>
                      {session.session_meta.show_pinyin &&
                        activeQuestion.pinyin && (
                          <p className="font-mono-nums mt-3 text-base font-medium text-[var(--accent)] lg:text-lg">
                            {activeQuestion.pinyin}
                          </p>
                        )}
                    </div>
                  )}

                  <p
                    className={`font-hanzi-body text-lg font-semibold leading-relaxed text-[var(--text-primary)] lg:text-xl ${
                      activeQuestion.question_type !== "def_to_hanzi"
                        ? "text-center text-[var(--text-secondary)]"
                        : "my-6"
                    }`}
                  >
                    {activeQuestion.prompt}
                  </p>

                  {/* Tautan kecil Intip Hint (khusus Mode Latihan) */}
                  {session.session_meta.mode === "latihan" && (
                    <div className="mt-4 text-center">
                      <button
                        type="button"
                        onClick={() =>
                          setRevealedHints((prev) => ({
                            ...prev,
                            [activeQuestion.id]: !prev[activeQuestion.id],
                          }))
                        }
                        className="rounded-sm text-sm font-medium text-[var(--text-muted)] underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40"
                      >
                        {revealedHints[activeQuestion.id]
                          ? "Sembunyikan Hint"
                          : "Intip Hint"}
                      </button>

                      {revealedHints[activeQuestion.id] && (
                        <motion.p
                          initial={{ opacity: 0, y: -4 }}
                          animate={{ opacity: 1, y: 0 }}
                          className="mt-3 rounded-xl bg-[var(--warn-bg)] px-4 py-2.5 text-sm text-[var(--warn-text)]"
                        >
                          Pinyin:{" "}
                          <span className="font-mono-nums font-semibold">
                            {activeQuestion.pinyin || "-"}
                          </span>
                          {activeQuestion.hint ? ` · ${activeQuestion.hint}` : ""}
                        </motion.p>
                      )}
                    </div>
                  )}

                  {/* 4 Kartu Pilihan Jawaban dengan Pintasan 1-4 + Hover Lift & Tap */}
                  <div className="mt-7 grid gap-3 sm:grid-cols-2">
                    {activeQuestion.options.map((opt, optIdx) => {
                      const userChoice = selectedAnswers[activeQuestion.id];
                      const isSelected = userChoice === opt;
                      const isLatihan =
                        session.session_meta.mode === "latihan";
                      const isAnswered = Boolean(userChoice);
                      const isCorrectOption =
                        opt === activeQuestion.correct_answer;
                      const lockedOption =
                        isSubmitting || (isLatihan && isAnswered);

                      let cardClass =
                        "border-[var(--border-soft)] bg-[var(--bg-subtle)] text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--glass-row-hover)]";

                      if (isLatihan && isAnswered) {
                        if (isCorrectOption) {
                          cardClass =
                            "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]";
                        } else if (isSelected) {
                          cardClass =
                            "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]";
                        } else {
                          cardClass =
                            "border-[var(--border-soft)] bg-transparent text-[var(--text-muted)] opacity-60";
                        }
                      } else if (isSelected) {
                        cardClass =
                          "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text-primary)]";
                      }

                      return (
                        <motion.button
                          key={`${activeQuestion.id}-${optIdx}`}
                          type="button"
                          disabled={lockedOption}
                          whileHover={!lockedOption ? { y: -2 } : undefined}
                          whileTap={!lockedOption ? { scale: 0.985 } : undefined}
                          transition={CARD_SPRING}
                          onClick={() =>
                            setSelectedAnswers((prev) => ({
                              ...prev,
                              [activeQuestion.id]: opt,
                            }))
                          }
                          className={`flex items-center gap-3.5 rounded-xl border px-4 py-4 text-left text-[15px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 lg:text-base ${cardClass}`}
                        >
                          <kbd className="font-mono-nums inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] text-xs font-semibold text-[var(--text-secondary)]">
                            {optIdx + 1}
                          </kbd>
                          <span className="font-hanzi-body font-medium leading-snug">
                            {opt}
                          </span>
                        </motion.button>
                      );
                    })}
                  </div>

                  {/* Umpan balik langsung Mode Latihan */}
                  {session.session_meta.mode === "latihan" &&
                    selectedAnswers[activeQuestion.id] && (
                      <motion.div
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={CARD_SPRING}
                        className={`mt-5 rounded-xl border px-4 py-3.5 text-sm ${
                          selectedAnswers[activeQuestion.id] ===
                          activeQuestion.correct_answer
                            ? "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-text)]"
                            : "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]"
                        }`}
                      >
                        <p className="font-semibold">
                          {selectedAnswers[activeQuestion.id] ===
                          activeQuestion.correct_answer
                            ? "Benar!"
                            : `Kurang tepat. Jawaban benar: ${activeQuestion.correct_answer}`}
                        </p>
                        <p className="font-hanzi-body mt-1 text-[var(--text-secondary)]">
                          {activeQuestion.hanzi} (
                          <span className="font-mono-nums">
                            {activeQuestion.pinyin}
                          </span>
                          ) — {activeQuestion.definition}
                        </p>
                      </motion.div>
                    )}
                </motion.div>
              </AnimatePresence>
            </SpotlightCard>

            {/* Kontrol Navigasi Bawah (Pola 2: Satu Tombol Utama Dinamis h-11) */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 text-sm">
                <button
                  type="button"
                  disabled={currentIdx === 0 || isSubmitting}
                  onClick={() => {
                    setQuestionDir(-1);
                    setCurrentIdx((i) => Math.max(0, i - 1));
                  }}
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl px-3 font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:pointer-events-none disabled:opacity-40"
                >
                  &larr; Sebelumnya
                </button>
                <span className="hidden text-xs text-[var(--text-muted)] md:inline">
                  Pintasan: <kbd className="font-mono-nums">1–4</kbd> pilih
                  &middot; <kbd className="font-mono-nums">Enter</kbd>{" "}
                  {isLastQuestion ? "selesai" : "lanjut"}
                </span>
              </div>

              {!isLastQuestion ? (
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => {
                    setQuestionDir(1);
                    setCurrentIdx((i) =>
                      Math.min(session.questions.length - 1, i + 1)
                    );
                  }}
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-xl border border-black/10 bg-[#141413] px-5 text-sm font-semibold text-[#FAF9F6] shadow-[0_1px_2px_rgba(0,0,0,0.08)] transition-[background-color,border-color,color,opacity,box-shadow] duration-200 hover:border-[var(--accent)] hover:bg-[var(--accent)] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]/40 disabled:pointer-events-none disabled:opacity-45 dark:border-white/15 dark:bg-[#FAF9F6] dark:text-[#141413] dark:hover:border-[var(--accent)] dark:hover:bg-[var(--accent)] dark:hover:text-white"
                >
                  <span>Berikutnya</span>
                  <span aria-hidden="true">&rarr;</span>
                </button>
              ) : (
                <StatefulActionButton
                  type="button"
                  variant="primary"
                  size="lg"
                  isLoading={isSubmitting}
                  loadingText="Menilai..."
                  icon={<CheckCircleIcon className="h-4 w-4" />}
                  onClick={() =>
                    void submitSessionEvaluation(session, selectedAnswers)
                  }
                >
                  Selesai &amp; Lihat Hasil
                </StatefulActionButton>
              )}
            </div>
          </motion.div>
        )}

        {/* FASE 3: HASIL & DIAGNOSTIK */}
        {phase === "result" && evaluation && (
          <motion.div
            key="hsk-phase-result"
            variants={phaseVariants}
            initial="enter"
            animate="center"
            exit="exit"
          >
            <motion.div
              variants={resultContainerVariants}
              initial="hidden"
              animate="visible"
              className="space-y-5"
            >
              {/* Kartu Skor */}
              <motion.div variants={resultUnfoldVariants}>
                {(() => {
                  const evalTone = getScoreTone(evaluation.score_percent);
                  return (
                    <div className="studio-glass-accent-ribbon flex flex-wrap items-center justify-between gap-5 rounded-2xl p-6 lg:p-7">
                      <div className="flex items-center gap-5">
                        <AccuracyRingSvg percent={evaluation.score_percent} />
                        <div>
                          <div className="flex items-center gap-2.5">
                            <span className="studio-micro-label">Skor Sesi</span>
                            <span
                              className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-0.5 text-[11px] font-semibold ${evalTone.pillClass}`}
                            >
                              <span
                                aria-hidden="true"
                                className={`h-1.5 w-1.5 rounded-full ${evalTone.dotClass}`}
                              />
                              <span>{evalTone.label}</span>
                            </span>
                          </div>
                          <p className="font-mono-nums tabular-nums mt-1 text-4xl font-bold tracking-tight text-[var(--text-primary)] lg:text-5xl">
                            {evaluation.score_percent.toFixed(1)}%
                          </p>
                          <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
                            <span className="font-mono-nums tabular-nums font-semibold text-[var(--ok-text)]">
                              {evaluation.correct_count} benar
                            </span>{" "}
                            &bull;{" "}
                            <span className="font-mono-nums tabular-nums font-semibold text-[var(--danger-text)]">
                              {evaluation.wrong_count} salah
                            </span>{" "}
                            dari{" "}
                            <span className="font-mono-nums tabular-nums">
                              {evaluation.total_questions}
                            </span>{" "}
                            soal
                          </p>
                        </div>
                      </div>

                      <StatefulActionButton
                        type="button"
                        variant="primary"
                        size="lg"
                        icon={<RefreshIcon className="h-4 w-4" />}
                        onClick={() => setPhase("config")}
                      >
                        Mulai Sesi Baru
                      </StatefulActionButton>
                    </div>
                  );
                })()}
              </motion.div>

              {/* Blok Evaluasi & Saran Latihan */}
              <motion.div variants={resultUnfoldVariants}>
                <div className="studio-glass-panel rounded-2xl p-6 lg:p-7">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Evaluasi &amp; Saran Latihan
                  </h3>
                  <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-[var(--text-primary)] lg:text-[15px]">
                    {evaluation.ai_feedback}
                  </p>

                  {evaluation.weakness_summary.dominant_weak_pos && (
                    <p className="mt-3.5 text-sm text-[var(--text-secondary)]">
                      <span className="font-semibold text-[var(--text-primary)]">
                        Pola Kelemahan Utama:
                      </span>{" "}
                      {evaluation.weakness_summary.dominant_weak_pos}
                    </p>
                  )}

                  {evaluation.weakness_summary.homograph_notes.length > 0 && (
                    <div className="mt-4 border-t border-[var(--border-soft)] pt-4 text-sm">
                      <p className="font-semibold text-[var(--text-primary)]">
                        Catatan Homograf (Lafal Ganda):
                      </p>
                      <ul className="mt-1.5 space-y-1 text-[var(--text-secondary)]">
                        {evaluation.weakness_summary.homograph_notes.map(
                          (note) => (
                            <li
                              key={note.hanzi}
                              className="font-hanzi-body text-base"
                            >
                              <strong className="text-[var(--accent)]">
                                {note.hanzi}
                              </strong>
                              :{" "}
                              <span className="font-mono-nums text-sm">
                                {note.readings.join(" · ")}
                              </span>
                            </li>
                          )
                        )}
                      </ul>
                    </div>
                  )}

                  {evaluation.weakness_summary.recommended_hanzi_drill.length >
                    0 && (
                    <div className="mt-4 flex flex-wrap items-center gap-2.5 border-t border-[var(--border-soft)] pt-4 text-sm">
                      <span className="text-[var(--text-muted)]">
                        Bedah cepat:
                      </span>
                      {evaluation.weakness_summary.recommended_hanzi_drill.map(
                        (ch) => (
                          <InspectHanziButton
                            key={ch}
                            label={ch}
                            compact
                            onClick={() => onInspectHanzi(ch)}
                            className="font-hanzi-body text-sm font-semibold"
                          />
                        )
                      )}
                    </div>
                  )}
                </div>
              </motion.div>

              {/* Review Jawaban Salah — Ubin Konsisten .hsk-flash-tile */}
              <motion.div variants={resultUnfoldVariants}>
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                      Review Jawaban Salah
                    </h3>
                    <span className="font-mono-nums tabular-nums inline-flex h-6 items-center rounded-lg border border-[var(--border-soft)] bg-[var(--bg-subtle)] px-2.5 text-xs font-semibold text-[var(--text-secondary)]">
                      {evaluation.wrong_items.length} item
                    </span>
                  </div>

                  {evaluation.wrong_items.length === 0 ? (
                    <div className="hsk-flash-tile rounded-2xl p-6">
                      <p className="rounded-xl border border-[var(--ok-border)] bg-[var(--ok-bg)] px-4 py-3 text-sm font-medium text-[var(--ok-text)]">
                        Sempurna — seluruh jawaban Anda benar pada sesi ini.
                      </p>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
                      {evaluation.wrong_items.map((item, idx) => (
                        <div
                          key={`${item.hanzi}-${idx}`}
                          className="hsk-flash-tile flex flex-col justify-between gap-3 rounded-2xl p-4"
                        >
                          <div>
                            <div className="flex items-start justify-between gap-3">
                              <div className="flex items-center gap-3">
                                <span className="studio-hanzi-tile font-hanzi-display inline-flex h-11 min-w-[44px] shrink-0 items-center justify-center rounded-xl px-2.5 text-lg font-semibold text-[var(--text-primary)]">
                                  {item.hanzi}
                                </span>
                                <div>
                                  {item.pinyin && (
                                    <p className="font-mono-nums text-xs font-medium text-[var(--text-primary)]">
                                      {item.pinyin}
                                    </p>
                                  )}
                                  {item.part_of_speech && (
                                    <p className="text-[11px] text-[var(--text-muted)]">
                                      {item.part_of_speech}
                                    </p>
                                  )}
                                </div>
                              </div>

                              <InspectHanziButton
                                label="Bedah Goresan"
                                compact
                                onClick={() => onInspectHanzi(item.hanzi)}
                              />
                            </div>

                            <p className="mt-2.5 text-sm leading-relaxed text-[var(--text-secondary)]">
                              {item.definition}
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-soft)] pt-2.5 text-xs">
                            <span className="font-medium text-[var(--danger-text)]">
                              Anda: {item.user_answer || "(Kosong)"}
                            </span>
                            <span className="font-semibold text-[var(--ok-text)]">
                              Benar: {item.correct_answer}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </motion.div>

              <motion.div variants={resultUnfoldVariants}>
                <HskProgressRibbon
                  progress={progress}
                  isLoading={isLoadingProgress}
                />
              </motion.div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function HskProgressRibbon({
  progress,
  isLoading,
}: {
  progress: HskProgressResponse | null;
  isLoading: boolean;
}) {
  const showPlaceholder = isLoading && !progress;
  const stats = progress?.stats ?? {
    total_attempts: 0,
    avg_score: 0,
    best_score: 0,
    total_weak_words: 0,
  };

  if (showPlaceholder) {
    return (
      <div className="studio-glass-accent-ribbon rounded-2xl p-5 lg:p-6">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="flex items-center gap-4">
            <div className="studio-shimmer h-[68px] w-[68px] shrink-0 rounded-full" />
            <div className="space-y-2">
              <div className="studio-shimmer h-5 w-44 rounded-lg" />
              <div className="studio-shimmer h-4 w-72 rounded-lg" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-6">
            <div className="studio-shimmer h-12 w-24 rounded-xl" />
            <div className="studio-shimmer h-12 w-24 rounded-xl" />
            <div className="studio-shimmer h-12 w-24 rounded-xl" />
          </div>
        </div>
      </div>
    );
  }

  const hasAttempts = stats.total_attempts > 0;
  const summaryText = hasAttempts
    ? stats.total_weak_words > 0
      ? `Skor terbaik ${stats.best_score.toFixed(1)}% · ${stats.total_weak_words} kata siap dilatihkan ulang`
      : `Skor terbaik ${stats.best_score.toFixed(1)}% · Seluruh kata terjawab rapi`
    : "Mulai sesi pertama untuk melacak progres Anda";

  return (
    <div className="studio-glass-accent-ribbon rounded-2xl p-5 lg:p-6">
      <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
        <div className="flex items-center gap-4 sm:gap-5">
          <AccuracyRingSvg percent={stats.avg_score} hasData={hasAttempts} />
          <div className="min-w-0">
            <p className="text-base font-semibold tracking-tight text-[var(--text-primary)] lg:text-lg">
              Progres HSK Anda
            </p>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {summaryText}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-3 divide-x divide-[var(--border-soft)] border-t border-[var(--border-soft)] pt-4 lg:border-t-0 lg:pt-0">
          <div className="pr-4 sm:px-6 lg:first:pl-0">
            <p className="text-xs font-medium text-[var(--text-muted)]">
              Total Sesi
            </p>
            <p className="font-mono-nums tabular-nums mt-1 text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              {stats.total_attempts}
            </p>
          </div>

          <div className="px-4 sm:px-6">
            <p className="text-xs font-medium text-[var(--text-muted)]">
              Skor Terbaik
            </p>
            <p
              className={`font-mono-nums tabular-nums mt-1 text-2xl font-bold tracking-tight ${
                stats.best_score >= 80
                  ? "text-[var(--ok-text)]"
                  : "text-[var(--text-primary)]"
              }`}
            >
              {hasAttempts ? `${stats.best_score.toFixed(1)}%` : "—"}
            </p>
          </div>

          <div className="pl-4 sm:px-6 lg:pr-0">
            <p className="text-xs font-medium text-[var(--text-muted)]">
              Kata Lemah
            </p>
            <p
              className={`font-mono-nums tabular-nums mt-1 text-2xl font-bold tracking-tight ${
                stats.total_weak_words > 0
                  ? "text-[var(--accent)]"
                  : "text-[var(--text-primary)]"
              }`}
            >
              {stats.total_weak_words}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
