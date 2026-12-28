import { expect, test } from "vitest";
import { markQuotes } from "./quotes";

const FILE = "7. The Client's liability is unlimited.\n9. Not less than ninety (90) days' notice.";

test("nothing of the file is lost, whatever is marked", () => {
  for (const quotes of [[], ["liability is unlimited"], ["Not less than", "less than ninety"], ["not in the file"], ["..."]]) {
    expect(markQuotes(FILE, quotes).map((p) => p.text).join("")).toBe(FILE);
  }
});

test("a quote is found by its words, not its punctuation", () => {
  const marked = markQuotes(FILE, ["ninety 90 days notice", "The client's LIABILITY"]).filter((p) => p.quote !== null);
  expect(marked).toEqual([{ text: "The Client's liability", quote: 1 }, { text: "ninety (90) days' notice", quote: 0 }]);
  expect(markQuotes(FILE, ["ninety (90) days’ notice"]).some((p) => p.quote === 0 && p.text === "ninety (90) days' notice")).toBe(true);
});

test("part of a word is not a match", () => {
  expect(markQuotes("unlimited", ["limited"])).toEqual([{ text: "unlimited", quote: null }]);
});
