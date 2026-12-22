import { describe, expect, it } from "vitest";
import { newId } from "./ids";

describe("newId", () => {
  it("only uses characters the backend accepts and is unique", () => {
    const ids = Array.from({ length: 50 }, newId);
    expect(new Set(ids).size).toBe(50);
    for (const id of ids) expect(id).toMatch(/^[A-Za-z0-9_-]{1,64}$/);
  });
});
