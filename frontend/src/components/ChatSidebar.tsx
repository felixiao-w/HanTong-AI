"use client";

import Link from "next/link";
import { FormEvent, KeyboardEvent, useEffect, useState } from "react";
import {
  BrandSeal,
  CheckIcon,
  EditIcon,
  LogoutIcon,
  MessageSquareIcon,
  PlusIcon,
  TrashIcon,
  XIcon,
} from "@/components/Icons";
import type { SessionItem, UserPublic } from "@/types/api";

interface ChatSidebarProps {
  user: UserPublic;
  sessions: SessionItem[];
  activeSessionId: string | null;
  isLoadingSessions: boolean;
  isOpenMobile: boolean;
  onCloseMobile: () => void;
  onNewChat: () => void;
  onSelectSession: (sessionId: string) => void;
  onRenameSession: (sessionId: string, newTitle: string) => Promise<void>;
  onDeleteSession: (sessionId: string) => Promise<void>;
  onLogout: () => Promise<void>;
}

function getInitials(name: string): string {
  const parts = (name || "U").trim().split(/\s+/);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[1][0]).toUpperCase();
  }
  return (parts[0]?.slice(0, 2) || "HT").toUpperCase();
}

export function ChatSidebar({
  user,
  sessions,
  activeSessionId,
  isLoadingSessions,
  isOpenMobile,
  onCloseMobile,
  onNewChat,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
  onLogout,
}: ChatSidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState<string>("");
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [busySessionId, setBusySessionId] = useState<string | null>(null);
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false);

  useEffect(() => {
    setEditingId(null);
    setDeletingId(null);
  }, [activeSessionId]);

  function startEdit(session: SessionItem) {
    setDeletingId(null);
    setEditingId(session.id);
    setEditingTitle(session.title);
  }

  async function submitRename(sessionId: string) {
    const trimmed = editingTitle.trim();
    if (!trimmed) {
      setEditingId(null);
      return;
    }
    setBusySessionId(sessionId);
    try {
      await onRenameSession(sessionId, trimmed);
      setEditingId(null);
    } finally {
      setBusySessionId(null);
    }
  }

  function handleRenameSubmit(e: FormEvent, sessionId: string) {
    e.preventDefault();
    void submitRename(sessionId);
  }

  function handleRenameKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Escape") {
      e.preventDefault();
      setEditingId(null);
    }
  }

  async function confirmDelete(sessionId: string) {
    setBusySessionId(sessionId);
    try {
      await onDeleteSession(sessionId);
      setDeletingId(null);
    } finally {
      setBusySessionId(null);
    }
  }

  async function handleLogoutClick() {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    try {
      await onLogout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  const sidebarContent = (
    <div className="flex h-full w-72 flex-col border-r border-stone-200/90 bg-white">
      {/* Brand + New Chat */}
      <div className="border-b border-stone-200/80 p-4">
        <div className="mb-3.5 flex items-center justify-between">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded-lg transition hover:opacity-85"
          >
            <BrandSeal size="sm" />
            <div>
              <p className="text-sm font-bold tracking-tight text-zinc-900">
                HanTong AI
              </p>
              <p className="text-[11px] text-stone-500">Mandarin Workspace</p>
            </div>
          </Link>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-stone-500 hover:bg-stone-100 lg:hidden"
            aria-label="Tutup menu sesi"
          >
            <XIcon className="h-4 w-4" />
          </button>
        </div>

        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#B91C1C] px-3.5 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-red-800 active:scale-[0.99]"
        >
          <PlusIcon className="h-4 w-4" />
          <span>Chat Baru</span>
        </button>
      </div>

      {/* Session List */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3">
        <div className="mb-2 flex items-center justify-between px-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-stone-400">
            Riwayat Sesi
          </span>
          <span className="text-[11px] text-stone-400">{sessions.length}</span>
        </div>

        {isLoadingSessions ? (
          <div className="space-y-2 px-1">
            {[1, 2, 3, 4].map((item) => (
              <div
                key={item}
                className="h-12 animate-pulse rounded-xl bg-stone-100"
              />
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-3 py-5 text-center">
            <MessageSquareIcon className="mx-auto mb-1.5 h-5 w-5 text-stone-400" />
            <p className="text-xs font-medium text-stone-600">
              Belum ada percakapan
            </p>
            <p className="mt-0.5 text-[11px] text-stone-400">
              Kirim pesan pertama untuk membuat sesi otomatis.
            </p>
          </div>
        ) : (
          <ul className="space-y-1">
            {sessions.map((session) => {
              const isActive = session.id === activeSessionId;
              const isEditing = editingId === session.id;
              const isDeleting = deletingId === session.id;
              const isBusy = busySessionId === session.id;

              return (
                <li key={session.id}>
                  {isEditing ? (
                    <form
                      onSubmit={(e) => handleRenameSubmit(e, session.id)}
                      className="flex items-center gap-1 rounded-xl border border-red-300 bg-red-50/40 px-2 py-1.5"
                    >
                      <input
                        type="text"
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onKeyDown={handleRenameKeyDown}
                        autoFocus
                        maxLength={120}
                        disabled={isBusy}
                        className="min-w-0 flex-1 rounded-md border border-stone-300 bg-white px-2 py-1 text-xs text-zinc-900 outline-none focus:border-red-700"
                      />
                      <button
                        type="submit"
                        disabled={isBusy}
                        className="rounded-md p-1 text-emerald-700 hover:bg-emerald-100"
                        title="Simpan judul"
                      >
                        <CheckIcon className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        disabled={isBusy}
                        className="rounded-md p-1 text-stone-500 hover:bg-stone-200"
                        title="Batal"
                      >
                        <XIcon className="h-3.5 w-3.5" />
                      </button>
                    </form>
                  ) : isDeleting ? (
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-2.5 py-2">
                      <span className="truncate text-[11px] font-medium text-red-900">
                        Hapus sesi ini?
                      </span>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => void confirmDelete(session.id)}
                          disabled={isBusy}
                          className="rounded-md bg-red-700 px-2 py-0.5 text-[11px] font-semibold text-white hover:bg-red-800 disabled:opacity-50"
                        >
                          Ya
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeletingId(null)}
                          disabled={isBusy}
                          className="rounded-md border border-stone-300 bg-white px-2 py-0.5 text-[11px] text-stone-600 hover:bg-stone-100"
                        >
                          Batal
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div
                      className={`group flex items-center gap-1.5 rounded-xl border px-2.5 py-2 transition ${
                        isActive
                          ? "border-red-200/90 bg-red-50/70 text-zinc-900 shadow-sm"
                          : "border-transparent text-stone-700 hover:border-stone-200/70 hover:bg-stone-50"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          onSelectSession(session.id);
                          onCloseMobile();
                        }}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p
                          className={`truncate text-xs ${
                            isActive ? "font-semibold text-red-950" : "font-medium"
                          }`}
                        >
                          {session.title}
                        </p>
                        <p className="mt-0.5 text-[10px] text-stone-400">
                          {session.message_count} pesan
                        </p>
                      </button>

                      <div
                        className={`flex shrink-0 items-center gap-0.5 transition ${
                          isActive
                            ? "opacity-100"
                            : "opacity-0 group-hover:opacity-100 focus-within:opacity-100"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => startEdit(session)}
                          className="rounded-md p-1 text-stone-400 hover:bg-white hover:text-zinc-800"
                          title="Ubah judul sesi"
                          aria-label="Ubah judul sesi"
                        >
                          <EditIcon className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(null);
                            setDeletingId(session.id);
                          }}
                          className="rounded-md p-1 text-stone-400 hover:bg-white hover:text-red-700"
                          title="Hapus sesi"
                          aria-label="Hapus sesi"
                        >
                          <TrashIcon className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* User Profile & Logout */}
      <div className="border-t border-stone-200/80 bg-stone-50/60 p-3">
        <div className="flex items-center gap-2.5 rounded-xl border border-stone-200/80 bg-white px-2.5 py-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-xs font-semibold text-white">
            {getInitials(user.name)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-zinc-900">
              {user.name}
            </p>
            <p className="truncate text-[11px] text-stone-500">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={() => void handleLogoutClick()}
            disabled={isLoggingOut}
            title="Keluar dari akun"
            aria-label="Keluar dari akun"
            className="rounded-lg p-1.5 text-stone-500 transition hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
          >
            <LogoutIcon className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden h-full lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {isOpenMobile && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-zinc-900/35 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full shadow-xl">{sidebarContent}</aside>
        </div>
      )}
    </>
  );
}
