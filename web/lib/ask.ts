import type { Tool } from "@/lib/face";

// What a person typed on the home page waits here until the job form opens.
// It is private, so it never goes into the address bar.
const KEY = "vouch-ask";

export function keepAsk(text: string): void {
  try { sessionStorage.setItem(KEY, text); } catch { /* storage is blocked: the form opens empty */ }
}

export function takeAsk(): string {
  try {
    const text = sessionStorage.getItem(KEY) ?? "";
    sessionStorage.removeItem(KEY);
    return text;
  } catch {
    return "";
  }
}

const KINDS: [Tool, RegExp][] = [
  ["plan", /outage|root cause|post-?mortem|downtime|incident/i],
  ["money", /due diligence|startup/i],
  ["legal", /contract|legal|law|clause|agreement|nda|notice|court|lease|policy|privacy|gdpr|dpdp/i],
  ["code", /code|bug|api|script|python|java|security|login|server|sql|deploy/i],
  ["money", /budget|money|tax|cash|invoice|forecast|price|cost|loan|salary|expense|audit|account/i],
  ["check", /check|review|tender|compliance|verify|proof|rules|test/i],
  ["research", /research|compare|find|market|rival|study|source|data|report|summar/i],
  ["plan", /plan|schedule|roadmap|trip|travel|event|launch/i],
];

/** Which kind of agent suits these words. Only for the drawing: the server chooses real agents by rules. */
export function kindOf(text: string): Tool {
  return KINDS.find(([, words]) => words.test(text))?.[0] ?? "write";
}
