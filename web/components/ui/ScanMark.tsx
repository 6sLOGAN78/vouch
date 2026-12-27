import * as React from "react";
import { cn } from "@/lib/cn";

export interface ScanMarkProps {
  children: React.ReactNode;
  block?: boolean;
  animate?: boolean;
  label?: string;
  className?: string;
}

/**
 * Vouch signature motif: see-through organic orange highlight with four corner brackets.
 * Renders all content as plain React text nodes, never HTML.
 */
export function ScanMark({
  children,
  block = false,
  animate = true,
  label,
  className,
}: ScanMarkProps) {
  const Tag = block ? "div" : "mark";

  return (
    <Tag
      aria-label={label}
      className={cn(
        block ? "scan-mark-block" : "scan-mark",
        animate && "scan-mark-animate",
        className
      )}
    >
      <span className="scan-corner scan-corner-tl" aria-hidden="true" />
      <span className="scan-corner scan-corner-tr" aria-hidden="true" />
      <span className="scan-corner scan-corner-bl" aria-hidden="true" />
      <span className="scan-corner scan-corner-br" aria-hidden="true" />
      {children}
    </Tag>
  );
}

/**
 * Safely wraps the first exact plain-text occurrence of `quote` inside `text` with ScanMark.
 * Never parses HTML; all fragments render as React text children.
 */
export function HighlightQuote({
  text,
  quote,
  animate = true,
}: {
  text: string;
  quote: string | null | undefined;
  animate?: boolean;
}) {
  if (!quote) {
    return <>{text}</>;
  }
  const needle = quote.trim();
  if (!needle) {
    return <>{text}</>;
  }
  const lowerText = text.toLowerCase();
  const lowerNeedle = needle.toLowerCase();
  const idx = lowerText.indexOf(lowerNeedle);
  if (idx === -1) {
    return <>{text}</>;
  }

  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + needle.length);
  const after = text.slice(idx + needle.length);

  return (
    <>
      {before}
      <ScanMark animate={animate} label={`Flagged evidence: ${match}`}>
        {match}
      </ScanMark>
      {after}
    </>
  );
}
