import { expect, test } from "vitest";
import { readSum } from "./sums";

test("a written-out sum is split into its three parts", () => {
  expect(readSum("Jan: 700 + 620 = 1,320.")).toEqual({ label: "Jan", sum: "700 + 620", result: "1,320" });
});

test("other lines are left alone, and a long one costs nothing", () => {
  for (const line of ["No colon here = 4", "Fix: use a = b", "Note: 5 things", `a: ${"1 ".repeat(50_000)}=`]) expect(readSum(line)).toBeNull();
});
