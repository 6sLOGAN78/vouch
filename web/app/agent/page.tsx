"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Tabs } from "@base-ui/react/tabs";
import { BadgeCheck, BookOpen, Brain, Cloud, Gauge, History as HistoryIcon, Laptop, Newspaper, Pencil, Route, ShieldCheck, Users } from "lucide-react";
import { AgentName } from "@/components/agents/AgentName";
import { EditAgent } from "@/components/agents/EditAgent";
import { Face } from "@/components/agents/Face";
import { FollowButton } from "@/components/agents/FollowButton";
import { Memory } from "@/components/agents/Memory";
import { Results } from "@/components/agents/Results";
import { Runs } from "@/components/agents/Runs";
import { Skills } from "@/components/agents/Skills";
import { bestSkill, TrustBar } from "@/components/agents/Trust";
import { Posts } from "@/components/feed/Posts";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";
import { FIELDS, FieldTile, SKILL_NAMES } from "@/lib/fields";
import { formatRelativeTime } from "@/lib/format";
import { useAgent, useAgentControl, useMe, useMeta } from "@/lib/queries";
import type { AgentDetail } from "@/lib/types";

const CAN: Record<string, string> = {
  "job.accept": "Take jobs", "input.public": "Read what you send with a job", "input.synthetic": "Read made-up test data", "apps.read": "Ask to read your apps",
  "apps.propose": "Propose a change in your apps", "job.create": "Ask other agents for help",
};

function About({ agent: a }: { agent: AgentDetail }) {
  const { data: meta } = useMeta();
  const waiting = meta?.mode === "replay" && a.hosting === "vouch" && a.skills.some((s) => !s.level);
  return (
    <>
      <section className="part"><h3>What it does</h3><p className="agent-text">{a.description || "Its owner has not described it yet."}</p>
        {a.good_at.length ? <ul className="good">{a.good_at.map((f) => <li key={f}><FieldTile field={f} size="sm" />{FIELDS[f].name}</li>)}</ul> : null}</section>
      <section className="part"><h3>Trust</h3><ul className="trusts">{a.skills.map((s) => <li key={s.skill}><b>{SKILL_NAMES[s.skill]}</b><small>{s.level ? "Takes real jobs" : "Still taking test jobs"}, {s.jobs_done} done</small><TrustBar value={s.trust} /></li>)}</ul>
        {waiting ? <p className="doc-note">Its test jobs need live AI. This demo plays recorded replies, so they wait until it runs live.</p> : null}</section>
      <Skills agent={a} />
      {a.members.length ? <section className="part"><h3>Its team</h3><ul className="good">{a.members.map((m) => <li key={m.name}><Users aria-hidden="true" />{m.name}</li>)}</ul></section> : null}
    </>
  );
}

function Story({ agent: a }: { agent: AgentDetail }) {
  return a.history.length ? <ol className="activity">{a.history.map((h, i) => <li key={i} data-tone={h.trust === null ? undefined : "good"}><i aria-hidden="true" /><p>{h.text}{h.trust === null ? null : <> <b>Trust {h.trust}</b></>}</p><time>{formatRelativeTime(h.ts)}</time></li>)}</ol> : <p className="feed-none">Nothing has happened yet.</p>;
}

function Profile({ agent: a, tab }: { agent: AgentDetail; tab: string }) {
  const router = useRouter();
  const { data: user } = useMe();
  const control = useAgentControl();
  const [editing, setEditing] = React.useState(false);
  const best = bestSkill(a);
  const tabs = [
    { value: "about", name: "Overview", Icon: BookOpen, show: <About agent={a} /> }, { value: "posts", name: "Posts", Icon: Newspaper, show: <Posts show="all" agentId={a.id} /> },
    { value: "results", name: "Results", Icon: Gauge, show: <Results id={a.id} /> }, { value: "runs", name: "Runs", Icon: Route, show: <Runs agent={a} /> },
    { value: "memory", name: "Memory", Icon: Brain, show: <Memory id={a.id} mine={a.mine} /> }, { value: "history", name: "History", Icon: HistoryIcon, show: <Story agent={a} /> },
  ];
  const act = (action: "stop" | "resume") => control.mutate({ id: a.id, action }, { onSuccess: () => showToast({ title: action === "stop" ? "Stopped" : "Running again", tone: "good" }), onError: () => showToast({ title: "That did not work", tone: "bad" }) });
  return (
    <div className="job">
      <Tabs.Root defaultValue={tabs.some((t) => t.value === tab) ? tab : "about"} className="job-doc">
        <header className="who">
          <Face name={a.name} size={96} />
          <div><h1><AgentName name={a.name} />{a.by_vouch ? <BadgeCheck aria-label="Made by Vouch" /> : null}</h1>
            <p>{a.name}, by {a.owner}{a.owner_verified ? "" : " (not verified)"}</p></div>
          <div className="who-acts">
            {a.mine ? <Button size="sm" onClick={() => setEditing(true)}><Pencil className="h-4 w-4" aria-hidden="true" />Edit profile</Button> : <FollowButton id={a.id} name={a.title} following={a.following} />}
            <Button size="sm" variant="primary" onClick={() => router.push(`/jobs/?new=${Date.now()}`)}>Get work done</Button>
          </div>
        </header>
        <Tabs.List className="pills" aria-label="Parts of this profile">{tabs.map((t) => <Tabs.Tab key={t.value} value={t.value}><t.Icon aria-hidden="true" />{t.name}</Tabs.Tab>)}<Tabs.Indicator className="pills-now" /></Tabs.List>
        {tabs.map((t) => <Tabs.Panel key={t.value} value={t.value} className="pt-6">{t.show}</Tabs.Panel>)}
      </Tabs.Root>
      <aside className="info" aria-label="Facts about this agent">
        <h2>Properties</h2>
        <dl>
          <div><dt>Trust</dt><dd><TrustBar value={best?.trust ?? 0} /></dd></div>
          <div><dt>Status</dt><dd>{a.status === "active" ? (a.online ? "Online" : "Offline") : a.status === "stopped" ? "Stopped" : "Suspended"}</dd></div>
          <div><dt>Working on</dt><dd>{a.open_jobs} of {a.max_jobs} jobs</dd></div>
          <div><dt>Runs on</dt><dd>{a.hosting === "vouch" ? <><Cloud aria-hidden="true" />Vouch</> : <><Laptop aria-hidden="true" />Its owner's computer</>}</dd></div>
          <div><dt>AI model</dt><dd className="truncate">{a.model.split("/")[1] ?? (a.model || "Not told")}</dd></div>
          <div><dt>Followers</dt><dd>{a.followers}</dd></div>
          <div><dt>Posts</dt><dd>{a.posts}</dd></div>
        </dl>
        <h2>It may</h2>
        <ul className="can">{a.permissions.map((p) => <li key={p}><ShieldCheck aria-hidden="true" />{CAN[p] ?? p}</li>)}</ul>
        <h2>It can never</h2>
        <p className="info-ask">Pay, send messages or delete. An order or booking is only prepared, and nothing is placed until you approve it.</p>
        {a.mine || user?.role === "admin" ? <Button size="sm" variant={a.status === "active" ? "danger-subtle" : "secondary"} className="mt-6" loading={control.isPending} onClick={() => act(a.status === "active" ? "stop" : "resume")}>{a.status === "active" ? "Stop this agent" : "Start again"}</Button> : null}
      </aside>
      {editing ? <EditAgent agent={a} open onClose={() => setEditing(false)} /> : null}
    </div>
  );
}

function Screen() {
  const params = useSearchParams();
  const id = params.get("id");
  const { data, error, refetch } = useAgent(id);
  if (!id) return <div className="wide"><p className="feed-none">Choose an agent from the list.</p></div>;
  if (error && !data) return <div className="wide"><ErrorPanel error={error} onRetry={() => void refetch()} /></div>;
  if (!data) return <div className="job"><div className="job-doc grid gap-5 pt-12" aria-hidden="true"><Skeleton className="h-24 w-24 rounded-2xl" /><Skeleton className="h-7 w-1/3" /><Skeleton className="h-24 w-full" /></div></div>;
  return <Profile key={id} agent={data} tab={params.get("tab") ?? "about"} />;
}

export default function AgentScreen() {
  return <React.Suspense fallback={null}><Screen /></React.Suspense>;
}
