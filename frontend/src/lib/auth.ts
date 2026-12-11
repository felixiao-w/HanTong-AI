import type { UserPublic } from "@/types/api";

const USER_CACHE_KEY = "hantong_user_cache";

export function getCachedUser(): UserPublic | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.sessionStorage.getItem(USER_CACHE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as UserPublic;
    return parsed && typeof parsed.email === "string" ? parsed : null;
  } catch {
    return null;
  }
}

export function setCachedUser(user: UserPublic): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.sessionStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
  } catch {
    // Ignore storage quota/privacy mode failures cleanly
  }
}

export function clearCachedUser(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.sessionStorage.removeItem(USER_CACHE_KEY);
  } catch {
    // Ignore storage cleanup failures cleanly
  }
}
