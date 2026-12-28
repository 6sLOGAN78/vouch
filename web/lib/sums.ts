/** Reads "Jan: 700 + 620 = 1,320". An agent wrote the line, so it is cut at fixed places instead of with one large pattern. */
export function readSum(line: string): { label: string; sum: string; result: string } | null {
  const text = line.trim().replace(/\.$/, "");
  const colon = text.indexOf(":"), equals = text.lastIndexOf("=");
  if (text.length > 200 || colon < 1 || colon > 28 || equals < colon) return null;
  const sum = text.slice(colon + 1, equals).trim(), result = text.slice(equals + 1).trim();
  return /\d/.test(sum) && /\d/.test(result) && /^-?[\d.,\s₹]+$/.test(result) ? { label: text.slice(0, colon), sum, result } : null;
}
