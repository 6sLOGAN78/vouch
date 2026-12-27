"use client";

import * as React from "react";
import { useReducedMotion } from "motion/react";
import type { Job, Plan, PlanVisit, TripProblem } from "@/lib/types";
import { formatInr, formatShortDay } from "@/lib/format";
import { replacedBy } from "@/lib/plan";
import { HighlightQuote } from "@/components/ui/ScanMark";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Textarea } from "@/components/ui/Field";

/** Sends the quote's four corners out from the chosen block, so both read as the same thing. */
function useCornersFromBlock(panel: React.RefObject<HTMLDivElement | null>, key: string, active: boolean) {
  const reduced = useReducedMotion();
  const seen = React.useRef<string | null>(null);
  React.useLayoutEffect(() => {
    const first = seen.current === null;
    if (seen.current === key) return;
    seen.current = key;
    const block = document.querySelector<HTMLElement>('.visit[aria-pressed="true"]')?.getBoundingClientRect();
    if (first || reduced || !active || !block) return;
    panel.current?.querySelectorAll<HTMLElement>(".scan-corner").forEach((corner) => {
      const box = corner.getBoundingClientRect();
      const left = /-(tl|bl)/.test(corner.className);
      const top = /-(tl|tr)/.test(corner.className);
      const x = (left ? block.left : block.right - box.width) - box.left;
      const y = (top ? block.top : block.bottom - box.height) - box.top;
      corner.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], {
        duration: 320,
        easing: "cubic-bezier(0.77, 0, 0.175, 1)",
      });
    });
  }, [panel, key, active, reduced]);
}

function foundBy(problem: TripProblem): string {
  const agents = problem.found_by.filter((name) => name !== "Code");
  if (agents.length === 0) return "Found by Vouch's own rule check.";
  if (agents.length > 1) return `Found by ${agents.join(" and ")}, who worked separately.`;
  return `Found by ${agents[0]}.`;
}

export interface InspectorProps {
  job: Job;
  plan: Plan;
  date: string | null;
  visit: PlanVisit | null;
  problem: TripProblem | null;
  selectedKey: string;
  dismissing: boolean;
  onDismiss: (problemId: string, reason: string) => void;
}

export function Inspector({ job, plan, date, visit, problem, selectedKey, dismissing, onDismiss }: InspectorProps) {
  const panel = React.useRef<HTMLDivElement>(null);
  const [asking, setAsking] = React.useState(false);
  const [reason, setReason] = React.useState("");
  const [missing, setMissing] = React.useState(false);
  useCornersFromBlock(panel, selectedKey, Boolean(problem?.quote));

  const line = visit ? plan.lines.find((l) => l.item_id === visit.item_id) : null;
  const old = visit && date ? replacedBy(plan, job.previous_plan, date, visit) : null;
  const inListing = Boolean(visit && problem && visit.description.toLowerCase().includes(problem.quote.trim().toLowerCase()));
  const fixed = old ? job.problems.find((p) => p.item_id === old.item_id && p.status === "fixed") : null;

  return (
    <div ref={panel} className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]" aria-live="polite">
      <div className="min-w-0">
        <h3 className="type-section-title text-ink">{visit ? visit.name : (problem?.subject ?? "")}</h3>
        {visit && date ? (
          <p className="type-small text-ink-soft tabular-nums">
            {formatShortDay(date)}, {visit.start} to {visit.end} in {visit.area}
            {line ? `, ${formatInr(line.unit_price)} each` : ""}
          </p>
        ) : null}
        {visit ? (
          <p className="mt-4 max-w-[52ch] text-[1.1875rem] leading-[1.7] text-ink">
            <HighlightQuote text={visit.description} quote={problem?.quote} animate={false} />
          </p>
        ) : null}
        {problem && !inListing ? (
          <p className="mt-4 max-w-[52ch] text-[1.1875rem] leading-[1.7] text-ink">
            <HighlightQuote text={problem.quote} quote={problem.quote} animate={false} />
          </p>
        ) : null}
      </div>

      <div className="min-w-0 type-small text-ink-soft lg:border-l border-edge lg:pl-8">
        {problem ? (
          <>
            <p className="text-ink type-body">{problem.explanation}</p>
            <p className="mt-3">
              {foundBy(problem)}
              {problem.judge_agrees === true ? " The Judge agrees." : problem.judge_agrees === false ? " The Judge does not agree." : ""}
              {problem.confirmed ? " Vouch checked the evidence against the listing." : " Only an agent's opinion: Vouch could not prove it."}
            </p>
            {job.actions.includes("dismiss") && problem.status === "open" ? (
              <button type="button" className="text-link mt-3" onClick={() => setAsking(true)}>
                This is fine for us, dismiss it
              </button>
            ) : null}
            {problem.status === "dismissed" ? <p className="mt-3 text-ink">You dismissed it: {problem.dismissed_reason}</p> : null}
          </>
        ) : old ? (
          <>
            <p className="type-body text-ink">
              Took the place of <s>{old.name}</s>.
            </p>
            {fixed ? <p className="mt-2">That one had a problem: {fixed.title}.</p> : null}
          </>
        ) : (
          <p>{job.state === "CHECKING" ? "The agents are still checking this stop." : "Nobody found a problem with this stop."}</p>
        )}
      </div>

      {problem ? (
        <Dialog
          open={asking}
          onOpenChange={setAsking}
          title="Dismiss this problem?"
          description="Your reason is written on the certificate, so everyone can see who decided."
          size="sm"
          footer={
            <>
              <Button onClick={() => setAsking(false)}>Keep it open</Button>
              <Button
                variant="primary"
                loading={dismissing}
                onClick={() => {
                  if (reason.trim().length < 4) return setMissing(true);
                  onDismiss(problem.id, reason.trim());
                  setAsking(false);
                  setReason("");
                }}
              >
                Dismiss with this reason
              </Button>
            </>
          }
        >
          <Field label="Your reason" htmlFor="dismiss-reason" error={missing ? "Write a few words." : null} required>
            <Textarea
              id="dismiss-reason"
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                setMissing(false);
              }}
              placeholder="Example: she will wait at the tea stall below."
            />
          </Field>
        </Dialog>
      ) : null}
    </div>
  );
}
