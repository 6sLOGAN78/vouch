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
  ["food", /tiffin|lunch|dinner|menu|recipe|cook|food|meal|diet|grocer/i],
  ["study", /test|exam|class|lesson|homework|teach|student|school|quiz|syllabus|study|learn/i],
  ["code", /code|bug|app|website|script|api|python|java|excel|formula|login/i],
  ["money", /budget|money|tax|rent|bill|price|cost|loan|salary|invoice|expense|emi/i],
  ["plan", /trip|travel|plan|event|wedding|party|schedule|move|weekend/i],
  ["check", /check|review|contract|agreement|legal|proof|clause|mistake/i],
];

/** Which kind of agent suits these words. Only for the drawing: the server chooses real agents by rules. */
export function kindOf(text: string): Tool {
  return KINDS.find(([, words]) => words.test(text))?.[0] ?? "write";
}
