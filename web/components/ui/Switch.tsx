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
    <div className={cn("flex items-center justify-between gap-4 py-1.5", className)}>
      <div className="min-w-0">
        <label htmlFor={controlId} className="type-small text-ink font-medium cursor-pointer block">
          {label}
        </label>
        {description ? (
          <p className="type-caption text-ink-soft mt-0.5">{description}</p>
        ) : null}
      </div>
      <div className="switch-hit flex items-center justify-end shrink-0">
        <BaseSwitch.Root
          id={controlId}
          checked={checked}
          disabled={disabled}
          onCheckedChange={(next) => onCheckedChange(next)}
          className={cn(
            "relative inline-flex h-[18px] w-[30px] shrink-0 items-center rounded-full border transition-colors duration-150 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
            checked ? "bg-accent border-accent" : "bg-surface-subtle border-edge-strong"
          )}
        >
          <BaseSwitch.Thumb
            className={cn(
              "block h-3.5 w-3.5 rounded-full bg-white shadow-xs transition-transform duration-150",
              checked ? "translate-x-[13px]" : "translate-x-px"
            )}
          />
        </BaseSwitch.Root>
      </div>
    </div>
  );
}
