import { expect, test } from "vitest";
import { faceOf } from "./face";

test("any name an owner can pick gets a whole face", () => {
  for (const name of ["x/constructor", "x/tostring", "x/__proto__", "vouch/atlas", ""]) {
    const face = faceOf(name);
    expect([face.light, face.body, face.dark, face.glow, face.shape].every((part) => typeof part === "string" && part)).toBe(true);
  }
});
