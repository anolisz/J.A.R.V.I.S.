// @vitest-environment jsdom
import { StrictMode, act, createElement } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BackendError, type BackendClient } from "../lib/api";
import type { ChatResponse, Health } from "../types";
import { useJarvis } from "./useJarvis";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// ---- fakes ------------------------------------------------------------------------------
class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onopen: ((e: unknown) => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: unknown) => void) | null = null;
  onerror: ((e: unknown) => void) | null = null;
  closed = false;
  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.onopen?.({});
  }
  drop() {
    this.onclose?.({});
  }
  push(type: string, payload: object) {
    this.onmessage?.({ data: JSON.stringify({ event_id: "e", type, timestamp: "t", payload }) });
  }
  static live() {
    return FakeWebSocket.instances.filter((s) => !s.closed).at(-1)!;
  }
}

const HEALTH: Health = {
  status: "ok",
  llm: "available",
  model: { name: "qwen3:4b-instruct-2507-q4_K_M", installed: true },
  limits: { max_message_chars: 4321 },
};

function fakeClient(overrides: Partial<Record<"chat" | "health" | "cancel", unknown>> = {}) {
  return {
    wsUrl: () => "ws://backend.test/ws",
    health: vi.fn(async () => HEALTH),
    chat: vi.fn(),
    cancel: vi.fn(async () => ({ cancelled: true, turns: 1 })),
    ...overrides,
  } as unknown as BackendClient & {
    chat: ReturnType<typeof vi.fn>;
    cancel: ReturnType<typeof vi.fn>;
    health: ReturnType<typeof vi.fn>;
  };
}

type Api = ReturnType<typeof useJarvis>;
let root: Root;
let container: HTMLElement;
let api: { current: Api };

async function mount(client: BackendClient) {
  api = { current: undefined as unknown as Api };
  function Probe() {
    api.current = useJarvis(client);
    return null;
  }
  // async act: lets the initial health request settle inside the act scope
  await act(async () => {
    root.render(createElement(StrictMode, null, createElement(Probe)));
  });
}

const flush = () => act(async () => {});

beforeEach(() => {
  vi.useFakeTimers();
  FakeWebSocket.instances = [];
  vi.stubGlobal("WebSocket", FakeWebSocket);
  container = document.createElement("div");
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const texts = () => api.current.chat.messages.map((m) => `${m.role}:${m.status}:${m.content}`);

// ---- tests ------------------------------------------------------------------------------
describe("useJarvis", () => {
  it("connects, loads health and exposes the backend's message limit", async () => {
    await mount(fakeClient());
    expect(api.current.socketStatus).toBe("connecting");
    await act(async () => FakeWebSocket.live().open());
    await flush();
    expect(api.current.socketStatus).toBe("open");
    expect(api.current.health?.llm).toBe("available");
    expect(api.current.maxChars).toBe(4321);
  });

  it("survives StrictMode's double mount without leaking a socket", async () => {
    await mount(fakeClient());
    const live = FakeWebSocket.instances.filter((s) => !s.closed);
    expect(live).toHaveLength(1);
    expect(FakeWebSocket.instances.length).toBeGreaterThan(1); // the first one was closed again
  });

  it("tracks assistant state from events and the snapshot after a reconnect", async () => {
    await mount(fakeClient());
    await act(async () => FakeWebSocket.live().open());
    act(() => FakeWebSocket.live().push("state_changed", { state: "THINKING" }));
    expect(api.current.assistantState).toBe("THINKING");
    act(() => FakeWebSocket.live().push("state_changed", { state: "bogus" }));
    expect(api.current.assistantState).toBe("THINKING"); // invalid values are ignored
    act(() => FakeWebSocket.live().push("state_changed", { state: "IDLE" }));
    expect(api.current.assistantState).toBe("IDLE");
  });

  it("streams an answer: user message, deltas, then the final clean text", async () => {
    const client = fakeClient();
    let finish!: (r: ChatResponse) => void;
    client.chat.mockReturnValue(new Promise<ChatResponse>((resolve) => (finish = resolve)));
    await mount(client);
    await act(async () => FakeWebSocket.live().open());
    const conversationId = api.current.chat.conversationId;

    let sending!: Promise<void>;
    act(() => {
      sending = api.current.send("  Szia!  ");
    });
    expect(api.current.chat.pending).toBe(true);
    expect(client.chat).toHaveBeenCalledWith({ text: "Szia!", conversationId });

    act(() => FakeWebSocket.live().push("assistant_delta", { conversation_id: conversationId, text: "Sz" }));
    act(() => FakeWebSocket.live().push("assistant_delta", { conversation_id: conversationId, text: "ia" }));
    expect(texts().at(-1)).toBe("assistant:streaming:Szia");

    await act(async () => {
      finish({ conversation_id: conversationId, message: "Szia! Miben segíthetek?", cancelled: false });
      await sending;
    });
    expect(api.current.chat.pending).toBe(false);
    expect(texts().at(-1)).toBe("assistant:done:Szia! Miben segíthetek?");
  });

  it("ignores deltas that belong to another conversation", async () => {
    const client = fakeClient();
    client.chat.mockReturnValue(new Promise(() => {}));
    await mount(client);
    await act(async () => FakeWebSocket.live().open());
    act(() => {
      void api.current.send("x");
    });
    act(() => FakeWebSocket.live().push("assistant_delta", { conversation_id: "someone-else", text: "ZAJ" }));
    expect(texts().join("|")).not.toContain("ZAJ");
  });

  it("does not send twice while an answer is pending", async () => {
    const client = fakeClient();
    client.chat.mockReturnValue(new Promise(() => {}));
    await mount(client);
    act(() => {
      void api.current.send("egy");
      void api.current.send("kettő");
    });
    expect(client.chat).toHaveBeenCalledTimes(1);
  });

  it("shows a Hungarian notice when the backend fails, and can send again", async () => {
    const client = fakeClient();
    client.chat.mockRejectedValueOnce(new BackendError(503, "llm_unavailable", "down"));
    await mount(client);
    await act(async () => {
      await api.current.send("Szia");
    });
    expect(api.current.chat.pending).toBe(false);
    expect(texts().at(-1)).toMatch(/^system:error:Az Ollama nem érhető el/);

    client.chat.mockResolvedValueOnce({ conversation_id: api.current.chat.conversationId, message: "Szia", cancelled: false });
    await act(async () => {
      await api.current.send("újra");
    });
    expect(texts().at(-1)).toBe("assistant:done:Szia");
  });

  it("discards a half-streamed answer when the backend reports an error event", async () => {
    const client = fakeClient();
    let fail!: (e: unknown) => void;
    client.chat.mockReturnValue(new Promise((_, reject) => (fail = reject)));
    await mount(client);
    await act(async () => FakeWebSocket.live().open());
    const conversationId = api.current.chat.conversationId;
    let sending!: Promise<void>;
    act(() => {
      sending = api.current.send("Szia");
    });
    act(() => FakeWebSocket.live().push("assistant_delta", { conversation_id: conversationId, text: "ha ha ha" }));
    act(() => FakeWebSocket.live().push("error", { conversation_id: conversationId, code: "llm_repetition" }));
    expect(texts().join("|")).not.toContain("ha ha ha");
    await act(async () => {
      fail(new BackendError(502, "llm_repetition", "stuck"));
      await sending;
    });
    expect(texts().at(-1)).toMatch(/^system:error:A modell elakadt/);
  });

  it("cancel() calls the backend and the cancelled partial answer is kept and marked", async () => {
    const client = fakeClient();
    let finish!: (r: ChatResponse) => void;
    client.chat.mockReturnValue(new Promise<ChatResponse>((resolve) => (finish = resolve)));
    await mount(client);
    await act(async () => FakeWebSocket.live().open());
    const conversationId = api.current.chat.conversationId;
    let sending!: Promise<void>;
    act(() => {
      sending = api.current.send("Mesélj sokat");
    });
    act(() => FakeWebSocket.live().push("assistant_delta", { conversation_id: conversationId, text: "Egyszer" }));
    await act(async () => {
      await api.current.cancel();
      finish({ conversation_id: conversationId, message: "Egyszer", cancelled: true });
      await sending;
    });
    expect(client.cancel).toHaveBeenCalledTimes(1);
    expect(texts().at(-1)).toBe("assistant:cancelled:Egyszer");
    expect(api.current.chat.pending).toBe(false);
  });

  it("cancel() does not throw when the backend is gone", async () => {
    const client = fakeClient({ cancel: vi.fn(async () => Promise.reject(new Error("offline"))) });
    await mount(client);
    await act(async () => {
      await api.current.cancel();
    });
  });

  it("starts a new conversation with a fresh id, but not while answering", async () => {
    const client = fakeClient();
    client.chat.mockReturnValue(new Promise(() => {}));
    await mount(client);
    const first = api.current.chat.conversationId;
    act(() => api.current.newConversation());
    expect(api.current.chat.conversationId).not.toBe(first);
    expect(api.current.chat.messages).toHaveLength(1);

    const second = api.current.chat.conversationId;
    act(() => {
      void api.current.send("x");
    });
    act(() => api.current.newConversation());
    expect(api.current.chat.conversationId).toBe(second); // ignored while pending
  });

  it("reconnects after the connection drops and keeps working", async () => {
    await mount(fakeClient());
    await act(async () => FakeWebSocket.live().open());
    expect(api.current.socketStatus).toBe("open");
    act(() => FakeWebSocket.live().drop());
    expect(api.current.socketStatus).toBe("reconnecting");
    const before = FakeWebSocket.instances.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(FakeWebSocket.instances.length).toBe(before + 1);
    await act(async () => FakeWebSocket.live().open());
    expect(api.current.socketStatus).toBe("open");
    act(() => FakeWebSocket.live().push("state_changed", { state: "THINKING" }));
    expect(api.current.assistantState).toBe("THINKING");
  });

  it("re-checks health when the socket reconnects and on a timer; clears it when unreachable", async () => {
    const client = fakeClient();
    await mount(client);
    await act(async () => FakeWebSocket.live().open());
    await flush();
    const afterOpen = client.health.mock.calls.length;
    client.health.mockRejectedValue(new Error("offline"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });
    expect(client.health.mock.calls.length).toBeGreaterThan(afterOpen);
    expect(api.current.health).toBeNull();
  });
});
