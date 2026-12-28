"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Tabs } from "@base-ui/react/tabs";
import { Activity as ActivityIcon, Bell, FileText, ListChecks, OctagonX, PanelRight, Route, ScrollText } from "lucide-react";
import type { Job } from "@/lib/types";
import { useApprovalDecision, useApprovals, useJob, useJobAction, useMe } from "@/lib/queries";
import { describeJobState, formatRelativeTime, isJobUnfinished } from "@/lib/format";
import { isApiError } from "@/lib/api";
import { FIELDS, FieldTile } from "@/lib/fields";
import { ApprovalCard } from "@/components/jobs/ApprovalCard";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { StateIcon } from "@/components/ui/StateIcon";
import { showToast } from "@/components/ui/Toast";
import { Checks } from "@/components/work/Checks";
import { Decision, type Act } from "@/components/work/Decision";
import { Activity, fieldOfJob, Info } from "@/components/work/Info";
import { Orders } from "@/components/work/Orders";
import { PlanView } from "@/components/work/PlanView";
import { DocSkeleton, Steps } from "@/components/work/Steps";
import { JobTrace } from "@/components/work/Trace";
import { FileView, WorkDoc } from "@/components/work/WorkDoc";

type Tab = "work" | "file" | "checks" | "activity" | "trace";

const Loading = () => <div className="job"><div className="job-doc" aria-busy="true"><Skeleton className="h-9 w-80 max-w-full" /><DocSkeleton /></div></div>;

const failed = (error: unknown) =>
  showToast({ title: isApiError(error) ? error.problem.title : "That did not work", description: isApiError(error) ? error.problem.detail : "Check your connection and try again.", tone: "bad" });

function Heading({ job, busy, onStop, onInfo }: { job: Job; busy: boolean; onStop: () => void; onInfo: () => void }) {
  const field = fieldOfJob(job);
  const state = describeJobState(job.state);
  return (
    <header className="job-head">
      <h1>{job.title}</h1>
      <div className="job-props">
        <span data-tone={state.tone}><StateIcon state={job.state} />{state.label}</span>
        <span><FieldTile field={field} />{FIELDS[field].name}</span>
        {job.revision > 0 ? <span>Version {job.revision}</span> : null}
        <span>Asked {formatRelativeTime(job.created_at).toLowerCase()}</span>
        {job.actions.includes("stop") ? <button type="button" disabled={busy} onClick={onStop}><OctagonX aria-hidden="true" />Stop this job</button> : null}
        <Link href={`/reminders/?job=${encodeURIComponent(job.id)}`}><Bell aria-hidden="true" />Remind me</Link>
        <button type="button" className="job-info-button" onClick={onInfo}><PanelRight aria-hidden="true" />Details</button>
      </div>
    </header>
  );
}

function JobScreen() {
  const id = useSearchParams().get("id");
  const { data: user } = useMe();
  const { data: job, isLoading, error, refetch } = useJob(id);
  const live = Boolean(job && (isJobUnfinished(job.state) || job.state === "ACCEPTED"));
  const { data: asked } = useApprovals(id ?? undefined, Boolean(id && user), live);
  const actions = useJobAction(id ?? "");
  const decide = useApprovalDecision(id ?? undefined);
  const [tab, setTab] = React.useState<Tab>("work");
  const [source, setSource] = React.useState<string | null>(null);
  const [info, setInfo] = React.useState(false);

  const all = <Link className="text-link" href="/jobs/">Your jobs</Link>;
  if (!id) return <div className="job"><div className="job-doc"><Empty title="No job chosen" description="Pick one from the sidebar." action={all} /></div></div>;
  if (isLoading) return <Loading />;
  if (error || !job) return <div className="job"><div className="job-doc"><ErrorPanel error={error} onRetry={() => void refetch()} secondaryAction={all} /></div></div>;

  const run = { fix: actions.fix, accept: actions.accept, reject: actions.reject, stop: actions.stop, add_to_calendar: actions.proposeCalendar };
  const busy = (Object.keys(run) as Act[]).find((name) => run[name].isPending) ?? null;
  const act = (name: Act) => run[name].mutate(undefined, { onError: failed });
  const keep = (problem_id: string, reason: string) => actions.dismiss.mutate({ problem_id, reason }, { onError: failed });
  const working = ["CREATED", "MATCHING", "WORKING", "CHECKING"].includes(job.state);
  const openPart = (heading: string) => {
    setTab("work");
    requestAnimationFrame(() => [...document.querySelectorAll(".part h3")].find((h) => h.textContent?.startsWith(heading))?.scrollIntoView({ block: "center" }));
  };
  const asking = (asked?.approvals ?? []).filter((a) => a.status === "pending");
  const tabs = [
    { value: "work" as const, name: "Overview", Icon: FileText },
    ...(job.type === "task" ? [{ value: "file" as const, name: "Your file", Icon: ScrollText }] : []),
    { value: "checks" as const, name: "Checks", Icon: ListChecks },
    { value: "activity" as const, name: "Activity", Icon: ActivityIcon },
    { value: "trace" as const, name: "Trace", Icon: Route },
  ];

  return (
    <div className="job" data-info={info || undefined}>
      <Tabs.Root value={tab} onValueChange={(v) => setTab(v as Tab)} className="job-doc">
        <Tabs.List className="pills" aria-label="Views of this job">
          <Tabs.Indicator className="pills-now" />
          {tabs.map(({ value, name, Icon }) => <Tabs.Tab key={value} value={value}><Icon aria-hidden="true" />{name}</Tabs.Tab>)}
        </Tabs.List>
        <Heading job={job} busy={busy !== null} onStop={() => act("stop")} onInfo={() => setInfo((on) => !on)} />

        {asking.map((a) => <ApprovalCard key={a.id} approval={a} pending={decide.isPending} onDecision={(which, decision) => decide.mutate({ id: which, decision }, { onError: failed })} />)}

        {job.type === "task" && user ? <Orders job={job} working={working} /> : null}

        <Tabs.Panel value="work">
          {job.type === "task" && job.brief.ask !== job.title ? <p className="job-ask">{job.brief.ask}</p> : null}
          {working ? <Steps job={job} /> : null}
          {job.type === "trip"
            ? job.plan ? <PlanView job={job} plan={job.plan} busy={actions.dismiss.isPending} onKeep={keep} /> : working ? <DocSkeleton /> : null
            : job.work ? <WorkDoc job={job} work={job.work} busy={actions.dismiss.isPending} onKeep={keep} onSource={(quote) => { setSource(quote); setTab("file"); }} /> : working ? <DocSkeleton /> : null}
        </Tabs.Panel>
        {job.type === "task" ? <Tabs.Panel value="file"><FileView job={job} chosen={source} onPart={openPart} /></Tabs.Panel> : null}
        <Tabs.Panel value="checks"><Checks job={job} busy={actions.dismiss.isPending} onKeep={keep} /></Tabs.Panel>
        <Tabs.Panel value="activity"><Activity job={job} /></Tabs.Panel>
        <Tabs.Panel value="trace"><JobTrace job={job.id} live={working} who={(s) => (s.kind === "agent" ? job.crew.find((c) => c.assignment_id === s.assignment_id)?.agent.name.split("/")[1] ?? null : null)} /></Tabs.Panel>

        {asking.length > 0 && working ? null : <Decision job={job} busy={busy} onAct={act} />}
      </Tabs.Root>
      <Info job={job} onAll={() => setTab("activity")} />
    </div>
  );
}

export default function JobPage() {
  return <React.Suspense fallback={<Loading />}><JobScreen /></React.Suspense>;
}
