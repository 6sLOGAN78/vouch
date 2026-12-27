"use client";

import * as React from "react";
import { CalendarPlus, Check, Wrench, X } from "lucide-react";
import type { Job } from "@/lib/types";
import { formatInr } from "@/lib/format";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";

export interface JobActionBannerProps {
  job: Job;
  busyAction: string | null;
  onFix: () => void;
  onAccept: () => void;
  onReject: () => void;
  onAddCalendar: () => void;
}

export function JobActionBanner({
  job,
  busyAction,
  onFix,
  onAccept,
  onReject,
  onAddCalendar,
}: JobActionBannerProps) {
  const [confirmReject, setConfirmReject] = React.useState(false);

  const canFix = job.actions.includes("fix");
  const canAccept = job.actions.includes("accept");
  const canReject = job.actions.includes("reject");
  const canAddCalendar = job.actions.includes("add_to_calendar");
  const openProblems = job.problems.filter((p) => p.status === "open").length;

  const hasAnyAction = canFix || canAccept || canReject || canAddCalendar;
  if (!hasAnyAction) return null;

  return (
    <section
      aria-label="Actions you can take"
      className={
        job.state === "AWAITING_HUMAN"
          ? "rounded-[18px] border border-organic/40 bg-surface p-5 sm:p-6"
          : "rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
      }
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0 max-w-[60ch]">
          {job.state === "AWAITING_HUMAN" && openProblems > 0 ? (
            <>
              <h2 className="type-section-title text-ink">
                Needs your decision ({openProblems} open {openProblems === 1 ? "problem" : "problems"})
              </h2>
              <p className="type-small text-ink-soft mt-1">
                Ask the Maker to replace the problem stop, or dismiss each problem with a reason below before accepting.
              </p>
            </>
          ) : job.state === "AWAITING_HUMAN" ? (
            <>
              <h2 className="type-section-title text-ink">Ready for your approval</h2>
              <p className="type-small text-ink-soft mt-1 tabular-nums">
                {job.plan
                  ? `Revision ${job.revision} totals ${formatInr(job.plan.total)} with ${job.plan.beds} beds for ${job.plan.people} people and zero open problems.`
                  : "All checks passed. Review the plan and accept when ready."}
              </p>
            </>
          ) : (
            <>
              <h2 className="type-section-title text-ink">Next step</h2>
              <p className="type-small text-ink-soft mt-1">
                Ask the Maker to propose adding these dates to your connected calendar. Nothing is added until you approve the exact event.
              </p>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {canFix ? (
            <Button
              variant="primary"
              loading={busyAction === "fix"}
              disabled={busyAction !== null && busyAction !== "fix"}
              onClick={onFix}
            >
              <Wrench className="h-4 w-4" aria-hidden="true" />
              Request a fix
            </Button>
          ) : null}

          {canAccept ? (
            <Button
              variant="primary"
              loading={busyAction === "accept"}
              disabled={busyAction !== null && busyAction !== "accept"}
              onClick={onAccept}
            >
              <Check className="h-4 w-4" aria-hidden="true" />
              Accept this trip
            </Button>
          ) : null}

          {canAddCalendar ? (
            <Button
              variant="primary"
              loading={busyAction === "calendar"}
              disabled={busyAction !== null && busyAction !== "calendar"}
              onClick={onAddCalendar}
            >
              <CalendarPlus className="h-4 w-4" aria-hidden="true" />
              Add to calendar
            </Button>
          ) : null}

          {canReject ? (
            <Button
              variant="secondary"
              disabled={busyAction !== null}
              onClick={() => setConfirmReject(true)}
            >
              <X className="h-4 w-4" aria-hidden="true" />
              Reject
            </Button>
          ) : null}
        </div>
      </div>

      <Dialog
        open={confirmReject}
        onOpenChange={setConfirmReject}
        title="Reject this trip plan?"
        description="The job will close as rejected without a certificate. You can start a new trip request any time."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmReject(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={busyAction === "reject"}
              onClick={() => {
                onReject();
                setConfirmReject(false);
              }}
            >
              Reject this trip
            </Button>
          </>
        }
      >
        <p className="type-small text-ink-soft">
          Rejecting a plan reflects your preference and never penalises an agent&apos;s trust score.
        </p>
      </Dialog>
    </section>
  );
}
