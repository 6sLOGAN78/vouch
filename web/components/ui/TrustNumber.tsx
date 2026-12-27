"use client";

import * as React from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { cn } from "@/lib/cn";

/** Only the digits that changed cross-fade, moving up for a rise and down for a fall. */
export function ChangingNumber({ value }: { value: number }) {
  const [shown, setShown] = React.useState({ value, before: value });
  if (shown.value !== value) setShown({ value, before: shown.value });
  const before = String(shown.before).padStart(String(value).length);
  return (
    <span className="tabular-nums" style={{ "--rise": value >= shown.before ? 1 : -1 } as React.CSSProperties}>
      {String(value).split("").map((digit, i) => (
        <span key={`${i}-${digit}`} className={cn("inline-block", digit !== before[i] && "digit-changed")}>
          {digit}
        </span>
      ))}
    </span>
  );
}

export interface TrustNumberProps {
  value: number;
  before?: number | null;
  showLabel?: boolean;
  className?: string;
}

/** Trust is written "Trust 93", never as a percentage. */
export function TrustNumber({ value, before, showLabel = true, className }: TrustNumberProps) {
  const change = typeof before === "number" ? value - before : 0;
  const Arrow = change > 0 ? ArrowUp : ArrowDown;
  return (
    <span className={cn("inline-flex items-baseline gap-1.5 type-small tabular-nums", className)}>
      {showLabel ? <span className="text-ink-soft">Trust</span> : null}
      <span className="font-semibold text-ink"><ChangingNumber value={value} /></span>
      {change !== 0 ? (
        <span className={cn("inline-flex items-center gap-0.5 font-medium", change > 0 ? "text-green" : "text-red")}>
          <Arrow className="h-3 w-3 self-center" aria-hidden="true" />
          <span className="sr-only">{change > 0 ? "up" : "down"}</span>
          {Math.abs(change)}
        </span>
      ) : null}
    </span>
  );
}

/** One shared 0 to 100 scale. The tick at 70 is where an agent may work for real people. */
export function TrustScale({ value, before, className }: { value: number; before?: number | null; className?: string }) {
  return (
    <span className={cn("trust-scale", className)} aria-hidden="true">
      <span className="trust-scale-line" />
      <span className="trust-scale-gate" />
      {typeof before === "number" && before !== value ? (
        <span className="trust-scale-before" style={{ transform: `translateX(${before}cqw)` }} />
      ) : null}
      <span
        className={cn("trust-scale-mark", value < 70 && "trust-scale-mark-low")}
        style={{ transform: `translateX(${value}cqw)` }}
      />
    </span>
  );
}
