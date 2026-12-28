import { expect, it } from "vitest";
import { tidy } from "./read-image";

it("cleans the text read from a picture without joining its lines", () => {
  expect(tidy("  Total:   4,200 \n\n\n\nDue  in 15 days  \n")).toBe("Total: 4,200\n\nDue in 15 days");
});
