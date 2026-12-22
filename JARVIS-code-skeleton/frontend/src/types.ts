export type AssistantState =
  | "IDLE"
  | "LISTENING"
  | "TRANSCRIBING"
  | "THINKING"
  | "WAITING_APPROVAL"
  | "EXECUTING"
  | "SPEAKING"
  | "ERROR";

export const ASSISTANT_STATES: readonly AssistantState[] = [
  "IDLE",
  "LISTENING",
  "TRANSCRIBING",
  "THINKING",
  "WAITING_APPROVAL",
  "EXECUTING",
  "SPEAKING",
  "ERROR",
];

export type LlmStatus = "available" | "model_missing" | "unavailable";

/** GET /api/health */
export interface Health {
  status: "ok";
  llm: LlmStatus;
  model: { name: string; installed: boolean | null };
  detail?: string;
  limits: { max_message_chars: number };
}

/** POST /api/chat */
export interface ChatResponse {
  conversation_id: string;
  message: string;
  cancelled: boolean;
}

/** Envelope of every event pushed over the WebSocket. */
export interface BackendEvent {
  event_id: string;
  type: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

export type SocketStatus = "connecting" | "open" | "reconnecting";

export type MessageStatus = "streaming" | "done" | "cancelled" | "error";

export interface UiMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  status: MessageStatus;
}
