"use client";

import * as React from "react";
import { Check, Loader2 } from "lucide-react";
import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "danger-subtle";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  /** Shows a tick in place of the label. */
  done?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-accent text-on-accent border border-accent hover:bg-accent-hover disabled:opacity-50",
  secondary:
    "bg-surface text-ink border border-edge-strong hover:bg-surface-subtle disabled:opacity-50",
  ghost:
    "bg-transparent text-ink-soft border border-transparent hover:bg-surface-subtle hover:text-ink disabled:opacity-50",
  danger:
    "bg-red text-on-fill border border-red hover:bg-red-hover disabled:opacity-50",
  "danger-subtle":
    "bg-red-tint text-red border border-red/25 hover:bg-red/15 disabled:opacity-50",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "min-h-11 sm:min-h-9 px-3.5 text-sm gap-1.5",
  md: "min-h-11 px-4 text-[0.9375rem] gap-2",
  lg: "min-h-12 px-5 text-base gap-2",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    className,
    variant = "secondary",
    size = "md",
    loading = false,
    done = false,
    disabled,
    type = "button",
    children,
    ...props
  },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      data-state={loading ? "busy" : done ? "done" : "idle"}
      aria-busy={loading || undefined}
      className={cn(
        "vouch-pressable vouch-button relative inline-flex items-center justify-center rounded-lg font-medium whitespace-nowrap cursor-pointer disabled:cursor-not-allowed",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className
      )}
      {...props}
    >
      <span className="vouch-button-label inline-flex items-center gap-[inherit]">{children}</span>
      <span className="vouch-button-icon vouch-button-busy" aria-hidden="true"><Loader2 className="h-4 w-4 animate-spin" /></span>
      <span className="vouch-button-icon vouch-button-done" aria-hidden="true"><Check className="h-4 w-4" /></span>
    </button>
  );
});
