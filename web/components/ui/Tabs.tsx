"use client";

import * as React from "react";
import { Tabs as BaseTabs } from "@base-ui/react/tabs";
import { cn } from "@/lib/cn";

export interface TabItem<V extends string = string> {
  value: V;
  label: string;
  count?: number;
}

export interface TabsProps<V extends string = string> {
  value: V;
  onValueChange: (value: V) => void;
  items: readonly TabItem<V>[];
  ariaLabel: string;
  className?: string;
  children?: React.ReactNode;
}

export function Tabs<V extends string = string>({
  value,
  onValueChange,
  items,
  ariaLabel,
  className,
  children,
}: TabsProps<V>) {
  return (
    <BaseTabs.Root
      value={value}
      onValueChange={(next) => {
        if (typeof next === "string") {
          onValueChange(next as V);
        }
      }}
      className={cn("w-full", className)}
    >
      <div className="overflow-x-auto -mx-1 px-1">
        <BaseTabs.List
          aria-label={ariaLabel}
          className="relative inline-flex min-w-max items-center rounded-[10px] border border-edge bg-surface-subtle p-1"
        >
          <BaseTabs.Indicator className="vouch-tab-indicator" />
          {items.map((item) => (
            <BaseTabs.Tab
              key={item.value}
              value={item.value}
              className={cn(
                "relative z-10 inline-flex min-h-10 items-center gap-2 rounded-[7px] px-3.5 py-2 text-sm font-medium whitespace-nowrap transition-colors duration-150 cursor-pointer",
                "text-ink-soft hover:text-ink data-[active]:text-ink"
              )}
            >
              <span>{item.label}</span>
              {typeof item.count === "number" ? (
                <span className="tabular-nums rounded-[4px] bg-edge/60 px-1.5 py-0.5 text-[0.75rem] leading-none text-ink">
                  {item.count}
                </span>
              ) : null}
            </BaseTabs.Tab>
          ))}
        </BaseTabs.List>
      </div>
      {children}
    </BaseTabs.Root>
  );
}

export const TabPanel = BaseTabs.Panel;
