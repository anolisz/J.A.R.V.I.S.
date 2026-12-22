import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { BACKEND_URL, DEFAULT_MAX_MESSAGE_CHARS } from "../config";
import { BackendClient, toBackendError } from "../lib/api";
import { isAssistantState, payloadString } from "../lib/events";
import { newId } from "../lib/ids";
import { ReconnectingSocket } from "../lib/reconnect";
import { chatReducer, initialChatState } from "../state/chat";
import type { AssistantState, BackendEvent, Health, SocketStatus } from "../types";

const HEALTH_POLL_MS = 10_000;

export function useJarvis(client: BackendClient = defaultClient) {
  const [chat, dispatch] = useReducer(chatReducer, undefined, () => initialChatState(newId()));
  const [socketStatus, setSocketStatus] = useState<SocketStatus>("connecting");
  const [assistantState, setAssistantState] = useState<AssistantState>("IDLE");
  const [health, setHealth] = useState<Health | null>(null);

  // Refs hold values that callbacks need synchronously, without waiting for a re-render.
  const conversationRef = useRef(chat.conversationId);
  conversationRef.current = chat.conversationId;
  const sendingRef = useRef(false);
  const socketIsOpen = socketStatus === "open";

  // Live events: streamed answer text, state changes and mid-stream errors.
  useEffect(() => {
    const handleEvent = (event: BackendEvent) => {
      const conversationId = payloadString(event, "conversation_id");
      switch (event.type) {
        case "state_changed": {
          const state = event.payload.state;
          if (isAssistantState(state)) setAssistantState(state);
          break;
        }
        case "assistant_delta": {
          const text = payloadString(event, "text");
          if (conversationId && text) dispatch({ type: "delta", conversationId, text });
          break;
        }
        case "error":
          if (conversationId) dispatch({ type: "discard_partial", conversationId });
          break;
      }
    };
    const socket = new ReconnectingSocket({
      url: client.wsUrl(),
      onEvent: handleEvent,
      onStatus: setSocketStatus,
    });
    socket.start();
    return () => socket.stop();
  }, [client]);

  // Health: poll, and refresh right after every (re)connect.
  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => {
      client
        .health(controller.signal)
        .then(setHealth)
        .catch(() => {
          // unreachable or failing: show "unknown" (the banner explains), unless we were stopped
          if (!controller.signal.aborted) setHealth(null);
        });
    };
    refresh();
    const timer = setInterval(refresh, HEALTH_POLL_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
    // Re-run (an immediate refresh) whenever the socket opens, i.e. after every (re)connect.
  }, [client, socketIsOpen]);

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || sendingRef.current) return;
      sendingRef.current = true;
      const conversationId = conversationRef.current;
      dispatch({ type: "user_sent", id: newId(), text: trimmed });
      try {
        const reply = await client.chat({ text: trimmed, conversationId });
        dispatch({
          type: "reply",
          conversationId: reply.conversation_id,
          message: reply.message,
          cancelled: reply.cancelled,
        });
      } catch (error) {
        const failure = toBackendError(error);
        dispatch({ type: "failed", conversationId, code: failure.code, message: failure.message });
      } finally {
        sendingRef.current = false;
      }
    },
    [client],
  );

  const cancel = useCallback(async () => {
    try {
      await client.cancel();
    } catch {
      // nothing to cancel, or the backend is gone: the pending chat call will report it
    }
  }, [client]);

  const newConversation = useCallback(() => {
    if (sendingRef.current) return;
    dispatch({ type: "reset", conversationId: newId() });
  }, []);

  return {
    chat,
    socketStatus,
    assistantState,
    health,
    maxChars: health?.limits.max_message_chars ?? DEFAULT_MAX_MESSAGE_CHARS,
    send,
    cancel,
    newConversation,
  };
}

const defaultClient = new BackendClient(BACKEND_URL);
