import { describe, expect, it } from "vitest";
import type { Health } from "../types";
import { describeError, describeHealth } from "./errors";

const health = (overrides: Partial<Health> = {}): Health => ({
  status: "ok",
  llm: "available",
  model: { name: "qwen3:4b", installed: true },
  limits: { max_message_chars: 6000 },
  ...overrides,
});

describe("describeError", () => {
  it.each([
    ["network", /backend/i],
    ["llm_unavailable", /Ollama/],
    ["llm_repetition", /ismétlés/],
    ["conversation_busy", /előző válasz/],
    ["message_too_long", /hosszú/],
    ["llm_timeout", /időben/],
  ])("explains %s in Hungarian", (code, pattern) => {
    expect(describeError(code, "")).toMatch(pattern);
  });

  it("includes the backend's pull command for a missing model", () => {
    expect(describeError("model_not_installed", "Run: ollama pull x")).toContain("ollama pull x");
  });

  it("falls back gracefully for unknown codes", () => {
    expect(describeError("weird", "details")).toBe("Hiba: details");
    expect(describeError("weird", "")).toContain("weird");
  });
});

describe("describeHealth", () => {
  it("is silent when everything works", () => {
    expect(describeHealth(health(), "open")).toBeNull();
  });

  it("is silent while the first health check is still loading on an open socket", () => {
    expect(describeHealth(null, "open")).toBeNull();
  });

  it("reports an unreachable backend", () => {
    expect(describeHealth(null, "reconnecting")?.text).toContain("python -m app.serve");
  });

  it("reports Ollama down and a missing model with the exact fix", () => {
    expect(describeHealth(health({ llm: "unavailable" }), "open")?.text).toContain("Ollama");
    const missing = describeHealth(health({ llm: "model_missing" }), "open");
    expect(missing?.text).toContain("ollama pull qwen3:4b");
    expect(missing?.level).toBe("error");
  });
});
