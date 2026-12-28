import Link from "next/link";
import type { JobSummary } from "@/lib/types";
import { fieldOf, FieldTile } from "@/lib/fields";
import { describeJobState, formatRelativeTime, isJobUnfinished } from "@/lib/format";
import { StateIcon } from "@/components/ui/StateIcon";
import { Skeleton } from "@/components/ui/Skeleton";

const GROUPS: [string, (j: JobSummary) => boolean][] = [
  ["Waiting for you", (j) => j.state === "AWAITING_HUMAN"],
  ["Agents are working", (j) => isJobUnfinished(j.state) && j.state !== "AWAITING_HUMAN"],
  ["Approved", (j) => j.state === "ACCEPTED" || j.state === "DONE"],
  ["Not used", (j) => ["REJECTED", "STOPPED", "FAILED"].includes(j.state)],
];

/** Every job as one line, in groups by what happens next. */
export function JobList({ jobs }: { jobs: JobSummary[] }) {
  return (
    <div className="joblist">
      {GROUPS.map(([name, belongs]) => {
        const list = jobs.filter(belongs);
        if (list.length === 0) return null;
        return (
          <section key={name} aria-label={name}>
            <h2 className="group"><StateIcon state={list[0]?.state ?? "CREATED"} />{name}<span>{list.length}</span></h2>
            <ul>
              {list.map((j) => (
                <li key={j.id}>
                  <Link href={`/job/?id=${encodeURIComponent(j.id)}`}>
                    <StateIcon state={j.state} /><FieldTile field={j.type === "trip" ? "travel" : fieldOf(j.title)} size="sm" />
                    <b>{j.title}</b><span>{describeJobState(j.state).label}</span><time>{formatRelativeTime(j.updated_at)}</time>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

export const JobListSkeleton = () => (
  <div className="joblist" aria-hidden="true">{[70, 52, 61, 44].map((w) => <Skeleton key={w} className="h-4 my-4 mx-4" style={{ width: `${w}%` }} />)}</div>
);
