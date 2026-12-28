"use client";

import * as React from "react";
import { Bot, BrainCircuit, CircleAlert, ListChecks, Plug, Route, Timer, Wrench, type LucideIcon } from "lucide-react";
import type { TraceSpan } from "@/lib/types";
import { layOut, nameSpan, shortTime } from "@/lib/trace";
import { useTrace } from "@/lib/queries";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";

const ICONS: Record<TraceSpan["kind"], LucideIcon> = { run: Route, step: Timer, model: BrainCircuit, tool: Wrench, check: ListChecks, agent: Bot, app: Plug };
const bad = (s: TraceSpan) => /fail|error|timed?_?out|replaced/.test(s.status);

/** Every step of one run on a time line: who worked, which model was asked, what was checked and how long it took. */
export function TraceView({ spans, who }: { spans: TraceSpan[]; who?: (s: TraceSpan) => string | null }) {
  const rows = React.useMemo(() => layOut(spans), [spans]);
  const [chosen, setChosen] = React.useState<string | null>(null);
  const models = spans.filter((s) => s.kind === "model");
  const tokens = models.reduce((n, s) => n + (s.tokens_in ?? 0) + (s.tokens_out ?? 0), 0);
  const total = rows[0]?.seconds ?? 0;
  return (
    <div className="trace">
      <dl className="trace-sum">
        <div><dt>Whole run</dt><dd>{shortTime(total)}</dd></div><div><dt>AI calls</dt><dd>{models.length}</dd></div>
        {tokens ? <div><dt>Tokens</dt><dd>{tokens.toLocaleString("en-IN")}</dd></div> : null}
        <div><dt>Checks failed</dt><dd>{spans.filter((s) => s.kind === "check" && bad(s)).length}</dd></div>
      </dl>
      <ol>
        {rows.map(({ span: s, depth, from, width, seconds }) => {
          const Icon = bad(s) ? CircleAlert : ICONS[s.kind];
          const open = chosen === s.id;
          const facts = [["Status", s.status], ["Source", s.source], ...(s.model ? [["Model", s.model]] : []), ...(s.tokens_in !== undefined ? [["Tokens", `${s.tokens_in} in, ${s.tokens_out ?? 0} out`]] : []),
            ...(s.cost !== undefined ? [["Cost", `$${s.cost.toFixed(5)}`]] : []), ...Object.entries(s.facts).map(([k, v]) => [k.replace(/_/g, " "), String(v)])];
          return (
            <li key={s.id} data-kind={s.kind} data-bad={bad(s) || undefined} data-told={s.source === "reported by the agent" || undefined}>
              <button type="button" aria-expanded={open} onClick={() => setChosen(open ? null : s.id)}>
                <span className="trace-name" style={{ paddingLeft: Math.min(depth, 5) * 16 }}><Icon aria-hidden="true" /><b>{who?.(s) ?? nameSpan(s)}</b></span>
                <span className="trace-line" aria-hidden="true"><i style={{ left: `${from}%`, width: `max(3px, ${width}%)` }} /></span>
                <span className="trace-time">{shortTime(seconds)}</span>
              </button>
              {open ? <dl>{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl> : null}
            </li>
          );
        })}
      </ol>
      <p className="trace-key"><i />Measured by Vouch<i data-told="" />Reported by the agent, not checked</p>
    </div>
  );
}

export function JobTrace({ job, live, who }: { job: string; live: boolean; who: (s: TraceSpan) => string | null }) {
  const { data, error, refetch } = useTrace(job, live);
  if (error) return <ErrorPanel error={error} onRetry={() => void refetch()} />;
  if (!data) return <div className="grid gap-3 pt-2" aria-hidden="true">{[92, 70, 80, 55].map((w) => <Skeleton key={w} className="h-6" style={{ width: `${w}%` }} />)}</div>;
  return <TraceView spans={data.spans} who={who} />;
}
