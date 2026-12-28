"use client";

import * as React from "react";
import type { JobProblem, Plan, PlanVisit, TripJob } from "@/lib/types";
import { openProblems, visitKey } from "@/lib/plan";
import { Inspector } from "@/components/jobs/Inspector";
import { Costs } from "@/components/jobs/PlanDetails";
import { PlanLanes } from "@/components/jobs/PlanLanes";

interface Stop { key: string; date: string; visit: PlanVisit }

/** A trip as days and hours. The chosen stop is explained below it. */
export function PlanView({ job, plan, busy, onKeep }: { job: TripJob; plan: Plan; busy: boolean; onKeep: (id: string, reason: string) => void }) {
  const [chosen, setChosen] = React.useState<string | null>(null);
  const stops: Stop[] = plan.days.flatMap((d) => d.visits.map((visit) => ({ key: visitKey(d.date, visit), date: d.date, visit })));
  const problems = openProblems(job);
  const flagged = new Set(problems.map((p) => p.item_id));
  // The person's choice if it still exists, else the problem, else what is new, else the first stop.
  const stop = stops.find((s) => s.key === chosen) ?? stops.find((s) => flagged.has(s.visit.item_id)) ?? stops.find((s) => s.visit.changed) ?? stops[0];
  const onStop = new Set(stops.map((s) => s.visit.item_id));
  const elsewhere = problems.filter((p) => !p.item_id || !onStop.has(p.item_id)); // the total, or a bed
  const here: JobProblem | null = problems.find((p) => p.item_id === stop?.visit.item_id) ?? null;
  const about = { job, plan, dismissing: busy, onDismiss: onKeep };
  return (
    <div className="plan">
      <p className="plan-summary">{plan.summary}</p>
      <PlanLanes job={job} plan={plan} selected={stop?.key ?? null} onSelect={setChosen} />
      {elsewhere.map((p) => <div key={p.id} className="plan-stop"><Inspector {...about} date={null} visit={null} problem={p} selectedKey={p.id} /></div>)}
      {stop ? <div className="plan-stop"><Inspector {...about} date={stop.date} visit={stop.visit} problem={here} selectedKey={stop.key} /></div> : null}
      <div className="plan-stop"><Costs plan={plan} /></div>
    </div>
  );
}
