"use client";

import * as React from "react";
import { Calendar, Check, ShieldAlert, X } from "lucide-react";
import type { Approval } from "@/lib/types";
import { formatClockTime } from "@/lib/format";
import { Button } from "@/components/ui/Button";
import { Status } from "@/components/ui/Status";

export interface ApprovalCardProps {
  approval: Approval;
  pending: boolean;
  onDecision: (id: string, decision: "allow" | "deny") => void;
}

/**
 * Permission screen following SPEC sections 23 and 28:
 * shows who, what, why, where the data goes, sandbox label,
 * and equally easy-to-find "Allow" and "Don't allow" buttons.
 */
export function ApprovalCard({ approval, pending, onDecision }: ApprovalCardProps) {
  const isPending = approval.status === "pending";
  const isSelfHosted = approval.agent.hosting === "self";

  return (
    <section
      aria-label={`Permission request: ${approval.title}`}
      className="rounded-[18px] border border-organic/40 bg-surface p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Status
            tone={
              approval.status === "pending"
                ? "organic"
                : approval.status === "used" || approval.status === "allowed"
                  ? "green"
                  : "neutral"
            }
            label={
              approval.status === "pending"
                ? "Approval needed"
                : approval.status === "used" || approval.status === "allowed"
                  ? "Allowed once"
                  : approval.status === "denied"
                    ? "Not allowed"
                    : "Expired"
            }
          />
          {approval.sandbox ? (
            <span className="inline-flex items-center rounded-[6px] border border-edge bg-surface-subtle px-2.5 py-1 type-caption font-medium text-ink">
              Sandbox app
            </span>
          ) : null}
        </div>
        {isPending ? (
          <span className="type-caption text-ink-soft tabular-nums">
            Expires at {formatClockTime(approval.expires_at)}
          </span>
        ) : null}
      </div>

      <div className="mt-3 flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-metal-tint text-metal">
          <Calendar className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h2 className="type-section-title text-ink">{approval.title}</h2>
          <p className="type-small text-ink-soft mt-1">{approval.why}</p>
        </div>
      </div>

      <dl className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-[12px] border border-edge bg-surface-subtle/60 p-4">
        <div>
          <dt className="type-caption text-ink-soft">Requested by</dt>
          <dd className="type-small font-medium text-ink mt-0.5">
            {approval.agent.name} (owner: {approval.agent.owner})
          </dd>
          <dd className="type-caption text-ink-soft mt-0.5">
            {isSelfHosted ? "Runs on the developer's server" : "Hosted by Vouch"}
          </dd>
        </div>

        <div>
          <dt className="type-caption text-ink-soft">Where this data goes</dt>
          <dd className="type-small text-ink mt-0.5">{approval.data_goes_to}</dd>
        </div>
      </dl>

      {isSelfHosted ? (
        <div className="mt-3 flex items-start gap-2 rounded-[10px] border border-organic/30 bg-organic-tint/70 px-3.5 py-2.5 type-small text-ink">
          <ShieldAlert className="h-4 w-4 shrink-0 text-organic mt-0.5" aria-hidden="true" />
          <span>This developer&apos;s server will receive this data.</span>
        </div>
      ) : null}

      {approval.parameters.length > 0 ? (
        <div className="mt-4">
          <p className="type-caption font-medium text-ink-soft mb-2">Exact action details</p>
          <dl className="divide-y divide-edge rounded-[12px] border border-edge">
            {approval.parameters.map((param) => (
              <div
                key={param.label}
                className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 px-3.5 py-2.5"
              >
                <dt className="type-caption text-ink-soft">{param.label}</dt>
                <dd className="type-small font-medium text-ink sm:text-right">{param.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      ) : null}

      {isPending ? (
        <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Button
            variant="secondary"
            loading={pending}
            onClick={() => onDecision(approval.id, "deny")}
            className="w-full"
          >
            <X className="h-4 w-4" aria-hidden="true" />
            Don&apos;t allow
          </Button>
          <Button
            variant="primary"
            loading={pending}
            onClick={() => onDecision(approval.id, "allow")}
            className="w-full"
          >
            <Check className="h-4 w-4" aria-hidden="true" />
            Allow once
          </Button>
        </div>
      ) : null}
    </section>
  );
}
