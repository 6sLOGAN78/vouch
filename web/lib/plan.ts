import type { Job, Plan, PlanVisit, TripProblem } from "@/lib/types";

export const toMinutes = (time: string): number => {
  const [h = 0, m = 0] = time.split(":").map(Number);
  return h * 60 + m;
};

/** Whole hours that hold every visit, so all days share one time axis. */
export function planHours(plan: Plan): { from: number; to: number } {
  const visits = plan.days.flatMap((d) => d.visits);
  if (visits.length === 0) return { from: 9, to: 18 };
  const from = Math.floor(Math.min(...visits.map((v) => toMinutes(v.start))) / 60);
  const to = Math.ceil(Math.max(...visits.map((v) => toMinutes(v.end))) / 60);
  return { from, to: Math.max(to, from + 8) };
}

export const openProblems = (job: Job): TripProblem[] => job.problems.filter((p) => p.status === "open");

export const visitKey = (date: string, visit: PlanVisit): string => `${date}/${visit.item_id}/${visit.start}`;

/** The visit of the earlier plan that this new one took the place of: same day, and gone from the new plan. */
export function replacedBy(plan: Plan, previous: Plan | null, date: string, visit: PlanVisit): PlanVisit | null {
  if (!previous || !visit.changed) return null;
  const kept = new Set(plan.days.flatMap((d) => d.visits.map((v) => v.item_id)));
  const gone = previous.days.find((d) => d.date === date)?.visits.filter((v) => !kept.has(v.item_id)) ?? [];
  const start = toMinutes(visit.start);
  return gone.sort((a, b) => Math.abs(toMinutes(a.start) - start) - Math.abs(toMinutes(b.start) - start))[0] ?? null;
}
