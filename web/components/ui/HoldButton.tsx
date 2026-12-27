"use client";

import * as React from "react";
import { cn } from "@/lib/cn";

const HOLD_MS = 1200;

export interface HoldButtonProps {
  children: React.ReactNode;
  busy?: boolean;
  onHold: () => void;
  /** A tap, Enter or Space: holding is never the only way to do it. */
  onTap: () => void;
}

export function HoldButton({ children, busy = false, onHold, onTap }: HoldButtonProps) {
  const [holding, setHolding] = React.useState(false);
  const timer = React.useRef<number | undefined>(undefined);
  const held = React.useRef(false);

  const release = () => {
    window.clearTimeout(timer.current);
    setHolding(false);
  };
  React.useEffect(() => () => window.clearTimeout(timer.current), []);

  return (
    <button
      type="button"
      disabled={busy}
      aria-busy={busy || undefined}
      title="Hold to stop at once, or tap to confirm first"
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        held.current = false;
        setHolding(true);
        timer.current = window.setTimeout(() => {
          held.current = true;
          setHolding(false);
          onHold();
        }, HOLD_MS);
      }}
      onPointerUp={release}
      onPointerLeave={release}
      onPointerCancel={release}
      onContextMenu={(e) => e.preventDefault()}
      onClick={() => {
        if (!held.current) onTap();
        held.current = false;
      }}
      className={cn("hold-button", holding && "is-holding")}
    >
      <span className="hold-button-label">{children}</span>
      <span className="hold-button-fill" aria-hidden="true"><span className="hold-button-label">{children}</span></span>
    </button>
  );
}
