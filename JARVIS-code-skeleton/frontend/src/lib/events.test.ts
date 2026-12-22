import { describe, expect, it } from "vitest";
import { isAssistantState, parseBackendEvent, payloadString } from "./events";

const valid = {
  event_id: "e1",
  type: "assistant_delta",
  timestamp: "2026-12-21T10:00:00Z",
  payload: { conversation_id: "c", text: "ő" },
};

describe("parseBackendEvent", () => {
  it("parses a well-formed event", () => {
    expect(parseBackendEvent(JSON.stringify(valid))).toEqual(valid);
  });

  it("defaults a missing payload to an empty object", () => {
    const { payload: _unused, ...rest } = valid;
    expect(parseBackendEvent(JSON.stringify(rest))?.payload).toEqual({});
  });

  it.each([
    ["not a string", 42],
    ["invalid json", "{oops"],
    ["a json array", "[]"],
    ["json null", "null"],
    ["missing type", JSON.stringify({ ...valid, type: undefined })],
    ["numeric event id", JSON.stringify({ ...valid, event_id: 1 })],
    ["payload is a string", JSON.stringify({ ...valid, payload: "x" })],
    ["payload is null", JSON.stringify({ ...valid, payload: null })],
  ])("rejects %s", (_name, raw) => {
    expect(parseBackendEvent(raw)).toBeNull();
  });
});

describe("helpers", () => {
  it("recognises assistant states", () => {
    expect(isAssistantState("THINKING")).toBe(true);
    expect(isAssistantState("thinking")).toBe(false);
    expect(isAssistantState(3)).toBe(false);
  });

  it("reads string payload fields only", () => {
    const event = parseBackendEvent(JSON.stringify({ ...valid, payload: { a: "x", b: 1 } }))!;
    expect(payloadString(event, "a")).toBe("x");
    expect(payloadString(event, "b")).toBeUndefined();
    expect(payloadString(event, "missing")).toBeUndefined();
  });
});
