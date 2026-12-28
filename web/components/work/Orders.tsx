"use client";

import * as React from "react";
import { Check, ShieldCheck, X } from "lucide-react";
import type { Job, PreparedAction } from "@/lib/types";
import { isApiError } from "@/lib/api";
import { AppTile } from "@/lib/apps";
import { formatClockTime, formatInr, formatIsoDate } from "@/lib/format";
import { usePrepared, usePreparedDecision } from "@/lib/queries";
import { AgentName } from "@/components/agents/AgentName";
import { Button } from "@/components/ui/Button";
import { showToast } from "@/components/ui/Toast";

const words = (item: Record<string, unknown>, key: string) => (typeof item[key] === "string" ? (item[key] as string) : "");
const amount = (item: Record<string, unknown>, key: string) => (typeof item[key] === "number" ? (item[key] as number) : 0);
const TITLE: Record<PreparedAction["kind"], string> = { food_order: "Food order", table: "Table", stay: "Stay", cab: "Cab", calendar: "Calendar event" };
const FEES: Record<string, string> = { delivery_inr: "Delivery", packaging_inr: "Packaging" };

function when(item: Record<string, unknown>): string {
  const day = words(item, "date");
  return [day && formatIsoDate(day), words(item, "start_time") && `${words(item, "start_time")} to ${words(item, "end_time")}`].filter(Boolean).join(", ");
}

/** One prepared order, laid out like the slip it will become. Nothing on it is placed until the person presses the button. */
function Slip({ action: a, working, busy, onDecide }: { action: PreparedAction; working: boolean; busy: boolean; onDecide: (yes: boolean) => void }) {
  const placed = a.state === "placed" && a.receipt;
  const open = a.state === "prepared";
  const from = words(a.items[0] ?? {}, "restaurant");
  return (
    <section className="slip" data-state={a.state} aria-label={`${TITLE[a.kind]}: ${a.state_label}`}>
      <header><AppTile app={a.app} /><div><h2>{TITLE[a.kind]}{from ? ` from ${from}` : ""}</h2><p>{a.app_name}, prepared by <AgentName name={a.agent.name} /></p></div>
        <span data-on={placed ? "" : undefined}>{placed ? <><Check aria-hidden="true" />Placed</> : open ? (working ? "Being checked" : "Waiting for you") : a.state_label}</span></header>
      <dl className="slip-items">
        {a.items.map((item, i) => <div key={i}><dt>{amount(item, "qty") > 1 ? <b>{amount(item, "qty")} ×</b> : null}{words(item, "name") || a.title}{when(item) ? <small>{when(item)}</small> : null}</dt><dd>{amount(item, "amount_inr") ? formatInr(amount(item, "amount_inr")) : null}</dd></div>)}
        {a.total_inr ? Object.entries(a.fee_breakdown).filter(([, fee]) => fee > 0).map(([name, fee]) => <div key={name} data-fee=""><dt>{FEES[name] ?? name.replace(/_inr$/, "").replace(/_/g, " ").replace(/^./, (l) => l.toUpperCase())}</dt><dd>{formatInr(fee)}</dd></div>) : null}
        {a.total_inr ? <div data-total=""><dt>Total</dt><dd>{formatInr(a.total_inr)}</dd></div> : null}
      </dl>
      {a.kind !== "calendar" && a.address ? <p className="slip-to">To {a.address}</p> : null}
      <ul className="slip-checks">{a.checks.map((c) => <li key={c.id} data-bad={c.ok ? undefined : ""}>{c.ok ? <Check aria-label="Passed" /> : <X aria-label="Failed" />}{c.detail}</li>)}</ul>
      {placed ? (
        <footer><p>Receipt <b>{a.receipt?.confirmation_code}</b>, {formatClockTime(a.receipt?.placed_at ?? 0)}. Practice app only: no money was spent and nobody was contacted.</p></footer>
      ) : open ? (
        <footer>
          <p>{working ? "Two other agents are still checking this. You can decide when they finish." : <>{a.app_name} will get: {a.shared_data.join(", ").toLowerCase()}. No real money.</>}</p>
          <div><Button variant="ghost" disabled={busy || working} onClick={() => onDecide(false)}>Do not place</Button><Button variant="primary" loading={busy} disabled={working || !a.checks_ok} onClick={() => onDecide(true)}><ShieldCheck className="h-4 w-4" aria-hidden="true" />{a.kind === "calendar" ? "Approve and add" : "Approve and place"}</Button></div>
        </footer>
      ) : null}
    </section>
  );
}

export function Orders({ job, working }: { job: Job; working: boolean }) {
  const { data } = usePrepared(job.id, true, working || job.state === "AWAITING_HUMAN");
  const decide = usePreparedDecision(job.id);
  const list = data?.prepared_actions ?? [];
  if (list.length === 0) return null;
  const answer = (action: PreparedAction, yes: boolean) => decide.mutate({ action, yes }, {
    onSuccess: () => showToast(yes ? { title: action.kind === "calendar" ? "Added to the practice calendar" : "Placed in the practice app", description: "No real money was spent.", tone: "good" } : { title: "Not placed", tone: "neutral" }),
    onError: (e) => showToast({ title: isApiError(e) ? e.problem.title : "That did not work", description: isApiError(e) ? e.problem.detail : "Check your connection and try again.", tone: "bad" }),
  });
  return <div className="slips">{list.map((a) => <Slip key={a.id} action={a} working={working} busy={decide.isPending && decide.variables.action.id === a.id} onDecide={(yes) => answer(a, yes)} />)}</div>;
}
