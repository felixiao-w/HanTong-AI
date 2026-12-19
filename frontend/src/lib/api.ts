import { clearCachedUser } from "@/lib/auth";
import { doneProgress, startProgress } from "@/lib/progress";
import type {
  AuthResponse,
  ChatRequest,
  ChatResponse,
  CulinaryDecideRequest as BaseCulinaryDecideRequest,
  CulinaryDecideResponse as BaseCulinaryDecideResponse,
  CulinaryDishItem as BaseCulinaryDishItem,
  CulinaryRestriction as BaseCulinaryRestriction,
  CulinarySituation,
  CulinaryTaste,
  DetailResponse,
  DramaItem as BaseDramaItem,
  DramaRecommendRequest as BaseDramaRecommendRequest,
  DramaRecommendResponse as BaseDramaRecommendResponse,
  DramaTimeBudget,
  HanziAnalyzeRequest as BaseHanziAnalyzeRequest,
  HanziAnalyzeResponse as BaseHanziAnalyzeResponse,
  HanziCardItem as BaseHanziCardItem,
  HanziComparisonMatrix as BaseHanziComparisonMatrix,
  HanziMode,
  HanziStrokeStep,
  HealthResponse,
  HskAnswerItem as BaseHskAnswerItem,
  HskAttemptRecord,
  HskEvaluateRequest as BaseHskEvaluateRequest,
  HskEvaluateResponse as BaseHskEvaluateResponse,
  HskHomographNote as BaseHskHomographNote,
  HskLevel,
  HskMode,
  HskPosFilter,
  HskProgressResponse,
  HskProgressStats,
  HskQuestionItem as BaseHskQuestionItem,
  HskQuestionType,
  HskSessionMeta,
  HskSessionRequest,
  HskSessionResponse as BaseHskSessionResponse,
  HskWeaknessSummary as BaseHskWeaknessSummary,
  HskWeakWordRecord,
  LoginRequest,
  RegisterRequest,
  SentenceAudience,
  SentenceCorpusExample as BaseSentenceCorpusExample,
  SentenceDirection,
  SentenceGrammarItem,
  SentenceTranslateRequest as BaseSentenceTranslateRequest,
  SentenceTranslateResponse as BaseSentenceTranslateResponse,
  SessionCreateRequest,
  SessionItem,
  SessionListResponse,
  SessionMessagesResponse,
  SessionRenameRequest,
  ShoppingAdviseRequest,
  ShoppingAdviseResponse as BaseShoppingAdviseResponse,
  ShoppingAuditBadge,
  ShoppingMode,
  ShoppingPriority,
  ShoppingProductItem as BaseShoppingProductItem,
  UserPublic,
} from "@/types/api";

const RAW_NEXT_PUBLIC_API_URL = process.env.NEXT_PUBLIC_API_URL;
export const API_BASE_URL =
  RAW_NEXT_PUBLIC_API_URL !== undefined
    ? RAW_NEXT_PUBLIC_API_URL.trim().replace(/\/$/, "")
    : "http://127.0.0.1:8000";

const LEGACY_TOKEN_STORAGE_KEY = "hantong_token";

const AUTH_NO_REFRESH_PATHS = new Set([
  "/api/v1/auth/login",
  "/api/v1/auth/register",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
]);

function purgeLegacyStoredToken(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY);
  } catch {
    // Abaikan kegagalan akses storage pada privacy mode
  }
}

if (typeof window !== "undefined") {
  purgeLegacyStoredToken();
}

function resolveApiBaseUrl(): string {
  if (!API_BASE_URL) {
    return "";
  }
  if (typeof window === "undefined") {
    return API_BASE_URL;
  }
  const pageHost = window.location.hostname;
  if (
    RAW_NEXT_PUBLIC_API_URL === undefined &&
    pageHost !== "localhost" &&
    pageHost !== "127.0.0.1" &&
    pageHost !== "::1"
  ) {
    return "";
  }
  try {
    const apiUrl = new URL(API_BASE_URL);
    const isLoopbackPair =
      (pageHost === "localhost" && apiUrl.hostname === "127.0.0.1") ||
      (pageHost === "127.0.0.1" && apiUrl.hostname === "localhost");
    if (isLoopbackPair) {
      apiUrl.hostname = pageHost;
      return apiUrl.toString().replace(/\/$/, "");
    }
  } catch {
    // Gunakan API_BASE_URL default jika URL parsing gagal
  }
  return API_BASE_URL;
}

let activeRefreshPromise: Promise<boolean> | null = null;

export async function refreshAuthSession(): Promise<boolean> {
  if (activeRefreshPromise) {
    return activeRefreshPromise;
  }

  activeRefreshPromise = (async () => {
    const baseUrl = resolveApiBaseUrl();
    try {
      const response = await fetch(`${baseUrl}/api/v1/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: {
          Accept: "application/json",
        },
      });
      if (!response.ok) {
        purgeLegacyStoredToken();
        clearCachedUser();
        return false;
      }
      return true;
    } catch {
      return false;
    } finally {
      activeRefreshPromise = null;
    }
  })();

  return activeRefreshPromise;
}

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
  structure_type: "Struktur karakter",
  category: "Situasi kalimat",
  text: "Teks kalimat",
  max_budget: "Budget maksimal",
  min_rating: "Rating minimal",
  min_votes: "Minimal voter",
  genres: "Genre",
  avoid_genres: "Genre yang dihindari",
  restrictions: "Pantangan makanan",
  main_ingredient: "Bahan utama",
  keyword: "Kata kunci",
  priority: "Prioritas belanja",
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
  progressOptions: RequestProgressOptions = {},
  hasRetriedAfterRefresh = false
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const baseUrl = resolveApiBaseUrl();
  const silent = Boolean(progressOptions.silent);
  if (!silent) {
    startProgress();
  }
  try {
    let response: Response;
    try {
      response = await fetch(`${baseUrl}${path}`, {
        ...options,
        headers,
        credentials: "include",
      });
    } catch {
      throw new ApiError(
        0,
        `Tidak dapat terhubung ke server backend (${baseUrl}). Pastikan server FastAPI aktif.`
      );
    }

    if (
      requireAuth &&
      response.status === 401 &&
      !hasRetriedAfterRefresh &&
      !AUTH_NO_REFRESH_PATHS.has(path)
    ) {
      const refreshed = await refreshAuthSession();
      if (refreshed) {
        return requestJson<T>(path, options, requireAuth, { silent: true }, true);
      }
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
        purgeLegacyStoredToken();
        clearCachedUser();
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

export async function logoutUser(): Promise<DetailResponse> {
  try {
    return await requestJson<DetailResponse>(
      "/api/v1/auth/logout",
      { method: "POST" },
      false
    );
  } finally {
    purgeLegacyStoredToken();
    clearCachedUser();
  }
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

export type {
  HskAttemptRecord,
  HskLevel,
  HskMode,
  HskPosFilter,
  HskProgressResponse,
  HskProgressStats,
  HskQuestionType,
  HskSessionMeta,
  HskSessionRequest,
  HskWeakWordRecord,
};

export interface HskQuestionItem extends BaseHskQuestionItem {
  entry?: string;
  homograph?: string;
  level_label?: string;
  is_multi_pos?: boolean;
  pinyin_variants?: string[];
  source_pdf_page?: number | string | null;
}

export type HskQuestion = HskQuestionItem;

export interface HskSessionResponse
  extends Omit<BaseHskSessionResponse, "questions"> {
  questions: HskQuestionItem[];
}

export interface HskAnswerItem extends BaseHskAnswerItem {
  entry?: string;
  homograph?: string;
  level_label?: string;
  is_multi_pos?: boolean;
  pinyin_variants?: string[];
  source_pdf_page?: number | string | null;
}

export type HskReviewItem = HskAnswerItem;

export interface HskEvaluateRequest
  extends Omit<BaseHskEvaluateRequest, "answers"> {
  answers: HskAnswerItem[];
}

export interface HskHomographNote extends BaseHskHomographNote {
  entries?: string[];
  homograph_indices?: string[];
  level_labels?: string[];
  is_homograph?: boolean;
  is_cross_level?: boolean;
}

export interface HskWeaknessSummary
  extends Omit<BaseHskWeaknessSummary, "homograph_notes"> {
  homograph_notes: HskHomographNote[];
}

export interface HskEvaluateResponse
  extends Omit<BaseHskEvaluateResponse, "wrong_items" | "weakness_summary"> {
  wrong_items: HskAnswerItem[];
  weakness_summary: HskWeaknessSummary;
}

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

export type { HanziMode, HanziStrokeStep };

export interface HanziAnalyzeRequest extends BaseHanziAnalyzeRequest {
  structure_type?: string | null;
}

export interface HanziCardItem extends BaseHanziCardItem {
  semantic_component?: string;
  phonetic_component?: string;
  turning_stroke_count?: number;
  total_stroke_length?: number;
  is_polyphonic?: boolean;
  unicode_block?: string;
}

export type HanziCard = HanziCardItem;

export interface HanziComparisonMatrix extends BaseHanziComparisonMatrix {
  component_diff?: string[];
}

export interface HanziAnalyzeResponse
  extends Omit<BaseHanziAnalyzeResponse, "items" | "comparison_matrix"> {
  items: HanziCardItem[];
  comparison_matrix: HanziComparisonMatrix | null;
}

export function analyzeHanziStudio(payload: HanziAnalyzeRequest): Promise<HanziAnalyzeResponse> {
  const sanitizedPayload: HanziAnalyzeRequest = { ...payload };
  const rawStructure =
    typeof sanitizedPayload.structure_type === "string"
      ? sanitizedPayload.structure_type.trim()
      : "";
  if (rawStructure && rawStructure.toLowerCase() !== "all") {
    sanitizedPayload.structure_type = rawStructure;
  } else {
    delete sanitizedPayload.structure_type;
  }

  return requestJson<HanziAnalyzeResponse>(
    "/api/v1/studio/hanzi/analyze",
    {
      method: "POST",
      body: JSON.stringify(sanitizedPayload),
    },
    true
  );
}

export type { SentenceAudience, SentenceDirection, SentenceGrammarItem };

export interface SentenceTranslateRequest extends BaseSentenceTranslateRequest {
  category?: string | null;
}

export interface SentenceCorpusExample extends BaseSentenceCorpusExample {
  sentence_id?: string;
  categories?: string[];
  script_type?: "simplified" | "traditional" | "mixed" | "neutral" | string;
  has_meaningful_grammar?: boolean;
}

export interface SentenceTranslateResponse
  extends Omit<BaseSentenceTranslateResponse, "corpus_examples"> {
  corpus_examples: SentenceCorpusExample[];
  relaxed_notice?: string | null;
}

export function translateSentenceStudio(
  payload: SentenceTranslateRequest
): Promise<SentenceTranslateResponse> {
  const sanitizedPayload: SentenceTranslateRequest = { ...payload };
  const rawCategory =
    typeof sanitizedPayload.category === "string"
      ? sanitizedPayload.category.trim()
      : "";
  if (rawCategory && rawCategory.toLowerCase() !== "all") {
    sanitizedPayload.category = rawCategory;
  } else {
    delete sanitizedPayload.category;
  }

  return requestJson<SentenceTranslateResponse>(
    "/api/v1/studio/sentence/translate",
    {
      method: "POST",
      body: JSON.stringify(sanitizedPayload),
    },
    true
  );
}

export type { DramaTimeBudget };

export interface DramaRecommendRequest extends BaseDramaRecommendRequest {
  genres?: string[];
  avoid_genres?: string[];
  min_votes?: number | null;
}

export interface DramaItem extends BaseDramaItem {
  content_type?: string;
  mdl_votes?: number;
  rating_avg?: number | null;
  duration_min?: number | null;
  total_runtime_min?: number | null;
  main_cast?: string | string[];
  tags?: string | string[];
  status?: string;
  url?: string | null;
}

export type DramaCard = DramaItem;

export interface DramaRecommendResponse
  extends Omit<BaseDramaRecommendResponse, "items"> {
  items: DramaItem[];
}

export function recommendDramasStudio(
  payload: DramaRecommendRequest
): Promise<DramaRecommendResponse> {
  const sanitizedPayload: DramaRecommendRequest = { ...payload };

  if (Array.isArray(sanitizedPayload.genres)) {
    const seenGenres = new Set<string>();
    const cleanedGenres: string[] = [];
    for (const rawGenre of sanitizedPayload.genres) {
      const trimmed = typeof rawGenre === "string" ? rawGenre.trim() : "";
      const key = trimmed.toLowerCase();
      if (trimmed && !seenGenres.has(key)) {
        seenGenres.add(key);
        cleanedGenres.push(trimmed);
      }
    }
    if (cleanedGenres.length > 0) {
      sanitizedPayload.genres = cleanedGenres;
      sanitizedPayload.genre =
        cleanedGenres.length === 1 ? cleanedGenres[0] : null;
    } else {
      delete sanitizedPayload.genres;
    }
  } else {
    delete sanitizedPayload.genres;
  }

  if (Array.isArray(sanitizedPayload.avoid_genres)) {
    const seen = new Set<string>();
    const cleanedAvoid: string[] = [];
    for (const rawItem of sanitizedPayload.avoid_genres) {
      const trimmed = typeof rawItem === "string" ? rawItem.trim() : "";
      const key = trimmed.toLowerCase();
      if (trimmed && !seen.has(key)) {
        seen.add(key);
        cleanedAvoid.push(trimmed);
      }
    }
    if (cleanedAvoid.length > 0) {
      sanitizedPayload.avoid_genres = cleanedAvoid;
    } else {
      delete sanitizedPayload.avoid_genres;
    }
  } else {
    delete sanitizedPayload.avoid_genres;
  }

  const rawVotes = sanitizedPayload.min_votes;
  if (typeof rawVotes === "number" && Number.isFinite(rawVotes) && rawVotes > 0) {
    sanitizedPayload.min_votes = Math.floor(rawVotes);
  } else {
    delete sanitizedPayload.min_votes;
  }

  return requestJson<DramaRecommendResponse>(
    "/api/v1/studio/drama/recommend",
    {
      method: "POST",
      body: JSON.stringify(sanitizedPayload),
    },
    true
  );
}

export type { CulinarySituation, CulinaryTaste };

export type CulinaryRestriction = BaseCulinaryRestriction | "no_alcohol";

export interface CulinaryDecideRequest
  extends Omit<BaseCulinaryDecideRequest, "restrictions"> {
  restrictions: CulinaryRestriction[];
}

export interface CulinaryDishItem extends BaseCulinaryDishItem {
  contains_pork?: boolean;
  contains_alcohol?: boolean;
  cooking_method?: string;
  prep_time_min?: number | null;
  not_suitable_for?: string;
  suitable_for?: string;
  nutrition_highlights?: string;
  price_cny_sim?: number | null;
}

export type CulinaryDishCard = CulinaryDishItem;

export interface CulinaryDecideResponse
  extends Omit<
    BaseCulinaryDecideResponse,
    "restrictions" | "primary_dish" | "companion_dish" | "items"
  > {
  restrictions: CulinaryRestriction[];
  primary_dish: CulinaryDishItem | null;
  companion_dish: CulinaryDishItem | null;
  items: CulinaryDishItem[];
}

const VALID_CULINARY_RESTRICTIONS = new Set<CulinaryRestriction>([
  "no_pork",
  "no_alcohol",
  "no_seafood",
  "not_spicy",
  "vegetarian",
]);

export function decideCulinaryStudio(
  payload: CulinaryDecideRequest
): Promise<CulinaryDecideResponse> {
  const seen = new Set<CulinaryRestriction>();
  const cleanedRestrictions: CulinaryRestriction[] = [];
  for (const raw of Array.isArray(payload.restrictions) ? payload.restrictions : []) {
    const norm = (typeof raw === "string" ? raw : "")
      .trim()
      .toLowerCase() as CulinaryRestriction;
    if (VALID_CULINARY_RESTRICTIONS.has(norm) && !seen.has(norm)) {
      seen.add(norm);
      cleanedRestrictions.push(norm);
    }
  }

  const sanitizedMain =
    typeof payload.main_ingredient === "string"
      ? payload.main_ingredient.trim() || null
      : null;

  const sanitizedPayload: CulinaryDecideRequest = {
    ...payload,
    restrictions: cleanedRestrictions,
    main_ingredient: sanitizedMain,
  };

  return requestJson<CulinaryDecideResponse>(
    "/api/v1/studio/culinary/decide",
    {
      method: "POST",
      body: JSON.stringify(sanitizedPayload),
    },
    true
  );
}

export type {
  ShoppingAdviseRequest,
  ShoppingAuditBadge,
  ShoppingMode,
  ShoppingPriority,
};

export interface ShoppingProductItem extends BaseShoppingProductItem {
  product_id?: string;
  product_name?: string;
  product_name_zh?: string;
  product_name_id?: string;
  pinyin?: string;
  subcategory?: string;
  store_name?: string;
  stock_status?: string;
  sales_volume?: number | null;
  specifications?: string;
  product_description?: string;
  price_cny?: number;
  original_price_cny?: number | null;
  discount_price_cny?: number;
  discount_pct?: number | null;
  rating_5?: number | null;
}

export type ShoppingItem = ShoppingProductItem;

export interface ShoppingAdviseResponse
  extends Omit<
    BaseShoppingAdviseResponse,
    "winner" | "alternatives" | "items"
  > {
  winner: ShoppingProductItem | null;
  alternatives: ShoppingProductItem[];
  items: ShoppingProductItem[];
  not_in_catalog_term?: string | null;
}

export function adviseShoppingStudio(
  payload: ShoppingAdviseRequest
): Promise<ShoppingAdviseResponse> {
  const rawBudget = Number(payload.max_budget);
  if (!Number.isFinite(rawBudget) || rawBudget <= 0) {
    return Promise.reject(
      new ApiError(422, "Masukkan total budget maksimal lebih besar dari 0.")
    );
  }

  const rawCategory =
    typeof payload.category === "string" ? payload.category.trim() : "";
  const cleanCategory =
    rawCategory && rawCategory.toLowerCase() !== "all" ? rawCategory : null;
  const cleanKeyword =
    typeof payload.keyword === "string" ? payload.keyword.trim() || null : null;

  const sanitizedPayload: ShoppingAdviseRequest = {
    ...payload,
    max_budget: rawBudget,
    category: cleanCategory,
    keyword: cleanKeyword,
  };

  return requestJson<ShoppingAdviseResponse>(
    "/api/v1/studio/shopping/advise",
    {
      method: "POST",
      body: JSON.stringify(sanitizedPayload),
    },
    true
  );
}

// ---------------------------------------------------------------------------
// Studio Contextual Assistant API Types & Functions
// ---------------------------------------------------------------------------

export interface AssistantStarterItem {
  label: string;
  prompt: string;
  kind: "module" | "cross_module";
}

export interface SentenceStudioHandoffPayload {
  source_text?: string;
  text?: string;
  direction?: SentenceDirection;
  audience?: SentenceAudience;
  category?: string | null;
  result?: SentenceTranslateResponse | null;
}

export interface AssistantActionHandoff {
  type:
    | "launch_hsk_quiz"
    | "open_hanzi_lab"
    | "open_sentence_studio"
    | "open_drama_finder"
    | "open_culinary_decider"
    | "open_shopping_advisor";
  target_tab:
    | "hsk"
    | "hanzi"
    | "sentence"
    | "translator"
    | "drama"
    | "culinary"
    | "shopping";
  label: string;
  payload: Record<string, unknown>;
}

export interface StudioAssistantChatRequest {
  message: string;
  active_module?: string | null;
  session_id?: string | null;
  show_pinyin?: boolean;
  history?: Array<{ role: string; content: string }>;
}

export interface StudioAssistantChatResponse {
  session_id: string;
  status: "ok" | "blocked";
  reply: string;
  modules_used: string[];
  action_handoff?: AssistantActionHandoff | null;
  recipe_matched: boolean;
  latency_ms: number;
}

interface StudioAssistantStartersResponse {
  starters: AssistantStarterItem[];
}

export async function getStudioAssistantStarters(
  activeModule?: string
): Promise<AssistantStarterItem[]> {
  const query = activeModule
    ? `?active_module=${encodeURIComponent(activeModule)}`
    : "";
  const res = await requestJson<StudioAssistantStartersResponse>(
    `/api/v1/studio/assistant/starters${query}`,
    { method: "GET", cache: "no-store" },
    true,
    { silent: true }
  );
  return Array.isArray(res?.starters) ? res.starters : [];
}

export async function sendStudioAssistantMessage(
  body: StudioAssistantChatRequest
): Promise<StudioAssistantChatResponse> {
  try {
    return await requestJson<StudioAssistantChatResponse>(
      "/api/v1/studio/assistant/chat",
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      true,
      { silent: true }
    );
  } catch (err) {
    if (err instanceof ApiError && err.status === 429) {
      const waitMsg = err.retryAfter
        ? `Terlalu banyak permintaan ke asisten. Silakan tunggu ${err.retryAfter} detik sebelum mencoba lagi.`
        : "Terlalu banyak permintaan ke asisten. Silakan coba lagi sebentar.";
      throw new ApiError(429, waitMsg, err.retryAfter);
    }
    throw err;
  }
}

export interface AssistantSessionSummary {
  session_id: string;
  title: string;
  turn_count: number;
  last_active_module?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AssistantSessionTurn {
  id: string | number;
  user_message: string;
  assistant_reply: string;
  status: "ok" | "blocked";
  modules_used: string[];
  action_handoff?: AssistantActionHandoff | null;
  created_at: string;
}

interface StudioAssistantSessionsResponse {
  sessions: AssistantSessionSummary[];
}

interface StudioAssistantSessionMessagesResponse {
  session_id: string;
  turns: AssistantSessionTurn[];
}

interface StudioAssistantDeleteSessionResponse {
  deleted: boolean;
  session_id: string;
}

export async function getStudioAssistantSessions(
  limit = 30
): Promise<{ sessions: AssistantSessionSummary[] }> {
  const res = await requestJson<StudioAssistantSessionsResponse>(
    `/api/v1/studio/assistant/sessions?limit=${encodeURIComponent(String(limit))}`,
    { method: "GET", cache: "no-store" },
    true,
    { silent: true }
  );
  return {
    sessions: Array.isArray(res?.sessions) ? res.sessions : [],
  };
}

export async function getStudioAssistantSessionMessages(
  sessionId: string
): Promise<{ session_id: string; turns: AssistantSessionTurn[] }> {
  const res = await requestJson<StudioAssistantSessionMessagesResponse>(
    `/api/v1/studio/assistant/sessions/${encodeURIComponent(sessionId)}/messages`,
    { method: "GET", cache: "no-store" },
    true,
    { silent: true }
  );
  return {
    session_id: res?.session_id ?? sessionId,
    turns: Array.isArray(res?.turns) ? res.turns : [],
  };
}

export async function deleteStudioAssistantSession(
  sessionId: string
): Promise<{ deleted: boolean; session_id: string }> {
  return requestJson<StudioAssistantDeleteSessionResponse>(
    `/api/v1/studio/assistant/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
    true,
    { silent: true }
  );
}

// ---------------------------------------------------------------------------
// Studio Per-User Private Module History API (Non-HSK)
// ---------------------------------------------------------------------------

export type StudioHistoryModule =
  | "hanzi"
  | "translator"
  | "drama"
  | "culinary"
  | "shopping";

export interface StudioModuleHistorySummary {
  id: string;
  module: StudioHistoryModule;
  title: string;
  request: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface StudioModuleHistoryDetail<
  TReq = Record<string, unknown>,
  TRes = Record<string, unknown>,
> {
  id: string;
  module: StudioHistoryModule;
  title: string;
  request: TReq;
  response: TRes;
  created_at: string;
  updated_at: string;
}

interface StudioModuleHistoryListResponse {
  items: StudioModuleHistorySummary[];
}

export async function getStudioModuleHistory(
  module?: StudioHistoryModule,
  limit = 15
): Promise<StudioModuleHistorySummary[]> {
  const params = new URLSearchParams();
  if (module) {
    params.set("module", module);
  }
  params.set("limit", String(limit));
  const res = await requestJson<StudioModuleHistoryListResponse>(
    `/api/v1/studio/history?${params.toString()}`,
    { method: "GET", cache: "no-store" },
    true,
    { silent: true }
  );
  return Array.isArray(res?.items) ? res.items : [];
}

export function getStudioModuleHistoryDetail<
  TReq = Record<string, unknown>,
  TRes = Record<string, unknown>,
>(historyId: string): Promise<StudioModuleHistoryDetail<TReq, TRes>> {
  return requestJson<StudioModuleHistoryDetail<TReq, TRes>>(
    `/api/v1/studio/history/${encodeURIComponent(historyId)}`,
    { method: "GET", cache: "no-store" },
    true,
    { silent: true }
  );
}

export function deleteStudioModuleHistory(
  historyId: string
): Promise<{ deleted: boolean; id: string }> {
  return requestJson<{ deleted: boolean; id: string }>(
    `/api/v1/studio/history/${encodeURIComponent(historyId)}`,
    { method: "DELETE" },
    true,
    { silent: true }
  );
}
