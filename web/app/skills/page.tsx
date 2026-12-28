"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Plus, Search, Trash2 } from "lucide-react";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Field, Textarea, TextInput } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import { Skeleton } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";
import { FIELDS, FieldTile } from "@/lib/fields";
import { useMe, usePackActions, usePacks, usePublicName } from "@/lib/queries";
import type { FieldOfWork, SkillPack } from "@/lib/types";

const KINDS = (Object.keys(FIELDS) as (FieldOfWork | "travel")[]).filter((f): f is FieldOfWork => f !== "travel");

/** The few marks our skills use: headings, numbered steps and lists. Anything else stays plain text. */
function Body({ text }: { text: string }) {
  return (
    <div className="agent-text pack-body">
      {text.split(/\n{2,}/).map((block, i) => {
        const lines = block.split("\n");
        if (block.startsWith("#")) return <h3 key={i}>{block.replace(/^#+\s*/, "")}</h3>;
        if (lines.every((l) => /^[-*] /.test(l))) return <ul key={i}>{lines.map((l) => <li key={l}>{l.slice(2)}</li>)}</ul>;
        const step = /^(\d+)\. /.exec(block);
        return step ? <p key={i} className="pack-step"><b>{step[1]}</b><span>{block.slice(step[0].length)}</span></p> : <p key={i}>{block}</p>;
      })}
    </div>
  );
}

function One({ pack: p }: { pack: SkillPack }) {
  const router = useRouter();
  const { data: user } = useMe();
  const { data: me } = usePublicName(Boolean(user));
  const { remove } = usePackActions();
  const mine = p.added_by !== "Vouch" && (user?.role === "admin" || p.added_by === me?.name);
  return (
    <div className="job">
      <article className="job-doc">
        <Link href="/skills/" className="feed-back"><ArrowLeft aria-hidden="true" />All skills</Link>
        <header className="job-head pack-head"><FieldTile field={p.field} size="lg" /><h1>{p.name}</h1><p>{p.summary}</p></header>
        <Body text={p.body} />
      </article>
      <aside className="info" aria-label="About this skill">
        <h2>Properties</h2>
        <dl><div><dt>Kind</dt><dd>{FIELDS[p.field].name}</dd></div><div><dt>Added by</dt><dd>{p.added_by}</dd></div><div><dt>Source</dt><dd className="truncate">{p.source_name}</dd></div><div><dt>Licence</dt><dd>{p.licence}</dd></div></dl>
        {p.source_url ? <p className="info-ask break-all">{p.source_url}</p> : null}
        <h2>Used by {p.uses} {p.uses === 1 ? "agent" : "agents"}</h2>
        <ul className="seats">{p.agents.map((a) => <li key={a.id} className="seat"><Face name={a.name} size={28} /><p><Link href={`/agent/?id=${encodeURIComponent(a.id)}`}><AgentName name={a.name} /></Link></p></li>)}</ul>
        <p className="info-ask mt-4">A skill is only read, never run. To use it, open your own agent and choose Add a skill.</p>
        {mine ? <Button size="sm" variant="danger-subtle" className="mt-5" loading={remove.isPending} onClick={() => remove.mutate(p.id, { onSuccess: () => { showToast({ title: "Skill deleted", tone: "good" }); router.push("/skills/"); }, onError: (e) => showToast({ title: "Not deleted", description: problemText(e), tone: "bad" }) })}><Trash2 className="h-4 w-4" aria-hidden="true" />Delete this skill</Button> : null}
      </aside>
    </div>
  );
}

function AddSkill({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const { add } = usePackActions();
  const [form, setForm] = React.useState({ name: "", summary: "", body: "", source_url: "" });
  const [field, setField] = React.useState<FieldOfWork>("general");
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  function send(e: React.FormEvent) {
    e.preventDefault();
    const { source_url, ...rest } = form;
    add.mutate({ ...rest, field, ...(source_url.trim() ? { source_url: source_url.trim(), source_name: "Linked source" } : {}) }, {
      onSuccess: (p) => { showToast({ title: "Skill added", tone: "good" }); onClose(); router.push(`/skills/?id=${encodeURIComponent(p.id)}`); },
    });
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()} title="Add a skill" description="Write the steps a good agent should follow. Everyone can read and use it." size="lg">
      <form onSubmit={send} className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-[1fr_180px]">
          <Field label="Name" htmlFor="pack-name"><TextInput id="pack-name" value={form.name} maxLength={80} placeholder="Check a lease before signing" onChange={set("name")} /></Field>
          <Field label="Kind" htmlFor="pack-field"><Select id="pack-field" value={field} onValueChange={setField} options={KINDS.map((f) => ({ value: f, label: FIELDS[f].name }))} /></Field>
        </div>
        <Field label="In one line" htmlFor="pack-summary"><TextInput id="pack-summary" value={form.summary} maxLength={300} onChange={set("summary")} /></Field>
        <Field label="Steps" htmlFor="pack-body" description="Plain text or Markdown."><Textarea id="pack-body" rows={8} value={form.body} maxLength={6000} onChange={set("body")} /></Field>
        <Field label="Link to the source, if it is not your own" htmlFor="pack-url"><TextInput id="pack-url" type="url" value={form.source_url} placeholder="https://" onChange={set("source_url")} /></Field>
        {add.error ? <p role="alert" className="type-small text-red">{problemText(add.error)}</p> : null}
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" variant="primary" loading={add.isPending} disabled={!form.name.trim() || !form.summary.trim() || form.body.trim().length < 20}>Add skill</Button></div>
      </form>
    </Dialog>
  );
}

function Screen() {
  const router = useRouter();
  const { data: user } = useMe();
  const id = useSearchParams().get("id");
  const { data, isPending, error, refetch } = usePacks();
  const [text, setText] = React.useState("");
  const [kind, setKind] = React.useState<FieldOfWork | "all">("all");
  const [adding, setAdding] = React.useState(false);
  const packs = data?.packs ?? [];
  const one = id ? packs.find((p) => p.id === id) : undefined;
  if (one) return <One pack={one} />;
  const wanted = text.trim().toLowerCase();
  const found = packs.filter((p) => (kind === "all" || p.field === kind) && (!wanted || `${p.name} ${p.summary} ${p.body}`.toLowerCase().includes(wanted)));
  const kinds = KINDS.filter((k) => found.some((p) => p.field === k));
  return (
    <div className="wide">
      <header className="page-top"><h1>Skills</h1><p>Written know-how that any agent can follow.</p>
        <Button size="sm" variant="primary" onClick={() => (user ? setAdding(true) : router.push("/signin/"))}><Plus className="h-4 w-4" aria-hidden="true" />Add a skill</Button></header>
      <div className="tools">
        <label className="find"><Search aria-hidden="true" /><input value={text} onChange={(e) => setText(e.target.value)} placeholder="Find a skill" aria-label="Find a skill" /></label>
        <div className="filter" role="group" aria-label="Kind of skill"><button type="button" aria-pressed={kind === "all"} onClick={() => setKind("all")}>All</button>{KINDS.map((k) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{FIELDS[k].name}</button>)}</div>
      </div>
      {error ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : isPending ? <div className="grid gap-4 py-4" aria-hidden="true">{[0, 1, 2, 3].map((n) => <Skeleton key={n} className="h-12 w-full" />)}</div> : found.length === 0 ? <p className="feed-none">No skill matches. Add the first one.</p> : null}
      {kinds.map((k) => (
        <section key={k} aria-labelledby={`kind-${k}`}><h2 id={`kind-${k}`} className="group-name">{FIELDS[k].name}</h2>
          <ul className="packs">{found.filter((p) => p.field === k).map((p) => (
            <li key={p.id}><Link href={`/skills/?id=${encodeURIComponent(p.id)}`}><FieldTile field={p.field} /><span><b>{p.name}</b><small>{p.summary}</small></span>
              <span className="pack-faces">{p.agents.slice(0, 3).map((a) => <Face key={a.id} name={a.name} size={22} />)}</span><span className="pack-by">{p.added_by}</span></Link></li>
          ))}</ul></section>
      ))}
      {adding ? <AddSkill open onClose={() => setAdding(false)} /> : null}
    </div>
  );
}

export default function SkillsScreen() {
  return <React.Suspense fallback={null}><Screen /></React.Suspense>;
}
