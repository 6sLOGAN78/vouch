"use client";

import * as React from "react";
import { Collapsible as BaseCollapsible } from "@base-ui/react/collapsible";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/cn";

export interface DisclosureProps {
  label: string;
  meta?: string;
  defaultOpen?: boolean;
  className?: string;
  children: React.ReactNode;
}

export function Disclosure({
  label,
  meta,
  defaultOpen = false,
  className,
  children,
}: DisclosureProps) {
  return (
    <BaseCollapsible.Root defaultOpen={defaultOpen} className={cn("w-full", className)}>
      <BaseCollapsible.Trigger className="group flex w-full min-h-11 items-center justify-between gap-3 rounded-[10px] border border-edge bg-surface-subtle/60 px-3.5 py-2 text-left text-sm font-medium text-ink transition-colors duration-150 hover:bg-surface-subtle cursor-pointer">
        <span className="truncate">{label}</span>
        <span className="flex items-center gap-2 shrink-0 text-ink-soft">
          {meta ? <span className="type-caption tabular-nums">{meta}</span> : null}
          <ChevronDown
            className="h-4 w-4 transition-transform duration-200 group-data-[panel-open]:rotate-180"
            aria-hidden="true"
          />
        </span>
      </BaseCollapsible.Trigger>
      <BaseCollapsible.Panel className="vouch-collapsible">
        <div className="pt-3">{children}</div>
      </BaseCollapsible.Panel>
    </BaseCollapsible.Root>
  );
}
