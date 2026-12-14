"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft,
  ArrowRight,
  History,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  ApiError,
  type AssistantActionHandoff,
  type AssistantSessionSummary,
  type AssistantStarterItem,
  deleteStudioAssistantSession,
  getStudioAssistantSessionMessages,
  getStudioAssistantSessions,
  getStudioAssistantStarters,
  sendStudioAssistantMessage,
} from "@/lib/api";

export interface StudioAssistantDrawerProps {
  open: boolean;
  activeModule: string;
  showPinyin: boolean;
  onClose: () => void;
  onExecuteHandoff: (handoff: AssistantActionHandoff) => void;
  onUnauthorized: () => void;
}

interface DrawerMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  status?: "ok" | "blocked" | "error";
  actionHandoff?: AssistantActionHandoff | null;
  fromHistory?: boolean;
  pairedUserPrompt?: string;
}

function hasLegacyActionPromise(content: string): boolean {
  return /(klik|tekan|pilih|gunakan)\s+tombol\s+di\s+bawah|tombol\s+di\s+bawah\s+untuk/i.test(
    content
  );
}

type DrawerViewMode = "chat" | "history";

const MONTHS_ID = [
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

function formatRelativeTimeId(isoString: string): string {
  const parsed = new Date(isoString);
  const timeMs = parsed.getTime();
  if (Number.isNaN(timeMs)) {
    return "Baru saja";
  }
  const diffSec = Math.max(0, Math.floor((Date.now() - timeMs) / 1000));
  if (diffSec < 60) {
    return "Baru saja";
  }
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) {
    return `${diffMin} menit lalu`;
  }
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) {
    return `${diffHours} jam lalu`;
  }
  const day = String(parsed.getDate()).padStart(2, "0");
  const month = MONTHS_ID[parsed.getMonth()] ?? "Jan";
  return `${day} ${month}`;
}

function renderInlineFormatting(text: string): ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  if (parts.length === 1) {
    return text;
  }
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return part;
  });
}

export function StudioAssistantDrawer({
  open,
  activeModule,
  showPinyin,
  onClose,
  onExecuteHandoff,
  onUnauthorized,
}: StudioAssistantDrawerProps) {
  const [messages, setMessages] = useState<DrawerMessage[]>([]);
  const [starters, setStarters] = useState<AssistantStarterItem[]>([]);
  const [isLoadingStarters, setIsLoadingStarters] = useState<boolean>(false);
  const [isSending, setIsSending] = useState<boolean>(false);
  const [input, setInput] = useState<string>("");
  const [conversationKey, setConversationKey] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<DrawerViewMode>("chat");
  const [sessions, setSessions] = useState<AssistantSessionSummary[]>([]);
  const [loadingHistory, setLoadingHistory] = useState<boolean>(false);
  const [loadingSessionId, setLoadingSessionId] = useState<string | null>(null);
  const [deletingSessionId, setDeletingSessionId] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const listRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const backdropRef = useRef<HTMLDivElement | null>(null);
  const panelRef = useRef<HTMLElement | null>(null);

  const handleSafeClose = useCallback(() => {
    if (backdropRef.current) {
      backdropRef.current.style.pointerEvents = "none";
    }
    if (
      typeof document !== "undefined" &&
      document.activeElement instanceof HTMLElement &&
      panelRef.current?.contains(document.activeElement)
    ) {
      document.activeElement.blur();
    }
    onClose();
  }, [onClose]);

  const loadSessions = useCallback(async () => {
    setLoadingHistory(true);
    setHistoryError(null);
    try {
      const res = await getStudioAssistantSessions(30);
      setSessions(res.sessions);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setHistoryError(
        err instanceof ApiError
          ? err.message
          : "Gagal memuat riwayat percakapan."
      );
    } finally {
      setLoadingHistory(false);
    }
  }, [onUnauthorized]);

  // Ambil 3 starter kontekstual secara senyap saat drawer dibuka atau tab berpindah saat masih kosong
  useEffect(() => {
    if (!open || messages.length > 0) {
      return;
    }
    let active = true;
    setIsLoadingStarters(true);
    getStudioAssistantStarters(activeModule)
      .then((items) => {
        if (!active) return;
        setStarters(items.slice(0, 3));
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
        }
      })
      .finally(() => {
        if (active) {
          setIsLoadingStarters(false);
        }
      });

    return () => {
      active = false;
    };
  }, [activeModule, open, messages.length, onUnauthorized]);

  // Dengarkan Escape dan fokuskan input tanpa memanipulasi body overflow agar halaman belakang tidak bergeser/berubah font
  useEffect(() => {
    if (!open) {
      setViewMode("chat");
      return;
    }

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        handleSafeClose();
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    const focusTimer = window.setTimeout(() => {
      textareaRef.current?.focus();
    }, 60);

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.clearTimeout(focusTimer);
    };
  }, [open, handleSafeClose]);

  // Auto-scroll ke pesan terbaru saat berada di mode percakapan
  useEffect(() => {
    if (!open || viewMode !== "chat" || !listRef.current) {
      return;
    }
    listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [open, viewMode, messages, isSending]);

  const submitPrompt = useCallback(
    async (rawText: string) => {
      const cleaned = rawText.trim();
      if (!cleaned || isSending) {
        return;
      }

      const userMsg: DrawerMessage = {
        id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        role: "user",
        content: cleaned,
      };
      const recentHistory = messages.slice(-6).map((m) => ({
        role: m.role,
        content: m.content,
      }));

      setMessages((prev) => [...prev, userMsg]);
      setInput("");
      setIsSending(true);

      try {
        const res = await sendStudioAssistantMessage({
          message: cleaned,
          active_module: activeModule,
          session_id: conversationKey,
          show_pinyin: showPinyin,
          history: recentHistory,
        });

        setConversationKey(res.session_id);
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            role: "assistant",
            content: res.reply,
            status: res.status,
            actionHandoff: res.action_handoff ?? null,
          },
        ]);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return;
        }
        const errMessage =
          err instanceof ApiError
            ? err.message
            : "Maaf, terjadi kendala saat menghubungi asisten. Silakan coba lagi.";
        setMessages((prev) => [
          ...prev,
          {
            id: `e-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            role: "assistant",
            content: errMessage,
            status: "error",
          },
        ]);
      } finally {
        setIsSending(false);
      }
    },
    [
      activeModule,
      conversationKey,
      isSending,
      messages,
      onUnauthorized,
      showPinyin,
    ]
  );

  function handleReset() {
    if (isSending) return;
    setMessages([]);
    setConversationKey(null);
    setInput("");
    setViewMode("chat");
    window.setTimeout(() => {
      textareaRef.current?.focus();
    }, 40);
  }

  function handleToggleHistory() {
    if (viewMode === "history") {
      setViewMode("chat");
      return;
    }
    setViewMode("history");
    void loadSessions();
  }

  async function handleSelectSession(targetSessionId: string) {
    if (loadingSessionId || deletingSessionId === targetSessionId) {
      return;
    }
    setLoadingSessionId(targetSessionId);
    setHistoryError(null);
    try {
      const res = await getStudioAssistantSessionMessages(targetSessionId);
      const mapped: DrawerMessage[] = [];
      for (const turn of res.turns) {
        mapped.push({
          id: `h-u-${turn.id}`,
          role: "user",
          content: turn.user_message,
        });
        mapped.push({
          id: `h-a-${turn.id}`,
          role: "assistant",
          content: turn.assistant_reply,
          status: turn.status === "blocked" ? "blocked" : "ok",
          actionHandoff: turn.action_handoff ?? null,
          fromHistory: true,
          pairedUserPrompt: turn.user_message,
        });
      }
      setConversationKey(res.session_id);
      setMessages(mapped);
      setViewMode("chat");
      window.setTimeout(() => {
        textareaRef.current?.focus();
      }, 60);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setHistoryError(
        err instanceof ApiError
          ? err.message
          : "Gagal membuka riwayat percakapan."
      );
    } finally {
      setLoadingSessionId(null);
    }
  }

  async function handleDeleteSession(targetSessionId: string) {
    if (deletingSessionId) {
      return;
    }
    setDeletingSessionId(targetSessionId);
    setHistoryError(null);
    try {
      await deleteStudioAssistantSession(targetSessionId);
      setSessions((prev) =>
        prev.filter((item) => item.session_id !== targetSessionId)
      );
      if (conversationKey === targetSessionId) {
        setMessages([]);
        setConversationKey(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setHistoryError(
        err instanceof ApiError
          ? err.message
          : "Gagal menghapus riwayat percakapan."
      );
    } finally {
      setDeletingSessionId(null);
    }
  }

  function handleTextareaKeyDown(e: ReactKeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitPrompt(input);
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Backdrop gelap lembut dengan animasi opacity murni (tanpa backdrop-blur) */}
          <motion.div
            ref={backdropRef}
            key="studio-assistant-backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1, pointerEvents: "auto" }}
            exit={{ opacity: 0, pointerEvents: "none" }}
            transition={{ duration: 0.16, ease: "easeOut" }}
            onClick={handleSafeClose}
            aria-hidden="true"
            className={`fixed inset-0 z-40 bg-black/30 dark:bg-black/50 ${
              open ? "pointer-events-auto" : "pointer-events-none"
            }`}
          />

          {/* Panel Side-Drawer kanan terisolasi dengan animasi translateX murni */}
          <motion.aside
            ref={panelRef}
            key="studio-assistant-panel"
            role="dialog"
            aria-modal="true"
            aria-label="Asisten HanTong"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 380, damping: 36 }}
            className="studio-glass-drawer fixed inset-y-0 right-0 z-50 isolate [contain:layout_style] flex w-full max-w-[420px] flex-col sm:max-w-[440px]"
          >
            {/* Header Drawer */}
            <div className="flex items-start justify-between gap-3 border-b border-[var(--border-soft)] px-5 py-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                    className="h-2 w-2 shrink-0 rounded-full"
                  />
                  <Sparkles
                    aria-hidden="true"
                    style={{ color: "rgb(var(--mod-rgb))" }}
                    className="h-4 w-4 shrink-0"
                  />
                  <h2 className="text-base font-semibold tracking-tight text-[var(--text-primary)]">
                    Asisten HanTong
                  </h2>
                </div>
                <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                  Tanya atau gabungkan modul dalam satu permintaan
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleToggleHistory}
                  title="Riwayat Percakapan"
                  aria-label="Riwayat Percakapan"
                  aria-pressed={viewMode === "history"}
                  style={
                    viewMode === "history"
                      ? { color: "rgb(var(--mod-rgb))" }
                      : undefined
                  }
                  className={`inline-flex h-9 w-9 items-center justify-center rounded-full border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] ${
                    viewMode === "history"
                      ? "border-[rgba(var(--mod-rgb),0.55)] bg-[rgba(var(--mod-rgb),0.12)]"
                      : "border-[var(--border-soft)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <History className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={handleReset}
                  disabled={(messages.length === 0 && viewMode === "chat") || isSending}
                  title="Percakapan Baru"
                  aria-label="Percakapan Baru"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border-soft)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-45"
                >
                  <RotateCcw className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={handleSafeClose}
                  title="Tutup asisten"
                  aria-label="Tutup asisten"
                  className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border-soft)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {viewMode === "history" ? (
              <div className="flex flex-1 flex-col overflow-hidden">
                {/* Bar Judul Mini Mode Riwayat */}
                <div className="flex items-center justify-between border-b border-[var(--border-soft)] px-5 py-2.5">
                  <span className="text-xs font-semibold tracking-wide text-[var(--text-secondary)]">
                    Riwayat Percakapan
                  </span>
                  <button
                    type="button"
                    onClick={() => setViewMode("chat")}
                    className="inline-flex h-8 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    <span>Kembali</span>
                  </button>
                </div>

                {/* Daftar Sesi Privat */}
                <div className="flex-1 space-y-2.5 overflow-y-auto overscroll-contain px-5 py-4 [mask-image:linear-gradient(to_bottom,transparent_0%,black_12px,black_calc(100%-12px),transparent_100%)]">
                  {historyError && (
                    <div className="rounded-xl border border-[var(--warn-border)] bg-[var(--warn-bg)] px-3.5 py-2.5 text-xs text-[var(--text-primary)]">
                      {historyError}
                    </div>
                  )}

                  {loadingHistory ? (
                    <div className="space-y-2.5 py-1">
                      <div className="studio-shimmer h-[66px] rounded-2xl" />
                      <div className="studio-shimmer h-[66px] rounded-2xl" />
                      <div className="studio-shimmer h-[66px] rounded-2xl" />
                    </div>
                  ) : sessions.length === 0 ? (
                    <div className="rounded-2xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-9 text-center">
                      <p className="text-sm text-[var(--text-secondary)]">
                        Belum ada riwayat percakapan tersimpan.
                      </p>
                      <button
                        type="button"
                        onClick={handleReset}
                        className="studio-cta-primary mt-4 inline-flex h-9 items-center justify-center rounded-xl px-4 text-xs font-medium transition-[background-color,border-color,color,opacity,box-shadow] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
                      >
                        Mulai Percakapan Baru
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {sessions.map((item) => {
                        const isActiveSession =
                          item.session_id === conversationKey;
                        const isOpeningThis =
                          loadingSessionId === item.session_id;
                        const isDeletingThis =
                          deletingSessionId === item.session_id;

                        return (
                          <div
                            key={item.session_id}
                            data-selected={isActiveSession ? "true" : undefined}
                            className="studio-glass-row flex items-center gap-2 p-3"
                          >
                            <button
                              type="button"
                              onClick={() =>
                                void handleSelectSession(item.session_id)
                              }
                              disabled={Boolean(loadingSessionId) || isDeletingThis}
                              className="min-w-0 flex-1 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:opacity-60"
                            >
                              <p className="line-clamp-1 text-sm font-medium text-[var(--text-primary)]">
                                {item.title}
                              </p>
                              <p className="mt-0.5 flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
                                {isOpeningThis ? (
                                  <>
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                    <span>Membuka percakapan...</span>
                                  </>
                                ) : (
                                  <span>
                                    {item.turn_count} giliran ·{" "}
                                    {formatRelativeTimeId(item.updated_at)}
                                  </span>
                                )}
                              </p>
                            </button>

                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleDeleteSession(item.session_id);
                              }}
                              disabled={isDeletingThis || isOpeningThis}
                              title="Hapus percakapan"
                              aria-label="Hapus percakapan"
                              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-transparent text-[var(--text-muted)] transition-colors hover:bg-[var(--danger-bg)] hover:text-[var(--danger-text)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-45"
                            >
                              {isDeletingThis ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Trash2 className="h-3.5 w-3.5" />
                              )}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <>
                {/* Area Percakapan atau Empty State dengan 3 Chip Starter */}
                <div
                  ref={listRef}
                  className="flex-1 space-y-3.5 overflow-y-auto overscroll-contain px-5 py-4 [mask-image:linear-gradient(to_bottom,transparent_0%,black_12px,black_calc(100%-12px),transparent_100%)]"
                >
                  {messages.length === 0 ? (
                    <div className="space-y-4 py-2">
                      <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                        Pilih contoh di bawah atau tulis permintaan langsung untuk
                        mulai.
                      </p>

                      {isLoadingStarters && starters.length === 0 ? (
                        <div className="space-y-2.5">
                          <div className="studio-shimmer h-16 rounded-2xl" />
                          <div className="studio-shimmer h-16 rounded-2xl" />
                          <div className="studio-shimmer h-16 rounded-2xl" />
                        </div>
                      ) : (
                        <div className="space-y-2.5">
                          {starters.map((starter) => (
                            <button
                              key={starter.label}
                              type="button"
                              onClick={() => void submitPrompt(starter.prompt)}
                              className="studio-glass-row group flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm focus-visible:outline-none"
                            >
                              <div className="min-w-0 flex-1">
                                <p className="font-semibold text-[var(--text-primary)]">
                                  {starter.label}
                                </p>
                                <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                                  {starter.prompt}
                                </p>
                              </div>
                              <ArrowRight
                                aria-hidden="true"
                                style={{ color: "rgb(var(--mod-rgb))" }}
                                className="h-4 w-4 shrink-0 transition-transform duration-150 group-hover:translate-x-0.5"
                              />
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <>
                      {messages.map((msg) => {
                        if (msg.role === "user") {
                          return (
                            <div
                              key={msg.id}
                              className="ml-auto max-w-[85%] whitespace-pre-line rounded-2xl rounded-br-md bg-[#16161A] px-4 py-2.5 text-sm leading-relaxed text-[#FAF9F6] shadow-[0_2px_8px_-2px_rgba(22,22,26,0.20)] dark:bg-[#F4F3EE] dark:text-[#121215]"
                            >
                              {msg.content}
                            </div>
                          );
                        }

                        const isBlockedOrError =
                          msg.status === "blocked" || msg.status === "error";

                        return (
                          <div
                            key={msg.id}
                            className={
                              isBlockedOrError
                                ? "mr-auto max-w-[92%] whitespace-pre-line rounded-2xl rounded-bl-md border border-[var(--warn-border)] bg-[var(--warn-bg)] p-4 text-sm leading-relaxed text-[var(--text-primary)]"
                                : "studio-sheet mr-auto max-w-[92%] whitespace-pre-line rounded-2xl rounded-bl-md p-4 text-sm leading-relaxed text-[var(--text-primary)]"
                            }
                          >
                            <p>{renderInlineFormatting(msg.content)}</p>

                            {msg.actionHandoff ? (
                              <button
                                type="button"
                                onClick={() =>
                                  onExecuteHandoff(msg.actionHandoff!)
                                }
                                className="studio-interactive-card group mt-3 inline-flex items-center gap-2 rounded-xl px-3.5 py-2.5 text-xs font-semibold text-[var(--text-primary)] focus-visible:outline-none"
                              >
                                <Sparkles
                                  aria-hidden="true"
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="h-3.5 w-3.5 shrink-0"
                                />
                                <span>{msg.actionHandoff.label}</span>
                                <ArrowRight
                                  aria-hidden="true"
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="h-3.5 w-3.5 shrink-0 transition-transform duration-150 group-hover:translate-x-0.5"
                                />
                              </button>
                            ) : msg.fromHistory &&
                              msg.status === "ok" &&
                              msg.pairedUserPrompt &&
                              hasLegacyActionPromise(msg.content) ? (
                              <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-[var(--border-soft)] pt-2 text-[11px] text-[var(--text-muted)]">
                                <span>Aksi cepat dari log lama belum tersimpan.</span>
                                <button
                                  type="button"
                                  disabled={isSending}
                                  onClick={() =>
                                    void submitPrompt(msg.pairedUserPrompt!)
                                  }
                                  style={{ color: "rgb(var(--mod-rgb))" }}
                                  className="font-semibold underline-offset-2 transition-colors hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-45"
                                >
                                  Jalankan ulang permintaan
                                </button>
                              </div>
                            ) : null}
                          </div>
                        );
                      })}

                      {isSending && (
                        <div className="studio-sheet mr-auto inline-flex items-center gap-2.5 rounded-2xl rounded-bl-md px-4 py-3 text-sm text-[var(--text-secondary)]">
                          <span
                            aria-hidden="true"
                            style={{ backgroundColor: "rgb(var(--mod-rgb))" }}
                            className="h-2 w-2 shrink-0 animate-pulse rounded-full"
                          />
                          <span>Menyusun jawaban...</span>
                        </div>
                      )}
                    </>
                  )}
                </div>

                {/* Composer Bawah */}
                <div className="border-t border-[var(--border-soft)] px-4 py-3.5">
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void submitPrompt(input);
                    }}
                  >
                    <div className="flex items-end gap-2 rounded-2xl border border-[var(--border-soft)] bg-[var(--bg-surface)] p-1.5 transition-[border-color,box-shadow,background-color] duration-150 focus-within:border-[rgba(var(--mod-rgb),0.55)] focus-within:bg-[var(--bg-canvas)] focus-within:shadow-[0_0_0_3px_rgba(var(--mod-rgb),0.12)]">
                      <textarea
                        ref={textareaRef}
                        rows={2}
                        maxLength={500}
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={handleTextareaKeyDown}
                        placeholder="Tulis permintaan... (Enter untuk kirim)"
                        className="flex-1 resize-none bg-transparent px-2.5 py-2 text-sm leading-relaxed text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
                      />

                      <button
                        type="submit"
                        disabled={!input.trim() || isSending}
                        title="Kirim pesan"
                        aria-label="Kirim pesan"
                        className="studio-cta-primary inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-[background-color,border-color,color,opacity,box-shadow] duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)] disabled:pointer-events-none disabled:opacity-45"
                      >
                        <Send className="h-4 w-4" />
                      </button>
                    </div>

                    {input.length >= 380 && (
                      <span className="font-mono-nums mt-1.5 block text-right text-[11px] text-[var(--text-muted)]">
                        {input.length}/500
                      </span>
                    )}
                  </form>
                </div>
              </>
            )}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
