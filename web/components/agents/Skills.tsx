"use client";

import * as React from "react";
import Link from "next/link";
import { Plus, X } from "lucide-react";
import type { AgentDetail } from "@/lib/types";
import { FieldTile } from "@/lib/fields";
import { usePackActions, usePacks } from "@/lib/queries";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { showToast } from "@/components/ui/Toast";

/** Skills this agent follows. Its owner can add three, and then it takes its test jobs again. */
export function Skills({ agent: a }: { agent: AgentDetail }) {
  const [adding, setAdding] = React.useState(false);
  const { data } = usePacks();
  const { use } = usePackActions();
  const has = new Set(a.skills_added.map((s) => s.id));
  const change = (pack: string, on: boolean) => use.mutate({ agent: a.id, pack, on }, {
    onSuccess: () => { setAdding(false); showToast({ title: on ? "Skill added" : "Skill removed", description: a.hosting === "vouch" ? "The agent takes its test jobs again." : undefined, tone: "good" }); },
    onError: (e) => showToast({ title: "Not changed", description: problemText(e), tone: "bad" }),
  });
  if (a.skills_added.length === 0 && !a.mine) return null;
  return (
    <section className="part"><h3>Skills</h3>
      <ul className="good">
        {a.skills_added.map((s) => <li key={s.id}><FieldTile field={s.field} size="sm" /><Link href={`/skills/?id=${encodeURIComponent(s.id)}`}>{s.name}</Link>{a.mine && !s.built_in ? <button type="button" aria-label={`Remove the skill ${s.name}`} onClick={() => change(s.id, false)}><X aria-hidden="true" /></button> : null}</li>)}
        {a.mine ? <li className="good-add"><button type="button" onClick={() => setAdding(true)}><Plus aria-hidden="true" />Add a skill</button></li> : null}
      </ul>
      <Dialog open={adding} onOpenChange={setAdding} title="Add a skill" description="A skill is written instructions. Because it changes how the agent works, trust starts again with test jobs." size="lg">
        <ul className="pack-pick">{(data?.packs ?? []).filter((p) => !has.has(p.id)).map((p) => (
          <li key={p.id}><FieldTile field={p.field} /><div><b>{p.name}</b><p>{p.summary}</p></div><Button size="sm" loading={use.isPending && use.variables.pack === p.id} onClick={() => change(p.id, true)}>Add</Button></li>
        ))}</ul>
      </Dialog>
    </section>
  );
}
