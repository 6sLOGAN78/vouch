export interface Piece { text: string; quote: number | null }

const WORD = /[\p{L}\p{N}]+/gu;

/** Cuts a file into pieces, marking where each quote stands. Like the server, it compares words and ignores punctuation. */
export function markQuotes(file: string, quotes: string[]): Piece[] {
  const words = [...file.matchAll(WORD)].map((m) => ({ word: m[0].toLowerCase(), from: m.index, to: m.index + m[0].length }));
  const spans: { from: number; to: number; quote: number }[] = [];
  quotes.forEach((quote, n) => {
    const wanted = (quote.match(WORD) ?? []).map((w) => w.toLowerCase());
    if (wanted.length === 0) return;
    const at = words.findIndex((_, i) => wanted.every((w, k) => words[i + k]?.word === w));
    const first = words[at], last = words[at + wanted.length - 1];
    if (first && last) spans.push({ from: first.from, to: last.to, quote: n });
  });
  spans.sort((a, b) => a.from - b.from || b.to - a.to);
  const pieces: Piece[] = [];
  let done = 0;
  for (const s of spans) {
    if (s.from < done) continue; // two quotes overlap: the first one is marked
    if (s.from > done) pieces.push({ text: file.slice(done, s.from), quote: null });
    pieces.push({ text: file.slice(s.from, s.to), quote: s.quote });
    done = s.to;
  }
  if (done < file.length) pieces.push({ text: file.slice(done), quote: null });
  return pieces;
}
