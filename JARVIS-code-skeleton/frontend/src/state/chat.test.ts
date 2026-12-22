import { describe, expect, it } from "vitest";
import { chatReducer, initialChatState, type ChatAction, type ChatState } from "./chat";

const run = (actions: ChatAction[], state: ChatState = initialChatState("c1")) =>
  actions.reduce(chatReducer, state);

const sent = (text = "Szia"): ChatAction => ({ type: "user_sent", id: "u", text });
const delta = (text: string, conversationId = "c1"): ChatAction => ({
  type: "delta",
  conversationId,
  text,
});
const reply = (message: string, cancelled = false): ChatAction => ({
  type: "reply",
  conversationId: "c1",
  message,
  cancelled,
});

describe("chatReducer", () => {
  it("starts with a welcome message and nothing pending", () => {
    const state = initialChatState("c1");
    expect(state.pending).toBe(false);
    expect(state.messages).toHaveLength(1);
  });

  it("adds the user message and marks the chat pending", () => {
    const state = run([sent("Helló")]);
    expect(state.pending).toBe(true);
    expect(state.messages.at(-1)).toMatchObject({ role: "user", content: "Helló" });
  });

  it("ignores a second send while an answer is pending", () => {
    const state = run([sent("egy"), sent("kettő")]);
    expect(state.messages.filter((m) => m.role === "user")).toHaveLength(1);
  });

  it("streams deltas into one growing assistant message", () => {
    const state = run([sent(), delta("Sz"), delta("ia"), delta("!")]);
    const last = state.messages.at(-1)!;
    expect(last).toMatchObject({ role: "assistant", content: "Szia!", status: "streaming" });
    expect(state.messages.filter((m) => m.status === "streaming")).toHaveLength(1);
  });

  it("replaces the streamed text with the final clean answer", () => {
    const state = run([sent(), delta("<think>hm"), reply("Szia!")]);
    expect(state.pending).toBe(false);
    expect(state.messages.at(-1)).toMatchObject({ content: "Szia!", status: "done" });
    expect(state.messages.filter((m) => m.role === "assistant")).toHaveLength(2); // welcome + answer
  });

  it("adds the answer even if no delta arrived (websocket down)", () => {
    const state = run([sent(), reply("Szia!")]);
    expect(state.messages.at(-1)).toMatchObject({ role: "assistant", content: "Szia!", status: "done" });
  });

  it("ignores deltas for other conversations and when nothing is pending", () => {
    expect(run([sent(), delta("x", "other")]).messages.at(-1)!.role).toBe("user");
    const idle = initialChatState("c1");
    expect(chatReducer(idle, delta("x"))).toBe(idle);
  });

  it("keeps a cancelled partial answer and marks it", () => {
    const state = run([sent(), delta("Szia, ez"), reply("Szia, ez", true)]);
    expect(state.pending).toBe(false);
    expect(state.messages.at(-1)).toMatchObject({ content: "Szia, ez", status: "cancelled" });
  });

  it("drops a cancelled answer that has no text", () => {
    const state = run([sent(), reply("", true)]);
    expect(state.pending).toBe(false);
    expect(state.messages.at(-1)!.role).toBe("user");
  });

  it("discards the partial answer on a mid-stream error, then shows one error notice", () => {
    const state = run([
      sent(),
      delta("ha ha ha"),
      { type: "discard_partial", conversationId: "c1" },
      { type: "failed", conversationId: "c1", code: "llm_repetition", message: "stuck" },
    ]);
    expect(state.pending).toBe(false);
    expect(state.messages.some((m) => m.status === "streaming")).toBe(false);
    expect(state.messages.at(-1)).toMatchObject({ role: "system", status: "error" });
    expect(state.messages.at(-1)!.content).toMatch(/ismétlés/);
    expect(state.messages.filter((m) => m.role === "assistant")).toHaveLength(1); // welcome only
  });

  it("failure without any partial text just adds the notice", () => {
    const state = run([sent(), { type: "failed", conversationId: "c1", code: "network", message: "x" }]);
    expect(state.messages.at(-1)).toMatchObject({ role: "system", status: "error" });
    expect(state.pending).toBe(false);
  });

  it("ignores replies and failures for a different conversation", () => {
    const state = run([sent()]);
    expect(chatReducer(state, { ...reply("x"), conversationId: "other" } as ChatAction)).toBe(state);
    expect(
      chatReducer(state, { type: "failed", conversationId: "other", code: "network", message: "" }),
    ).toBe(state);
  });

  it("reset starts a fresh conversation", () => {
    const state = run([sent(), reply("Szia"), { type: "reset", conversationId: "c2" }]);
    expect(state).toEqual(initialChatState("c2"));
  });

  it("allows sending again after a failure", () => {
    const state = run([
      sent("egy"),
      { type: "failed", conversationId: "c1", code: "network", message: "" },
      sent("kettő"),
    ]);
    expect(state.pending).toBe(true);
    expect(state.messages.filter((m) => m.role === "user")).toHaveLength(2);
  });
});
