"use client";

import { useRouter } from "next/navigation";
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { ChatSidebar } from "@/components/ChatSidebar";
import {
  ChevronDownIcon,
  DatabaseIcon,
  MenuIcon,
  RefreshIcon,
  SendIcon,
  SparklesIcon,
} from "@/components/Icons";
import { MarkdownMessage } from "@/components/MarkdownMessage";
import {
  ApiError,
  deleteSession,
  getHealth,
  getMe,
  getSessionMessages,
  listSessions,
  logoutUser,
  renameSession,
  sendChatMessage,
} from "@/lib/api";
import { clearToken, hasToken } from "@/lib/auth";
import type {
  ChatMessageItem,
  HealthResponse,
  SessionItem,
  UserPublic,
} from "@/types/api";

const AGENT_META: Record<string, { label: string; badgeClass: string }> = {
  hsk_quiz: {
    label: "HSK Quiz",
    badgeClass: "border-red-200 bg-red-50 text-red-800",
  },
  sentence_translator: {
    label: "Translator",
    badgeClass: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
  hanzi_stroke: {
    label: "Hanzi Stroke",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
  },
  drama_recommender: {
    label: "Drama",
    badgeClass: "border-purple-200 bg-purple-50 text-purple-800",
  },
  culinary_menu: {
    label: "Culinary Menu",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  shopping_assistant: {
    label: "Shopping",
    badgeClass: "border-orange-200 bg-orange-50 text-orange-800",
  },
};

const QUICK_PROMPTS = [
  {
    tag: "Multi-Agent",
    tagClass: "text-[#B91C1C] bg-red-50 border-red-200",
    title: "Estafet Kuliner + Hanzi + Kalimat",
    text: "Rekomendasikan makanan pedas khas Sichuan, bedah goresan Hanzi-nya, lalu beri contoh kalimat cara memesannya!",
  },
  {
    tag: "HSK Quiz",
    tagClass: "text-red-800 bg-stone-100 border-stone-200",
    title: "Kuis Kosakata HSK 1",
    text: "Beri kuis kosakata HSK 1 lengkap dengan pinyin dan artinya",
  },
  {
    tag: "Hanzi Stroke",
    tagClass: "text-amber-800 bg-amber-50 border-amber-200",
    title: "Bedah Karakter & Radikal",
    text: "Bedah radikal dan jumlah goresan karakter 麻婆豆腐",
  },
  {
    tag: "Drama",
    tagClass: "text-indigo-800 bg-indigo-50 border-indigo-200",
    title: "Rekomendasi C-Drama Romantis",
    text: "Rekomendasikan drama Tiongkok romantis yang cocok untuk belajar Mandarin",
  },
  {
    tag: "Culinary",
    tagClass: "text-emerald-800 bg-emerald-50 border-emerald-200",
    title: "Menu Halal & Tidak Pedas",
    text: "Rekomendasikan makanan khas Tiongkok yang tidak pedas dan ramah halal",
  },
  {
    tag: "Shopping",
    tagClass: "text-orange-800 bg-orange-50 border-orange-200",
    title: "Cari Produk & Frasa Tawar",
    text: "Carikan produk earphone bluetooth di Taobao dan kalimat menawar harganya",
  },
];

interface FailedTurn {
  message: string;
  error: string;
}

export default function ChatWorkspacePage() {
  const router = useRouter();
  const [user, setUser] = useState<UserPublic | null>(null);
  const [isAuthReady, setIsAuthReady] = useState<boolean>(false);

  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [isLoadingSessions, setIsLoadingSessions] = useState<boolean>(true);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [activeSessionTitle, setActiveSessionTitle] =
    useState<string>("Percakapan Baru");

  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [isLoadingMessages, setIsLoadingMessages] = useState<boolean>(false);
  const [input, setInput] = useState<string>("");
  const [isSending, setIsSending] = useState<boolean>(false);
  const [failedTurn, setFailedTurn] = useState<FailedTurn | null>(null);
  const [workspaceError, setWorkspaceError] = useState<string>("");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthOffline, setHealthOffline] = useState<boolean>(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] =
    useState<boolean>(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  // Strict Auth Guard + Initial Load
  useEffect(() => {
    let active = true;

    async function bootstrap() {
      if (!hasToken()) {
        router.replace("/login");
        return;
      }

      try {
        const me = await getMe();
        if (!active) return;
        setUser(me);
        setIsAuthReady(true);

        const [sessionRes, healthRes] = await Promise.allSettled([
          listSessions(30, 0),
          getHealth(),
        ]);

        if (!active) return;

        if (sessionRes.status === "fulfilled") {
          setSessions(sessionRes.value.sessions);
        }
        setIsLoadingSessions(false);

        if (healthRes.status === "fulfilled") {
          setHealth(healthRes.value);
          setHealthOffline(false);
        } else {
          setHealthOffline(true);
        }
      } catch {
        clearToken();
        if (active) {
          router.replace("/login");
        }
      }
    }

    void bootstrap();
    return () => {
      active = false;
    };
  }, [router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending, failedTurn]);

  // Auto-resize composer textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  function handleUnauthorized() {
    clearToken();
    router.replace("/login");
  }

  async function refreshSessionList() {
    try {
      const res = await listSessions(30, 0);
      setSessions(res.sessions);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
      }
    }
  }

  function handleNewChat() {
    setActiveSessionId(null);
    setActiveSessionTitle("Percakapan Baru");
    setMessages([]);
    setFailedTurn(null);
    setWorkspaceError("");
  }

  async function handleSelectSession(sessionId: string) {
    if (isSending) return;
    setWorkspaceError("");
    setFailedTurn(null);
    setActiveSessionId(sessionId);
    const matched = sessions.find((s) => s.id === sessionId);
    if (matched) {
      setActiveSessionTitle(matched.title);
    }

    setIsLoadingMessages(true);
    try {
      const res = await getSessionMessages(sessionId, 100, 0);
      setActiveSessionTitle(res.session.title);
      setMessages(res.messages);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      setWorkspaceError(
        err instanceof ApiError
          ? err.message
          : "Gagal memuat riwayat percakapan."
      );
    } finally {
      setIsLoadingMessages(false);
    }
  }

  async function handleRenameSession(sessionId: string, newTitle: string) {
    try {
      const updated = await renameSession(sessionId, { title: newTitle });
      setSessions((prev) =>
        prev.map((s) => (s.id === sessionId ? updated : s))
      );
      if (activeSessionId === sessionId) {
        setActiveSessionTitle(updated.title);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      setWorkspaceError(
        err instanceof ApiError ? err.message : "Gagal mengganti judul sesi."
      );
    }
  }

  async function handleDeleteSession(sessionId: string) {
    try {
      await deleteSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        handleNewChat();
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      setWorkspaceError(
        err instanceof ApiError ? err.message : "Gagal menghapus sesi."
      );
    }
  }

  async function handleLogout() {
    try {
      await logoutUser();
    } catch {
      // Tetap hapus token lokal meskipun token sudah expired
    } finally {
      clearToken();
      router.replace("/login");
    }
  }

  async function dispatchMessage(textToSend: string, isRetry = false) {
    const trimmed = textToSend.trim();
    if (!trimmed || isSending) return;

    setWorkspaceError("");
    setFailedTurn(null);

    if (!isRetry) {
      const optimisticUserMsg: ChatMessageItem = {
        id: `temp-user-${Date.now()}`,
        role: "user",
        content: trimmed,
        agents_used: [],
        routing_mode: null,
        data_references: [],
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);
      setInput("");
    }

    setIsSending(true);

    try {
      const res = await sendChatMessage({
        session_id: activeSessionId,
        message: trimmed,
      });

      const assistantMsg: ChatMessageItem = {
        id: res.message_id,
        role: "assistant",
        content: res.response,
        agents_used: res.agents_used,
        routing_mode: res.routing_mode,
        data_references: res.data_references,
        created_at: res.created_at,
      };

      setMessages((prev) => [...prev, assistantMsg]);
      setActiveSessionId(res.session_id);
      setActiveSessionTitle(res.session_title);
      await refreshSessionList();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }

      const message =
        err instanceof ApiError
          ? err.message
          : "Terjadi gangguan saat memproses pesan. Silakan coba lagi.";

      setFailedTurn({ message: trimmed, error: message });
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void dispatchMessage(input, false);
  }

  function handleTextareaKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void dispatchMessage(input, false);
    }
  }

  // Loading skeleton during auth check
  if (!isAuthReady || !user) {
    return (
      <div className="flex h-screen bg-[#FAFAF8]">
        <div className="hidden w-72 border-r border-stone-200 bg-white p-4 lg:block">
          <div className="mb-4 h-10 animate-pulse rounded-xl bg-stone-100" />
          <div className="space-y-2.5">
            {[1, 2, 3, 4, 5].map((i) => (
              <div
                key={i}
                className="h-11 animate-pulse rounded-xl bg-stone-100"
              />
            ))}
          </div>
        </div>
        <div className="flex flex-1 flex-col p-6">
          <div className="mb-6 h-12 animate-pulse rounded-xl bg-white" />
          <div className="flex-1 animate-pulse rounded-2xl bg-white/70" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden bg-[#FAFAF8] text-zinc-900">
      <ChatSidebar
        user={user}
        sessions={sessions}
        activeSessionId={activeSessionId}
        isLoadingSessions={isLoadingSessions}
        isOpenMobile={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
        onNewChat={handleNewChat}
        onSelectSession={(sid) => void handleSelectSession(sid)}
        onRenameSession={handleRenameSession}
        onDeleteSession={handleDeleteSession}
        onLogout={handleLogout}
      />

      {/* Main Chat Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Thin Header */}
        <header className="flex shrink-0 items-center justify-between gap-3 border-b border-stone-200/80 bg-white/90 px-4 py-3 backdrop-blur-sm sm:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setIsMobileSidebarOpen(true)}
              className="rounded-lg border border-stone-200 p-1.5 text-stone-600 hover:bg-stone-100 lg:hidden"
              aria-label="Buka daftar sesi"
            >
              <MenuIcon className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold text-zinc-900">
                {activeSessionTitle}
              </h1>
              <p className="text-[11px] text-stone-500">
                Orkestrasi Multi-Agent LangGraph &bull; SQLite FTS5
              </p>
            </div>
          </div>

          <div className="shrink-0">
            {healthOffline ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700">
                <span className="h-1.5 w-1.5 rounded-full bg-red-600" />
                Backend Offline
              </span>
            ) : health ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
                {health.llm?.provider || "llm"} &bull;{" "}
                {health.database?.status || "connected"}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] text-stone-500">
                Memeriksa API...
              </span>
            )}
          </div>
        </header>

        {/* Scrollable Message Stream */}
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {workspaceError && (
              <div
                role="alert"
                className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
              >
                {workspaceError}
              </div>
            )}

            {isLoadingMessages ? (
              <div className="space-y-4">
                <div className="ml-auto h-12 w-2/3 animate-pulse rounded-2xl bg-stone-200/70" />
                <div className="h-36 w-5/6 animate-pulse rounded-2xl bg-white" />
                <div className="ml-auto h-10 w-1/2 animate-pulse rounded-2xl bg-stone-200/70" />
              </div>
            ) : messages.length === 0 ? (
              /* Empty State + 6 Quick Prompts */
              <div className="py-4 sm:py-8">
                <div className="mb-7 text-center">
                  <div className="mx-auto mb-3 inline-flex items-center gap-1.5 rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 shadow-sm">
                    <SparklesIcon className="h-3.5 w-3.5 text-[#B91C1C]" />
                    <span>6 AI Agent Siap Membantu</span>
                  </div>
                  <h2 className="text-2xl font-bold tracking-tight text-zinc-900">
                    Halo, {user.name}!
                  </h2>
                  <p className="mx-auto mt-2 max-w-lg text-sm leading-relaxed text-stone-600">
                    Ajukan pertanyaan seputar HSK, terjemahan kalimat, goresan
                    Hanzi, C-Drama, kuliner Tiongkok, atau belanja e-commerce.
                    Pilih salah satu contoh cepat di bawah ini:
                  </p>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  {QUICK_PROMPTS.map((item) => (
                    <button
                      key={item.tag}
                      type="button"
                      disabled={isSending}
                      onClick={() => void dispatchMessage(item.text, false)}
                      className="flex flex-col items-start rounded-2xl border border-stone-200/90 bg-white p-4 text-left shadow-sm transition hover:border-red-300 hover:bg-red-50/20 disabled:opacity-50"
                    >
                      <span
                        className={`mb-2 inline-flex rounded-md border px-2 py-0.5 text-[10px] font-semibold ${item.tagClass}`}
                      >
                        {item.tag}
                      </span>
                      <span className="text-xs font-semibold text-zinc-900">
                        {item.title}
                      </span>
                      <span className="mt-1 line-clamp-2 text-xs leading-relaxed text-stone-500">
                        {item.text}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              /* Message History */
              messages.map((msg) => {
                const isUser = msg.role === "user";

                if (isUser) {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="font-cjk max-w-[85%] rounded-2xl rounded-tr-sm bg-zinc-900 px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-white shadow-sm">
                        {msg.content}
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={msg.id} className="flex flex-col items-start">
                    <div className="font-cjk w-full max-w-[92%] rounded-2xl rounded-tl-sm border border-stone-200/90 bg-white px-5 py-4 shadow-sm">
                      <MarkdownMessage content={msg.content} />

                      {/* Metadata Footer */}
                      {(msg.routing_mode ||
                        (msg.agents_used && msg.agents_used.length > 0) ||
                        (msg.data_references &&
                          msg.data_references.length > 0)) && (
                        <div className="mt-4 border-t border-stone-100 pt-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            {msg.routing_mode && (
                              <span
                                className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-semibold ${
                                  msg.routing_mode === "python_rule"
                                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                    : "border-amber-200 bg-amber-50 text-amber-800"
                                }`}
                              >
                                {msg.routing_mode}
                              </span>
                            )}

                            {msg.agents_used?.map((agentId) => {
                              const meta = AGENT_META[agentId] || {
                                label: agentId,
                                badgeClass:
                                  "border-stone-200 bg-stone-100 text-stone-700",
                              };
                              return (
                                <span
                                  key={agentId}
                                  className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${meta.badgeClass}`}
                                >
                                  {meta.label}
                                </span>
                              );
                            })}
                          </div>

                          {msg.data_references &&
                            msg.data_references.length > 0 && (
                              <details className="group mt-2.5 text-xs text-stone-600">
                                <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] font-medium text-stone-700 transition hover:bg-stone-100">
                                  <DatabaseIcon className="h-3.5 w-3.5 text-emerald-700" />
                                  <span>
                                    Referensi SQLite (
                                    {msg.data_references.length} baris data)
                                  </span>
                                  <ChevronDownIcon className="h-3.5 w-3.5 transition group-open:rotate-180" />
                                </summary>
                                <pre className="mt-2 max-h-60 overflow-auto rounded-xl border border-stone-200 bg-stone-50 p-3 font-mono text-[11px] leading-relaxed text-zinc-800">
                                  {JSON.stringify(msg.data_references, null, 2)}
                                </pre>
                              </details>
                            )}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })
            )}

            {/* Typing / Multi-Agent Loading */}
            {isSending && (
              <div className="flex items-start">
                <div className="inline-flex items-center gap-3 rounded-2xl rounded-tl-sm border border-stone-200 bg-white px-4 py-3 text-xs text-stone-600 shadow-sm">
                  <span className="inline-flex items-center gap-1">
                    <span className="typing-dot h-2 w-2 rounded-full bg-[#B91C1C]" />
                    <span className="typing-dot typing-dot-2 h-2 w-2 rounded-full bg-[#B91C1C]" />
                    <span className="typing-dot typing-dot-3 h-2 w-2 rounded-full bg-[#B91C1C]" />
                  </span>
                  <span>
                    Supervisor sedang merutekan &amp; memeriksa database SQLite...
                  </span>
                </div>
              </div>
            )}

            {/* Atomic Error Recovery Banner (429 / 503 / Network) */}
            {failedTurn && (
              <div
                role="alert"
                className="flex flex-col justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-4 py-3.5 text-xs text-red-900 sm:flex-row sm:items-center"
              >
                <div className="space-y-0.5">
                  <p className="font-semibold">Pesan gagal diproses</p>
                  <p className="leading-relaxed text-red-800">
                    {failedTurn.error}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={isSending}
                  onClick={() => void dispatchMessage(failedTurn.message, true)}
                  className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[#B91C1C] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:opacity-50"
                >
                  <RefreshIcon className="h-3.5 w-3.5" />
                  <span>Coba Lagi</span>
                </button>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </main>

        {/* Sticky Input Composer */}
        <footer className="shrink-0 border-t border-stone-200/80 bg-white/95 px-4 py-3 backdrop-blur-sm sm:px-6">
          <form onSubmit={handleSubmit} className="mx-auto max-w-3xl">
            <div className="flex items-end gap-2 rounded-2xl border border-stone-300 bg-white p-2 shadow-sm transition focus-within:border-[#B91C1C] focus-within:ring-2 focus-within:ring-red-100">
              <textarea
                ref={textareaRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleTextareaKeyDown}
                placeholder="Tanya tentang HSK, terjemahan, goresan Hanzi, drama, kuliner, atau belanja Mandarin..."
                disabled={isSending}
                className="font-cjk max-h-40 min-h-[40px] flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-zinc-900 outline-none placeholder:text-stone-400 disabled:opacity-60"
              />
              <button
                type="submit"
                disabled={isSending || !input.trim()}
                aria-label="Kirim pesan"
                className="inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[#B91C1C] px-4 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:cursor-not-allowed disabled:bg-stone-300"
              >
                <span className="hidden sm:inline">
                  {isSending ? "Memproses" : "Kirim"}
                </span>
                <SendIcon className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1.5 text-center text-[11px] text-stone-400">
              Jawaban diambil secara deterministik dari database SQLite lokal
              HanTong AI &bull; Tekan Enter untuk kirim, Shift+Enter untuk baris
              baru.
            </p>
          </form>
        </footer>
      </div>
    </div>
  );
}
