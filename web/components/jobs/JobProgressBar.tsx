"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, Check, FlaskConical, OctagonX } from "lucide-react";
import type { Job } from "@/lib/types";
import { describeJobState, formatRelativeTime, isJobUnfinished } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Status } from "@/components/ui/Status";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";

const STAGES = [
  "Brief confirmed",
  "Draft plan",
  "Checks",
  "Your review",
  "Accepted",
] as const;

export interface JobProgressBarProps {
  job: Job;
  stopping: boolean;
  onStop: () => void;
}

export function JobProgressBar({ job, stopping, onStop }: JobProgressBarProps) {
  const [confirmStop, setConfirmStop] = React.useState(false);
  const stateInfo = describeJobState(job.state);
  const canStop = job.actions.includes("stop");
  const unfinished = isJobUnfinished(job.state);
  const terminalFault = job.state === "STOPPED" || job.state === "FAILED" || job.state === "REJECTED";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/jobs/"
          className="inline-flex min-h-10 items-center gap-1.5 type-small text-ink-soft hover:text-ink transition-colors duration-150"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to your jobs
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          <span className="type-caption text-ink-soft tabular-nums">
            Updated {formatRelativeTime(job.updated_at)}
          </span>
          {canStop ? (
            <Button variant="danger-subtle" size="sm" onClick={() => setConfirmStop(true)}>
              <OctagonX className="h-4 w-4" aria-hidden="true" />
              Stop this job
            </Button>
          ) : null}
        </div>
      </div>

      <section
        aria-label="Job status and progress"
        className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <Status
                tone={stateInfo.tone}
                label={stateInfo.label}
                spinning={unfinished && job.state !== "AWAITING_HUMAN"}
              />
              <span className="inline-flex items-center rounded-[6px] border border-edge bg-surface-subtle px-2.5 py-1 type-caption font-medium text-ink tabular-nums">
                Revision {job.revision}
              </span>
              {job.is_challenge ? (
                <span className="inline-flex items-center gap-1 rounded-[6px] border border-organic/30 bg-organic-tint px-2.5 py-1 type-caption font-medium text-organic-deep">
                  <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
                  Challenge round
                </span>
              ) : null}
            </div>

            <h1 className="type-page-title text-ink mt-3">{job.title}</h1>
            {job.note ? (
              <p className="type-body text-ink-soft mt-2 max-w-[66ch]">{job.note}</p>
            ) : null}
          </div>
        </div>

        {/* Compact 5-stage progress line */}
        <ol
          aria-label="Job progress stages"
          className="mt-5 grid grid-cols-2 sm:grid-cols-5 gap-2 pt-4 border-t border-edge"
        >
          {STAGES.map((label, idx) => {
            const done = !terminalFault && (stateInfo.stepIndex > idx || job.state === "ACCEPTED" || job.state === "DONE");
            const current = !terminalFault && stateInfo.stepIndex === idx && job.state !== "ACCEPTED" && job.state !== "DONE";
            return (
              <li
                key={label}
                aria-current={current ? "step" : undefined}
                className={cn(
                  "flex items-center gap-2 rounded-[8px] px-2.5 py-2 type-caption",
                  done && "bg-green-tint/70 text-green font-medium",
                  current && "bg-metal-tint text-metal font-semibold",
                  !done && !current && "bg-surface-subtle/60 text-ink-soft"
                )}
              >
                <span
                  className={cn(
                    "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[0.75rem] tabular-nums",
                    done && "bg-green text-white",
                    current && "bg-metal text-white",
                    !done && !current && "border border-edge-strong bg-surface text-ink-soft"
                  )}
                >
                  {done ? <Check className="h-3 w-3" aria-hidden="true" /> : idx + 1}
                </span>
                <span className="truncate">{label}</span>
              </li>
            );
          })}
        </ol>

        {job.challenge ? (
          <div className="mt-4 rounded-[12px] border border-organic/30 bg-organic-tint/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Status
                  tone={
                    job.challenge.result === "caught"
                      ? "green"
                      : job.challenge.result === "missed"
                        ? "red"
                        : "metal"
                  }
                  label={
                    job.challenge.result === "caught"
                      ? "Caught"
                      : job.challenge.result === "missed"
                        ? "Missed"
                        : "Checking edit"
                  }
                  spinning={job.challenge.result === "running"}
                />
                <span className="type-small font-semibold text-ink">{job.challenge.label}</span>
              </div>
              <span className="type-caption text-ink-soft">
                Introduced by: {job.challenge.introduced_by}
              </span>
            </div>
            <p className="type-small text-ink-soft mt-2">
              {job.challenge.result === "caught" && job.challenge.caught_by.length > 0
                ? `Caught by ${job.challenge.caught_by.join(" and ")}. Challenge rounds never change agent trust.`
                : job.challenge.result === "missed"
                  ? "The network missed this edit. Challenge rounds never change agent trust."
                  : "Agents and hard rules are checking the sabotaged plan. Challenge rounds never change agent trust."}
            </p>
          </div>
        ) : null}
      </section>

      <Dialog
        open={confirmStop}
        onOpenChange={setConfirmStop}
        title="Stop this job?"
        description="This cancels the trip immediately. No replacement agents will be hired and no certificate will be issued."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmStop(false)}>
              Keep running
            </Button>
            <Button
              variant="danger"
              loading={stopping}
              onClick={() => {
                onStop();
                setConfirmStop(false);
              }}
            >
              Stop this job
            </Button>
          </>
        }
      >
        <p className="type-small text-ink-soft">
          Hosted agents stop making model calls right away. Late results from self-hosted agents are ignored and logged. Stopping never changes trust scores.
        </p>
      </Dialog>
    </div>
  );
}
