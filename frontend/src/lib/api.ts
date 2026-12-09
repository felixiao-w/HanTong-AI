import { clearToken, getToken } from "@/lib/auth";
import { doneProgress, startProgress } from "@/lib/progress";
import type {
  AuthResponse,
  ChatRequest,
  ChatResponse,
  CulinaryDecideRequest,
  CulinaryDecideResponse,
  DetailResponse,
  DramaRecommendRequest,
  DramaRecommendResponse,
  HanziAnalyzeRequest,
  HanziAnalyzeResponse,
  HealthResponse,
  HskEvaluateRequest,
  HskEvaluateResponse,
  HskProgressResponse,
  HskSessionRequest,
  HskSessionResponse,
  LoginRequest,
  RegisterRequest,
  SentenceTranslateRequest,
  SentenceTranslateResponse,
  SessionCreateRequest,
  SessionItem,
  SessionListResponse,
  SessionMessagesResponse,
  SessionRenameRequest,
  ShoppingAdviseRequest,
  ShoppingAdviseResponse,
  UserPublic,
} from "@/types/api";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  retryAfter?: string | null;

  constructor(status: number, message: string, retryAfter?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

interface ValidationErrorItem {
  loc?: Array<string | number>;
  msg?: string;
}

const FIELD_LABELS: Record<string, string> = {
  name: "Nama",
  email: "Email",
  password: "Password",
  title: "Judul sesi",
  message: "Pesan",
  level: "Level HSK",
  question_count: "Jumlah soal",
  characters: "Karakter Hanzi",
  text: "Teks kalimat",
  max_budget: "Budget maksimal",
  min_rating: "Rating minimal",
};

function formatFastApiValidationErrors(items: ValidationErrorItem[]): string {
  const messages = items
    .map((item) => {
      const rawMsg = (item.msg || "").replace(/^Value error,\s*/i, "").trim();
      const fieldKey = item.loc && item.loc.length > 0 ? String(item.loc[item.loc.length - 1]) : "";
      const label = FIELD_LABELS[fieldKey] || fieldKey;

      if (!rawMsg) {
        return label ? `Input ${label} tidak valid.` : "Input tidak valid.";
      }

      if (/at least (\d+) characters/i.test(rawMsg)) {
        const count = rawMsg.match(/at least (\d+) characters/i)?.[1] || "";
        return `${label || "Input"} minimal ${count} karakter.`;
      }
      if (/at most (\d+) characters/i.test(rawMsg)) {
        const count = rawMsg.match(/at most (\d+) characters/i)?.[1] || "";
        return `${label || "Input"} maksimal ${count} karakter.`;
      }
      if (/field required/i.test(rawMsg)) {
        return `${label || "Kolom"} wajib diisi.`;
      }

      return rawMsg;
    })
    .filter(Boolean);

  return messages.length > 0
    ? Array.from(new Set(messages)).join(" ")
    : "Data yang dimasukkan belum valid. Silakan periksa kembali.";
}

function parseErrorMessage(status: number, payload: unknown): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail)) {
      return formatFastApiValidationErrors(detail as ValidationErrorItem[]);
    }
  }

  switch (status) {
    case 401:
      return "Sesi autentikasi tidak valid atau telah berakhir. Silakan masuk kembali.";
    case 404:
      return "Data atau sesi percakapan tidak ditemukan.";
    case 409:
      return "Data sudah terdaftar sebelumnya.";
    case 422:
      return "Format data yang dikirim tidak valid.";
    case 429:
      return "Terlalu banyak permintaan ke server atau kuota AI sedang padat. Coba lagi sebentar.";
    case 503:
      return "Layanan AI sedang sibuk atau konfigurasi API belum siap (HTTP 503).";
    default:
      return `Permintaan gagal diproses (HTTP ${status}).`;
  }
}

export interface RequestProgressOptions {
  silent?: boolean;
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  requireAuth = false,
  progressOptions: RequestProgressOptions = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (requireAuth) {
    const token = getToken();
    if (!token) {
      throw new ApiError(401, "Sesi login tidak ditemukan. Silakan masuk terlebih dahulu.");
    }
    headers.set("Authorization", `Bearer ${token}`);
  }

  const silent = Boolean(progressOptions.silent);
  if (!silent) {
    startProgress();
  }
  try {
    let response: Response;
    try {
      response = await fetch(`${API_BASE_URL}${path}`, {
        ...options,
        headers,
      });
    } catch {
      throw new ApiError(
        0,
        `Tidak dapat terhubung ke server backend (${API_BASE_URL}). Pastikan server FastAPI aktif.`
      );
    }

    if (response.status === 204) {
      return undefined as T;
    }

    const rawText = await response.text().catch(() => "");
    let parsed: unknown = null;
    if (rawText) {
      try {
        parsed = JSON.parse(rawText);
      } catch {
        parsed = null;
      }
    }

    if (!response.ok) {
      if (requireAuth && response.status === 401) {
        clearToken();
      }
      const retryAfter = response.headers.get("Retry-After");
      throw new ApiError(response.status, parseErrorMessage(response.status, parsed), retryAfter);
    }

    return parsed as T;
  } finally {
    if (!silent) {
      doneProgress();
    }
  }
}

export function getHealth(
  progressOptions?: RequestProgressOptions
): Promise<HealthResponse> {
  return requestJson<HealthResponse>(
    "/api/v1/health",
    { method: "GET", cache: "no-store" },
    false,
    progressOptions
  );
}

export function registerUser(payload: RegisterRequest): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginRequest): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getMe(
  progressOptions?: RequestProgressOptions
): Promise<UserPublic> {
  return requestJson<UserPublic>(
    "/api/v1/auth/me",
    { method: "GET", cache: "no-store" },
    true,
    progressOptions
  );
}

export function logoutUser(): Promise<DetailResponse> {
  return requestJson<DetailResponse>("/api/v1/auth/logout", { method: "POST" }, true);
}

export function listSessions(limit = 30, offset = 0): Promise<SessionListResponse> {
  return requestJson<SessionListResponse>(
    `/api/v1/sessions?limit=${limit}&offset=${offset}`,
    { method: "GET", cache: "no-store" },
    true
  );
}

export function createSession(payload: SessionCreateRequest = {}): Promise<SessionItem> {
  return requestJson<SessionItem>(
    "/api/v1/sessions",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function renameSession(sessionId: string, payload: SessionRenameRequest): Promise<SessionItem> {
  return requestJson<SessionItem>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function deleteSession(sessionId: string): Promise<DetailResponse> {
  return requestJson<DetailResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
    true
  );
}

export function getSessionMessages(
  sessionId: string,
  limit = 100,
  offset = 0
): Promise<SessionMessagesResponse> {
  return requestJson<SessionMessagesResponse>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/messages?limit=${limit}&offset=${offset}`,
    { method: "GET", cache: "no-store" },
    true
  );
}

export function sendChatMessage(payload: ChatRequest): Promise<ChatResponse> {
  return requestJson<ChatResponse>(
    "/api/v1/agent/chat",
    {
      method: "POST",
      body: JSON.stringify({
        session_id: payload.session_id ?? null,
        message: payload.message,
      }),
    },
    true
  );
}

// ---------------------------------------------------------------------------
// 6-Module Interactive Studio API Functions
// ---------------------------------------------------------------------------

export function createHskSession(payload: HskSessionRequest): Promise<HskSessionResponse> {
  return requestJson<HskSessionResponse>(
    "/api/v1/studio/hsk/session",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function evaluateHskSession(payload: HskEvaluateRequest): Promise<HskEvaluateResponse> {
  return requestJson<HskEvaluateResponse>(
    "/api/v1/studio/hsk/evaluate",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function getHskProgress(
  progressOptions?: RequestProgressOptions
): Promise<HskProgressResponse> {
  return requestJson<HskProgressResponse>(
    "/api/v1/studio/hsk/progress",
    { method: "GET", cache: "no-store" },
    true,
    progressOptions
  );
}

export function analyzeHanziStudio(payload: HanziAnalyzeRequest): Promise<HanziAnalyzeResponse> {
  return requestJson<HanziAnalyzeResponse>(
    "/api/v1/studio/hanzi/analyze",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function translateSentenceStudio(
  payload: SentenceTranslateRequest
): Promise<SentenceTranslateResponse> {
  return requestJson<SentenceTranslateResponse>(
    "/api/v1/studio/sentence/translate",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function recommendDramasStudio(
  payload: DramaRecommendRequest
): Promise<DramaRecommendResponse> {
  return requestJson<DramaRecommendResponse>(
    "/api/v1/studio/drama/recommend",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function decideCulinaryStudio(
  payload: CulinaryDecideRequest
): Promise<CulinaryDecideResponse> {
  return requestJson<CulinaryDecideResponse>(
    "/api/v1/studio/culinary/decide",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}

export function adviseShoppingStudio(
  payload: ShoppingAdviseRequest
): Promise<ShoppingAdviseResponse> {
  return requestJson<ShoppingAdviseResponse>(
    "/api/v1/studio/shopping/advise",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    true
  );
}
