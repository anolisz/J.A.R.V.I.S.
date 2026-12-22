import { describe, expect, it, vi } from "vitest";
import { BackendClient, BackendError, toBackendError } from "./api";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function clientWith(fetchImpl: (url: string, init?: RequestInit) => Promise<Response>) {
  return new BackendClient("http://backend.test", fetchImpl);
}

describe("BackendClient", () => {
  it("posts chat as json and returns the reply", async () => {
    const fetchMock = vi.fn(async () =>
      json({ conversation_id: "c1", message: "Szia!", cancelled: false }),
    );
    const reply = await clientWith(fetchMock).chat({ text: "Helló", conversationId: "c1" });
    expect(reply.message).toBe("Szia!");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://backend.test/api/chat");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ text: "Helló", conversation_id: "c1" });
  });

  it("maps the backend error envelope to a BackendError", async () => {
    const client = clientWith(async () =>
      json({ error: { code: "llm_repetition", message: "stuck" } }, 502),
    );
    const error = await client.chat({ text: "x", conversationId: "c" }).catch((e) => e);
    expect(error).toBeInstanceOf(BackendError);
    expect(error).toMatchObject({ status: 502, code: "llm_repetition", message: "stuck" });
  });

  it("maps FastAPI validation errors (422)", async () => {
    const client = clientWith(async () => json({ detail: [{ msg: "too short" }] }, 422));
    const error = await client.chat({ text: "", conversationId: "c" }).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "invalid_request" });
  });

  it("falls back to http_<status> for non-json errors", async () => {
    const client = clientWith(async () => new Response("<html>", { status: 500 }));
    const error = await client.health().catch((e) => e);
    expect(error).toMatchObject({ status: 500, code: "http_500" });
  });

  it("reports an unreachable backend as code 'network'", async () => {
    const client = clientWith(async () => {
      throw new TypeError("Failed to fetch");
    });
    const error = await client.health().catch((e) => e);
    expect(error).toMatchObject({ status: 0, code: "network" });
    expect(error.message).toContain("http://backend.test");
  });

  it("lets aborts through untouched", async () => {
    const client = clientWith(async () => {
      throw new DOMException("aborted", "AbortError");
    });
    const error = await client.health().catch((e) => e);
    expect(error).toBeInstanceOf(DOMException);
  });

  it("calls health and cancel on the right paths", async () => {
    const fetchMock = vi.fn(async (url: string) =>
      url.endsWith("/health") ? json({ status: "ok" }) : json({ cancelled: true, turns: 1 }),
    );
    const client = clientWith(fetchMock);
    await client.health();
    expect(await client.cancel()).toEqual({ cancelled: true, turns: 1 });
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      "http://backend.test/api/health",
      "http://backend.test/api/cancel",
    ]);
  });

  it("derives the websocket url", () => {
    expect(new BackendClient("http://127.0.0.1:8000").wsUrl()).toBe("ws://127.0.0.1:8000/ws");
    expect(new BackendClient("https://h.test").wsUrl()).toBe("wss://h.test/ws");
  });
});

describe("toBackendError", () => {
  it("wraps unknown throwables as network errors", () => {
    expect(toBackendError(new Error("boom"))).toMatchObject({ code: "network", message: "boom" });
    expect(toBackendError("x")).toMatchObject({ code: "network" });
    const existing = new BackendError(409, "conversation_busy", "busy");
    expect(toBackendError(existing)).toBe(existing);
  });
});
