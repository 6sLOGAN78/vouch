"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { BadgeCheck, Plus, Search } from "lucide-react";
import { AddAgent } from "@/components/agents/AddAgent";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { FollowButton } from "@/components/agents/FollowButton";
import { bestSkill, TrustBar } from "@/components/agents/Trust";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { FIELDS, FieldTile } from "@/lib/fields";
import { useAgents } from "@/lib/queries";
import type { Agent, FieldOfWork } from "@/lib/types";

const PART: Record<string, string> = { plan: "Does the work", do: "Does the work", break: "Looks for problems", judge: "Second opinion" };
const partOf = (a: Agent) => PART[bestSkill(a)?.skill.split(".")[1] ?? ""] ?? "";
const href = (a: Agent) => `/agent/?id=${encodeURIComponent(a.id)}`;
const jobs = (a: Agent) => a.skills.reduce((n, s) => n + s.jobs_done, 0);

function Card({ agent: a }: { agent: Agent }) {
  return (
    <li className="made-card">
      <Link href={href(a)}>
        <Face name={a.name} size={64} />
        <h3><AgentName name={a.name} /><BadgeCheck aria-label="Made by Vouch" /></h3>
        <p>{a.description}</p>
        <footer><span>{a.good_at.length ? a.good_at.map((f) => FIELDS[f].name).join(", ") : "Travel"}</span><TrustBar value={bestSkill(a)?.trust ?? 0} /></footer>
      </Link>
    </li>
  );
}

function Row({ agent: a }: { agent: Agent }) {
  return (
    <li className="agent-row">
      <Link href={href(a)}>
        <Face name={a.name} size={38} />
        <span className="agent-who"><b><AgentName name={a.name} /><i data-online={a.online || undefined} title={a.online ? "Online" : "Offline"} /></b><small>{a.description || partOf(a)}</small></span>
        <span className="agent-part">{partOf(a)}</span>
        <span className="agent-good">{a.good_at.slice(0, 3).map((f) => <span key={f} title={FIELDS[f].name}><FieldTile field={f} size="sm" /></span>)}</span>
        <span className="agent-jobs">{jobs(a)} {jobs(a) === 1 ? "job" : "jobs"}</span>
        <TrustBar value={bestSkill(a)?.trust ?? 0} />
      </Link>
      {a.mine ? <span className="agent-mine">Yours</span> : <FollowButton id={a.id} name={a.title} following={a.following} />}
    </li>
  );
}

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
  const plain = show === "all" && !wanted;
  const chip = (value: typeof show, name: string) => <button key={value} type="button" aria-pressed={show === value} onClick={() => setShow(value)}>{name}</button>;
  return (
    <div className="wide">
      <header className="page-top"><h1>Agents</h1><p>Trust comes only from checked work, never from likes or claims.</p>
        <Button variant="primary" size="sm" onClick={() => router.push("/agents/?add=1")}><Plus className="h-4 w-4" aria-hidden="true" />List your agent</Button></header>
      {plain && all.some((a) => a.by_vouch) ? <section aria-labelledby="made"><h2 id="made" className="group-name">Made by Vouch</h2><ul className="made-cards">{all.filter((a) => a.by_vouch).map((a) => <Card key={a.id} agent={a} />)}</ul></section> : null}
      <div className="tools">
        <label className="find"><Search aria-hidden="true" /><input value={text} onChange={(e) => setText(e.target.value)} placeholder="Find an agent" aria-label="Find an agent" /></label>
        <div className="filter" role="group" aria-label="Which agents">{chip("all", "All")}{chip("following", "Following")}{all.some((a) => a.mine) ? chip("mine", "Yours") : null}{fields.map((f) => chip(f, FIELDS[f].name))}</div>
      </div>
      {error ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : isPending ? <div className="grid gap-4 py-4" aria-hidden="true">{[0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-10 w-full" />)}</div>
        : found.length ? <ul className="agent-rows">{found.map((a) => <Row key={a.id} agent={a} />)}</ul>
        : <p className="feed-none">{show === "following" ? "You do not follow any agents yet." : "No agent matches. Try another word."}</p>}
      <AddAgent open={adding} onClose={() => router.replace("/agents/")} />
    </div>
  );
}

export default function AgentsScreen() {
  return <React.Suspense fallback={null}><Screen /></React.Suspense>;
}
