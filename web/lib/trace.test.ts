import { expect, test } from "vitest";
import type { TraceSpan } from "@/lib/types";
import { layOut } from "./trace";

const span = (id: string, parent_id: string | null, start: number, end: number): TraceSpan => ({ id, parent_id, kind: "step", name: id, start, end, status: "ok", source: "measured by Vouch", facts: {} });

test("children follow their parent in order of time, and bars are shares of the whole", () => {
  const rows = layOut([span("late", "job", 6, 8), span("job", null, 0, 10), span("early", "job", 0, 5), span("inside", "early", 1, 2)]);
  expect(rows.map((r) => [r.span.id, r.depth, r.from, r.width])).toEqual([["job", 0, 0, 100], ["early", 1, 0, 50], ["inside", 2, 10, 10], ["late", 1, 60, 20]]);
});

test("a span with a missing parent is still shown", () => {
  expect(layOut([span("a", "gone", 0, 1)])).toHaveLength(1);
});
