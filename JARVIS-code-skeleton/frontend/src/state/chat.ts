import { describeError } from "../lib/errors";
import type { UiMessage } from "../types";

export interface ChatState {
  conversationId: string;
  messages: UiMessage[];
  /** True from the moment a message is sent until the backend has answered (or failed). */
  pending: boolean;
}

export type ChatAction =
  | { type: "user_sent"; id: string; text: string }
  | { type: "delta"; conversationId: string; text: string }
  /** The final answer from POST /api/chat; `message` is the clean text, or the partial text if cancelled. */
  | { type: "reply"; conversationId: string; message: string; cancelled: boolean }
  | { type: "failed"; conversationId: string; code: string; message: string }
  /** Throw away a half-streamed answer (the backend reported an error mid-stream). */
  | { type: "discard_partial"; conversationId: string }
  | { type: "reset"; conversationId: string };

export const WELCOME: UiMessage = {
  id: "welcome",
  role: "assistant",
  content: "J.A.R.V.I.S. készen áll. Miben segíthetek?",
  status: "done",
};

export function initialChatState(conversationId: string): ChatState {
  return { conversationId, messages: [WELCOME], pending: false };
}

function lastIsStreaming(messages: UiMessage[]): boolean {
  const last = messages.at(-1);
  return last?.role === "assistant" && last.status === "streaming";
}

function withoutStreaming(messages: UiMessage[]): UiMessage[] {
  return lastIsStreaming(messages) ? messages.slice(0, -1) : messages;
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "user_sent": {
      if (state.pending) return state; // one answer at a time
      const message: UiMessage = { id: action.id, role: "user", content: action.text, status: "done" };
      return { ...state, pending: true, messages: [...state.messages, message] };
    }

    case "delta": {
      if (!state.pending || action.conversationId !== state.conversationId) return state;
      const last = state.messages.at(-1);
      if (last && lastIsStreaming(state.messages)) {
        const grown = { ...last, content: last.content + action.text };
        return { ...state, messages: [...state.messages.slice(0, -1), grown] };
      }
      const started: UiMessage = {
        id: `assistant-${state.messages.length}`,
        role: "assistant",
        content: action.text,
        status: "streaming",
      };
      return { ...state, messages: [...state.messages, started] };
    }

    case "reply": {
      if (action.conversationId !== state.conversationId) return state;
      const rest = withoutStreaming(state.messages);
      if (action.cancelled) {
        const streamed = state.messages.length !== rest.length ? state.messages.at(-1)!.content : "";
        const content = action.message || streamed;
        if (!content.trim()) return { ...state, pending: false, messages: rest };
        const stopped: UiMessage = {
          id: `assistant-${rest.length}`,
          role: "assistant",
          content,
          status: "cancelled",
        };
        return { ...state, pending: false, messages: [...rest, stopped] };
      }
      const done: UiMessage = {
        id: `assistant-${rest.length}`,
        role: "assistant",
        content: action.message,
        status: "done",
      };
      return { ...state, pending: false, messages: [...rest, done] };
    }

    case "discard_partial": {
      if (action.conversationId !== state.conversationId) return state;
      return { ...state, messages: withoutStreaming(state.messages) };
    }

    case "failed": {
      if (action.conversationId !== state.conversationId) return state;
      const rest = withoutStreaming(state.messages);
      const notice: UiMessage = {
        id: `system-${rest.length}`,
        role: "system",
        content: describeError(action.code, action.message),
        status: "error",
      };
      return { ...state, pending: false, messages: [...rest, notice] };
    }

    case "reset":
      return initialChatState(action.conversationId);
  }
}
