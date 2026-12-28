"use client";

import * as React from "react";
import { ChevronRight } from "lucide-react";
import type { AgentDetail } from "@/lib/types";
import { SKILL_NAMES } from "@/lib/fields";
import { formatRelativeTime } from "@/lib/format";
import { shortTime } from "@/lib/trace";
import { useJobs, useMe, useRuns } from "@/lib/queries";
import { TraceView } from "@/components/work/Trace";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";

const ENDED: Record<string, string> = { done: "Finished", timed_out: "Ran out of time", replaced: "Replaced", stopped: "Stopped", working: "Working", waiting: "Waiting" };

/** Each time this agent worked for you, with the steps it reported. Its owner sees every run. */
export function Runs({ agent }: { agent: AgentDetail }) {
  const { data, error, refetch } = useRuns(agent.id);
  const { data: user } = useMe();
  const { data: mine } = useJobs(Boolean(user));
  const titles = new Map((mine?.jobs ?? []).map((j) => [j.id, j.title]));
  const [open, setOpen] = React.useState<string | null>(null);
  if (error) return <ErrorPanel error={error} onRetry={() => void refetch()} />;
  if (!data) return <div className="grid gap-4" aria-hidden="true">{[0, 1, 2].map((n) => <Skeleton key={n} className="h-9 w-full" />)}</div>;
  return (
    <>
      <p className="doc-note">{agent.mine ? "Every time this agent worked." : "Each time this agent worked on one of your jobs."} Steps never contain what people wrote.</p>
      {data.runs.length === 0 ? <p className="feed-none">No runs yet.</p> : (
        <ul className="runs">
          {data.runs.map((r) => (
            <li key={r.assignment_id}>
              <button type="button" aria-expanded={open === r.assignment_id} onClick={() => setOpen(open === r.assignment_id ? null : r.assignment_id)}>
                <ChevronRight aria-hidden="true" /><b className="truncate">{titles.get(r.job_id) ?? SKILL_NAMES[r.skill]}</b><span>{ENDED[r.status] ?? r.status}</span><span>{r.ended_at ? shortTime(r.ended_at - r.created_at) : "Now"}</span><time>{formatRelativeTime(r.created_at)}</time>
              </button>
              {open === r.assignment_id ? (r.spans.length ? <TraceView spans={r.spans} /> : <p className="doc-note">This agent did not report its steps. The job page shows what Vouch measured.</p>) : null}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
