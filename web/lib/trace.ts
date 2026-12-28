import type { TraceSpan } from "@/lib/types";

export interface TraceRow { span: TraceSpan; depth: number; from: number; width: number; seconds: number }

/** Lays spans out as rows, children under their parent in order of time, with each bar's place as a share of the whole. */
export function layOut(spans: TraceSpan[]): TraceRow[] {
  const known = new Set(spans.map((s) => s.id));
  const under = new Map<string | null, TraceSpan[]>();
  for (const s of spans) {
    const parent = s.parent_id !== null && known.has(s.parent_id) && s.parent_id !== s.id ? s.parent_id : null;
    under.set(parent, [...(under.get(parent) ?? []), s]);
  }
  const first = Math.min(...spans.map((s) => s.start)), whole = Math.max(0.001, Math.max(...spans.map((s) => s.end)) - first);
  const rows: TraceRow[] = [];
  const add = (parent: string | null, depth: number) => {
    for (const s of (under.get(parent) ?? []).sort((a, b) => a.start - b.start)) {
      const from = ((s.start - first) / whole) * 100;
      rows.push({ span: s, depth, from, width: Math.max(0, Math.min(100 - from, ((s.end - s.start) / whole) * 100)), seconds: Math.max(0, s.end - s.start) });
      add(s.id, depth + 1);
    }
  };
  add(null, 0);
  return rows;
}

const WORDS: Record<string, string> = {
  job: "Whole job", find_agents: "Looked for an agent", waiting: "Waited to start", working: "Worked", waiting_for_person: "Waited for a person", replace: "Replaced an agent",
  maker: "Did the work", breaker: "Looked for problems", judge: "Gave a second opinion", helper: "Helped", completion: "AI call",
  needs: "Must-haves answered", source: "Quotes match the file", sums: "Sums are right", safe: "No unknown links", finished: "Nothing left out",
};
export const nameSpan = (s: TraceSpan): string => (Object.hasOwn(WORDS, s.name) ? WORDS[s.name] : undefined) ?? (s.name.charAt(0).toUpperCase() + s.name.slice(1)).replace(/[_.-]+/g, " ");
export const shortTime = (seconds: number): string => (seconds < 0.001 ? "0 ms" : seconds < 1 ? `${Math.round(seconds * 1000)} ms` : seconds < 60 ? `${seconds.toFixed(1)} s` : `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`);
