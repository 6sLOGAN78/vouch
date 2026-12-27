"use client";

import * as React from "react";
import { Switch as BaseSwitch } from "@base-ui/react/switch";
import { cn } from "@/lib/cn";

export interface SwitchProps {
  id?: string;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
  className?: string;
}

export function Switch({
  id,
  checked,
  onCheckedChange,
  label,
  description,
  disabled,
  className,
}: SwitchProps) {
  const generatedId = React.useId();
  const controlId = id ?? generatedId;

  return (
    <div className={cn("flex items-start justify-between gap-4 py-1", className)}>
      <div className="min-w-0">
        <label htmlFor={controlId} className="type-small text-ink font-medium cursor-pointer block">
          {label}
        </label>
        {description ? (
          <p className="type-caption text-ink-soft mt-0.5">{description}</p>
        ) : null}
      </div>
      <div className="min-h-11 min-w-11 flex items-center justify-end shrink-0">
        <BaseSwitch.Root
          id={controlId}
          checked={checked}
          disabled={disabled}
          onCheckedChange={(next) => onCheckedChange(next)}
          className={cn(
            "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors duration-150 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
            checked ? "bg-accent border-accent" : "bg-surface-subtle border-edge-strong"
          )}
        >
          <BaseSwitch.Thumb
            className={cn(
              "block h-5 w-5 rounded-full bg-surface shadow-xs transition-transform duration-150",
              checked ? "translate-x-5" : "translate-x-0.5"
            )}
          />
        </BaseSwitch.Root>
      </div>
    </div>
  );
}
