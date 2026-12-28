import { describe, expect, it } from "vitest";
import { plainActivity } from "./format";

describe("plainActivity", () => {
  it("says the name once and the part in plain words", () => {
    expect(plainActivity("stone-gate/patch", "stone-gate/patch sent version 1: 7 parts.")).toBe("sent version 1: 7 parts.");
    expect(plainActivity("Vouch", "north-loop/nitpick joined as Breaker. Next best was tara-tools/second-look with trust 74."))
      .toBe("nitpick joined to look for problems. Next best was second-look with trust 74.");
    expect(plainActivity("You", "You confirmed the brief.")).toBe("confirmed the brief.");
  });
});
