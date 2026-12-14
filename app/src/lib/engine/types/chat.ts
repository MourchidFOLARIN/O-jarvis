// Conversations, mémoire, modèles et le flux d'une réponse.

import type { PlanSummary, ToolActivity } from "./actions";

export interface Conversation {
  id: string;
  title: string;
  channel: "app" | "voice" | "telegram";
  created_at: string;
  updated_at: string;
  message_count: number;
  preview: string;
  /** Pendant une recherche : trouvée par le sens, par les mots, ou les deux. */
  via?: "sens" | "mots" | "les deux" | null;
}

export interface StoredMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  status: "ok" | "error" | "interrupted" | "streaming";
  created_at: string;
  provider: string | null;
  model: string | null;
  tokens_in: number | null;
  tokens_out: number | null;
  cost_usd: number | null;
  latency_ms: number | null;
  trace_id: string | null;
  /** Outils utilisés, plans proposés et images jointes pendant ce tour. */
  meta?: { tools?: ToolActivity[]; plans?: string[]; images?: ShownImage[] };
}

/** Image jointe à une réponse. `kind` : « ecran » aujourd'hui, d'autres plus tard. */
export interface ShownImage {
  id: string;
  kind: string;
  mime?: string;
  /** Avertissement affiché avec l'image (une capture peut montrer des secrets). */
  warning?: string;
}

export interface ConversationDetail extends Conversation {
  messages: StoredMessage[];
}

/** Un modèle plus fort que Jarvis propose pour refaire une réponse : tu choisis. */
export interface StrongerModel {
  model: string;
  label: string;
}

export type MemoryKind = "fait" | "preference" | "profil" | "impasse" | "machine";

export interface MemoryItem {
  id: number;
  kind: MemoryKind;
  content: string;
  source: "conversation" | "manuel";
  confidence: number;
  pinned: boolean;
  created_at: string;
  updated_at: string;
  last_used_at: string | null;
  use_count: number;
  /** Santé, argent, adresse… : envoyé à Jarvis seulement quand la question en parle. */
  personnel: boolean;
  /** Le jour dont parle le souvenir (AAAA-MM-JJ), s'il est dit. */
  event_date: string | null;
  /** Un souvenir de quelques jours s'efface seul à ce moment (jamais s'il est épinglé). */
  expires_at: string | null;
}

export interface ProviderStatus {
  provider: string;
  configured: boolean;
  local: boolean;
  available: boolean;
  degraded: boolean;
  last_error: string | null;
}

export interface ModelInfo {
  provider: string;
  model: string;
  label: string;
  tools: boolean;
  vision: boolean;
  local: boolean;
  price_in: number | null;
  price_out: number | null;
}

export interface ContextItemSummary {
  kind: string;
  preview: string;
  kept: boolean;
}

export type ChatStreamEvent =
  | {
      type: "start";
      conversation_id: string;
      user_message_id: number;
      assistant_message_id: number;
    }
  | {
      type: "context";
      budget: number;
      used: number;
      items: ContextItemSummary[];
      /** Une tâche lourde : un modèle plus fort est proposé (« fournisseur/modèle »). */
      stronger?: StrongerModel;
    }
  | { type: "route"; provider: string; model: string; fallback_from: string | null }
  | { type: "delta"; text: string }
  /** Image jointe à la réponse : les octets se lisent sur le moteur, le temps de l'affichage. */
  | ({ type: "image" } & ShownImage)
  /** Le modèle commence un appel d'outil (ses arguments, parfois un fichier entier, suivent). */
  | { type: "writing"; tool: string }
  | ({ type: "tool" } & ToolActivity)
  | ({ type: "plan" } & PlanSummary)
  | {
      type: "done";
      conversation_id: string;
      message_id: number;
      provider: string | null;
      model: string | null;
      tokens_in: number;
      tokens_out: number;
      cost_usd: number | null;
      latency_ms: number | null;
      first_token_ms: number | null;
      trace_id: string;
      plans?: string[];
    }
  | { type: "error"; message: string; partial?: boolean };
