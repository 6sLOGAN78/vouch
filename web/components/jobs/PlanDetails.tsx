import * as React from "react";
import type { Plan } from "@/lib/types";
import { formatInr } from "@/lib/format";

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
