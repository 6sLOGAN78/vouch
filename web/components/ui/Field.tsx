"use client";

import * as React from "react";
import { Field as BaseField } from "@base-ui/react/field";
import { cn } from "@/lib/cn";

export interface FieldProps {
  label: string;
  htmlFor?: string;
  description?: string;
  error?: string | null;
  required?: boolean;
  className?: string;
  children: React.ReactNode;
}

export function Field({
  label,
  htmlFor,
  description,
  error,
  required,
  className,
  children,
}: FieldProps) {
  return (
    <BaseField.Root invalid={Boolean(error)} className={cn("flex flex-col gap-1.5", className)}>
      <BaseField.Label htmlFor={htmlFor} className="type-small text-ink font-medium">
        {label}
        {required ? <span className="text-red ml-0.5" aria-hidden="true">*</span> : null}
      </BaseField.Label>
      {children}
      {description && !error ? (
        <BaseField.Description className="type-caption text-ink-soft">
          {description}
        </BaseField.Description>
      ) : null}
      {error ? (
        <BaseField.Error match className="type-caption text-red font-medium">
          {error}
        </BaseField.Error>
      ) : null}
    </BaseField.Root>
  );
}

const INPUT_BASE =
  "w-full min-h-11 rounded-[10px] border border-edge-strong bg-surface px-3.5 py-2.5 text-base sm:text-[0.9375rem] text-ink placeholder:text-ink-soft/75 transition-colors duration-150 focus:border-metal focus:outline-none focus-visible:outline-2 focus-visible:outline-metal focus-visible:outline-offset-0 disabled:bg-surface-subtle disabled:text-ink-soft";

export const TextInput = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(function TextInput({ className, ...props }, ref) {
  return <input ref={ref} className={cn(INPUT_BASE, className)} {...props} />;
});

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(function Textarea({ className, rows = 3, ...props }, ref) {
  return (
    <textarea
      ref={ref}
      rows={rows}
      className={cn(INPUT_BASE, "min-h-24 resize-y leading-relaxed", className)}
      {...props}
    />
  );
});
