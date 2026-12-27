import * as React from "react";
import { cn } from "@/lib/cn";

export interface EmptyProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}

export function Empty({ icon, title, description, action, className }: EmptyProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-start gap-3 rounded-[18px] border border-edge bg-surface p-8",
        className
      )}
    >
      {icon ? <div className="flex h-11 w-11 items-center justify-center rounded-[10px] bg-surface-subtle text-ink-soft">
        {icon}
      </div> : null}
      <div className="max-w-[52ch]">
        <h2 className="type-section-title text-ink">{title}</h2>
        <p className="type-body text-ink-soft mt-1">{description}</p>
      </div>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
