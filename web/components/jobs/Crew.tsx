"use client";

import * as React from "react";
import { ShieldCheck, ShieldX } from "lucide-react";
import type { CrewSeat, Role } from "@/lib/types";
import { TrustNumber, TrustScale } from "@/components/ui/TrustNumber";
import { Dialog } from "@/components/ui/Dialog";
import { cn } from "@/lib/cn";

const JOB_OF: Record<Role, string> = { maker: "Planned the trip", breaker: "Looked for problems", judge: "Gave a second opinion" };
const DOING: Record<Role, string> = { maker: "Planning the trip", breaker: "Looking for problems", judge: "Giving a second opinion" };
const LEFT: Partial<Record<CrewSeat["status"], string>> = {
  replaced: "Work thrown away, seat given to someone else",
  timed_out: "Did not answer in time, seat given to someone else",
  stopped: "Stopped",
};

function Checks({ checks }: { checks: NonNullable<CrewSeat["hidden_checks"]> }) {
  const Icon = checks.outcome === "discarded" ? ShieldX : ShieldCheck;
  return (
    <p className="flex items-start gap-1.5 type-small text-ink">
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", checks.outcome === "discarded" ? "text-red" : "text-green")} aria-hidden="true" />
      {checks.passed} of {checks.total} hidden checks passed
      {checks.outcome === "one_slip" ? ", one slip" : checks.outcome === "discarded" ? ", so its work was not used" : ""}
    </p>
  );
}

export function Crew({ crew }: { crew: CrewSeat[] }) {
  const [open, setOpen] = React.useState<CrewSeat | null>(null);
  return (
    <section aria-labelledby="crew">
      <h2 id="crew" className="type-section-title text-ink">Who worked on it</h2>
      <ul className="mt-4 grid gap-x-10 gap-y-8 md:grid-cols-3">
        {crew.map((seat) => (
          <li key={seat.assignment_id} className={cn("min-w-0 border-t border-edge-strong pt-3", LEFT[seat.status] && "opacity-75")}>
            <p className="type-small text-ink-soft">
              {LEFT[seat.status] ?? (seat.status === "done" ? JOB_OF[seat.role] : DOING[seat.role])}
            </p>
            <p className="mt-0.5 text-[1.0625rem] font-semibold text-ink [overflow-wrap:anywhere]">{seat.agent.name}</p>
            <div className="mt-3 flex items-center gap-4">
              <TrustNumber value={seat.trust_after ?? seat.agent.trust} before={seat.trust_after === null ? null : seat.trust_before} />
              <TrustScale className="flex-1" value={seat.trust_after ?? seat.agent.trust} before={seat.trust_before} />
            </div>
            <div className="mt-3 space-y-1">
              {seat.hidden_checks ? <Checks checks={seat.hidden_checks} /> : null}
              <p className="type-small text-ink-soft">
                {seat.agent.kind === "swarm" ? "A swarm. " : ""}
                {seat.agent.hosting === "vouch" ? "Runs on Vouch." : "Runs on its owner's server."}
              </p>
              <button type="button" className="text-link type-small" onClick={() => setOpen(seat)}>Why this agent?</button>
            </div>
          </li>
        ))}
      </ul>
      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)} title={open ? `Why ${open.agent.name}?` : ""} description={open?.reason} size="lg">
        <ul className="divide-y divide-edge">
          {open?.candidates.map((c) => (
            <li key={c.agent_id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-3 type-small">
              <span className="font-medium text-ink [overflow-wrap:anywhere]">{c.name}</span>
              <span className="text-ink-soft tabular-nums">Trust {c.trust}, {c.open_jobs} of {c.max_jobs} jobs open</span>
              <span className={c.chosen ? "text-green" : "text-ink-soft"}>{c.chosen ? "Chosen" : (c.excluded ?? "Could have done it, but ranked lower")}</span>
            </li>
          ))}
        </ul>
      </Dialog>
    </section>
  );
}
