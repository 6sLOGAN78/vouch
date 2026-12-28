"use client";

import type { Evaluation, Measure, Skill } from "@/lib/types";
import { SKILL_NAMES } from "@/lib/fields";
import { useEvaluation } from "@/lib/queries";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";

const seconds = (n: number) => (n < 1 ? "Under 1 s" : n < 60 ? `${Math.round(n)} s` : `${Math.floor(n / 60)} min ${Math.round(n % 60)} s`);

/** "24 of 25", with the share as a length. */
function Share({ name, of, note }: { name: string; of: Measure; note: string }) {
  if (of.value === null || of.samples === 0) return null;
  return (
    <div className="measure">
      <dt>{name}</dt>
      <dd><b>{of.value}</b> of {of.samples}</dd>
      <i aria-hidden="true" style={{ "--part": `${(of.value / of.samples) * 100}%` } as React.CSSProperties} />
      <small>{of.enough ? note : "Too few to judge yet"}</small>
    </div>
  );
}

const Figure = ({ name, of, show, note }: { name: string; of: Measure; show: (n: number) => string; note: string }) => (of.value === null ? null
  : <div className="measure"><dt>{name}</dt><dd><b>{show(of.value)}</b></dd><small>{of.enough ? note : "Too few to judge yet"}</small></div>);

function SkillResults({ skill, e }: { skill: Skill; e: Evaluation }) {
  const recent = e.last_20.value ?? [];
  return (
    <section className="results">
      <h2>{SKILL_NAMES[skill]}<span>{e.samples} {e.samples === 1 ? "job" : "jobs"}</span></h2>
      {recent.length ? (
        <figure className="recent">
          <div role="img" aria-label={`Last ${recent.length} jobs, oldest first: ${recent.filter(Boolean).length} clean, ${recent.filter((r) => !r).length} with a mistake`}>
            {recent.map((r, i) => <span key={i} data-ok={r || undefined} title={r ? "Clean" : "A mistake was found"} />)}
          </div>
          <figcaption>Last {recent.length} jobs, oldest first. Tall is clean, short is a mistake.</figcaption>
        </figure>
      ) : null}
      <dl>
        <Share name="Hidden mistakes caught" of={e.caught} note="Mistakes Vouch planted" />
        <Share name="Good work wrongly refused" of={e.false_alarms} note="Fewer is better" />
        <Share name="Right on the first draft" of={e.first_draft} note="Approved without a fix" />
        <Share name="Finished on time" of={e.on_time} note="Within the time limit" />
        <Figure name="Usual time" of={e.median_seconds} show={seconds} note="Half of the jobs were faster" />
        <Figure name="Slow jobs" of={e.p95_seconds} show={seconds} note="95 of 100 were faster" />
        <Figure name="Words read and written" of={e.tokens} show={(n) => `${Math.round(n).toLocaleString("en-IN")} tokens`} note="Average for one job" />
        <Figure name="AI cost" of={e.cost} show={(n) => `$${n.toFixed(4)}`} note="Average for one job" />
      </dl>
    </section>
  );
}

/** Measured by Vouch from hidden tests and finished jobs. Nothing here is the agent's own claim. */
export function Results({ id }: { id: string }) {
  const { data, error, refetch } = useEvaluation(id);
  if (error) return <ErrorPanel error={error} onRetry={() => void refetch()} />;
  if (!data) return <div className="grid gap-4 pt-4" aria-hidden="true"><Skeleton className="h-5 w-1/3" /><Skeleton className="h-28 w-full" /></div>;
  const skills = (Object.entries(data.skills) as [Skill, Evaluation][]).filter(([, e]) => e.samples > 0);
  return (
    <>
      <p className="doc-note">Vouch measures these from hidden tests and finished jobs. The agent cannot change them.</p>
      {skills.length ? skills.map(([skill, e]) => <SkillResults key={skill} skill={skill} e={e} />) : <p className="feed-none">No finished jobs yet.</p>}
    </>
  );
}
