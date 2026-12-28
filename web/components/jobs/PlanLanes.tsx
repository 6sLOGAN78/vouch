"use client";

import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { BedDouble, Check, TriangleAlert } from "lucide-react";
import type { Job, Plan } from "@/lib/types";
import { formatShortDay } from "@/lib/format";
import { openProblems, planHours, toMinutes, visitKey } from "@/lib/plan";

const CORNERS = ["tl", "tr", "bl", "br"] as const;
const EASE_IN_OUT = [0.77, 0, 0.175, 1] as const;
const EASE_OUT = [0.23, 1, 0.32, 1] as const;

/** The same four corners move from block to block, so the eye can follow what is being looked at. */
function Brackets() {
  return CORNERS.map((corner) => (
    <motion.span
      key={corner}
      layoutId={`bracket-${corner}`}
      className={`bracket bracket-${corner}`}
      transition={{ duration: 0.25, ease: EASE_IN_OUT }}
      aria-hidden="true"
    />
  ));
}

export interface PlanLanesProps {
  job: Job;
  plan: Plan;
  selected: string | null;
  onSelect: (key: string) => void;
}

export function PlanLanes({ job, plan, selected, onSelect }: PlanLanesProps) {
  const { from, to } = planHours(plan);
  const hours = to - from;
  const flagged = new Set(openProblems(job).map((p) => p.item_id));

  return (
    <div className="relative" style={{ "--hours": hours } as React.CSSProperties}>
      <div className="hidden min-[900px]:grid grid-cols-[92px_1fr] items-end pb-1.5" aria-hidden="true">
        <span />
        <div className="flex type-caption text-ink-soft tabular-nums">
          {Array.from({ length: hours }, (_, i) => (
            <span key={i} className="flex-1">{String(from + i).padStart(2, "0")}:00</span>
          ))}
        </div>
      </div>

      <ol className="space-y-5 min-[900px]:space-y-0">
        {plan.days.map((day, index) => (
          <li
            key={day.date}
            className="grid grid-cols-1 gap-2 min-[900px]:grid-cols-[92px_1fr] min-[900px]:gap-0 min-[900px]:border-t border-edge"
          >
            <h3 className="type-small min-[900px]:pt-4">
              <span className="font-semibold text-ink">Day {index + 1}</span>
              <span className="text-ink-soft max-[899px]:ml-2 min-[900px]:block">{formatShortDay(day.date)}</span>
            </h3>
            <div className="lane-track hour-lines">
              <AnimatePresence initial={false}>
                {day.visits.map((visit) => {
                  const key = visitKey(day.date, visit);
                  const problem = flagged.has(visit.item_id);
                  const tone = problem ? "problem" : visit.changed ? "new" : "plain";
                  const start = (toMinutes(visit.start) / 60 - from) / hours;
                  const span = (toMinutes(visit.end) - toMinutes(visit.start)) / 60 / hours;
                  return (
                    <motion.button
                      key={key}
                      type="button"
                      className="visit"
                      data-kind={visit.kind}
                      data-tone={tone}
                      data-narrow={toMinutes(visit.end) - toMinutes(visit.start) <= 60 || undefined}
                      aria-pressed={selected === key}
                      onClick={() => onSelect(key)}
                      style={{ "--from": start, "--span": span } as React.CSSProperties}
                      initial={{ opacity: 0, clipPath: "inset(-6px 100% -6px -6px)" }}
                      animate={{ opacity: 1, clipPath: "inset(-6px -6px -6px -6px)" }}
                      exit={{ opacity: 0, clipPath: "inset(-6px -6px -6px 100%)", transition: { duration: 0.15, ease: EASE_OUT } }}
                      transition={{ duration: 0.25, ease: EASE_OUT }}
                    >
                      {selected === key ? <Brackets /> : null}
                      {problem ? <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn-deep" aria-hidden="true" /> : null}
                      {tone === "new" ? <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-green" aria-hidden="true" /> : null}
                      <span className="min-w-0">
                        <span className="block tabular-nums type-caption text-ink-soft min-[900px]:sr-only">
                          {visit.start} to {visit.end}
                        </span>
                        {visit.name}
                        <span className="sr-only">{problem ? ", has a problem" : tone === "new" ? ", new in this version" : ""}</span>
                      </span>
                    </motion.button>
                  );
                })}
              </AnimatePresence>
            </div>
          </li>
        ))}
      </ol>

      {plan.stays.map((stay) => (
        <p
          key={stay.item_id}
          className="mt-4 flex items-start gap-2 border-t border-edge pt-3 type-small text-ink-soft min-[900px]:mt-0 min-[900px]:pl-[92px]"
        >
          <BedDouble className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            <span className="font-medium text-ink">{stay.name}</span>, {stay.area}. {stay.nights}{" "}
            {stay.nights === 1 ? "night" : "nights"}, {stay.rooms} rooms, {stay.beds} beds for {plan.people} people.
          </span>
        </p>
      ))}
      {job.state === "CHECKING" ? <div className="scan-sweep hidden min-[900px]:block min-[900px]:left-[92px]!" aria-hidden="true" /> : null}
    </div>
  );
}
