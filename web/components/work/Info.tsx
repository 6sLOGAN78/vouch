"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowDownRight, ArrowUpRight, Check, Lock, ShieldCheck, ShieldX } from "lucide-react";
import type { CrewSeat, Job, Role } from "@/lib/types";
import { describeJobState, formatClockTime, formatInr, formatIsoDate, plainActivity } from "@/lib/format";
import { fieldOf, FIELDS, shortName } from "@/lib/fields";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { Dialog } from "@/components/ui/Dialog";
import { StateIcon } from "@/components/ui/StateIcon";

const PART_OF: Record<Role, string> = { maker: "Does the work", breaker: "Looks for problems", judge: "Second opinion" };
const LEFT: Partial<Record<CrewSeat["status"], string>> = { replaced: "Replaced, its work was not used", timed_out: "Replaced, no answer in time", stopped: "Stopped" };

export const fieldOfJob = (job: Job) => (job.type === "trip" ? "travel" as const : fieldOf(job.brief.ask));

function Seat({ seat, onWhy }: { seat: CrewSeat; onWhy: () => void }) {
  const after = seat.trust_after, before = seat.trust_before;
  const moved = after !== null && before !== null ? after - before : 0;
  const checks = seat.hidden_checks;
  const Shield = checks?.outcome === "discarded" ? ShieldX : ShieldCheck;
  return (
    <li className="seat" data-left={LEFT[seat.status] ? "" : undefined}>
      <Face name={seat.agent.name} size={34} />
      <div>
        <p><Link href={`/agent/?id=${encodeURIComponent(seat.agent.id)}`}><AgentName name={seat.agent.name} /></Link><span>{LEFT[seat.status] ?? PART_OF[seat.role]}</span></p>
        <p className="seat-facts">
          <span title="Trust in this skill">Trust {after ?? seat.agent.trust}{moved !== 0 ? <em data-up={moved > 0 || undefined}>{moved > 0 ? <ArrowUpRight aria-label="up" /> : <ArrowDownRight aria-label="down" />}{Math.abs(moved)}</em> : null}</span>
          {checks ? <span data-bad={checks.outcome === "discarded" || undefined}><Shield aria-hidden="true" />{checks.passed} of {checks.total} hidden checks</span> : null}
          <button type="button" onClick={onWhy}>Why?</button>
        </p>
      </div>
    </li>
  );
}

/** Everything around the work: what was asked, who does it and what happened. */
/** After a fix every seat is filled again. Only the newest crew is shown here; Activity has the whole story. */
const latest = (crew: Job["crew"]) => { const newest = Math.max(...crew.map((s) => s.revision)); return crew.filter((s) => s.revision === newest); };

export function Info({ job, onAll }: { job: Job; onAll: () => void }) {
  const [why, setWhy] = React.useState<CrewSeat | null>(null);
  const field = FIELDS[fieldOfJob(job)];
  const unmet = new Set(job.problems.filter((p) => p.status === "open").map((p) => p.subject));
  const checked = ["AWAITING_HUMAN", "ACCEPTED", "DONE"].includes(job.state);
  return (
    <aside className="info" aria-label="About this job">
      <h2>Properties</h2>
      <dl>
        <div><dt>Status</dt><dd><StateIcon state={job.state} />{describeJobState(job.state).label}</dd></div>
        <div><dt>Kind</dt><dd><field.Icon aria-hidden="true" />{field.name}</dd></div>
        {job.type === "trip" ? <div><dt>Starts</dt><dd>{formatIsoDate(job.brief.start_date)}</dd></div> : null}
        {job.type === "trip" ? <div><dt>Budget</dt><dd>{formatInr(job.brief.budget)}</dd></div> : null}
        <div><dt>Version</dt><dd>{job.revision}</dd></div>
        <div><dt>Can read</dt><dd><Lock aria-hidden="true" />{job.type === "trip" ? "Only this request" : job.brief.material ? "Only your file" : "Only your words"}</dd></div>
      </dl>
      <h2>What you asked for</h2>
      {job.type === "trip"
        ? <p className="info-ask">{job.brief.needs || "No special needs."}</p>
        : <ul className="needs">{job.brief.needs.map((n, i) => <li key={n} data-ok={checked && !unmet.has(n) ? "" : undefined} style={{ "--n": i } as React.CSSProperties}><i><Check aria-hidden="true" /></i><span>{n}{checked ? <span className="sr-only">{unmet.has(n) ? ", not met yet" : ", met"}</span> : null}</span></li>)}</ul>}
      {job.crew.length > 0 ? <><h2>Agents</h2><ul className="seats">{latest(job.crew).map((s) => <Seat key={s.assignment_id} seat={s} onWhy={() => setWhy(s)} />)}</ul></> : null}
      <h2>Activity</h2>
      <Activity job={job} last={6} />
      {job.timeline.length > 6 ? <button type="button" className="info-all" onClick={onAll}>Show all {job.timeline.length}</button> : null}

      <Dialog open={why !== null} onOpenChange={(o) => !o && setWhy(null)} title={why ? `Why ${shortName(why.agent.name)}?` : ""} description={why?.reason} size="lg">
        <ul className="candidates">
          {why?.candidates.map((c) => (
            <li key={c.agent_id} data-chosen={c.chosen || undefined}>
              <Face name={c.name} size={30} /><b>{shortName(c.name)}</b><span>Trust {c.trust}, {c.open_jobs} of {c.max_jobs} jobs open</span>
              <em>{c.chosen ? "Chosen" : (c.excluded ?? "Could have done it, but ranked lower")}</em>
            </li>
          ))}
        </ul>
      </Dialog>
    </aside>
  );
}

export function Activity({ job, last }: { job: Job; last?: number }) {
  const agents = new Set(job.crew.map((s) => s.agent.name));
  return (
    <ol className="activity">
      {(last ? job.timeline.slice(-last) : job.timeline).map((e) => (
        <li key={e.seq} data-tone={e.tone}>
          {agents.has(e.actor) ? <Face name={e.actor} size={20} /> : <i aria-hidden="true" />}
          <p><b>{shortName(e.actor)}</b> {plainActivity(e.actor, e.text)}</p>
          <time>{formatClockTime(e.ts)}</time>
        </li>
      ))}
    </ol>
  );
}
