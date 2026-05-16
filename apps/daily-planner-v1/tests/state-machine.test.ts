import { describe, expect, it } from "vitest";

import { allowedTransitionsFor, canTransition } from "@/lib/state-machine";

describe("state machine", () => {
  it("allows pending -> doing", () => {
    expect(canTransition("pending", "doing")).toBe(true);
  });

  it("allows doing -> done", () => {
    expect(canTransition("doing", "done")).toBe(true);
  });

  it("allows doing -> blocked", () => {
    expect(canTransition("doing", "blocked")).toBe(true);
  });

  it("does not allow done -> pending", () => {
    expect(canTransition("done", "pending")).toBe(false);
    expect(allowedTransitionsFor("done")).toEqual([]);
  });
});
