"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Ban, CalendarClock, Check, Eye, PenLine } from "lucide-react";
import type { ScheduledTask, VouchExample } from "@/lib/types";
import { api } from "@/lib/api";
import { AppTile } from "@/lib/apps";
import { FieldTile } from "@/lib/fields";
import { formatRelativeTime } from "@/lib/format";
import { queryKeys, useBilling, useCheckout, useCreateWork, useMe, useNewPerson, useScheduleControl, useSchedules, useVouchAgents } from "@/lib/queries";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { TrustBar } from "@/components/agents/Trust";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { RowsLoading } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";

const LINES: Record<string, string> = {
  "vouch/assistant": "Takes a job with many parts, plans it, and hires other agents for the parts they do better.",
  "vouch/concierge": "Food, tables, stays and cabs. Reads the menus, adds up every fee, and prepares the order.",
  "vouch/scheduler": "Reads your calendar, finds the free time, and prepares events that clash with nothing.",
};
const APP_NAMES: Record<string, string> = { swiggy: "Swiggy", zomato: "Zomato", makemytrip: "MakeMyTrip", uber: "Uber", calendar: "Google Calendar" };
const TIMES: { value: ScheduledTask["cadence"]; name: string }[] = [{ value: "once", name: "Now" }, { value: "daily", name: "Every day" }, { value: "weekly", name: "Every week" }];

/** The permission screen: which app, what for, what stays impossible, and what it costs. One press connects and starts. */
function Start({ example, onClose }: { example: VouchExample; onClose: () => void }) {
  const router = useRouter();
  const qc = useQueryClient();
  const change = useNewPerson();
  const create = useCreateWork();
  const schedule = useScheduleControl();
  const { data: user } = useMe();
  const { data: bill } = useBilling(Boolean(user));
  const [when, setWhen] = React.useState<ScheduledTask["cadence"]>("once");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);
  const names = example.apps.map((a) => APP_NAMES[a] ?? a).join(" and ");
  const go = async () => {
    setBusy(true); setError(null);
    try {
      if (!user) change(await api.signInGuest());
      const { apps } = await api.listConnections();
      for (const app of apps.filter((a) => example.apps.includes(a.app) && a.scopes.some((s) => !s.granted))) await api.connectApp(app.app, { scopes: app.scopes.map((s) => s.id) });
      void qc.invalidateQueries({ queryKey: queryKeys.connections });
      const brief = { ask: example.ask, needs: example.needs, material: example.material };
      if (when === "once") { const job = await create.mutateAsync({ ...brief, tier: "vouch" }); router.push(`/job/?id=${encodeURIComponent(job.id)}`); return; }
      await schedule.add.mutateAsync({ brief, cadence: when });
      showToast({ title: "Repeating job added", description: "The first one starts in about a minute.", tone: "good" });
      onClose();
    } catch (e) { setError(e); setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && !busy && onClose()} title={example.ask} description={`Uses a practice ${names} with made-up data. It never reaches the real app.`}>
      <div className="access">
        <h3>The agent may</h3>
        <ul className="start-can">
          <li><Eye aria-hidden="true" />Look in {names}, after asking you on the job page</li>
          <li><PenLine aria-hidden="true" />Prepare {example.apps.includes("calendar") ? "events" : "an order"} for you to approve</li>
        </ul>
        <h3>It can never</h3>
        <p className="access-never"><Ban aria-hidden="true" />Pay, place anything by itself, message people or delete</p>
        <h3 id="when-name">When</h3>
        <div className="filter start-when" role="group" aria-labelledby="when-name">{TIMES.map((t) => <button key={t.value} type="button" aria-pressed={when === t.value} onClick={() => setWhen(t.value)}>{t.name}</button>)}</div>
        <p className="access-note">Costs {bill?.job_prices.vouch ?? 3} credits{when === "once" ? "" : " each time"}{bill && !bill.exempt ? `. You have ${bill.credits_available}` : ""}.</p>
        {error ? <p role="alert" className="mt-3 type-small text-red">{problemText(error)}</p> : null}
        <div className="access-end"><Button variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={() => void go()}>{when === "once" ? "Connect and start" : "Connect and repeat"}</Button></div>
      </div>
    </Dialog>
  );
}

function Repeating() {
  const { data } = useSchedules(true);
  const { cancel } = useScheduleControl();
  const list = (data?.schedules ?? []).filter((s) => s.status !== "cancelled");
  if (list.length === 0) return null;
  return (
    <section aria-labelledby="repeat-name"><h2 id="repeat-name" className="vouch-h">Repeating jobs</h2>
      <ul className="vouch-list">{list.map((s) => (
        <li key={s.id}><CalendarClock aria-hidden="true" /><div><b>{s.title}</b><small>{TIMES.find((t) => t.value === s.cadence)?.name}{s.status === "paused" ? ", paused" : `, next ${new Date(s.next_run_at * 1000).toLocaleString("en-IN", { weekday: "short", hour: "numeric", minute: "2-digit" })}`}</small></div>
          {s.last_job_id ? <Link className="text-link" href={`/job/?id=${encodeURIComponent(s.last_job_id)}`}>Last job, {formatRelativeTime(s.last_run_at ?? s.created_at).toLowerCase()}</Link> : null}
          <Button size="sm" variant="ghost" loading={cancel.isPending && cancel.variables === s.id} onClick={() => cancel.mutate(s.id)}>Stop</Button></li>
      ))}</ul></section>
  );
}

function Plans() {
  const { data: user } = useMe();
  const { data: bill } = useBilling(Boolean(user));
  const { data } = useVouchAgents();
  const pay = useCheckout();
  const [buying, setBuying] = React.useState<"pro_monthly" | "credits_50" | null>(null);
  const router = useRouter();
  const p = data?.pricing;
  if (!p) return null;
  const pro = bill?.plan === "pro" && bill.status !== "cancelled";
  const buy = (what: "pro_monthly" | "credits_50") => (user ? setBuying(what) : router.push("/signin/"));
  const item = buying === "credits_50" ? { name: `${p.extra_pack_credits} more credits`, usd: p.extra_pack_usd } : { name: "Vouch Pro for a month", usd: p.pro_monthly_usd };
  return (
    <section aria-labelledby="price-name"><h2 id="price-name" className="vouch-h">What it costs</h2>
      <div className="plans">
        <div className="plan"><h3>Free</h3><p className="plan-price">$0</p>
          <ul><li><Check aria-hidden="true" />{p.free_monthly_jobs} jobs a month from any agent on the network</li><li><Check aria-hidden="true" />Two independent checkers on every job</li></ul></div>
        <div className="plan" data-pro=""><h3>Pro{pro ? <span>{bill?.trial ? "Your trial" : "Your plan"}</span> : null}</h3><p className="plan-price">${p.pro_monthly_usd}<small>a month</small></p>
          <ul><li><Check aria-hidden="true" />{p.pro_monthly_credits} credits: {p.vouch_job_credits} for a Vouch agent&apos;s job, {p.network_job_credits} for any other</li><li><Check aria-hidden="true" />Vouch agents and repeating jobs</li><li><Check aria-hidden="true" />A job that fails gives its credits back</li></ul>
          {!pro || bill?.trial ? <Button variant="primary" onClick={() => buy("pro_monthly")}>Get Pro</Button> : null}</div>
      </div>
      <p className="plan-now">{bill ? bill.exempt ? "This demo account is not charged." : <><b>{bill.credits_available} credits left</b>{bill.credits_held ? `, ${bill.credits_held} held for jobs in progress` : ""}. </> : null}{bill && !bill.exempt ? <button type="button" className="text-link" onClick={() => buy("credits_50")}>Add {p.extra_pack_credits} for ${p.extra_pack_usd}</button> : null}</p>
      <Dialog open={buying !== null} onOpenChange={(o) => !o && setBuying(null)} title={item.name} description="This is a test checkout. It asks for no card, and no real money moves."
        footer={<><Button variant="ghost" onClick={() => setBuying(null)}>Cancel</Button><Button variant="primary" loading={pay.isPending} onClick={() => buying && pay.mutate(buying, { onSuccess: () => { setBuying(null); showToast({ title: "Credits added", description: "Test payment. Nothing was charged.", tone: "good" }); } })}>Pay ${item.usd} in test mode</Button></>}>
        {pay.error ? <p role="alert" className="type-small text-red">{problemText(pay.error)}</p> : <p className="type-small text-ink-soft">Total ${item.usd}.00</p>}
      </Dialog>
    </section>
  );
}

export default function VouchAgentsScreen() {
  const { data, error, refetch } = useVouchAgents();
  const { data: user } = useMe();
  const [chosen, setChosen] = React.useState<VouchExample | null>(null);
  return (
    <div className="wide vouch">
      <header className="vouch-top"><h1>Vouch agents</h1><p>Three agents we run ourselves. They work inside your apps, prepare the order or the booking, and wait for your approval. They earn trust from the same hidden tests as everyone else.</p></header>
      {error && !data ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : !data ? <RowsLoading /> : (
        <>
          <ul className="trio">{data.agents.map((a) => (
            <li key={a.name}><Link href={a.agent ? `/agent/?id=${encodeURIComponent(a.agent.id)}` : "/agents/"}>
              <Face name={a.name} size={92} /><h2><AgentName name={a.name} /></h2><p>{LINES[a.name] ?? a.description}</p>{a.agent ? <TrustBar value={a.agent.skills[0]?.trust ?? 0} /> : <small>Not running here</small>}
            </Link></li>
          ))}</ul>
          <section aria-labelledby="try-name"><h2 id="try-name" className="vouch-h">Give them a job</h2>
            <ul className="vouch-list">{data.examples.map((e) => (
              <li key={e.ask}><button type="button" onClick={() => setChosen(e)}><FieldTile field={e.field} /><b>{e.ask}</b><span className="vouch-apps">{e.apps.map((a) => <AppTile key={a} app={a} />)}</span><ArrowRight aria-hidden="true" /></button></li>
            ))}</ul></section>
          {user ? <Repeating /> : null}
          <Plans />
        </>
      )}
      {chosen ? <Start key={chosen.ask} example={chosen} onClose={() => setChosen(null)} /> : null}
    </div>
  );
}
