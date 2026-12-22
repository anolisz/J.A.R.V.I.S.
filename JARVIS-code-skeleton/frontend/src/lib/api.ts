import type { ChatResponse, Health } from "../types";

/** A failed backend call. `code` is the backend's stable error code, or one of the client codes
 * "network" (could not connect), "invalid_request" (422) and "http_<status>". */
export class BackendError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "BackendError";
  }
}

export function toBackendError(error: unknown): BackendError {
  if (error instanceof BackendError) return error;
  const message = error instanceof Error ? error.message : String(error);
  return new BackendError(0, "network", message);
}

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export class BackendClient {
  constructor(
    private readonly baseUrl: string,
    private readonly fetchImpl: FetchLike = (input, init) => fetch(input, init),
  ) {}

  wsUrl(): string {
    return `${this.baseUrl.replace(/^http/, "ws")}/ws`;
  }

  health(signal?: AbortSignal): Promise<Health> {
    return this.request<Health>("/api/health", { signal });
  }

  chat(args: {
    text: string;
    conversationId: string;
    signal?: AbortSignal;
  }): Promise<ChatResponse> {
    return this.request<ChatResponse>("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: args.text, conversation_id: args.conversationId }),
      signal: args.signal,
    });
  }

  async cancel(): Promise<{ cancelled: boolean; turns: number }> {
    return this.request("/api/cancel", { method: "POST" });
  }

  private async request<T>(path: string, init: RequestInit): Promise<T> {
    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}${path}`, init);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") throw error;
      throw new BackendError(0, "network", `Cannot reach the backend at ${this.baseUrl}.`);
    }
    if (!response.ok) throw await readError(response);
    return (await response.json()) as T;
  }
}

async function readError(response: Response): Promise<BackendError> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // not JSON
  }
  const record = (body ?? {}) as { error?: { code?: unknown; message?: unknown }; detail?: unknown };
  if (record.error && typeof record.error.code === "string") {
    const message = typeof record.error.message === "string" ? record.error.message : "";
    return new BackendError(response.status, record.error.code, message);
  }
  if (response.status === 422) {
    return new BackendError(422, "invalid_request", "The backend rejected the request.");
  }
  return new BackendError(response.status, `http_${response.status}`, response.statusText);
}
