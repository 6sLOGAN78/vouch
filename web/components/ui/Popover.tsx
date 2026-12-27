"use client";

import * as React from "react";
import { Popover as BasePopover } from "@base-ui/react/popover";
import { cn } from "@/lib/cn";

export interface PopoverProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  trigger: React.ReactElement;
  align?: "start" | "center" | "end";
  side?: "bottom" | "top";
  sideOffset?: number;
  className?: string;
  children: React.ReactNode;
}

export function Popover({
  open,
  onOpenChange,
  trigger,
  align = "end",
  side = "bottom",
  sideOffset = 8,
  className,
  children,
}: PopoverProps) {
  return (
    <BasePopover.Root open={open} onOpenChange={onOpenChange}>
      <BasePopover.Trigger render={trigger} />
      <BasePopover.Portal>
        <BasePopover.Positioner side={side} align={align} sideOffset={sideOffset} className="z-50">
          <BasePopover.Popup
            className={cn(
              "vouch-popup max-w-[calc(100vw-24px)] rounded-[14px] border border-edge bg-surface p-3 text-ink",
              className
            )}
            style={{ boxShadow: "var(--shadow-floating)" }}
          >
            {children}
          </BasePopover.Popup>
        </BasePopover.Positioner>
      </BasePopover.Portal>
    </BasePopover.Root>
  );
}
