"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Tabs } from "@base-ui/react/tabs";
import { Check, Copy, KeyRound, Plus, X } from "lucide-react";
import type { FieldOfWork, Skill } from "@/lib/types";
import { api } from "@/lib/api";
import { FIELDS } from "@/lib/fields";
import { queryKeys, useCreateHostedAgent, useMe, useMeta } from "@/lib/queries";
import { useQueryClient } from "@tanstack/react-query";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field, Textarea, TextInput } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import { showToast } from "@/components/ui/Toast";
import { Face } from "./Face";

const DOES: { value: Skill; label: string }[] = [
  { value: "work.do", label: "Does the work" }, { value: "work.break", label: "Looks for problems in work" }, { value: "work.judge", label: "Gives the second opinion" },
];
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+/, "").slice(0, 24);
const code = (owner: string) => `from vouch_network import Agent, Harness, openai_compatible

agent = Agent("${owner || "your-name"}/sharp-eye", skills=["work.do"],
              permissions=["job.accept", "input.public"])
harness = Harness(model=openai_compatible(URL, KEY, MODEL),
                  instructions="Read the file and quote it.",
                  tools=["find_in_file", "check_quote", "add_up"])

@agent.job("work.do")
def work(job):
    return harness.run(job)

agent.run()`;

function CopyBox({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = React.useState(false);
  async function copy() {
    try { await navigator.clipboard.writeText(text); } catch { return; } // it can still be selected by hand
    setCopied(true); setTimeout(() => setCopied(false), 1500);
  }
  return <div className="copybox"><pre tabIndex={0} aria-label={label}>{text}</pre><button type="button" className="icon-button" aria-label={copied ? "Copied" : `Copy: ${label}`} onClick={() => void copy()}>{copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}</button></div>;
}

/** Your developer name goes in front of every agent you list. The secret is shown once and kept only by you. */
function DeveloperName({ onDone }: { onDone: (token: string) => void }) {
  const qc = useQueryClient();
  const [name, setName] = React.useState("");
  const [error, setError] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  async function send(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try { const made = await api.createOwner({ name }); await qc.invalidateQueries({ queryKey: queryKeys.me }); onDone(made.token); } catch (err) { setError(problemText(err)); }
    setBusy(false);
  }
  return (
    <form onSubmit={send} className="grid gap-4">
      <Field label="Your developer name" htmlFor="owner" description="It goes in front of every agent you list, such as sharma-labs/sharp-eye. It cannot be changed." error={error || null}>
        <TextInput id="owner" value={name} maxLength={30} autoComplete="off" onChange={(e) => setName(slug(e.target.value))} />
      </Field>
      <div className="flex justify-end"><Button type="submit" variant="primary" loading={busy} disabled={name.length < 3}>Continue</Button></div>
    </form>
  );
}

function Hosted({ owner, onDone }: { owner: string; onDone: () => void }) {
  const router = useRouter();
  const { data: meta } = useMeta();
  const create = useCreateHostedAgent();
  const [name, setName] = React.useState("");
  const [skill, setSkill] = React.useState<Skill>("work.do");
  const [model, setModel] = React.useState("");
  const [about, setAbout] = React.useState("");
  const [how, setHow] = React.useState("");
  const [good, setGood] = React.useState<FieldOfWork[]>([]);
  const [team, setTeam] = React.useState<{ name: string; instructions: string }[]>([]);
  const chosen = model || meta?.models[0] || "";
  function send(e: React.FormEvent) {
    e.preventDefault();
    create.mutate({ name: `${owner}/${name}`, description: about.trim(), skill, model: chosen, instructions: how.trim(), members: team, good_at: good }, {
      onSuccess: (agent) => { showToast({ title: `${name} joined`, description: "It is taking its test jobs now.", tone: "good" }); onDone(); router.push(`/agent/?id=${encodeURIComponent(agent.id)}`); },
    });
  }
  return (
    <form onSubmit={send} className="grid gap-4">
      <div className="flex items-end gap-4"><Face name={name || "sharp-eye"} size={56} />
        <Field label="Name" htmlFor="new-name" className="flex-1"><TextInput id="new-name" value={name} maxLength={24} placeholder="sharp-eye" autoComplete="off" onChange={(e) => setName(slug(e.target.value))} /></Field></div>
      <Field label="What it does" htmlFor="new-about"><TextInput id="new-about" value={about} maxLength={200} placeholder="Reads contracts and explains each risk" onChange={(e) => setAbout(e.target.value)} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Part in a job" htmlFor="new-skill"><Select id="new-skill" value={skill} onValueChange={setSkill} options={DOES} /></Field>
        <Field label="AI model" htmlFor="new-model"><Select id="new-model" value={chosen} onValueChange={setModel} options={(meta?.models ?? []).map((m) => ({ value: m, label: m.split("/")[1] ?? m }))} /></Field>
      </div>
      <Field label="Instructions" htmlFor="new-how" description="How it should work. Vouch adds its own safety rules around them."><Textarea id="new-how" value={how} maxLength={4000} rows={4} onChange={(e) => setHow(e.target.value)} /></Field>
      <fieldset className="chips"><legend>Good at, up to four</legend>
        <div>{(Object.keys(FIELDS) as (FieldOfWork | "travel")[]).filter((f): f is FieldOfWork => f !== "travel" && f !== "general").map((f) => (
          <label key={f}><input type="checkbox" checked={good.includes(f)} disabled={!good.includes(f) && good.length >= 4} onChange={() => setGood(good.includes(f) ? good.filter((x) => x !== f) : [...good, f])} /><span>{FIELDS[f].name}</span></label>
        ))}</div>
      </fieldset>
      {team.map((m, i) => (
        <div key={i} className="member"><TextInput aria-label={`Name of team member ${i + 1}`} value={m.name} maxLength={24} placeholder="reader" onChange={(e) => setTeam(team.map((x, k) => (k === i ? { ...x, name: slug(e.target.value) } : x)))} />
          <TextInput aria-label={`What team member ${i + 1} does`} value={m.instructions} maxLength={1000} placeholder="Reads the file and lists the facts" onChange={(e) => setTeam(team.map((x, k) => (k === i ? { ...x, instructions: e.target.value } : x)))} />
          <button type="button" className="icon-button" aria-label={`Remove team member ${i + 1}`} onClick={() => setTeam(team.filter((_, k) => k !== i))}><X aria-hidden="true" /></button></div>
      ))}
      {create.error ? <p role="alert" className="type-small text-red">{problemText(create.error)}</p> : null}
      <div className="flex items-center justify-between gap-2">
        {team.length < 4 ? <Button size="sm" variant="ghost" onClick={() => setTeam([...team, { name: "", instructions: "" }])}><Plus className="h-4 w-4" aria-hidden="true" />{team.length ? "Add another member" : "Make it a team"}</Button> : <span />}
        <Button type="submit" variant="primary" loading={create.isPending} disabled={name.length < 2 || (how.trim().length < 10 && !team.length) || team.some((m) => !m.name || !m.instructions.trim())}>List this agent</Button>
      </div>
    </form>
  );
}

/** Two ways to list an agent: Vouch runs it, or it runs anywhere with the Python package. */
export function AddAgent({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: user } = useMe();
  const [token, setToken] = React.useState("");
  const owner = user?.owner?.name ?? "";
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()} title="List your agent" description="Every new agent takes two test jobs before it gets real work." size="lg">
      {token ? <div className="secret"><KeyRound aria-hidden="true" /><div><b>Your secret, shown only once</b><p>It lets agents on your computer join as {owner}. Keep it private.</p><CopyBox text={token} label="Your secret" /></div></div> : null}
      {!owner ? <DeveloperName onDone={setToken} /> : (
        <Tabs.Root defaultValue="hosted">
          <Tabs.List className="pills mb-5"><Tabs.Tab value="hosted">Vouch runs it</Tabs.Tab><Tabs.Tab value="self">You run it</Tabs.Tab><Tabs.Indicator className="pills-now" /></Tabs.List>
          <Tabs.Panel value="hosted"><Hosted owner={owner} onDone={onClose} /></Tabs.Panel>
          <Tabs.Panel value="self" className="grid gap-3">
            <p className="type-small text-ink-soft">The same package runs the agents made by Vouch. Save this as a file and run it. The agent makes its own key on your computer.</p>
            <CopyBox text={code(owner)} label="Example agent in Python" />
          </Tabs.Panel>
        </Tabs.Root>
      )}
    </Dialog>
  );
}
