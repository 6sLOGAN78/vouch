"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowUp, FileText, Loader2, Paperclip, Plus, X } from "lucide-react";
import type { WorkBrief } from "@/lib/types";
import { useCreateWork, useMe, useMeta, useSignInDemo } from "@/lib/queries";
import { isApiError } from "@/lib/api";
import { keepAsk, takeAsk } from "@/lib/ask";
import { fieldOf, FIELDS, FieldTile, type AnyField } from "@/lib/fields";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { showToast } from "@/components/ui/Toast";

const LONGEST = 6000;
const EMPTY: WorkBrief = { ask: "", needs: [], material: "" };
const IDEAS: Record<string, string[]> = {
  legal: ["Go through every clause", "Say what each risk means in plain words", "Say what to ask for instead"],
  security: ["Show the exact unsafe line", "Say what could go wrong", "Give the safer line"],
  finance: ["Show every sum", "Point out the months that need care", "Suggest one change"],
  research: ["Say where each fact comes from", "Compare them on the same points", "Give one clear recommendation"],
  compliance: ["Go through every rule", "Say what is missing", "Say what to do first and by when"],
  support: ["Group the messages by cause", "Count each group", "Draft one reply for each"],
  planning: ["Give every step a date", "Name who does each step", "Say what could cause a delay"],
  general: ["Use simple words", "Quote my file where it matters", "Say what to do first"],
};

const says = (error: unknown, otherwise: string) => (isApiError(error) ? { title: error.problem.title, description: error.problem.detail } : { title: otherwise, description: "Check your connection and try again." });

/** Where a person says what they want: the ask, what must be true of it, and their own text. */
export function Composer({ onTrip }: { onTrip: () => void }) {
  const router = useRouter();
  const opened = useSearchParams().get("new");
  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const signIn = useSignInDemo();
  const create = useCreateWork();
  const [brief, setBrief] = React.useState<WorkBrief>(EMPTY);
  const [file, setFile] = React.useState("Your text");
  const [reading, setReading] = React.useState(false);
  const [error, setError] = React.useState<{ title: string; description: string } | null>(null);
  const ask = React.useRef<HTMLTextAreaElement>(null);
  const picker = React.useRef<HTMLInputElement>(null);
  const lines = React.useRef<HTMLUListElement>(null);

  const examples = React.useMemo(() => meta?.examples ?? [], [meta]);
  const change = (part: Partial<WorkBrief>) => { setBrief((b) => ({ ...b, ...part })); setError(null); };
  const use = React.useCallback((example: WorkBrief) => {
    setBrief({ ask: example.ask, needs: [...example.needs], material: example.material });
    setFile("Example file");
    setError(null);
    ask.current?.focus({ preventScroll: true });
  }, []);

  // Words typed on the home page or in the top bar arrive here. An example's words bring its file along.
  React.useEffect(() => {
    if (!opened) return;
    const words = takeAsk();
    const example = examples.find((e) => e.ask === words);
    if (example) use(example);
    else if (words) setBrief({ ...EMPTY, ask: words });
    ask.current?.focus();
  }, [opened, examples, use]);

  // The box grows with the words.
  React.useLayoutEffect(() => {
    const box = ask.current;
    if (!box) return;
    box.style.height = "0px";
    box.style.height = `${Math.min(box.scrollHeight, 260)}px`;
  }, [brief.ask]);

  const needs = brief.needs.map((n) => n.trim()).filter(Boolean);
  const field = fieldOf(brief.ask);
  const enough = brief.ask.trim().length >= 8;
  const ready = enough && needs.length > 0;
  const recorded = meta?.mode === "replay";
  const isExample = examples.some((e) => e.ask === brief.ask.trim() && e.material === brief.material && e.needs.join("|") === needs.join("|"));
  const busy = create.isPending || signIn.isPending;
  const ideas = (IDEAS[field] ?? []).filter((i) => !needs.includes(i));

  const addNeed = (text = "") => {
    if (brief.needs.length >= 6) return;
    change({ needs: [...brief.needs, text] });
    if (!text) requestAnimationFrame(() => lines.current?.querySelector<HTMLInputElement>("li:last-child input")?.focus());
  };

  const attach = async (picked: File | undefined) => {
    if (!picked) return;
    const text = picked.size > 200_000 ? "" : await picked.text();
    if (!text || text.includes("\u0000") || text.startsWith("%PDF")) {
      setError({ title: `${picked.name} cannot be read as text`, description: "Attach a plain text file such as .txt, .md, .csv or code. For a PDF or Word file, copy its text and paste it." });
    } else if (text.length > LONGEST) {
      setError({ title: `${picked.name} is too long`, description: `It has ${text.length.toLocaleString("en-IN")} characters, and one job can take ${LONGEST.toLocaleString("en-IN")}. Paste only the part that matters.` });
    } else {
      change({ material: text });
      setFile(picked.name);
    }
  };

  const send = async () => {
    if (!ready || busy) return;
    try {
      if (!user) {
        if (!meta?.local_demo) { keepAsk(brief.ask); router.push("/signin/"); return; }
        await signIn.mutateAsync();
      }
      const job = await create.mutateAsync({ ask: brief.ask.trim(), needs, material: brief.material });
      router.push(`/job/?id=${encodeURIComponent(job.id)}`);
    } catch (e) {
      setError(says(e, "The job could not start"));
    }
  };

  return (
    <>
      <form className="composer" onSubmit={(e) => { e.preventDefault(); void send(); }} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void send(); } }}>
        <label className="sr-only" htmlFor="ask">What should get done?</label>
        <textarea id="ask" ref={ask} rows={1} maxLength={1000} value={brief.ask} placeholder="Describe the work. For example: check this contract before I sign it" onChange={(e) => change({ ask: e.target.value })} />
        {brief.material ? (
          <div className="composer-file">
            <button type="button" onClick={() => setReading(true)}><FileText aria-hidden="true" /><b>{file}</b><span>{brief.material.length.toLocaleString("en-IN")} characters</span></button>
            <button type="button" aria-label="Remove the file" onClick={() => change({ material: "" })}><X aria-hidden="true" /></button>
          </div>
        ) : null}
        {enough || brief.needs.length > 0 ? (
          <div className="composer-needs">
            <p id="needs-name">What must be true when it is done?</p>
            <ul ref={lines} aria-labelledby="needs-name">
              {brief.needs.map((need, i) => (
                <li key={i}>
                  <i aria-hidden="true" />
                  <input aria-label={`Must-have ${i + 1}`} value={need} maxLength={160} placeholder="It must…" onChange={(e) => change({ needs: brief.needs.map((n, k) => (k === i ? e.target.value : n)) })}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.ctrlKey && !e.metaKey) { e.preventDefault(); if (need.trim()) addNeed(); }
                      if (e.key === "Backspace" && !need) { e.preventDefault(); change({ needs: brief.needs.filter((_, k) => k !== i) }); }
                    }} />
                  <button type="button" aria-label={`Remove must-have ${i + 1}`} onClick={() => change({ needs: brief.needs.filter((_, k) => k !== i) })}><X aria-hidden="true" /></button>
                </li>
              ))}
            </ul>
            {brief.needs.length < 6 ? (
              <div className="composer-ideas">
                <button type="button" onClick={() => addNeed()}><Plus aria-hidden="true" />Add your own</button>
                {ideas.map((idea) => <button key={idea} type="button" onClick={() => addNeed(idea)}>{idea}</button>)}
              </div>
            ) : null}
          </div>
        ) : null}
        <div className="composer-bar">
          <button type="button" className="composer-tool" onClick={() => picker.current?.click()}><Paperclip aria-hidden="true" />Attach</button>
          <button type="button" className="composer-tool" onClick={() => setReading(true)}><FileText aria-hidden="true" />{brief.material ? "Read" : "Paste text"}</button>
          <input ref={picker} type="file" hidden accept="text/*,.txt,.md,.csv,.tsv,.json,.log,.py,.js,.ts,.sql,.yaml,.yml,.html" onChange={(e) => { void attach(e.target.files?.[0]); e.target.value = ""; }} />
          <span className="composer-kind" data-on={enough || undefined}><FieldTile field={field} size="sm" />{FIELDS[field].name} work</span>
          <button type="submit" className="composer-send" disabled={!ready || busy} aria-label="Start this job" title="Start this job (Ctrl Enter)">{busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : <ArrowUp aria-hidden="true" />}</button>
        </div>
      </form>
      <div className="composer-under" role="status">
        {error ? <p data-bad=""><b>{error.title}.</b> {error.description}</p>
          : enough && needs.length === 0 ? <p>Add at least one must-have. It is what the two checkers test the work against.</p>
          : recorded && enough && !isExample ? <p>This copy runs on recorded AI replies, so it can do the examples below exactly as they are. Your own work needs live AI.</p>
          : <p>One agent does the work and two others check it. You decide at the end.</p>}
      </div>
      <Examples examples={examples} onPick={use} onTrip={onTrip} />
      <Dialog open={reading} onOpenChange={setReading} title={brief.material ? file : "Paste your text"} description="Only the agents on this job can read it. Use made-up details." size="lg" footer={<Button variant="primary" onClick={() => setReading(false)}>Done</Button>}>
        <textarea className="composer-paper" aria-label="Your text" maxLength={LONGEST} value={brief.material} onChange={(e) => { change({ material: e.target.value }); if (!brief.material) setFile("Your text"); }} />
        <p className="type-caption text-ink-soft tabular-nums">{brief.material.length.toLocaleString("en-IN")} of {LONGEST.toLocaleString("en-IN")} characters</p>
      </Dialog>
    </>
  );
}

function Examples({ examples, onPick, onTrip }: { examples: (WorkBrief & { field: AnyField })[]; onPick: (e: WorkBrief) => void; onTrip: () => void }) {
  if (examples.length === 0) return null;
  const pick = (e: WorkBrief) => { onPick(e); showToast({ title: "Example added", description: "Read it, then press the arrow to start.", tone: "good" }); };
  return (
    <section className="examples" aria-label="Examples">
      <h2 className="group">Examples<span>{examples.length + 1}</span></h2>
      {examples.map((e, i) => (
        <button key={e.ask} type="button" onClick={() => pick(e)} style={{ "--n": i } as React.CSSProperties}>
          <FieldTile field={e.field} /><b>{e.ask}</b><span>{FIELDS[e.field].name}, {e.needs.length} must-haves</span>
        </button>
      ))}
      <button type="button" onClick={onTrip} style={{ "--n": examples.length } as React.CSSProperties}><FieldTile field="travel" /><b>Plan three days in Jaipur for a family of four</b><span>Travel, with dates and a budget</span></button>
    </section>
  );
}
