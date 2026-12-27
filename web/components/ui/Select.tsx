"use client";

import * as React from "react";
import { Select as BaseSelect } from "@base-ui/react/select";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/cn";

export interface SelectOption<V extends string = string> {
  value: V;
  label: string;
  description?: string;
}

export interface SelectProps<V extends string = string> {
  id?: string;
  value: V;
  onValueChange: (value: V) => void;
  options: readonly SelectOption<V>[];
  placeholder?: string;
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
}

export function Select<V extends string = string>({
  id,
  value,
  onValueChange,
  options,
  placeholder = "Choose an option",
  disabled,
  ariaLabel,
  className,
}: SelectProps<V>) {
  const items = React.useMemo(
    () => options.map((opt) => ({ value: opt.value, label: opt.label })),
    [options]
  );

  return (
    <BaseSelect.Root
      id={id}
      value={value}
      items={items}
      disabled={disabled}
      onValueChange={(next) => {
        if (next !== null) {
          onValueChange(next as V);
        }
      }}
    >
      <BaseSelect.Trigger
        aria-label={ariaLabel}
        className={cn(
          "vouch-pressable flex w-full min-h-11 items-center justify-between gap-2 rounded-lg border border-edge-strong bg-surface px-3.5 py-2 text-left text-base sm:text-[0.9375rem] text-ink hover:bg-surface-subtle disabled:opacity-50 cursor-pointer",
          className
        )}
      >
        <BaseSelect.Value placeholder={placeholder} className="truncate" />
        <BaseSelect.Icon className="shrink-0 text-ink-soft">
          <ChevronDown className="h-4 w-4" aria-hidden="true" />
        </BaseSelect.Icon>
      </BaseSelect.Trigger>
      <BaseSelect.Portal>
        <BaseSelect.Positioner sideOffset={6} alignItemWithTrigger={false} className="z-50">
          <BaseSelect.Popup
            className="vouch-popup min-w-[var(--anchor-width)] max-w-[92vw] rounded-[12px] border border-edge bg-surface p-1.5"
            style={{ boxShadow: "var(--shadow-floating)" }}
          >
            <BaseSelect.List className="flex flex-col gap-0.5 max-h-72 overflow-y-auto">
              {options.map((opt) => (
                <BaseSelect.Item
                  key={opt.value}
                  value={opt.value}
                  className="flex min-h-10 items-start justify-between gap-3 rounded-[8px] px-3 py-2 text-sm text-ink cursor-pointer select-none data-[highlighted]:bg-surface-subtle data-[selected]:font-medium"
                >
                  <div className="min-w-0">
                    <BaseSelect.ItemText className="block truncate">{opt.label}</BaseSelect.ItemText>
                    {opt.description ? (
                      <span className="block type-caption text-ink-soft mt-0.5">{opt.description}</span>
                    ) : null}
                  </div>
                  <BaseSelect.ItemIndicator className="shrink-0 text-accent-text mt-0.5">
                    <Check className="h-4 w-4" aria-hidden="true" />
                  </BaseSelect.ItemIndicator>
                </BaseSelect.Item>
              ))}
            </BaseSelect.List>
          </BaseSelect.Popup>
        </BaseSelect.Positioner>
      </BaseSelect.Portal>
    </BaseSelect.Root>
  );
}
