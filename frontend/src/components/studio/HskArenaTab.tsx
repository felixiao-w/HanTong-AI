"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircleIcon,
  ClockIcon,
  RefreshIcon,
  TargetIcon,
} from "@/components/Icons";
import { InteractiveHoverButton } from "@/components/ui/interactive-hover-button";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import { StudioErrorBanner } from "@/components/studio/StudioControls";
import {
  ApiError,
  createHskSession,
  evaluateHskSession,
  getHskProgress,
} from "@/lib/api";
import {
  CARD_SPRING,
  phaseVariants,
  PILL_SPRING,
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
}: HskArenaTabProps) {
  const [level, setLevel] = useState<HskLevel>("1");
  const [mode, setMode] = useState<HskMode>("latihan");
  const [posFilter, setPosFilter] = useState<HskPosFilter>("all");
  const [questionCount, setQuestionCount] = useState<number>(5);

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
  const answersRef = useRef<Record<number, string>>({});
  answersRef.current = selectedAnswers;

  useEffect(() => {
    onZenModeChange(phase === "playing");
  }, [phase, onZenModeChange]);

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
        } else if (session && answersRef.current[question.id]) {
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

  const weakWordsCount = progress?.stats.total_weak_words ?? 0;
  const activeQuestion =
    phase === "playing" && session ? session.questions[currentIdx] : null;
  const answeredCount = session
    ? session.questions.filter((q) => Boolean(selectedAnswers[q.id])).length
    : 0;

  return (
    <div className="space-y-6">
      <StudioErrorBanner message={errorMsg} onDismiss={() => setErrorMsg("")} />

      <AnimatePresence mode="wait" initial={false}>
        {/* FASE 1: SETUP (2-Column Editorial Full-Canvas Layout) */}
        {phase === "config" && (
          <motion.div
            key="hsk-phase-config"
            variants={phaseVariants}
            initial="enter"
            animate="center"
            exit="exit"
            className="space-y-6"
          >
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <SpotlightCard variant="elevated" className="space-y-6 p-6 lg:p-8">
                {/* Level Segmented Strip dengan Spring Slider */}
                <div>
                  <label className="studio-micro-label mb-2.5 block">
                    Level HSK
                  </label>
                  <div className="studio-segmented grid w-full grid-cols-7">
                    {HSK_LEVEL_OPTIONS.map((opt) => {
                      const active = level === opt.value;
                      return (
                        <button
                          key={opt.value}
                          type="button"
                          onClick={() => setLevel(opt.value)}
                          className={`relative flex h-11 items-center justify-center rounded-xl text-sm font-semibold transition-colors font-mono-nums ${
                            active
                              ? "text-[var(--text-primary)]"
                              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          {active && (
                            <motion.div
                              layoutId="hsk-level-active-pill"
                              transition={PILL_SPRING}
                              className="pointer-events-none absolute inset-0 rounded-xl bg-[var(--bg-canvas)] shadow-sm ring-1 ring-[var(--border-soft)]"
                            />
                          )}
                          <span className="relative z-10">{opt.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Mode Cards */}
                <div>
                  <label className="studio-micro-label mb-2.5 block">
                    Mode Sesi
                  </label>
                  <div className="grid gap-3 sm:grid-cols-3">
                    {MODE_OPTIONS.map((opt) => {
                      const active = mode === opt.value;
                      return (
                        <motion.button
                          key={opt.value}
                          type="button"
                          whileHover={{ y: -2 }}
                          whileTap={{ scale: 0.985 }}
                          transition={CARD_SPRING}
                          onClick={() => handleSelectMode(opt.value)}
                          className={`relative overflow-hidden rounded-xl border px-4 py-4 text-left transition-colors ${
                            active
                              ? "border-transparent bg-transparent"
                              : "border-[var(--border-soft)] bg-[var(--bg-subtle)]/50 hover:border-[var(--border-strong)]"
                          }`}
                        >
                          {active && (
                            <motion.div
                              layoutId="hsk-mode-active-card"
                              transition={PILL_SPRING}
                              className="pointer-events-none absolute inset-0 rounded-xl border border-[var(--accent)] bg-[var(--accent-soft)] shadow-[inset_0_1px_0_rgba(255,255,255,0.45)] dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                            />
                          )}
                          <div className="relative z-10">
                            <p className="text-base font-semibold text-[var(--text-primary)]">
                              {opt.label}
                            </p>
                            <p className="mt-1 text-sm leading-snug text-[var(--text-secondary)]">
                              {opt.desc}
                            </p>
                          </div>
                        </motion.button>
                      );
                    })}
                  </div>
                </div>

                {/* Fokus Materi & Jumlah Soal */}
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
                      className="studio-select h-12 w-full"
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
                      onChange={(e) => setQuestionCount(Number(e.target.value))}
                      className="studio-select font-mono-nums h-12 w-full"
                    >
                      {COUNT_OPTIONS.map((cnt) => (
                        <option key={cnt} value={cnt}>
                          {cnt} Pertanyaan
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Tombol CTA Primer + Latih Ulang */}
                <div className="flex flex-wrap items-center gap-3 border-t border-[var(--border-soft)] pt-5">
                  <InteractiveHoverButton
                    text="Mulai Sesi"
                    loadingText="Menyiapkan..."
                    variant="accent"
                    shape="rounded"
                    size="lg"
                    disabled={isStarting}
                    isLoading={isStarting && startingTarget === "normal"}
                    onClick={() => void handleStartSession(false)}
                  />

                  {weakWordsCount > 0 && (
                    <StatefulActionButton
                      type="button"
                      variant="secondary"
                      size="lg"
                      disabled={isStarting}
                      isLoading={isStarting && startingTarget === "weak"}
                      loadingText="Menyiapkan..."
                      icon={<TargetIcon className="h-4 w-4 text-[var(--accent)]" />}
                      onClick={() => void handleStartSession(true)}
                    >
                      Latih Ulang Kata Salah (
                      <span className="font-mono-nums">{weakWordsCount}</span>)
                    </StatefulActionButton>
                  )}
                </div>
                </SpotlightCard>
              </div>

              <div className="lg:col-span-5">
                <HskProgressSidebar
                  progress={progress}
                  isLoading={isLoadingProgress}
                  onInspectHanzi={onInspectHanzi}
                />
              </div>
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
                    className="text-sm font-medium text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)]"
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
              className="overflow-hidden p-6 sm:p-8 lg:p-10"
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
                        className="text-sm font-medium text-[var(--text-muted)] underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--text-primary)]"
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
                        "border-[var(--border-soft)] bg-[var(--bg-subtle)]/45 text-[var(--text-primary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-subtle)]";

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
                          className={`flex items-center gap-3.5 rounded-xl border px-4 py-4 text-left text-[15px] transition-colors lg:text-base ${cardClass}`}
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

            {/* Kontrol Navigasi Bawah */}
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-5 text-sm">
                <button
                  type="button"
                  disabled={currentIdx === 0 || isSubmitting}
                  onClick={() => {
                    setQuestionDir(-1);
                    setCurrentIdx((i) => Math.max(0, i - 1));
                  }}
                  className="font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] disabled:opacity-35"
                >
                  &larr; Sebelumnya
                </button>
                <button
                  type="button"
                  disabled={
                    currentIdx >= session.questions.length - 1 || isSubmitting
                  }
                  onClick={() => {
                    setQuestionDir(1);
                    setCurrentIdx((i) =>
                      Math.min(session.questions.length - 1, i + 1)
                    );
                  }}
                  className="font-medium text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)] disabled:opacity-35"
                >
                  Berikutnya &rarr;
                </button>
                <span className="hidden text-xs text-[var(--text-muted)] sm:inline">
                  Pintasan: <kbd className="font-mono-nums">1–4</kbd> pilih
                  &bull; <kbd className="font-mono-nums">Enter</kbd> lanjut
                </span>
              </div>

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
                {session.session_meta.mode === "ujian"
                  ? "Kumpulkan Ujian"
                  : "Lihat Hasil"}
              </StatefulActionButton>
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
              className="grid gap-6 lg:grid-cols-12"
            >
              <div className="space-y-6 lg:col-span-7">
                {/* Kartu Skor */}
                <motion.div variants={resultUnfoldVariants}>
                  <SpotlightCard
                    variant="elevated"
                    className="flex flex-wrap items-center justify-between gap-4 p-6 lg:p-8"
                  >
                  <div>
                    <span className="studio-micro-label">Skor Sesi</span>
                    <p className="font-mono-nums mt-1.5 text-5xl font-bold tracking-tight text-[var(--text-primary)] lg:text-6xl">
                      {evaluation.score_percent.toFixed(1)}%
                    </p>
                    <p className="mt-2 text-sm text-[var(--text-secondary)]">
                      <span className="font-mono-nums font-semibold text-[var(--ok-text)]">
                        {evaluation.correct_count} benar
                      </span>{" "}
                      &bull;{" "}
                      <span className="font-mono-nums font-semibold text-[var(--danger-text)]">
                        {evaluation.wrong_count} salah
                      </span>{" "}
                      dari{" "}
                      <span className="font-mono-nums">
                        {evaluation.total_questions}
                      </span>{" "}
                      soal
                    </p>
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
                  </SpotlightCard>
                </motion.div>

                {/* Blok Evaluasi Latihan */}
                <motion.div variants={resultUnfoldVariants}>
                  <SpotlightCard variant="inset" className="p-6 lg:p-7">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Evaluasi Latihan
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
                          <button
                            key={ch}
                            type="button"
                            onClick={() => onInspectHanzi(ch)}
                            className="font-hanzi-body text-base font-semibold text-[var(--accent)] underline decoration-dotted underline-offset-4 transition-colors hover:text-[var(--accent-hover)]"
                          >
                            {ch} &rarr;
                          </button>
                        )
                      )}
                    </div>
                  )}
                  </SpotlightCard>
                </motion.div>

                {/* Daftar Review Jawaban Salah */}
                <motion.div variants={resultUnfoldVariants}>
                  <SpotlightCard variant="surface" className="p-6 lg:p-8">
                  <div className="border-b border-[var(--border-soft)] pb-4">
                    <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
                      Review Jawaban Salah (
                      <span className="font-mono-nums">
                        {evaluation.wrong_items.length}
                      </span>
                      )
                    </h3>
                  </div>

                  {evaluation.wrong_items.length === 0 ? (
                    <p className="mt-4 rounded-xl bg-[var(--ok-bg)] px-4 py-3 text-sm font-medium text-[var(--ok-text)]">
                      Sempurna — seluruh jawaban Anda benar pada sesi ini.
                    </p>
                  ) : (
                    <div className="divide-y divide-[var(--border-soft)]">
                      {evaluation.wrong_items.map((item, idx) => (
                        <div
                          key={`${item.hanzi}-${idx}`}
                          className="flex flex-wrap items-center justify-between gap-4 py-4"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-baseline gap-2.5">
                              <span className="font-hanzi-body text-xl font-bold text-[var(--text-primary)] lg:text-2xl">
                                {item.hanzi}
                              </span>
                              {item.pinyin && (
                                <span className="font-mono-nums text-sm text-[var(--text-secondary)]">
                                  {item.pinyin}
                                </span>
                              )}
                              {item.part_of_speech && (
                                <span className="text-xs text-[var(--text-muted)]">
                                  ({item.part_of_speech})
                                </span>
                              )}
                            </div>
                            <p className="mt-1 text-sm text-[var(--text-secondary)]">
                              {item.definition}
                            </p>
                            <p className="mt-1.5 text-sm">
                              <span className="text-[var(--danger-text)]">
                                Anda: {item.user_answer || "(Kosong)"}
                              </span>
                              <span className="mx-2 text-[var(--text-muted)]">
                                &bull;
                              </span>
                              <span className="font-medium text-[var(--ok-text)]">
                                Benar: {item.correct_answer}
                              </span>
                            </p>
                          </div>

                          <button
                            type="button"
                            onClick={() => onInspectHanzi(item.hanzi)}
                            className="shrink-0 text-sm font-semibold text-[var(--accent)] transition-colors hover:text-[var(--accent-hover)]"
                          >
                            Bedah Goresan &rarr;
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  </SpotlightCard>
                </motion.div>
              </div>

              <motion.div
                variants={resultUnfoldVariants}
                className="lg:col-span-5"
              >
                <HskProgressSidebar
                  progress={progress}
                  isLoading={isLoadingProgress}
                  onInspectHanzi={onInspectHanzi}
                />
              </motion.div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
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
  const showPlaceholder = isLoading && !progress;
  const stats = progress?.stats ?? {
    total_attempts: 0,
    avg_score: 0,
    best_score: 0,
    total_weak_words: 0,
  };
  const weakWords = progress?.weak_words ?? [];
  const recentAttempts = progress?.recent_attempts ?? [];

  return (
    <SpotlightCard variant="surface" className="space-y-6 p-6 lg:p-8">
      <div className="border-b border-[var(--border-soft)] pb-4">
        <h3 className="text-base font-semibold text-[var(--text-primary)] lg:text-lg">
          Progres &amp; Kata Lemah
        </h3>
      </div>

      {/* Hairline Bento Metric Matrix 2x2 */}
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-[var(--border-soft)] bg-[var(--border-soft)]">
        <div className="bg-[var(--bg-canvas)] p-4 transition-colors hover:bg-[var(--bg-subtle)]/35">
          <p className="text-xs font-medium text-[var(--text-muted)]">
            Total Sesi
          </p>
          <p className="font-mono-nums mt-1.5 text-2xl font-bold tracking-tight text-[var(--text-primary)]">
            {showPlaceholder ? (
              <span className="text-[var(--text-muted)]">—</span>
            ) : (
              stats.total_attempts
            )}
          </p>
        </div>

        <div className="bg-[var(--bg-canvas)] p-4 transition-colors hover:bg-[var(--bg-subtle)]/35">
          <p className="text-xs font-medium text-[var(--text-muted)]">
            Rata-Rata
          </p>
          <p className="font-mono-nums mt-1.5 text-2xl font-bold tracking-tight text-[var(--text-primary)]">
            {showPlaceholder ? (
              <span className="text-[var(--text-muted)]">—</span>
            ) : (
              `${stats.avg_score.toFixed(1)}%`
            )}
          </p>
        </div>

        <div className="bg-[var(--bg-canvas)] p-4 transition-colors hover:bg-[var(--bg-subtle)]/35">
          <p className="text-xs font-medium text-[var(--text-muted)]">
            Skor Terbaik
          </p>
          <p className="font-mono-nums mt-1.5 text-2xl font-bold tracking-tight text-[var(--ok-text)]">
            {showPlaceholder ? (
              <span className="text-[var(--text-muted)]">—</span>
            ) : (
              `${stats.best_score.toFixed(1)}%`
            )}
          </p>
        </div>

        <div className="bg-[var(--bg-canvas)] p-4 transition-colors hover:bg-[var(--bg-subtle)]/35">
          <p className="text-xs font-medium text-[var(--text-muted)]">
            Kata Lemah
          </p>
          <p className="font-mono-nums mt-1.5 text-2xl font-bold tracking-tight text-[var(--accent)]">
            {showPlaceholder ? (
              <span className="text-[var(--text-muted)]">—</span>
            ) : (
              stats.total_weak_words
            )}
          </p>
        </div>
      </div>

      {/* Daftar Kata Lemah */}
      <div>
        <p className="studio-micro-label mb-3">
          Perlu Diulang ({showPlaceholder ? "—" : weakWords.length})
        </p>
        {showPlaceholder ? (
          <p className="text-sm text-[var(--text-muted)]">
            Memuat data progres...
          </p>
        ) : weakWords.length === 0 ? (
          <p className="text-sm text-[var(--text-muted)]">
            Belum ada kata salah tercatat.
          </p>
        ) : (
          <div className="custom-thin-scrollbar max-h-60 divide-y divide-[var(--border-soft)] overflow-y-auto pr-1">
            {weakWords.map((w) => (
              <div
                key={w.id}
                className="flex items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="font-hanzi-body text-xl font-bold text-[var(--text-primary)] lg:text-2xl">
                      {w.hanzi}
                    </span>
                    <span className="font-mono-nums text-xs text-[var(--text-secondary)]">
                      {w.pinyin}
                    </span>
                    <span className="font-mono-nums text-xs font-semibold text-[var(--danger-text)]">
                      {w.wrong_count}x
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-sm text-[var(--text-muted)]">
                    {w.definition}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onInspectHanzi(w.hanzi)}
                  className="shrink-0 text-sm font-semibold text-[var(--accent)] transition-colors hover:text-[var(--accent-hover)]"
                >
                  Bedah &rarr;
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Riwayat Terbaru */}
      <div>
        <p className="studio-micro-label mb-3">Riwayat Terbaru</p>
        {showPlaceholder ? (
          <p className="text-sm text-[var(--text-muted)]">
            Memuat riwayat...
          </p>
        ) : recentAttempts.length === 0 ? (
          <p className="text-sm text-[var(--text-muted)]">
            Belum ada riwayat percobaan.
          </p>
        ) : (
          <div className="custom-thin-scrollbar max-h-44 divide-y divide-[var(--border-soft)] overflow-y-auto pr-1">
            {recentAttempts.map((att) => (
              <div
                key={att.id}
                className="flex items-center justify-between py-2 text-sm"
              >
                <span className="text-[var(--text-secondary)]">
                  <strong className="font-mono-nums text-[var(--text-primary)]">
                    HSK {att.level}
                  </strong>{" "}
                  &bull; <span className="capitalize">{att.mode}</span> (
                  <span className="font-mono-nums">
                    {att.correct_count}/{att.total_questions}
                  </span>
                  )
                </span>
                <span
                  className={`font-mono-nums font-semibold ${
                    att.score_percent >= 70
                      ? "text-[var(--ok-text)]"
                      : "text-[var(--danger-text)]"
                  }`}
                >
                  {att.score_percent.toFixed(0)}%
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </SpotlightCard>
  );
}
