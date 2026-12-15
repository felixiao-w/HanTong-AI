export type RoutingMode = "python_rule" | "llm_router";

export type AgentId =
  | "hsk_quiz"
  | "sentence_translator"
  | "hanzi_stroke"
  | "drama_recommender"
  | "culinary_menu"
  | "shopping_assistant";

export interface HealthDatabaseStatus {
  status: string;
  path?: string;
  detail?: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  subtitle?: string;
  version: string;
  llm?: {
    provider?: string;
    model?: string;
    api_key_configured?: boolean;
  };
  database?: HealthDatabaseStatus;
  user_database?: HealthDatabaseStatus;
  agents?: string[];
}

export interface UserPublic {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserPublic;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface SessionItem {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface SessionListResponse {
  sessions: SessionItem[];
  total: number;
}

export interface SessionCreateRequest {
  title?: string | null;
}

export interface SessionRenameRequest {
  title: string;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  agents_used: string[];
  routing_mode: RoutingMode | string | null;
  data_references: Record<string, unknown>[];
  created_at: string;
}

export interface SessionMessagesResponse {
  session: SessionItem;
  messages: ChatMessageItem[];
}

export interface ChatRequest {
  session_id?: string | null;
  message: string;
}

export interface ChatResponse {
  session_id: string;
  session_title: string;
  message_id: string;
  response: string;
  agents_used: string[];
  routing_mode: RoutingMode;
  data_references: Record<string, unknown>[];
  created_at: string;
}

export interface DetailResponse {
  detail: string;
}

// ---------------------------------------------------------------------------
// 6-Module Interactive Studio Types
// ---------------------------------------------------------------------------

export type StudioTabId =
  | "hsk"
  | "hanzi"
  | "translator"
  | "drama"
  | "culinary"
  | "shopping";

// 1. HSK Quiz & Ujian Arena
export type HskLevel = "1" | "2" | "3" | "4" | "5" | "6" | "7-9";
export type HskMode = "latihan" | "kuis" | "ujian";
export type HskPosFilter = "all" | "verb" | "noun" | "adj" | "idiom";
export type HskQuestionType = "hanzi_to_def" | "def_to_hanzi" | "pos_match";

export interface HskSessionRequest {
  level: HskLevel;
  mode: HskMode;
  pos_filter: HskPosFilter;
  question_count: number;
  show_pinyin: boolean;
  focus_weak_words?: boolean;
}

export interface HskSessionMeta {
  level: string;
  mode: HskMode;
  show_pinyin: boolean;
  time_limit_seconds: number | null;
  source_row_count: number;
}

export interface HskQuestionItem {
  id: number;
  question_type: HskQuestionType;
  prompt: string;
  hanzi: string;
  pinyin: string;
  level: string;
  part_of_speech: string;
  definition: string;
  options: string[];
  correct_answer: string;
  hint: string | null;
}

export interface HskSessionResponse {
  session_meta: HskSessionMeta;
  questions: HskQuestionItem[];
}

export interface HskAnswerItem {
  hanzi: string;
  pinyin: string;
  level: string;
  part_of_speech: string;
  definition: string;
  user_answer: string;
  correct_answer: string;
  is_correct: boolean;
}

export interface HskEvaluateRequest {
  level: string;
  mode: HskMode;
  show_pinyin: boolean;
  duration_seconds: number;
  answers: HskAnswerItem[];
}

export interface HskHomographNote {
  hanzi: string;
  entries_count: number;
  readings: string[];
}

export interface HskWeaknessSummary {
  wrong_count: number;
  dominant_weak_pos: string | null;
  pos_breakdown: Record<string, number>;
  homograph_notes: HskHomographNote[];
  recommended_hanzi_drill: string[];
}

export interface HskEvaluateResponse {
  score_percent: number;
  correct_count: number;
  wrong_count: number;
  total_questions: number;
  wrong_items: HskAnswerItem[];
  weakness_summary: HskWeaknessSummary;
  ai_feedback: string;
}

export interface HskProgressStats {
  total_attempts: number;
  avg_score: number;
  best_score: number;
  total_weak_words: number;
}

export interface HskAttemptRecord {
  id: number;
  level: string;
  mode: string;
  show_pinyin: boolean;
  total_questions: number;
  correct_count: number;
  score_percent: number;
  duration_seconds: number;
  ai_feedback: string;
  created_at: string;
}

export interface HskWeakWordRecord {
  id: number;
  hanzi: string;
  pinyin: string;
  level: string;
  part_of_speech: string;
  definition: string;
  wrong_count: number;
  last_wrong_at: string;
}

export interface HskProgressResponse {
  stats: HskProgressStats;
  recent_attempts: HskAttemptRecord[];
  weak_words: HskWeakWordRecord[];
}

// 2. Hanzi Stroke & Confusable Disambiguator
export type HanziMode = "inspect" | "compare" | "filter";

export interface HanziAnalyzeRequest {
  mode: HanziMode;
  characters?: string | null;
  radical?: string | null;
  min_strokes?: number | null;
  max_strokes?: number | null;
  etymology_type?: string | null;
  limit?: number;
  show_pinyin: boolean;
}

export interface HanziStrokeStep {
  step: number;
  stroke: string;
}

export interface HanziCardItem {
  character: string;
  pinyin: string;
  pinyin_raw: string;
  definition: string;
  radical: string;
  stroke_count: number;
  stroke_complexity: string;
  decomposition: string;
  structure_type: string;
  etymology_type: string;
  etymology_hint: string;
  stroke_order_summary: string;
  stroke_steps: HanziStrokeStep[];
}

export interface HanziComparisonMatrix {
  characters: string[];
  radical_diff: string[];
  stroke_count_diff: string[];
  structure_ids_diff: string[];
  first_stroke_diff: string[];
  key_differences: string[];
  ai_memory_tip: string;
}

export interface HanziAnalyzeResponse {
  mode: HanziMode;
  show_pinyin: boolean;
  items: HanziCardItem[];
  comparison_matrix: HanziComparisonMatrix | null;
  ai_summary: string;
}

// 3. Sentence Translator (Social Context)
export type SentenceDirection = "auto" | "id_to_zh" | "zh_to_id";
export type SentenceAudience = "teman" | "dosen_atasan" | "umum";

export interface SentenceTranslateRequest {
  text: string;
  direction: SentenceDirection;
  audience: SentenceAudience;
  show_pinyin: boolean;
}

export interface SentenceGrammarItem {
  segment: string;
  role: string;
  note: string;
}

export interface SentenceCorpusExample {
  mandarin: string;
  pinyin: string;
  indonesian: string;
  category: string;
  grammar_note: string;
}

export interface SentenceTranslateResponse {
  source_text: string;
  direction: "id_to_zh" | "zh_to_id";
  audience: SentenceAudience;
  show_pinyin: boolean;
  translated_text: string;
  pinyin: string;
  hanzi_tokens: string[];
  politeness_note: string;
  grammar_breakdown: SentenceGrammarItem[];
  corpus_examples: SentenceCorpusExample[];
}

// 4. C-Drama & C-Movie Matchmaker
export type DramaTimeBudget = "movie" | "short_series" | "marathon" | "any";

export interface DramaRecommendRequest {
  time_budget: DramaTimeBudget;
  mood: string;
  genre?: string | null;
  region?: string | null;
  min_rating?: number | null;
}

export interface DramaItem {
  title: string;
  title_en: string;
  title_zh: string;
  type: string;
  genre: string;
  region: string;
  year: number | null;
  rating: number | null;
  episodes: number | null;
  duration: string;
  synopsis: string;
}

export interface DramaRecommendResponse {
  time_budget: DramaTimeBudget;
  mood: string;
  relaxed_notice: string | null;
  items: DramaItem[];
  ai_vibe_check: string;
}

// 5. Chinese Culinary Decider & Pantangan Guard
export type CulinarySituation = "bingung_pilihkan" | "makan_cepat" | "rombongan";
export type CulinaryTaste = "any" | "pedas" | "gurih" | "manis" | "asam" | "berkuah";
export type CulinaryRestriction = "no_pork" | "no_seafood" | "not_spicy" | "vegetarian";

export interface CulinaryDecideRequest {
  situation: CulinarySituation;
  taste: CulinaryTaste;
  restrictions: CulinaryRestriction[];
  main_ingredient?: string | null;
}

export interface CulinaryDishItem {
  dish_zh: string;
  pinyin: string;
  dish_id: string;
  region: string;
  flavor_profile: string;
  main_ingredients: string;
  spicy_level: string;
  halal_note: string;
  description_id: string;
}

export interface CulinaryDecideResponse {
  situation: CulinarySituation;
  taste: CulinaryTaste;
  restrictions: CulinaryRestriction[];
  relaxed_notice: string | null;
  safety_note: string;
  primary_dish: CulinaryDishItem | null;
  companion_dish: CulinaryDishItem | null;
  items: CulinaryDishItem[];
  hanzi_extract: string[];
  ai_decision_reason: string;
}

// 6. Mandarin Shopping Advisor & Budget Bundler
export type ShoppingMode = "single_best" | "budget_bundle";
export type ShoppingPriority = "safe_trusted" | "max_savings";
export type ShoppingAuditBadge =
  | "Teruji & Aman"
  | "Layak Pertimbang"
  | "Waspada: Cek Kualitas / Ulasan Minim"
  | string;

export interface ShoppingAdviseRequest {
  mode: ShoppingMode;
  category?: string | null;
  keyword?: string | null;
  max_budget: number;
  priority: ShoppingPriority;
}

export interface ShoppingProductItem {
  name: string;
  product_zh: string;
  category: string;
  platform: string;
  price: number;
  original_price: number | null;
  discount_percent: number | null;
  rating: number | null;
  review_count: number | null;
  specs: string;
  trust_score: number;
  audit_badge: ShoppingAuditBadge;
  audit_reason: string;
}

export interface ShoppingAdviseResponse {
  mode: ShoppingMode;
  priority: ShoppingPriority;
  max_budget: number;
  relaxed_notice: string | null;
  bundle_total: number;
  remaining_budget: number;
  winner: ShoppingProductItem | null;
  alternatives: ShoppingProductItem[];
  items: ShoppingProductItem[];
  ai_tradeoff_summary: string;
}
