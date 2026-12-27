"use client";

import * as React from "react";
import { motion, useReducedMotion } from "motion/react";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { cn } from "@/lib/cn";

export interface TrustNumberProps {
  value: number;
  before?: number | null;
  showLabel?: boolean;
  className?: string;
}

/**
 * Displays trust as "Trust 93" (never a percentage), with tabular numerals
 * and an accessible before/after indicator when a job changed the score.
 */
export function TrustNumber({
  value,
  before,
  showLabel = true,
  className,
}: TrustNumberProps) {
  const reduced = useReducedMotion();
  const hasChange = typeof before === "number" && before !== value;
  const delta = hasChange ? value - before : 0;

  return (
    <span className={cn("inline-flex items-center gap-1.5 tabular-nums type-small", className)}>
      {showLabel ? <span className="text-ink-soft">Trust</span> : null}
      {hasChange ? (
        <span className="inline-flex items-center gap-1">
          <span className="text-ink-soft line-through decoration-ink-soft/60">{before}</span>
          <motion.span
            key={value}
            initial={reduced ? false : { opacity: 0.4, y: delta > 0 ? 4 : -4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: reduced ? 0 : 0.2, ease: [0.2, 0, 0, 1] }}
            className={cn(
              "inline-flex items-center gap-0.5 font-semibold",
              delta > 0 ? "text-green" : "text-red"
            )}
          >
            {delta > 0 ? (
              <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            ) : (
              <ArrowDownRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            <span>{value}</span>
            <span className="sr-only">
              {delta > 0 ? `increased by ${delta}` : `fell by ${Math.abs(delta)}`}
            </span>
          </motion.span>
        </span>
      ) : (
        <span className="inline-flex items-center gap-0.5 font-semibold text-ink">
          {typeof before === "number" && before === value ? (
            <Minus className="h-3 w-3 shrink-0 text-ink-soft" aria-hidden="true" />
          ) : null}
          <span>{value}</span>
        </span>
      )}
    </span>
  );
}
