import * as React from "react";
import { AlertTriangle, CheckCircle2, Circle, OctagonX, UserCheck } from "lucide-react";
import type { TimelineEntry } from "@/lib/types";
import { formatClockTime } from "@/lib/format";

function ToneIcon({ tone }: { tone: TimelineEntry["tone"] }) {
  switch (tone) {
    case "good":
      return <CheckCircle2 className="h-4 w-4 shrink-0 text-green mt-0.5" aria-hidden="true" />;
    case "warning":
      return <AlertTriangle className="h-4 w-4 shrink-0 text-organic mt-0.5" aria-hidden="true" />;
    case "bad":
      return <OctagonX className="h-4 w-4 shrink-0 text-red mt-0.5" aria-hidden="true" />;
    case "you":
      return <UserCheck className="h-4 w-4 shrink-0 text-metal mt-0.5" aria-hidden="true" />;
    default:
      return <Circle className="h-3.5 w-3.5 shrink-0 text-ink-soft mt-1" aria-hidden="true" />;
  }
}

export function ActivityLogPanel({ timeline }: { timeline: TimelineEntry[] }) {
  return (
    <section
      aria-labelledby="activity-log-heading"
      className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
    >
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="activity-log-heading" className="type-section-title text-ink">
          Activity log
        </h2>
        <span className="type-caption text-ink-soft tabular-nums">
          {timeline.length} events
        </span>
      </div>

      {timeline.length === 0 ? (
        <p className="type-small text-ink-soft mt-3">No events recorded yet.</p>
      ) : (
        <ol className="mt-4 divide-y divide-edge">
          {timeline.map((entry) => (
            <li
              key={entry.seq}
              className="flex flex-col sm:flex-row sm:items-start gap-2 sm:gap-4 py-3 first:pt-1 last:pb-0"
            >
              <span className="type-caption text-ink-soft tabular-nums sm:w-20 shrink-0 mt-0.5">
                {formatClockTime(entry.ts)}
              </span>

              <div className="flex items-start gap-2.5 min-w-0 flex-1">
                <ToneIcon tone={entry.tone} />
                <div className="min-w-0 flex-1">
                  <p className="type-small text-ink max-w-[68ch]">{entry.text}</p>
                  <p className="type-caption text-ink-soft mt-0.5">
                    {entry.actor}
                  </p>
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
