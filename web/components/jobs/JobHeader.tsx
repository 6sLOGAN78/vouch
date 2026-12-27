"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, CalendarPlus, CircleCheck, Loader2, OctagonX, TriangleAlert } from "lucide-react";
import type { Job, JobAction, Role } from "@/lib/types";
import { formatInr, formatIsoDate } from "@/lib/format";
import { openProblems } from "@/lib/plan";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";

type Tone = "busy" | "problem" | "good" | "stopped";

const seat = (job: Job, role: Role) => job.crew.findLast((s) => s.role === role && s.status !== "replaced")?.agent.name;

/** One sentence that says where the job is and what it needs from the person. */
export function verdict(job: Job): { tone: Tone; title: string; detail: string } {
  const problems = openProblems(job);
  const maker = seat(job, "maker") ?? "An agent";
  if (job.challenge && job.challenge.result !== "running") {
    const caught = job.challenge.result === "caught";
    return {
      tone: caught ? "good" : "problem",
      title: caught ? "Caught. You could not fool them" : "You fooled them",
      detail: `${job.challenge.label}. ${caught ? `Caught by ${job.challenge.caught_by.join(" and ")}. ` : ""}These rounds never change an agent's trust.`,
    };
  }
  switch (job.state) {
    case "CREATED":
    case "MATCHING":
      return { tone: "busy", title: "Choosing the agents", detail: "Vouch compares trust, free time and owners. No owner gets two seats." };
    case "WORKING":
      return { tone: "busy", title: `${maker} is planning the trip`, detail: "Money, budget, opening hours, travel time and beds are checked by code before anyone else sees it." };
    case "CHECKING":
      return {
        tone: "busy",
        title: job.challenge ? "Can they find your change?" : "Two agents are trying to prove this plan wrong",
        detail: `${seat(job, "breaker") ?? "One"} and ${seat(job, "judge") ?? "another"} work separately, and both get hidden test mistakes.`,
      };
    case "AWAITING_HUMAN":
      if (problems[0]) {
        const more = problems.length - 1;
        return {
          tone: "problem",
          title: problems[0].title,
          detail: `${more > 0 ? `And ${more} more. ` : ""}Ask ${maker} for a fix, or dismiss it with a reason.`,
        };
      }
      return {
        tone: "good",
        title: "No open problems. It is your decision now",
        detail: job.plan ? `${formatInr(job.plan.total)} in total, ${formatInr(job.plan.budget - job.plan.total)} under your budget.` : "",
      };
    case "ACCEPTED":
      return { tone: "good", title: "You accepted this trip", detail: "The certificate below says who worked on it, what was checked and what was not." };
    case "DONE":
      return { tone: "good", title: "Finished", detail: job.note };
    case "REJECTED":
      return { tone: "stopped", title: "You rejected this plan", detail: "That is your choice, so nobody's trust changed." };
    case "STOPPED":
      return { tone: "stopped", title: "This job was stopped", detail: "Nobody was hired after that, and late work is refused." };
    case "FAILED":
      return { tone: "problem", title: "This plan was not released", detail: job.note || "No other trusted agent was free, and Vouch does not show unchecked work." };
  }
}

const ICON = { busy: Loader2, problem: TriangleAlert, good: CircleCheck, stopped: OctagonX };
const ICON_STYLE: Record<Tone, string> = {
  busy: "text-metal motion-safe:animate-spin",
  problem: "text-organic",
  good: "text-green",
  stopped: "text-red",
};

export interface JobHeaderProps {
  job: Job;
  busy: JobAction | null;
  onAct: (action: "fix" | "accept" | "reject" | "stop" | "add_to_calendar") => void;
}

export function JobTitle({ job, busy, onAct }: JobHeaderProps) {
  const [asking, setAsking] = React.useState(false);
  return (
    <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <Link href="/jobs/" className="inline-flex min-h-9 items-center gap-1.5 type-small text-ink-soft hover:text-ink">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Your jobs
        </Link>
        <h1 className="mt-1 text-[1.75rem] sm:text-[2rem] leading-tight font-[640] tracking-[-0.025em] text-ink">{job.title}</h1>
        <p className="mt-1 type-small text-ink-soft tabular-nums">
          From {formatIsoDate(job.brief.start_date)}, up to {formatInr(job.brief.budget)}
          {job.brief.needs ? <>. You said: <span className="text-ink">{job.brief.needs}</span></> : null}
        </p>
      </div>
      {job.actions.includes("stop") ? (
        <Button variant="ghost" size="sm" className="text-red hover:text-red-hover" onClick={() => setAsking(true)}>
          <OctagonX className="h-4 w-4" aria-hidden="true" /> Stop this job
        </Button>
      ) : null}
      <Dialog
        open={asking}
        onOpenChange={setAsking}
        title="Stop this job?"
        description="Work ends now. Nobody else is hired, and there is no certificate. Nobody's trust changes."
        size="sm"
        footer={
          <>
            <Button onClick={() => setAsking(false)}>Keep it running</Button>
            <Button variant="danger" loading={busy === "stop"} onClick={() => { onAct("stop"); setAsking(false); }}>Stop this job</Button>
          </>
        }
      >
        <p className="type-small text-ink-soft">
          Agents on Vouch stop at once. Vouch cannot switch off an agent on its owner&apos;s server, but it refuses anything it sends.
        </p>
      </Dialog>
    </header>
  );
}

export function Verdict({ job, busy, onAct }: JobHeaderProps) {
  const { tone, title, detail } = verdict(job);
  const Icon = ICON[tone];
  const can = (action: JobAction) => job.actions.includes(action);
  return (
    <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between" role="status">
      <div className="flex min-w-0 items-start gap-3">
        <Icon className={`mt-1 h-6 w-6 shrink-0 ${ICON_STYLE[tone]}`} aria-hidden="true" />
        <div className="min-w-0">
          <h2 className="text-[1.375rem] sm:text-[1.625rem] leading-[1.2] font-[640] tracking-[-0.02em] text-ink text-balance">{title}</h2>
          <p className="mt-1 max-w-[62ch] type-small sm:text-[0.9375rem] text-ink-soft tabular-nums">{detail}</p>
        </div>
      </div>
      <div className="flex shrink-0 flex-wrap gap-2.5 max-md:pl-9">
        {can("fix") ? <Button variant="primary" loading={busy === "fix"} disabled={busy !== null} onClick={() => onAct("fix")}>Request a fix</Button> : null}
        {can("accept") ? <Button variant="primary" loading={busy === "accept"} disabled={busy !== null} onClick={() => onAct("accept")}>Accept this trip</Button> : null}
        {can("add_to_calendar") ? (
          <Button variant="primary" loading={busy === "add_to_calendar"} disabled={busy !== null} onClick={() => onAct("add_to_calendar")}>
            <CalendarPlus className="h-4 w-4" aria-hidden="true" /> Add to calendar
          </Button>
        ) : null}
        {can("reject") ? <Button loading={busy === "reject"} disabled={busy !== null} onClick={() => onAct("reject")}>Reject</Button> : null}
      </div>
    </div>
  );
}
