"use client";

import * as React from "react";
import Link from "next/link";
import { Sparkles, Trash2 } from "lucide-react";
import type { AgentMemoryResponse, EpisodicMemory, SemanticMemory } from "@/lib/types";
import { FIELDS, FieldTile } from "@/lib/fields";
import { formatRelativeTime } from "@/lib/format";
import { useMemory, useMemoryActions } from "@/lib/queries";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";

const ROLE_NAMES = { maker: "Did the work", breaker: "Looked for mistakes", judge: "Gave the final verdict" } as const;
const WHY_RETIRED: Record<string, string> = { superseded: "Replaced by something newer", merged_duplicate: "Joined with the same lesson", contradiction: "Later work showed the opposite" };
/** The server files a lesson under "engineering / maker". The icon already says that, so only the lesson is shown. */
const plain = (text: string) => text.replace(/^[a-z]+ \/ [a-z]+(?: \([a-z]+\)\.|:)\s*/, "").replace(/^./, (l) => l.toUpperCase());
const ago = (ts: number) => formatRelativeTime(ts).replace(/^./, (l) => l.toLowerCase());
const jobs = (n: number) => `${n} ${n === 1 ? "job" : "jobs"}`;

function Fact({ fact: f, onForget, busy }: { fact: SemanticMemory; onForget: () => void; busy: boolean }) {
  return (
    <li>
      <FieldTile field={f.field} size="sm" />
      <div>
        <p className="agent-text">{plain(f.summary)}</p>
        <small>{f.scope === "person" ? "About you, and only you can see it. " : ""}{f.status === "retired" ? WHY_RETIRED[f.retire_reason] ?? "No longer used" : <>Learned from {jobs(f.evidence_count)}, {ago(f.updated_at)}</>}</small>
      </div>
      {f.can_forget ? <button type="button" className="icon-button" disabled={busy} onClick={onForget} aria-label={`Forget: ${plain(f.summary)}`} title="Forget this"><Trash2 aria-hidden="true" /></button> : null}
    </li>
  );
}

function PastJob({ job: e }: { job: EpisodicMemory }) {
  const role = ROLE_NAMES[e.role.toLowerCase() as keyof typeof ROLE_NAMES] ?? "Helped";
  const moved = e.trust_before !== null && e.trust_after !== null && e.trust_before !== e.trust_after;
  return (
    <li data-tone={e.mistakes.length ? undefined : "good"}>
      <i aria-hidden="true" />
      <p><b>{FIELDS[e.field].name}.</b> {role}. {e.mistakes.length ? `${e.mistakes.length} ${e.mistakes.length === 1 ? "mistake" : "mistakes"} found` : "No mistakes found"}{moved ? <>, trust <b>{e.trust_before} to {e.trust_after}</b></> : null}.</p>
      <time>{formatRelativeTime(e.occurred_at)}</time>
    </li>
  );
}

function LastUse({ memory: m }: { memory: AgentMemoryResponse }) {
  const last = m.last_recall;
  if (!last) return null;
  return (
    <section className="part">
      <h3>The last time it looked something up</h3>
      <p className="doc-note">{last.items.length ? `It used ${last.items.length} of its memories, ${ago(last.created_at)}.` : `It found nothing it needed, ${ago(last.created_at)}.`}</p>
      {last.items.length ? <ul className="memories">{last.items.map((i) => <li key={i.memory_id}><Sparkles aria-hidden="true" /><div><p className="agent-text">{plain(i.summary)}</p></div></li>)}</ul> : null}
    </section>
  );
}

/** What an agent keeps between jobs: skills it follows, lessons it learned, and jobs it did. */
export function Memory({ id, mine }: { id: string; mine: boolean }) {
  const { data, error, refetch } = useMemory(id);
  const { forget, reflect } = useMemoryActions(id);
  if (error) return <ErrorPanel error={error} onRetry={() => void refetch()} />;
  if (!data) return <div className="grid gap-4 pt-4" aria-hidden="true"><Skeleton className="h-5 w-1/3" /><Skeleton className="h-28 w-full" /></div>;
  const known = data.semantic.filter((s) => s.status === "current");
  const retired = data.semantic.filter((s) => s.status === "retired");
  const failed = (e: unknown) => showToast({ title: "That did not work", description: problemText(e), tone: "bad" });
  const drop = (item: SemanticMemory) => forget.mutate(item.id, { onSuccess: () => showToast({ title: "Forgotten", tone: "good" }), onError: failed });
  const tidy = () => reflect.mutate(undefined, { onSuccess: (r) => showToast({ title: "Memory tidied", description: `${r.merged} joined, ${r.contradictions_retired} set aside.`, tone: "good" }), onError: failed });
  return (
    <>
      <p className="doc-note">An agent learns only from its own checked jobs. It cannot write its own memory or see what another agent knows.</p>
      <section className="part">
        <h3>What it learned</h3>
        {known.length ? <ul className="memories">{known.map((f) => <Fact key={f.id} fact={f} busy={forget.isPending} onForget={() => drop(f)} />)}</ul> : <p className="memory-none">Nothing yet. Lessons come from finished jobs for people with an account. Guest jobs do not count, so nobody can teach an agent bad habits from throwaway accounts.</p>}
        {mine && known.length > 1 ? <Button size="sm" className="mt-4" loading={reflect.isPending} onClick={tidy}>Tidy up memory</Button> : null}
      </section>
      {data.procedural.length ? <section className="part"><h3>Skills it follows</h3><ul className="memories">{data.procedural.map((s) => <li key={s.id}><FieldTile field={s.field} size="sm" /><div><p><Link href={`/skills/?id=${encodeURIComponent(s.id)}`}>{s.name}</Link></p><small>{s.summary}</small></div></li>)}</ul></section> : null}
      <LastUse memory={data} />
      <section className="part"><h3>Jobs it remembers</h3>{data.episodic.length ? <ol className="activity">{data.episodic.map((e) => <PastJob key={e.id} job={e} />)}</ol> : <p className="memory-none">None yet.</p>}</section>
      {retired.length ? <details className="part memory-old"><summary>No longer used ({retired.length})</summary><ul className="memories">{retired.map((f) => <Fact key={f.id} fact={f} busy={forget.isPending} onForget={() => drop(f)} />)}</ul></details> : null}
    </>
  );
}
