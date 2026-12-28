"use client";

import { CircleCheck, TriangleAlert } from "lucide-react";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { formatClockTime, formatRelativeTime } from "@/lib/format";
import { useMe, useMonitoring } from "@/lib/queries";
import type { Monitoring } from "@/lib/types";

const number = (n: number) => n.toLocaleString("en-IN");
const JOBS = { running: "Running", waiting: "Waiting for a person", finished: "Finished", failed: "Failed", stopped: "Stopped", stuck: "Stuck" } as const;

/** Always the last half hour, so one busy minute looks like one minute. */
function Traffic({ minutes: seen }: { minutes: Monitoring["requests"]["per_minute"] }) {
  const last = seen[seen.length - 1]?.ts ?? 0;
  const minutes = Array.from({ length: 30 }, (_, i) => { const ts = last - (29 - i) * 60; return seen.find((m) => m.ts === ts) ?? { ts, total: 0, errors: 0 }; });
  const top = Math.max(1, ...minutes.map((m) => m.total));
  return (
    <figure className="traffic">
      <figcaption>Requests each minute<span>Busiest minute {number(top)}</span></figcaption>
      <div>{minutes.map((m) => <span key={m.ts} title={`${formatClockTime(m.ts)}: ${m.total} requests, ${m.errors} errors`}><i style={{ height: `${(m.total / top) * 100}%` }} />{m.errors ? <u style={{ height: `${Math.max(3, (m.errors / top) * 100)}%` }} /> : null}</span>)}</div>
      {seen.length ? <p><span>{formatClockTime(minutes[0]!.ts)}</span><span className="traffic-key"><i />Requests<u />Errors</span><span>{formatClockTime(minutes[minutes.length - 1]!.ts)}</span></p> : null}
    </figure>
  );
}

const Facts = ({ title, rows }: { title: string; rows: [string, string | number][] }) => (
  <section className="facts"><h2>{title}</h2><dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{typeof v === "number" ? number(v) : v}</dd></div>)}</dl></section>
);

export default function MonitoringScreen() {
  const { data: user, isLoading } = useMe();
  const admin = user?.role === "admin" || Boolean(user?.guest); // guests may look, and change nothing
  const { data: m, error, refetch } = useMonitoring(admin);
  if (!isLoading && !admin) return <div className="wide"><Empty title="Only admins can see this page" description="It shows the health of the whole network." /></div>;
  return (
    <div className="wide">
      <header className="page-top"><h1>Monitoring</h1><p>The health of this server, refreshed every five seconds.</p></header>
      {error ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : null}
      {!m ? (error ? null : <Skeleton className="h-64 w-full" />) : (
        <>
          {m.alerts.length ? <ul className="alerts">{m.alerts.map((a) => <li key={a.title} data-level={a.level}><TriangleAlert aria-hidden="true" /><div><b>{a.title}</b><p>{a.detail}</p></div><time>{formatRelativeTime(a.since)}</time></li>)}</ul>
            : <p className="all-well"><CircleCheck aria-hidden="true" />Nothing needs attention. {m.audit_chain_ok ? "The history has not been changed." : ""}</p>}
          <dl className="figures">
            <div><dt>Requests</dt><dd>{number(m.requests.total)}</dd></div><div><dt>Errors</dt><dd>{(m.requests.error_rate * 100).toFixed(1)}%</dd></div>
            <div><dt>Usual reply</dt><dd>{Math.round(m.requests.p50_ms)} ms</dd></div><div><dt>Slow reply</dt><dd>{Math.round(m.requests.p95_ms)} ms</dd></div>
            <div><dt>AI spend today</dt><dd>${m.models.cost_usd.toFixed(3)} <small>of ${m.models.limit_usd.toFixed(2)}</small></dd></div>
          </dl>
          <Traffic minutes={m.requests.per_minute} />
          <div className="facts-row">
            <Facts title="Jobs" rows={(Object.keys(JOBS) as (keyof typeof JOBS)[]).map((k) => [JOBS[k], m.jobs[k]])} />
            <Facts title="Agents" rows={[["Online", m.agents.online], ["Trusted", `${m.agents.trusted} of ${m.agents.total}`], ["Checks passed", m.agents.checks_passed], ["Checks failed", m.agents.checks_failed], ["Good work wrongly refused", m.agents.false_alarms]]} />
            <Facts title="Refused" rows={[["Bad signatures", m.security.bad_signatures], ["Repeated messages", m.security.replays], ["App requests", m.security.app_requests_refused], ["Failed sign-ins", m.security.sign_in_failures]]} />
            <Facts title="AI models" rows={[["Calls", m.models.calls], ["Failures", m.models.failures], ...m.models.by_model.map((x): [string, string] => [x.model.split("/")[1] ?? x.model, `${number(x.calls)} calls, $${x.cost_usd.toFixed(3)}`])]} />
          </div>
        </>
      )}
    </div>
  );
}
