import type { JobState, Role } from "@/lib/types";

const inrFormatter = new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: 0,
});

/** Formats rupee amounts as ₹18,400 per docs/design-system.md. */
export function formatInr(amount: number): string {
  const safe = Number.isFinite(amount) ? Math.round(amount) : 0;
  if (safe < 0) {
    return `-₹${inrFormatter.format(Math.abs(safe))}`;
  }
  return `₹${inrFormatter.format(safe)}`;
}

const dateFormatter = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const shortDayFormatter = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const timeOnlyFormatter = new Intl.DateTimeFormat("en-IN", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

/** Parses YYYY-MM-DD safely in UTC so dates never shift by timezone. */
export function formatIsoDate(isoDate: string): string {
  const parts = isoDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return isoDate;
  }
  const [y, m, d] = parts as [number, number, number];
  return dateFormatter.format(new Date(Date.UTC(y, m - 1, d)));
}

export function formatShortDay(isoDate: string): string {
  const parts = isoDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return isoDate;
  }
  const [y, m, d] = parts as [number, number, number];
  return shortDayFormatter.format(new Date(Date.UTC(y, m - 1, d)));
}

/** Handles both epoch seconds and epoch milliseconds. */
function toDate(ts: number): Date {
  return ts < 1e12 ? new Date(ts * 1000) : new Date(ts);
}

export function formatTimestamp(ts: number): string {
  return dateTimeFormatter.format(toDate(ts));
}

export function formatClockTime(ts: number): string {
  return timeOnlyFormatter.format(toDate(ts));
}

export function formatRelativeTime(ts: number, nowMs: number = Date.now()): string {
  const diffSec = Math.round((nowMs - toDate(ts).getTime()) / 1000);
  if (diffSec < 15) return "Just now";
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return formatTimestamp(ts);
}

export const ROLE_LABELS: Record<Role, string> = {
  maker: "Maker",
  breaker: "Breaker",
  judge: "Judge",
};

export const ROLE_DESCRIPTIONS: Record<Role, string> = {
  maker: "Creates and repairs the plan",
  breaker: "Hunts for problems with evidence",
  judge: "Independent verdict in plain English",
};

export type StatusTone = "accent" | "warn" | "green" | "red" | "neutral";

export function describeJobState(state: JobState): {
  label: string;
  tone: StatusTone;
  stepIndex: number;
} {
  switch (state) {
    case "CREATED":
      return { label: "Starting", tone: "accent", stepIndex: 0 };
    case "MATCHING":
      return { label: "Choosing agents", tone: "accent", stepIndex: 1 };
    case "WORKING":
      return { label: "Working", tone: "accent", stepIndex: 1 };
    case "CHECKING":
      return { label: "Being checked", tone: "accent", stepIndex: 2 };
    case "AWAITING_HUMAN":
      return { label: "Waiting for you", tone: "warn", stepIndex: 3 };
    case "ACCEPTED":
      return { label: "Accepted", tone: "green", stepIndex: 4 };
    case "DONE":
      return { label: "Finished", tone: "green", stepIndex: 4 };
    case "REJECTED":
      return { label: "Rejected", tone: "neutral", stepIndex: 3 };
    case "STOPPED":
      return { label: "Stopped", tone: "red", stepIndex: 3 };
    case "FAILED":
      return { label: "Failed", tone: "red", stepIndex: 3 };
  }
}

export const UNFINISHED_JOB_STATES = new Set<JobState>([
  "CREATED",
  "MATCHING",
  "WORKING",
  "CHECKING",
  "AWAITING_HUMAN",
]);

export function isJobUnfinished(state: JobState): boolean {
  return UNFINISHED_JOB_STATES.has(state);
}

/** Newest first, in the groups a person thinks in. */
export function groupByDay<T extends { updated_at: number }>(list: T[], now = new Date()): [string, T[]][] {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86_400_000;
  const groups: [string, T[]][] = [["Today", []], ["Yesterday", []], ["Last 7 days", []], ["Older", []]];
  for (const item of [...list].sort((a, b) => b.updated_at - a.updated_at)) {
    const at = toDate(item.updated_at).getTime();
    const place = at >= today ? 0 : at >= today - day ? 1 : at >= today - 7 * day ? 2 : 3;
    groups[place]?.[1].push(item);
  }
  return groups.filter(([, items]) => items.length > 0);
}

const DOES: Record<string, string> = { Maker: "to do the work", Breaker: "to look for problems", Judge: "for a second opinion" };

/** The record says "north-loop/nitpick joined as Breaker". People read "nitpick joined to look for problems". */
export function plainActivity(actor: string, text: string): string {
  const rest = text.startsWith(`${actor} `) ? text.slice(actor.length + 1) : actor === "You" ? text.replace(/^You /, "") : text;
  return rest
    .replace(/ as (Maker|Breaker|Judge)\./, (_, role: string) => ` ${DOES[role]}.`)
    .replace(/\b[a-z0-9-]+\/([a-z0-9-]+)/g, "$1");
}
