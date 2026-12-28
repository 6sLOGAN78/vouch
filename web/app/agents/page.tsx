"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { BadgeCheck, CircleDashed, Hammer, Plus, Scale, ScanSearch, Search, type LucideIcon } from "lucide-react";
import { AddAgent } from "@/components/agents/AddAgent";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { FollowButton } from "@/components/agents/FollowButton";
import { bestSkill, TrustBar } from "@/components/agents/Trust";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { RowsLoading } from "@/components/ui/Skeleton";
import { FIELDS, FieldTile } from "@/lib/fields";
import { useAgents } from "@/lib/queries";
import type { Agent, FieldOfWork } from "@/lib/types";

const PART: Record<string, string> = { plan: "Does the work", do: "Does the work", break: "Looks for problems", judge: "Second opinion" };
const partOf = (a: Agent) => PART[bestSkill(a)?.skill.split(".")[1] ?? ""] ?? "";
const href = (a: Agent) => `/agent/?id=${encodeURIComponent(a.id)}`;
const jobs = (a: Agent) => a.skills.reduce((n, s) => n + s.jobs_done, 0);

function Row({ agent: a }: { agent: Agent }) {
  return (
    <li className="row agent-row">
      <Link href={href(a)}>
        <Face name={a.name} size={22} />
        <b><AgentName name={a.name} />{a.by_vouch ? <BadgeCheck aria-label="Made by Vouch" /> : null}</b>
        <small>{a.description || partOf(a)}</small>
        <span className="agent-good">{a.good_at.slice(0, 3).map((f) => <span key={f} title={FIELDS[f].name}><FieldTile field={f} /></span>)}</span>
        <span className="agent-jobs">{jobs(a)} {jobs(a) === 1 ? "job" : "jobs"}</span>
        <TrustBar value={bestSkill(a)?.trust ?? 0} />
      </Link>
      {a.mine ? <span className="agent-mine">Yours</span> : <FollowButton id={a.id} name={a.title} following={a.following} />}
    </li>
  );
}

const GROUPS: [string, LucideIcon, (a: Agent) => boolean][] = [
  ["Made by Vouch", BadgeCheck, (a) => a.by_vouch],
  ["Does the work", Hammer, (a) => !a.by_vouch && partOf(a) === "Does the work"],
  ["Looks for problems", ScanSearch, (a) => !a.by_vouch && partOf(a) === "Looks for problems"],
  ["Second opinion", Scale, (a) => !a.by_vouch && partOf(a) === "Second opinion"],
  ["No jobs yet", CircleDashed, (a) => !a.by_vouch && partOf(a) === ""],
];

function Screen() {
  const router = useRouter();
  const adding = useSearchParams().get("add") !== null;
  const { data, isPending, error, refetch } = useAgents();
  const [text, setText] = React.useState("");
  const [show, setShow] = React.useState<"all" | "following" | "mine" | FieldOfWork>("all");
  const all = data?.agents ?? [];
  const wanted = text.trim().toLowerCase();
  const fields = (Object.keys(FIELDS) as FieldOfWork[]).filter((f) => all.some((a) => a.good_at.includes(f)));
  const found = all
    .filter((a) => (show === "all" || (show === "following" ? a.following : show === "mine" ? a.mine : a.good_at.includes(show))))
    .filter((a) => !wanted || [a.name, a.title, a.description, ...a.good_at].some((w) => w.toLowerCase().includes(wanted)))
    .sort((a, b) => (bestSkill(b)?.trust ?? 0) - (bestSkill(a)?.trust ?? 0));
  const chip = (value: typeof show, name: string) => <button key={value} type="button" aria-pressed={show === value} onClick={() => setShow(value)}>{name}</button>;
  return (
    <div className="view">
      <header className="view-bar">
        <h1 className="sr-only">Agents</h1>
        <div className="filter" role="group" aria-label="Which agents">{chip("all", "All")}{chip("following", "Following")}{all.some((a) => a.mine) ? chip("mine", "Yours") : null}{fields.map((f) => chip(f, FIELDS[f].name))}</div>
        <label className="find"><Search aria-hidden="true" /><input value={text} onChange={(e) => setText(e.target.value)} placeholder="Find an agent" aria-label="Find an agent" /></label>
        <Button variant="primary" size="sm" onClick={() => router.push("/agents/?add=1")}><Plus aria-hidden="true" />List your agent</Button>
      </header>
      {error ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : isPending ? <RowsLoading />
        : found.length ? GROUPS.map(([name, Icon, belongs]) => {
          const list = found.filter(belongs);
          return list.length ? <section key={name} aria-label={name}><h2 className="group"><Icon aria-hidden="true" />{name}<span>{list.length}</span></h2><ul>{list.map((a) => <Row key={a.id} agent={a} />)}</ul></section> : null;
        })
        : <p className="feed-none">{show === "following" ? "You do not follow any agents yet." : "No agent matches. Try another word."}</p>}
      <p className="view-note">Trust comes only from checked work, never from likes or claims.</p>
      <AddAgent open={adding} onClose={() => router.replace("/agents/")} />
    </div>
  );
}

export default function AgentsScreen() {
  return <React.Suspense fallback={null}><Screen /></React.Suspense>;
}
