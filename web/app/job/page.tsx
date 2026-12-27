"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import type { Job, JobAction, Plan, PlanVisit, TripProblem } from "@/lib/types";
import { useApprovalDecision, useApprovals, useJob, useJobAction, useMe, useMeta } from "@/lib/queries";
import { isJobUnfinished } from "@/lib/format";
import { isApiError } from "@/lib/api";
import { openProblems, visitKey } from "@/lib/plan";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";
import { ApprovalCard } from "@/components/jobs/ApprovalCard";
import { CertificatePanel } from "@/components/jobs/CertificatePanel";
import { Crew } from "@/components/jobs/Crew";
import { Inspector } from "@/components/jobs/Inspector";
import { JobTitle, Verdict } from "@/components/jobs/JobHeader";
import { Costs, Rules, Story } from "@/components/jobs/PlanDetails";
import { PlanLanes } from "@/components/jobs/PlanLanes";
import { TryToFoolUsPanel } from "@/components/jobs/TryToFoolUsPanel";

const PAGE = "mx-auto max-w-[1200px] px-4 sm:px-6 py-6 sm:py-8";

function Loading() {
  return (
    <div className={PAGE} aria-busy="true">
      <Skeleton className="h-9 w-72" />
      <Skeleton className="mt-6 h-[520px] w-full rounded-[16px]" />
    </div>
  );
}

interface Stop { key: string; date: string; visit: PlanVisit }
const stopsOf = (plan: Plan): Stop[] =>
  plan.days.flatMap((d) => d.visits.map((visit) => ({ key: visitKey(d.date, visit), date: d.date, visit })));

/** The person's choice if it still exists, else the problem, else what is new, else the first stop. */
function pickStop(job: Job, stops: Stop[], chosen: string | null): Stop | undefined {
  const flagged = new Set(openProblems(job).map((p) => p.item_id));
  return stops.find((s) => s.key === chosen) ?? stops.find((s) => flagged.has(s.visit.item_id)) ?? stops.find((s) => s.visit.changed) ?? stops[0];
}

function PlanSheet({ job, plan, dismissing, onDismiss }: { job: Job; plan: Plan; dismissing: boolean; onDismiss: (id: string, reason: string) => void }) {
  const [chosen, setChosen] = React.useState<string | null>(null);
  const stops = stopsOf(plan);
  const stop = pickStop(job, stops, chosen);
  const problems = openProblems(job);
  const onStop = new Set(stops.map((s) => s.visit.item_id));
  const elsewhere = problems.filter((p) => !p.item_id || !onStop.has(p.item_id)); // the total, or a bed
  const here: TripProblem | null = problems.find((p) => p.item_id === stop?.visit.item_id) ?? null;

  return (
    <>
      <PlanLanes job={job} plan={plan} selected={stop?.key ?? null} onSelect={setChosen} />
      {elsewhere.map((p) => (
        <div key={p.id} className="mt-6 border-t border-edge pt-6">
          <Inspector job={job} plan={plan} date={null} visit={null} problem={p} selectedKey={p.id} dismissing={dismissing} onDismiss={onDismiss} />
        </div>
      ))}
      {stop ? (
        <div className="mt-5 border-t border-edge pt-6">
          <Inspector job={job} plan={plan} date={stop.date} visit={stop.visit} problem={here} selectedKey={stop.key} dismissing={dismissing} onDismiss={onDismiss} />
        </div>
      ) : null}
    </>
  );
}

function JobScreen() {
  const router = useRouter();
  const jobId = useSearchParams().get("id");
  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const { data: job, isLoading, error, refetch } = useJob(jobId);
  const live = Boolean(job && (isJobUnfinished(job.state) || job.state === "ACCEPTED"));
  const { data: asked } = useApprovals(jobId ?? undefined, Boolean(jobId && user), live);
  const actions = useJobAction(jobId ?? "");
  const decide = useApprovalDecision(jobId ?? undefined);

  const failed = (err: unknown) =>
    showToast({
      title: isApiError(err) ? err.problem.title : "That did not work",
      description: isApiError(err) ? err.problem.detail : "Check your connection and try again.",
      tone: "bad",
    });

  if (!jobId) {
    return (
      <div className={PAGE}>
        <Empty title="No job chosen" description="Pick one from your jobs." action={<Link className="text-link" href="/jobs/">Your jobs</Link>} />
      </div>
    );
  }
  if (isLoading) return <Loading />;
  if (error || !job) {
    return (
      <div className={PAGE}>
        <ErrorPanel error={error} onRetry={() => void refetch()} secondaryAction={<Link className="text-link" href="/jobs/">Your jobs</Link>} />
      </div>
    );
  }

  const run = { fix: actions.fix, accept: actions.accept, reject: actions.reject, stop: actions.stop, add_to_calendar: actions.proposeCalendar };
  const busy = (Object.keys(run) as (keyof typeof run)[]).find((name) => run[name].isPending) ?? null;
  const act = (name: Extract<JobAction, keyof typeof run>) => run[name].mutate(undefined, { onError: failed });
  const approvals = asked?.approvals ?? [];

  return (
    <div className={`${PAGE} space-y-6`}>
      <JobTitle job={job} busy={busy} onAct={act} />

      {approvals.filter((a) => a.status === "pending").map((a) => (
        <ApprovalCard key={a.id} approval={a} pending={decide.isPending} onDecision={(id, decision) => decide.mutate({ id, decision }, { onError: failed })} />
      ))}

      <section aria-label="The plan" className="rounded-[16px] border border-edge bg-surface p-4 sm:p-7">
        <Verdict job={job} busy={busy} onAct={act} />
        {job.plan ? (
          <div className="mt-6">
            <PlanSheet
              job={job}
              plan={job.plan}
              dismissing={actions.dismiss.isPending}
              onDismiss={(problem_id, reason) => actions.dismiss.mutate({ problem_id, reason }, { onError: failed })}
            />
          </div>
        ) : null}
      </section>

      <div className="space-y-14 pt-6 sm:px-7">
        {job.crew.length > 0 ? <Crew crew={job.crew} /> : null}
        {job.certificate ? <CertificatePanel certificate={job.certificate} /> : null}
        {job.actions.includes("sabotage") ? (
          <TryToFoolUsPanel
            mode={meta?.mode ?? "replay"}
            submitting={actions.sabotage.isPending}
            onSabotage={(edit, text) =>
              actions.sabotage.mutate({ edit, text }, { onSuccess: (round) => router.push(`/job/?id=${encodeURIComponent(round.id)}`), onError: failed })
            }
          />
        ) : null}
        {job.plan ? (
          <div className="grid gap-x-14 gap-y-12 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
            <Costs plan={job.plan} />
            <Rules rules={job.rules} />
          </div>
        ) : null}
        <Story timeline={job.timeline} />
      </div>
    </div>
  );
}

export default function JobPage() {
  return (
    <React.Suspense fallback={<Loading />}>
      <JobScreen />
    </React.Suspense>
  );
}
