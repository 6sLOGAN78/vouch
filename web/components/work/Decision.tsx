"use client";

import { CalendarPlus, CircleCheck, Loader2, OctagonX, TriangleAlert, WandSparkles } from "lucide-react";
import type { Job, JobAction } from "@/lib/types";
import { nameOf, verdict } from "@/lib/verdict";
import { Button } from "@/components/ui/Button";

const ICON = { busy: Loader2, problem: TriangleAlert, good: CircleCheck, stopped: OctagonX };
export type Act = Extract<JobAction, "fix" | "accept" | "reject" | "stop" | "add_to_calendar">;

/** Floats over the page: what the job needs from the person, with every choice they have. */
export function Decision({ job, busy, onAct }: { job: Job; busy: Act | null; onAct: (act: Act) => void }) {
  const { tone, title, detail } = verdict(job);
  const Icon = ICON[tone];
  const can = (a: JobAction) => job.actions.includes(a);
  const props = (a: Act) => ({ size: "sm" as const, loading: busy === a, disabled: busy !== null, onClick: () => onAct(a) });
  return (
    <div className="decision" data-tone={tone} role="status">
      <Icon aria-hidden="true" />
      <p><b>{title}</b><span>{detail}</span></p>
      <div>
        {can("reject") ? <Button variant="ghost" {...props("reject")}>Reject</Button> : null}
        {can("fix") ? <Button variant="primary" {...props("fix")}><WandSparkles className="h-4 w-4" aria-hidden="true" />Ask {nameOf(job, "maker", "the agent")} for a fix</Button> : null}
        {can("accept") ? <Button variant="primary" {...props("accept")}>Approve</Button> : null}
        {can("add_to_calendar") ? <Button variant="primary" {...props("add_to_calendar")}><CalendarPlus className="h-4 w-4" aria-hidden="true" />Add to calendar</Button> : null}
      </div>
    </div>
  );
}
