import * as React from "react";
import {
  BedDouble,
  CheckCircle2,
  Clock,
  MapPin,
  OctagonX,
  RefreshCw,
  Utensils,
} from "lucide-react";
import type { Brief, Job, Plan, TripProblem } from "@/lib/types";
import { formatInr, formatIsoDate, formatShortDay } from "@/lib/format";
import { HighlightQuote } from "@/components/ui/ScanMark";
import { cn } from "@/lib/cn";

export interface ItineraryPanelProps {
  brief: Brief;
  plan: Plan | null;
  previousPlan: Plan | null;
  revision: number;
  rules: Job["rules"];
  problems: TripProblem[];
}

function getDiffSummary(previous: Plan, current: Plan) {
  const prevVisits = previous.days.flatMap((d) => d.visits);
  const currVisits = current.days.flatMap((d) => d.visits);
  const currIds = new Set(currVisits.map((v) => v.item_id));
  const prevIds = new Set(prevVisits.map((v) => v.item_id));

  const removed = prevVisits.filter((v) => !currIds.has(v.item_id));
  const added = currVisits.filter((v) => !prevIds.has(v.item_id) || v.changed);
  const totalDelta = current.total - previous.total;

  return { removed, added, totalDelta };
}

export function ItineraryPanel({
  brief,
  plan,
  previousPlan,
  revision,
  rules,
  problems,
}: ItineraryPanelProps) {
  // Map item_id -> quote for open problems so ScanMark highlights exact listing words inline.
  const quoteByItem = React.useMemo(() => {
    const map = new Map<string, string>();
    for (const p of problems) {
      if (p.item_id && p.quote && p.status === "open") {
        map.set(p.item_id, p.quote);
      }
    }
    return map;
  }, [problems]);

  const diff = previousPlan && plan ? getDiffSummary(previousPlan, plan) : null;

  return (
    <div className="space-y-6">
      {/* Confirmed brief */}
      <section
        aria-labelledby="brief-heading"
        className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
      >
        <h2 id="brief-heading" className="type-section-title text-ink">
          Confirmed brief
        </h2>
        <dl className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div>
            <dt className="type-caption text-ink-soft">Destination</dt>
            <dd className="type-small font-semibold text-ink mt-0.5">{brief.city}</dd>
          </div>
          <div>
            <dt className="type-caption text-ink-soft">Start date</dt>
            <dd className="type-small font-semibold text-ink mt-0.5 tabular-nums">
              {formatIsoDate(brief.start_date)}
            </dd>
          </div>
          <div>
            <dt className="type-caption text-ink-soft">Group</dt>
            <dd className="type-small font-semibold text-ink mt-0.5 tabular-nums">
              {brief.people} people, {brief.days} days
            </dd>
          </div>
          <div>
            <dt className="type-caption text-ink-soft">Budget</dt>
            <dd className="type-small font-semibold text-ink mt-0.5 tabular-nums">
              {formatInr(brief.budget)}
            </dd>
          </div>
        </dl>

        {brief.needs ? (
          <div className="mt-4 pt-4 border-t border-edge">
            <p className="type-caption text-ink-soft">Needs</p>
            <p className="type-body text-ink mt-1 max-w-[66ch]">{brief.needs}</p>
          </div>
        ) : null}
      </section>

      {/* Before and after comparison for revision 2+ */}
      {diff && previousPlan && plan ? (
        <section
          aria-labelledby="diff-heading"
          className="rounded-[18px] border border-green/35 bg-surface p-5 sm:p-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <RefreshCw className="h-4 w-4 text-green" aria-hidden="true" />
              <h2 id="diff-heading" className="type-section-title text-ink">
                Before and after (revision {revision})
              </h2>
            </div>
            <span className="type-small font-semibold text-green tabular-nums">
              {formatInr(previousPlan.total)} to {formatInr(plan.total)}
              {diff.totalDelta < 0 ? ` (saved ${formatInr(Math.abs(diff.totalDelta))})` : ""}
            </span>
          </div>

          <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-[12px] border border-edge bg-surface-subtle/60 p-4">
              <p className="type-caption font-medium text-ink-soft">
                Before (revision {revision - 1})
              </p>
              {diff.removed.length > 0 ? (
                <ul className="mt-2 space-y-2">
                  {diff.removed.map((v) => (
                    <li key={v.item_id} className="type-small text-ink-soft">
                      <span className="line-through text-ink font-medium">{v.name}</span>
                      <span className="block type-caption mt-0.5">{v.area}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="type-small text-ink-soft mt-2">Total: {formatInr(previousPlan.total)}</p>
              )}
              <p className="type-caption text-ink-soft mt-3 tabular-nums">
                Total {formatInr(previousPlan.total)}, {previousPlan.beds} beds for {previousPlan.people} people
              </p>
            </div>

            <div className="rounded-[12px] border border-green/30 bg-green-tint/45 p-4">
              <p className="type-caption font-medium text-green">
                After (revision {revision})
              </p>
              {diff.added.length > 0 ? (
                <ul className="mt-2 space-y-2">
                  {diff.added.map((v) => (
                    <li key={v.item_id} className="type-small text-ink">
                      <span className="font-semibold text-ink">{v.name}</span>
                      <span className="block type-caption text-ink-soft mt-0.5">{v.area}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="type-small text-ink mt-2">Total: {formatInr(plan.total)}</p>
              )}
              <p className="type-caption text-ink mt-3 font-medium tabular-nums">
                Total {formatInr(plan.total)}, {plan.beds} beds for {plan.people} people
              </p>
            </div>
          </div>
        </section>
      ) : null}

      {/* Main itinerary surface */}
      {plan ? (
        <section
          aria-labelledby="itinerary-heading"
          className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6 space-y-6"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id="itinerary-heading" className="type-section-title text-ink">
              Trip plan
            </h2>
            <div className="flex flex-wrap items-center gap-4 type-small tabular-nums">
              <span>
                Total <strong className="font-semibold text-ink">{formatInr(plan.total)}</strong> of{" "}
                {formatInr(plan.budget)}
              </span>
              <span className="inline-flex items-center gap-1.5 text-ink-soft">
                <BedDouble className="h-4 w-4 text-metal" aria-hidden="true" />
                {plan.beds} beds for {plan.people} people
              </span>
            </div>
          </div>

          {plan.summary ? (
            <p className="type-body text-ink-soft max-w-[66ch]">{plan.summary}</p>
          ) : null}

          {/* Stays */}
          {plan.stays.length > 0 ? (
            <div className="pt-4 border-t border-edge">
              <h3 className="type-small font-semibold text-ink mb-3">Where you stay</h3>
              <ul className="space-y-3">
                {plan.stays.map((stay) => (
                  <li
                    key={stay.item_id}
                    className="rounded-[12px] border border-edge bg-canvas/70 p-4"
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-semibold text-ink">{stay.name}</span>
                      <span className="type-caption text-ink-soft tabular-nums">
                        {stay.area}, {stay.nights} nights, {stay.rooms} rooms, {stay.beds} beds
                      </span>
                    </div>
                    <p className="type-small text-ink-soft mt-1.5 max-w-[66ch]">
                      <HighlightQuote
                        text={stay.description}
                        quote={quoteByItem.get(stay.item_id)}
                      />
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {/* Days */}
          <div className="space-y-6 pt-4 border-t border-edge">
            {plan.days.map((day, idx) => (
              <div key={day.date}>
                <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
                  <h3 className="text-[1.0625rem] font-semibold text-ink">
                    Day {idx + 1}
                  </h3>
                  <span className="type-caption text-ink-soft tabular-nums">
                    {formatShortDay(day.date)}
                  </span>
                </div>

                <ol className="divide-y divide-edge rounded-[12px] border border-edge bg-surface">
                  {day.visits.map((visit) => {
                    const flaggedQuote = quoteByItem.get(visit.item_id);
                    return (
                      <li
                        key={`${day.date}-${visit.item_id}-${visit.start}`}
                        className={cn(
                          "p-4 transition-colors duration-150",
                          visit.changed && "bg-green-tint/35"
                        )}
                      >
                        <div className="flex flex-col sm:flex-row sm:items-start gap-3">
                          <div className="flex items-center gap-1.5 sm:w-32 shrink-0 type-small text-ink-soft tabular-nums">
                            <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>
                              {visit.start} to {visit.end}
                            </span>
                          </div>

                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
                                {visit.kind === "meal" ? (
                                  <Utensils className="h-3.5 w-3.5 text-ink-soft shrink-0" aria-hidden="true" />
                                ) : (
                                  <MapPin className="h-3.5 w-3.5 text-metal shrink-0" aria-hidden="true" />
                                )}
                                {visit.name}
                              </span>
                              <span className="type-caption text-ink-soft">{visit.area}</span>
                              {visit.changed ? (
                                <span className="inline-flex items-center rounded-[5px] border border-green/30 bg-green-tint px-2 py-0.5 type-caption font-medium text-green">
                                  Updated in revision {revision}
                                </span>
                              ) : null}
                            </div>

                            <p className="type-small text-ink-soft mt-1.5 max-w-[66ch]">
                              <HighlightQuote text={visit.description} quote={flaggedQuote} />
                            </p>
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </div>
            ))}
          </div>

          {/* Cost breakdown */}
          <div className="pt-5 border-t border-edge">
            <h3 className="type-small font-semibold text-ink mb-3">Cost breakdown</h3>
            <div
              tabIndex={0}
              role="region"
              aria-label="Cost breakdown table"
              className="overflow-x-auto -mx-2 px-2 rounded-[8px]"
            >
              <table className="w-full min-w-[440px] border-collapse text-left">
                <thead>
                  <tr className="border-b border-edge type-caption text-ink-soft">
                    <th className="py-2 pr-3 font-medium">Item</th>
                    <th className="py-2 px-3 font-medium text-right">Qty</th>
                    <th className="py-2 px-3 font-medium text-right">Unit price</th>
                    <th className="py-2 pl-3 font-medium text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge/70 type-small">
                  {plan.lines.map((line) => (
                    <tr key={`${line.item_id}-${line.label}`}>
                      <td className="py-2.5 pr-3 text-ink">{line.label}</td>
                      <td className="py-2.5 px-3 text-right text-ink-soft tabular-nums">{line.qty}</td>
                      <td className="py-2.5 px-3 text-right text-ink-soft tabular-nums">
                        {formatInr(line.unit_price)}
                      </td>
                      <td className="py-2.5 pl-3 text-right font-medium text-ink tabular-nums">
                        {formatInr(line.amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-edge">
                    <td colSpan={3} className="py-3 pr-3 type-small font-semibold text-ink">
                      Total (budget {formatInr(plan.budget)})
                    </td>
                    <td className="py-3 pl-3 text-right text-base font-semibold text-ink tabular-nums">
                      {formatInr(plan.total)}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </section>
      ) : (
        <section className="rounded-[18px] border border-edge bg-surface p-6">
          <h2 className="type-section-title text-ink">Trip plan</h2>
          <p className="type-body text-ink-soft mt-2">
            The Maker is still drafting the itinerary from the Jaipur catalogue. This view updates every second.
          </p>
        </section>
      )}

      {/* Five hard rules */}
      {rules.length > 0 ? (
        <section
          aria-labelledby="rules-heading"
          className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
        >
          <h2 id="rules-heading" className="type-section-title text-ink">
            Code checks
          </h2>
          <p className="type-small text-ink-soft mt-1">
            Verified by plain code against the Jaipur catalogue, independent of the agents.
          </p>
          <ul className="mt-4 divide-y divide-edge">
            {rules.map((rule) => (
              <li key={rule.id} className="flex items-start gap-3 py-3 first:pt-1 last:pb-0">
                {rule.ok ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-green mt-1" aria-hidden="true" />
                ) : (
                  <OctagonX className="h-4 w-4 shrink-0 text-red mt-1" aria-hidden="true" />
                )}
                <div className="min-w-0">
                  <p className="type-small font-medium text-ink">{rule.label}</p>
                  <p className="type-caption text-ink-soft mt-0.5">{rule.detail}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
