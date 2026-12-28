import type { JobState } from "@/lib/types";
import { describeJobState } from "@/lib/format";
import { cn } from "@/lib/cn";

const FULL = 2 * Math.PI * 1.9;
const PART: Record<JobState, number> = { CREATED: 0, MATCHING: 0.15, WORKING: 0.4, CHECKING: 0.7, AWAITING_HUMAN: 0.88, ACCEPTED: 1, DONE: 1, REJECTED: 1, STOPPED: 1, FAILED: 1 };

/** How far a job is, as a circle that fills up. The words are always next to it or read out. */
export function StateIcon({ state, spoken = false, className }: { state: JobState; spoken?: boolean; className?: string }) {
  const { tone, label } = describeJobState(state);
  const over = PART[state] === 1;
  const good = state === "ACCEPTED" || state === "DONE";
  return (
    <svg className={cn("state-icon", className)} data-tone={tone} data-turning={!over && state !== "AWAITING_HUMAN" ? "" : undefined} viewBox="0 0 16 16" width="16" height="16" role={spoken ? "img" : undefined} aria-label={spoken ? label : undefined} aria-hidden={spoken ? undefined : true}>
      <circle className="state-ring" cx="8" cy="8" r="6.2" fill={over ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.6" strokeDasharray={state === "CREATED" || state === "MATCHING" ? "2 2.2" : undefined} />
      {over
        ? <path d={good ? "M5.2 8.3l2 2 3.7-4.3" : "M5.9 5.9l4.2 4.2M10.1 5.9l-4.2 4.2"} fill="none" stroke="var(--canvas)" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
        : <circle cx="8" cy="8" r="1.9" fill="none" stroke="currentColor" strokeWidth="3.8" strokeDasharray={`${PART[state] * FULL} ${FULL}`} transform="rotate(-90 8 8)" />}
    </svg>
  );
}
