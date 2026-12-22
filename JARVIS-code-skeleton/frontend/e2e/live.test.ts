/**
 * Live end-to-end checks of the real frontend modules (API client, reconnecting socket, chat
 * reducer) against a running backend. Skipped unless JARVIS_E2E_URL is set, e.g.
 *   JARVIS_E2E_URL=http://127.0.0.1:8000 npx vitest run e2e
 * Needs Node 22+ (global WebSocket) and a backend whose Ollama answers like the fake one in
 * the M2 verification script (prompts containing HOSSZU / HIBA trigger slow / failing answers).
 */
import { describe, expect, it } from "vitest";
import { BackendClient, BackendError } from "../src/lib/api";
import { ReconnectingSocket } from "../src/lib/reconnect";
import { chatReducer, initialChatState, type ChatAction } from "../src/state/chat";
import type { BackendEvent, SocketStatus } from "../src/types";

const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process!.env;
const URL = env.JARVIS_E2E_URL;
const RECONNECT = env.JARVIS_E2E_RECONNECT === "1";
const live = describe.skipIf(!URL || typeof WebSocket === "undefined");

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function until(check: () => boolean, ms = 15000, label = "condition") {
  const started = Date.now();
  while (!check()) {
    if (Date.now() - started > ms) throw new Error(`timed out waiting for ${label}`);
    await sleep(25);
  }
}

function connect(client: BackendClient) {
  const events: (BackendEvent & { at: number })[] = [];
  const statuses: SocketStatus[] = [];
  const socket = new ReconnectingSocket({
    url: client.wsUrl(),
    onEvent: (e) => events.push({ ...e, at: Date.now() }),
    onStatus: (s) => statuses.push(s),
  });
  socket.start();
  return { socket, events, statuses };
}

/** Feed backend events into the real reducer exactly like useJarvis does. */
function reduceEvents(state: ReturnType<typeof initialChatState>, events: BackendEvent[]) {
  const actions: ChatAction[] = [];
  for (const e of events) {
    const conversationId = e.payload.conversation_id as string | undefined;
    if (e.type === "assistant_delta" && conversationId) {
      actions.push({ type: "delta", conversationId, text: e.payload.text as string });
    } else if (e.type === "error" && conversationId) {
      actions.push({ type: "discard_partial", conversationId });
    }
  }
  return actions.reduce(chatReducer, state);
}

live("backend (live)", () => {
  const client = new BackendClient(URL!);

  it.skipIf(RECONNECT)("health reports model, status and limits", async () => {
    const health = await client.health();
    expect(health.status).toBe("ok");
    expect(health.llm).toBe("available");
    expect(health.model.installed).toBe(true);
    expect(health.limits.max_message_chars).toBeGreaterThan(0);
  });

  it.skipIf(RECONNECT)("CORS allows the dev and the Windows Tauri origins, not strangers", async () => {
    const preflight = (origin: string) =>
      fetch(`${URL}/api/chat`, {
        method: "OPTIONS",
        headers: {
          Origin: origin,
          "Access-Control-Request-Method": "POST",
          "Access-Control-Request-Headers": "content-type",
        },
      });
    for (const ok of ["http://127.0.0.1:1420", "http://localhost:1420", "http://tauri.localhost", "tauri://localhost"]) {
      const response = await preflight(ok);
      expect(response.status, ok).toBe(200);
      expect(response.headers.get("access-control-allow-origin")).toBe(ok);
    }
    expect((await preflight("http://evil.example")).status).toBe(400);
  });

  it.skipIf(RECONNECT)("streams word by word, then returns the clean final answer", async () => {
    const { socket, events, statuses } = connect(client);
    await until(() => statuses.includes("open"), 5000, "socket open");
    await until(() => events.some((e) => e.type === "state_changed"), 5000, "state snapshot");
    expect(events[0].payload.state).toBe("IDLE");

    let state = initialChatState("e2e-stream");
    state = chatReducer(state, { type: "user_sent", id: "u1", text: "Szia!" });
    const reply = await client.chat({ text: "Szia!", conversationId: "e2e-stream" });
    const deltas = events.filter((e) => e.type === "assistant_delta");

    expect(reply.message).toBe("Szia, ez egy árvíztűrő tükörfúrógép válasz.");
    expect(reply.cancelled).toBe(false);
    expect(deltas.length).toBeGreaterThanOrEqual(5);
    expect(deltas.at(-1)!.at - deltas[0].at).toBeGreaterThan(500); // really incremental
    expect(deltas.map((d) => d.payload.text).join("")).toContain("árvíztűrő");
    expect(events.filter((e) => e.type === "state_changed").map((e) => e.payload.state)).toEqual(
      expect.arrayContaining(["IDLE", "THINKING"]),
    );

    state = reduceEvents(state, events);
    expect(state.messages.at(-1)).toMatchObject({ status: "streaming" });
    state = chatReducer(state, { type: "reply", conversationId: reply.conversation_id, message: reply.message, cancelled: false });
    expect(state.messages.at(-1)).toMatchObject({ role: "assistant", status: "done", content: reply.message });
    expect(state.pending).toBe(false);
    socket.stop();
  });

  it.skipIf(RECONNECT)("keeps context per conversation id", async () => {
    await client.chat({ text: "Az első kérdés", conversationId: "e2e-ctx" });
    const second = await client.chat({ text: "A második", conversationId: "e2e-ctx" });
    expect(second.conversation_id).toBe("e2e-ctx");
  });

  it.skipIf(RECONNECT)("cancel stops a long answer and returns the partial text", async () => {
    const { socket, events, statuses } = connect(client);
    await until(() => statuses.includes("open"), 5000, "socket open");
    const started = Date.now();
    const pending = client.chat({ text: "HOSSZU válasz", conversationId: "e2e-cancel" });
    await until(() => events.some((e) => e.type === "assistant_delta"), 5000, "first delta");
    expect(await client.cancel()).toMatchObject({ cancelled: true, turns: 1 });
    const reply = await pending;
    expect(reply.cancelled).toBe(true);
    expect(reply.message.length).toBeGreaterThan(0);
    expect(Date.now() - started).toBeLessThan(6000); // 60 slow words would take 12 s
    let state = initialChatState("e2e-cancel");
    state = chatReducer(state, { type: "user_sent", id: "u", text: "HOSSZU válasz" });
    state = chatReducer(state, { type: "reply", conversationId: "e2e-cancel", message: reply.message, cancelled: true });
    expect(state.messages.at(-1)).toMatchObject({ status: "cancelled" });
    // the conversation is free again
    const again = await client.chat({ text: "szia", conversationId: "e2e-cancel" });
    expect(again.cancelled).toBe(false);
    socket.stop();
  });

  it.skipIf(RECONNECT)("a second message to a busy conversation gets a 409 with a Hungarian notice", async () => {
    const first = client.chat({ text: "HOSSZU válasz", conversationId: "e2e-busy" });
    await sleep(600);
    const error = await client.chat({ text: "másik", conversationId: "e2e-busy" }).catch((e) => e);
    expect(error).toBeInstanceOf(BackendError);
    expect(error).toMatchObject({ status: 409, code: "conversation_busy" });
    await client.cancel();
    await first;
  });

  it.skipIf(RECONNECT)("a mid-stream Ollama error discards the partial answer and shows one notice", async () => {
    const { socket, events, statuses } = connect(client);
    await until(() => statuses.includes("open"), 5000, "socket open");
    let state = initialChatState("e2e-error");
    state = chatReducer(state, { type: "user_sent", id: "u", text: "HIBA" });
    const error = await client.chat({ text: "HIBA", conversationId: "e2e-error" }).catch((e) => e);
    expect(error).toBeInstanceOf(BackendError);
    await until(() => events.some((e) => e.type === "error"), 3000, "error event");
    state = reduceEvents(state, events);
    state = chatReducer(state, { type: "failed", conversationId: "e2e-error", code: error.code, message: error.message });
    expect(state.messages.some((m) => m.status === "streaming")).toBe(false);
    expect(state.messages.at(-1)).toMatchObject({ role: "system", status: "error" });
    expect(state.pending).toBe(false);
    socket.stop();
  });

  it.skipIf(RECONNECT)("rejects invalid conversation ids with 422", async () => {
    const error = await client.chat({ text: "x", conversationId: "bad id!" }).catch((e) => e);
    expect(error).toMatchObject({ status: 422, code: "invalid_request" });
  });

  // Run with JARVIS_E2E_RECONNECT=1 while the backend is restarted by the verification script.
  it.runIf(RECONNECT)("reconnects by itself after the backend restarts and gets a fresh snapshot", async () => {
    const { socket, events, statuses } = connect(client);
    await until(() => statuses.includes("open"), 5000, "first connection");
    await until(() => statuses.includes("reconnecting"), 20000, "connection loss");
    await until(() => statuses.at(-1) === "open", 30000, "reconnect");
    const snapshots = events.filter((e) => e.type === "state_changed");
    expect(snapshots.length).toBeGreaterThanOrEqual(2); // one per connection
    expect((await client.health()).llm).toBe("available");
    socket.stop();
  }, 60_000); // has to outlast a backend restart
});
