import { ASSISTANT_STATES, type AssistantState, type BackendEvent } from "../types";

/** Parse one WebSocket message. Returns null for anything that is not a well-formed event. */
export function parseBackendEvent(raw: unknown): BackendEvent | null {
  if (typeof raw !== "string") return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof data !== "object" || data === null) return null;
  const record = data as Record<string, unknown>;
  const { event_id, type, timestamp, payload } = record;
  if (typeof event_id !== "string" || typeof type !== "string" || typeof timestamp !== "string") {
    return null;
  }
  if (payload !== undefined && (typeof payload !== "object" || payload === null)) return null;
  return {
    event_id,
    type,
    timestamp,
    payload: (payload ?? {}) as Record<string, unknown>,
  };
}

export function isAssistantState(value: unknown): value is AssistantState {
  return typeof value === "string" && (ASSISTANT_STATES as readonly string[]).includes(value);
}

export function payloadString(event: BackendEvent, key: string): string | undefined {
  const value = event.payload[key];
  return typeof value === "string" ? value : undefined;
}
