import type { Health, SocketStatus } from "../types";

/** Hungarian, user-facing text for a backend error code (the backend message is English). */
export function describeError(code: string, backendMessage: string): string {
  switch (code) {
    case "network":
      return "A backend nem érhető el. Indítsd el: python -m app.serve";
    case "llm_unavailable":
      return "Az Ollama nem érhető el. Indítsd el az Ollamát, majd próbáld újra.";
    case "model_not_installed":
      return `A modell nincs telepítve. ${backendMessage}`;
    case "llm_timeout":
      return "A modell nem válaszolt időben. Próbáld újra.";
    case "llm_repetition":
      return "A modell elakadt az ismétlésben. Küldd el újra, vagy fogalmazd át.";
    case "llm_bad_response":
    case "llm_error":
      return `A modell hibát jelzett. ${backendMessage}`.trim();
    case "conversation_busy":
      return "Még az előző válaszon dolgozom. Várj, vagy szakítsd meg.";
    case "message_too_long":
      return "Az üzenet túl hosszú. Rövidítsd le.";
    case "invalid_request":
      return "A kérés érvénytelen.";
    default:
      return backendMessage ? `Hiba: ${backendMessage}` : `Ismeretlen hiba (${code}).`;
  }
}

export interface Notice {
  level: "warn" | "error";
  text: string;
}

/** A banner for the most important thing that is wrong right now, or null when all is well. */
export function describeHealth(health: Health | null, socket: SocketStatus): Notice | null {
  if (health === null) {
    if (socket === "open") return null; // first health check still in flight
    return {
      level: "error",
      text: "A backend nem érhető el. Indítsd el: python -m app.serve (a backend mappából).",
    };
  }
  if (health.llm === "unavailable") {
    return { level: "error", text: "Az Ollama nem fut. Indítsd el az Ollamát." };
  }
  if (health.llm === "model_missing") {
    return {
      level: "error",
      text: `A(z) ${health.model.name} modell nincs letöltve. Futtasd: ollama pull ${health.model.name}`,
    };
  }
  return null;
}
