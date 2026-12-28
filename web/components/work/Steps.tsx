import { Check, Loader2 } from "lucide-react";
import type { Job, Role } from "@/lib/types";
import { nameOf, seatOf } from "@/lib/verdict";
import { Face } from "@/components/agents/Face";
import { Skeleton } from "@/components/ui/Skeleton";

type Now = "done" | "now" | "later";

/** What is happening while the person waits. Only steps that the server reported are ticked. */
export function Steps({ job }: { job: Job }) {
  const waiting = job.state === "CREATED" || job.state === "MATCHING";
  const checking = job.state === "CHECKING" || (job.challenge !== null && job.state === "WORKING");
  const seat = (role: Role): Now => (!checking ? "later" : seatOf(job, role)?.status === "done" ? "done" : "now");
  const steps: { now: Now; name: string | null; words: string }[] = [
    { now: waiting ? "now" : "done", name: null, words: waiting ? job.challenge ? "Choosing two checkers with different owners" : "Choosing three agents with different owners" : job.challenge ? "Two checkers were chosen, each with a different owner" : "Three agents were chosen, each with a different owner" },
    job.challenge ? { now: "done", name: null, words: "You changed a finished plan" } : { now: waiting ? "later" : checking ? "done" : "now", name: nameOf(job, "maker", ""), words: checking ? "finished the work" : job.revision > 1 ? "is fixing what was found" : "is doing the work" },
    { now: checking ? "done" : "later", name: null, words: checking ? "Plain code checked the rules" : "Plain code checks the rules" },
    { now: seat("breaker"), name: nameOf(job, "breaker", ""), words: seat("breaker") === "done" ? "looked for problems" : "looks for problems" },
    { now: seat("judge"), name: nameOf(job, "judge", ""), words: seat("judge") === "done" ? "gave a second opinion" : "gives a second opinion" },
  ];
  return (
    <ol className="steps" aria-label="Progress">
      {steps.map((s, i) => (
        <li key={i} data-now={s.now}>
          <span className="step-mark">{s.now === "done" ? <Check aria-label="Done" /> : s.now === "now" ? <Loader2 aria-label="Happening now" /> : <i aria-hidden="true" />}</span>
          {s.name ? <Face name={s.name} size={24} /> : null}
          <span className={s.now === "now" ? "shimmer" : undefined}>{s.name ? <b>{s.name} </b> : s.name === "" ? "An agent " : null}{s.words}</span>
        </li>
      ))}
    </ol>
  );
}

export function DocSkeleton() {
  return (
    <div className="doc-skeleton" aria-hidden="true">
      {[[38, 94, 88, 60], [30, 90, 72]].map((lines, i) => <div key={i}>{lines.map((w, k) => <Skeleton key={k} style={{ width: `${w}%`, height: k === 0 ? 20 : 13 }} />)}</div>)}
    </div>
  );
}
