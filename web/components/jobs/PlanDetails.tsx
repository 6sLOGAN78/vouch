import * as React from "react";
import { Check, X } from "lucide-react";
import type { Job, Plan } from "@/lib/types";
import { formatClockTime, formatInr } from "@/lib/format";
import { cn } from "@/lib/cn";

export function Costs({ plan }: { plan: Plan }) {
  return (
    <section aria-labelledby="costs">
      <h2 id="costs" className="type-section-title text-ink">What it costs</h2>
      <table className="mt-3 w-full type-small tabular-nums">
        <thead className="sr-only"><tr><th>Item</th><th>How many</th><th>Amount</th></tr></thead>
        <tbody className="divide-y divide-edge">
          {plan.lines.map((line) => (
            <tr key={line.item_id}>
              <td className="py-2 pr-3 text-ink">{line.label}</td>
              <td className="py-2 pr-3 text-right text-ink-soft whitespace-nowrap">{line.qty} at {formatInr(line.unit_price)}</td>
              <td className="py-2 text-right text-ink">{formatInr(line.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-edge-strong font-semibold text-ink">
            <td className="py-2.5" colSpan={2}>Total, with a budget of {formatInr(plan.budget)}</td>
            <td className="py-2.5 text-right">{formatInr(plan.total)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

export function Rules({ rules }: { rules: Job["rules"] }) {
  return (
    <section aria-labelledby="rules">
      <h2 id="rules" className="type-section-title text-ink">What code checked</h2>
      <p className="mt-1 type-small text-ink-soft">These five rules need no AI, so they are checked by plain code.</p>
      <ul className="mt-3 divide-y divide-edge">
        {rules.map((rule) => (
          <li key={rule.id} className="flex gap-2.5 py-2.5 type-small">
            {rule.ok ? <Check className="mt-0.5 h-4 w-4 shrink-0 text-green" aria-label="Passed" /> : <X className="mt-0.5 h-4 w-4 shrink-0 text-red" aria-label="Failed" />}
            <span className="text-ink">
              {rule.label}
              {rule.detail ? <span className="block text-ink-soft">{rule.detail}</span> : null}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const DOT: Record<Job["timeline"][number]["tone"], string> = {
  neutral: "bg-edge-strong", good: "bg-green", warning: "bg-organic", bad: "bg-red", you: "bg-metal",
};

export function Story({ timeline }: { timeline: Job["timeline"] }) {
  return (
    <section aria-labelledby="story">
      <h2 id="story" className="type-section-title text-ink">Everything that happened</h2>
      <ol className="mt-4 max-w-[76ch]">
        {timeline.map((entry) => (
          <li key={entry.seq} className="grid grid-cols-[4.5rem_auto_minmax(0,1fr)] gap-x-3 type-small">
            <time className="pt-0.5 type-caption text-ink-soft tabular-nums">{formatClockTime(entry.ts)}</time>
            <span className="relative w-2 before:absolute before:inset-y-0 before:left-[3.5px] before:w-px before:bg-edge" aria-hidden="true">
              <span className={cn("absolute top-1.5 h-2 w-2 rounded-full", DOT[entry.tone])} />
            </span>
            <p className="pb-4 text-ink"><span className="font-semibold">{entry.actor}:</span> {entry.text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
