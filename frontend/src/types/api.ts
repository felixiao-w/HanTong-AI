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
