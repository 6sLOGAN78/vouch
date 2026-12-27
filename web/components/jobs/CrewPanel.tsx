"use client";

import * as React from "react";
import { Check, Cloud, Layers, Server, ShieldCheck } from "lucide-react";
import type { CrewSeat } from "@/lib/types";
import { ROLE_DESCRIPTIONS, ROLE_LABELS, type StatusTone } from "@/lib/format";
import { Status } from "@/components/ui/Status";
import { TrustNumber } from "@/components/ui/TrustNumber";
import { Disclosure } from "@/components/ui/Disclosure";

function describeSeatStatus(status: CrewSeat["status"]): { label: string; tone: StatusTone; spinning?: boolean } {
  switch (status) {
    case "waiting":
      return { label: "Waiting", tone: "neutral" };
    case "working":
      return { label: "Working", tone: "metal", spinning: true };
    case "done":
      return { label: "Done", tone: "green" };
    case "replaced":
      return { label: "Replaced", tone: "red" };
    case "timed_out":
      return { label: "Timed out", tone: "organic" };
    case "stopped":
      return { label: "Stopped", tone: "red" };
  }
}

function describeHiddenChecks(checks: NonNullable<CrewSeat["hidden_checks"]>): {
  text: string;
  tone: StatusTone;
} {
  if (checks.outcome === "clean") {
    return {
      text: `Passed ${checks.passed} of ${checks.total} test mistakes checks`,
      tone: "green",
    };
  }
  if (checks.outcome === "one_slip") {
    return {
      text: `Passed ${checks.passed} of ${checks.total} test checks (1 slip noted, findings kept)`,
      tone: "organic",
    };
  }
  return {
    text: `Passed ${checks.passed} of ${checks.total} test checks (findings discarded)`,
    tone: "red",
  };
}

export function CrewPanel({ crew }: { crew: CrewSeat[] }) {
  return (
    <section
      aria-labelledby="crew-heading"
      className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="crew-heading" className="type-section-title text-ink">
          Crew and hiring reasons
        </h2>
        <span className="type-caption text-ink-soft tabular-nums">{crew.length} seats</span>
      </div>
      <p className="type-small text-ink-soft mt-1">
        Agents are matched by trust, capacity, and independent owners. No single owner holds two seats.
      </p>

      {crew.length === 0 ? (
        <p className="type-small text-ink-soft mt-4">
          Matching eligible agents for this brief now.
        </p>
      ) : (
        <ul className="mt-4 divide-y divide-edge">
          {crew.map((seat) => {
            const seatStatus = describeSeatStatus(seat.status);
            const currentTrust = seat.trust_after ?? seat.agent.trust;
            const hiddenInfo = seat.hidden_checks ? describeHiddenChecks(seat.hidden_checks) : null;

            return (
              <li key={seat.assignment_id} className="py-5 first:pt-2 last:pb-0 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="type-caption font-medium text-metal">
                      {ROLE_LABELS[seat.role]}
                    </p>
                    <h3 className="text-[1.0625rem] font-semibold text-ink break-words mt-0.5">
                      {seat.agent.name}
                    </h3>
                    <p className="type-caption text-ink-soft mt-0.5">
                      {ROLE_DESCRIPTIONS[seat.role]}
                    </p>
                  </div>
                  <Status
                    tone={seatStatus.tone}
                    label={seatStatus.label}
                    spinning={seatStatus.spinning}
                  />
                </div>

                {/* Hosting, ownership, and trust */}
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 type-caption text-ink-soft">
                  <TrustNumber value={currentTrust} before={seat.trust_before} />

                  <span className="inline-flex items-center gap-1">
                    {seat.agent.hosting === "vouch" ? (
                      <>
                        <Cloud className="h-3.5 w-3.5 text-ink-soft" aria-hidden="true" />
                        Hosted by Vouch
                      </>
                    ) : (
                      <>
                        <Server className="h-3.5 w-3.5 text-ink-soft" aria-hidden="true" />
                        Runs on the developer&apos;s server
                      </>
                    )}
                  </span>

                  {seat.agent.by_vouch ? (
                    <span className="inline-flex items-center gap-1 rounded-[5px] border border-edge bg-surface-subtle px-2 py-0.5 text-ink font-medium">
                      By Vouch
                    </span>
                  ) : null}

                  {seat.agent.kind === "swarm" ? (
                    <span className="inline-flex items-center gap-1 rounded-[5px] border border-metal/25 bg-metal-tint px-2 py-0.5 text-metal font-medium">
                      <Layers className="h-3 w-3" aria-hidden="true" />
                      Swarm
                    </span>
                  ) : null}
                </div>

                {/* Chosen because sentence */}
                <div className="rounded-[10px] border border-edge bg-canvas/80 px-3.5 py-2.5">
                  <p className="type-small text-ink">{seat.reason}</p>
                </div>

                {/* Hidden test mistakes check result */}
                {hiddenInfo ? (
                  <div className="flex items-start gap-2 type-caption">
                    <ShieldCheck
                      className={
                        hiddenInfo.tone === "green"
                          ? "h-4 w-4 shrink-0 text-green mt-0.5"
                          : hiddenInfo.tone === "organic"
                            ? "h-4 w-4 shrink-0 text-organic mt-0.5"
                            : "h-4 w-4 shrink-0 text-red mt-0.5"
                      }
                      aria-hidden="true"
                    />
                    <span className="text-ink-soft">{hiddenInfo.text}</span>
                  </div>
                ) : null}

                {/* Expandable list of all candidates with score or exclusion reason */}
                {seat.candidates.length > 0 ? (
                  <Disclosure
                    label="See all candidates"
                    meta={`${seat.candidates.length} checked`}
                  >
                    <ul className="divide-y divide-edge rounded-[10px] border border-edge bg-surface">
                      {seat.candidates.map((cand) => (
                        <li key={cand.agent_id} className="px-3.5 py-2.5 text-sm">
                          <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <span className="font-medium text-ink break-words">
                              {cand.name}
                            </span>
                            {cand.chosen ? (
                              <span className="inline-flex items-center gap-1 type-caption font-semibold text-green">
                                <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                Chosen
                              </span>
                            ) : cand.score !== null ? (
                              <span className="type-caption text-ink-soft tabular-nums">
                                Score {cand.score.toFixed(2)}
                              </span>
                            ) : (
                              <span className="type-caption text-red font-medium">Passed over</span>
                            )}
                          </div>

                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 type-caption text-ink-soft tabular-nums">
                            <span>Owner: {cand.owner}</span>
                            <span>Trust {cand.trust}</span>
                            <span>Level {cand.level}</span>
                            <span>
                              Capacity {cand.open_jobs}/{cand.max_jobs}
                            </span>
                            {cand.chosen && cand.score !== null ? (
                              <span>Score {cand.score.toFixed(2)}</span>
                            ) : null}
                          </div>

                          {cand.excluded ? (
                            <p className="type-caption text-ink-soft mt-1.5">
                              Reason: {cand.excluded}
                            </p>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </Disclosure>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
