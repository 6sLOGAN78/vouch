"use client";

import * as React from "react";
import { CheckCircle2, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import type { TripProblem } from "@/lib/types";
import { Status } from "@/components/ui/Status";
import { ScanMark } from "@/components/ui/ScanMark";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Textarea } from "@/components/ui/Field";

export interface ProblemsPanelProps {
  problems: TripProblem[];
  canDismiss: boolean;
  dismissing: boolean;
  onDismiss: (problemId: string, reason: string) => void;
}

export function ProblemsPanel({
  problems,
  canDismiss,
  dismissing,
  onDismiss,
}: ProblemsPanelProps) {
  const [target, setTarget] = React.useState<TripProblem | null>(null);
  const [reason, setReason] = React.useState("");
  const [reasonError, setReasonError] = React.useState<string | null>(null);

  if (problems.length === 0) {
    return null;
  }

  const openCount = problems.filter((p) => p.status === "open").length;

  const submitDismiss = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = reason.trim();
    if (cleaned.length < 4) {
      setReasonError("Write a short reason so it is recorded on the certificate.");
      return;
    }
    if (!target) return;
    onDismiss(target.id, cleaned);
    setTarget(null);
    setReason("");
    setReasonError(null);
  };

  return (
    <section
      aria-labelledby="problems-heading"
      className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="problems-heading" className="type-section-title text-ink">
          Findings and evidence
        </h2>
        <span className="type-caption text-ink-soft tabular-nums">
          {openCount > 0 ? `${openCount} open` : `${problems.length} resolved`}
        </span>
      </div>

      <ul className="mt-4 divide-y divide-edge">
        {problems.map((problem) => {
          const isOpen = problem.status === "open";
          return (
            <li key={problem.id} className="py-4 first:pt-1 last:pb-0">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Status
                      tone={
                        problem.status === "open"
                          ? "organic"
                          : problem.status === "fixed"
                            ? "green"
                            : "neutral"
                      }
                      label={
                        problem.status === "open"
                          ? "Needs you"
                          : problem.status === "fixed"
                            ? "Fixed"
                            : "Dismissed"
                      }
                    />
                    <span className="type-caption text-ink-soft">{problem.subject}</span>
                  </div>

                  <h3 className="text-[1.0625rem] leading-snug font-semibold text-ink mt-2">
                    {problem.title}
                  </h3>
                </div>

                {isOpen && canDismiss ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setTarget(problem);
                      setReason("");
                      setReasonError(null);
                    }}
                  >
                    Dismiss with a reason
                  </Button>
                ) : null}
              </div>

              {/* Signature ScanMark around exact evidence quote (plain text only) */}
              {problem.quote ? (
                <div className="mt-3">
                  <p className="type-caption text-ink-soft mb-1.5">Evidence from listing or check</p>
                  <ScanMark block animate={isOpen}>
                    <p className="type-small text-ink font-medium">{problem.quote}</p>
                  </ScanMark>
                </div>
              ) : null}

              {/* Agent explanation rendered strictly as plain text */}
              <p className="type-body text-ink-soft mt-3 max-w-[66ch] whitespace-pre-line">
                {problem.explanation}
              </p>

              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 type-caption text-ink-soft">
                <span>
                  Found by: <span className="text-ink font-medium">{problem.found_by.join(", ")}</span>
                </span>

                {problem.confirmed ? (
                  <span className="inline-flex items-center gap-1 text-green font-medium">
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    Confirmed by code
                  </span>
                ) : null}

                {problem.judge_agrees === true ? (
                  <span className="inline-flex items-center gap-1 text-green font-medium">
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Independent Judge agrees
                  </span>
                ) : problem.judge_agrees === false ? (
                  <span className="inline-flex items-center gap-1 text-organic-deep font-medium">
                    <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                    Judge disagrees (your call)
                  </span>
                ) : null}
              </div>

              {problem.status === "dismissed" && problem.dismissed_reason ? (
                <div className="mt-3 rounded-[10px] border border-edge bg-surface-subtle/70 px-3.5 py-2.5 type-small text-ink-soft flex items-start gap-2">
                  <XCircle className="h-4 w-4 shrink-0 text-ink-soft mt-0.5" aria-hidden="true" />
                  <span>
                    Dismissed by you: <span className="text-ink">{problem.dismissed_reason}</span>
                  </span>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>

      <Dialog
        open={Boolean(target)}
        onOpenChange={(open) => {
          if (!open) setTarget(null);
        }}
        title="Dismiss this problem?"
        description="Your reason is logged in the audit trail and printed on the final certificate."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setTarget(null)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" form="dismiss-problem-form" loading={dismissing}>
              Record dismissal
            </Button>
          </>
        }
      >
        <form id="dismiss-problem-form" onSubmit={submitDismiss} className="space-y-4">
          {target ? (
            <div className="rounded-[10px] border border-edge bg-surface-subtle/70 p-3 type-small text-ink">
              {target.title}
            </div>
          ) : null}
          <Field
            label="Reason for dismissing"
            htmlFor="dismiss-reason"
            description="Explain why this stop is acceptable for your group."
            error={reasonError}
            required
          >
            <Textarea
              id="dismiss-reason"
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                if (reasonError) setReasonError(null);
              }}
              placeholder="Example: We will arrange a private vehicle to the top gate instead of using the stairs."
            />
          </Field>
        </form>
      </Dialog>
    </section>
  );
}
