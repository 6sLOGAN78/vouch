"use client";

import * as React from "react";
import { FileText, History } from "lucide-react";
import type { JobProblem, TaskJob, Work, WorkPart } from "@/lib/types";
import { markQuotes } from "@/lib/quotes";
import { AgentText } from "./Text";
import { Problem } from "./Problem";

interface DocProps { job: TaskJob; work: Work; busy: boolean; onKeep: (id: string, reason: string) => void; onSource: (quote: string) => void }

/** The earlier words of a part that was changed: the part with the same heading, or the one in the same place. */
const earlier = (job: TaskJob, part: WorkPart, at: number): WorkPart | undefined =>
  part.changed ? (job.previous_work?.parts.find((p) => p.heading === part.heading) ?? job.previous_work?.parts[at]) : undefined;

/** The finished work as a document. Every part shows which words of the person's file it rests on. */
export function WorkDoc({ job, work, busy, onKeep, onSource }: DocProps) {
  const keep = (p: JobProblem) => (job.actions.includes("dismiss") ? (reason: string) => onKeep(p.id, reason) : null);
  const headings = new Set(work.parts.map((p) => p.heading));
  const now = job.problems.filter((p) => p.status !== "fixed");
  const whole = now.filter((p) => !headings.has(p.subject));
  return (
    <div className="doc-parts">
      {whole.map((p) => <Problem key={p.id} problem={p} busy={busy} onKeep={keep(p)} />)}
      {work.parts.map((part, i) => {
        const old = earlier(job, part, i);
        return (
          <section key={`${i}-${part.heading}`} className="part" data-changed={part.changed || undefined} style={{ "--n": i } as React.CSSProperties}>
            <h3>{part.heading}{part.changed ? <span>Fixed after a check</span> : null}</h3>
            <AgentText text={part.text} />
            {now.filter((p) => p.subject === part.heading).map((p) => <Problem key={p.id} problem={p} busy={busy} onKeep={keep(p)} />)}
            {part.quotes.length > 0 ? (
              <div className="sources" role="group" aria-label="Taken from your file">
                {part.quotes.map((q) => <button key={q} type="button" onClick={() => onSource(q)} title="Show this in your file"><FileText aria-hidden="true" /><span>{q}</span></button>)}
              </div>
            ) : null}
            {old ? <details className="before"><summary><History aria-hidden="true" />What it said before</summary><AgentText text={old.text} /></details> : null}
          </section>
        );
      })}
    </div>
  );
}

/** The person's own file, with every quoted passage marked. The chosen one is scrolled to and lights up. */
export function FileView({ job, chosen, onPart }: { job: TaskJob; chosen: string | null; onPart: (heading: string) => void }) {
  const box = React.useRef<HTMLPreElement>(null);
  const quoted = React.useMemo(() => (job.work?.parts ?? []).flatMap((p) => p.quotes.map((quote) => ({ quote, heading: p.heading }))), [job.work]);
  const pieces = React.useMemo(() => markQuotes(job.brief.material, quoted.map((q) => q.quote)), [job.brief.material, quoted]);
  React.useEffect(() => { box.current?.querySelector("[data-chosen]")?.scrollIntoView({ block: "center" }); }, [chosen]);
  if (!job.brief.material) return <p className="doc-note">You gave no file for this job. The agents had only your words.</p>;
  return (
    <>
      <p className="doc-note">{quoted.length > 0 ? "Marked words are quoted in the work. Choose one to see the part it belongs to." : "This is all that the agents can read for this job."}</p>
      <pre ref={box} className="paper" tabIndex={0} aria-label="Your file">
        {pieces.map((piece, i) => {
          const from = piece.quote === null ? undefined : quoted[piece.quote];
          return from ? <mark key={i} data-chosen={from.quote === chosen || undefined}><button type="button" title={from.heading} onClick={() => onPart(from.heading)}>{piece.text}</button></mark> : piece.text;
        })}
      </pre>
    </>
  );
}
