"use client";

import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  OctagonX,
} from "lucide-react";
import { cn } from "@/lib/cn";
import type { StatusTone } from "@/lib/format";

export interface StatusProps {
  tone: StatusTone;
  label: string;
  spinning?: boolean;
  className?: string;
}

const TONE_STYLES: Record<StatusTone, string> = {
  accent: "bg-accent-tint text-accent-text border-accent/25",
  warn: "bg-warn-tint text-warn-deep border-warn/30",
  green: "bg-green-tint text-green border-green/25",
  red: "bg-red-tint text-red border-red/25",
  neutral: "bg-surface-subtle text-ink-soft border-edge",
};

function StatusIcon({ tone, spinning }: { tone: StatusTone; spinning?: boolean }) {
  const cls = "h-3.5 w-3.5 shrink-0";
  if (spinning) {
    return <Loader2 className={cn(cls, "animate-spin")} aria-hidden="true" />;
  }
  switch (tone) {
    case "green":
      return <CheckCircle2 className={cls} aria-hidden="true" />;
    case "warn":
      return <AlertTriangle className={cls} aria-hidden="true" />;
    case "red":
      return <OctagonX className={cls} aria-hidden="true" />;
    case "accent":
    case "neutral":
      return <Circle className={cls} aria-hidden="true" />;
  }
}

/** Always combines icon, plain-English words, and semantic colour. */
export function Status({ tone, label, spinning, className }: StatusProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 text-[0.8125rem] leading-none font-medium whitespace-nowrap",
        TONE_STYLES[tone],
        className
      )}
    >
      <StatusIcon tone={tone} spinning={spinning} />
      <span>{label}</span>
    </span>
  );
}
