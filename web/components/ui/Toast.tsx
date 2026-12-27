"use client";

import * as React from "react";
import { Toast as BaseToast } from "@base-ui/react/toast";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "@/lib/cn";

export type ToastTone = "neutral" | "good" | "warning" | "bad";

interface ToastData {
  tone?: ToastTone;
}

export const toastManager = BaseToast.createToastManager<ToastData>();

export function showToast(options: {
  title: string;
  description?: string;
  tone?: ToastTone;
}) {
  toastManager.add({
    title: options.title,
    description: options.description,
    data: { tone: options.tone ?? "neutral" },
  });
}

function ToastIcon({ tone }: { tone: ToastTone }) {
  switch (tone) {
    case "good":
      return <CheckCircle2 className="h-4 w-4 shrink-0 text-green mt-0.5" aria-hidden="true" />;
    case "bad":
      return <AlertCircle className="h-4 w-4 shrink-0 text-red mt-0.5" aria-hidden="true" />;
    case "warning":
      return <AlertCircle className="h-4 w-4 shrink-0 text-warn mt-0.5" aria-hidden="true" />;
    default:
      return <Info className="h-4 w-4 shrink-0 text-accent-text mt-0.5" aria-hidden="true" />;
  }
}

function ToastList() {
  const { toasts } = BaseToast.useToastManager();

  return (
    <BaseToast.Portal>
      <BaseToast.Viewport
        aria-label="Status notices"
        className="fixed bottom-4 right-4 z-[60] flex w-[min(380px,calc(100vw-32px))] flex-col gap-2.5 outline-none"
      >
        {toasts.map((toast) => {
          const data = toast.data as ToastData | undefined;
          const tone = data?.tone ?? "neutral";
          return (
            <BaseToast.Root
              key={toast.id}
              toast={toast}
              className={cn(
                "vouch-popup flex items-start justify-between gap-3 rounded-[12px] border border-edge bg-surface p-3.5 text-ink"
              )}
              style={{ boxShadow: "var(--shadow-floating)" }}
            >
              <div className="flex items-start gap-2.5 min-w-0">
                <ToastIcon tone={tone} />
                <BaseToast.Content className="min-w-0">
                  {toast.title ? (
                    <BaseToast.Title className="type-small text-ink font-medium">
                      {toast.title}
                    </BaseToast.Title>
                  ) : null}
                  {toast.description ? (
                    <BaseToast.Description className="type-caption text-ink-soft mt-0.5">
                      {toast.description}
                    </BaseToast.Description>
                  ) : null}
                </BaseToast.Content>
              </div>
              <BaseToast.Close
                aria-label="Dismiss notice"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] text-ink-soft hover:bg-surface-subtle hover:text-ink cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </BaseToast.Close>
            </BaseToast.Root>
          );
        })}
      </BaseToast.Viewport>
    </BaseToast.Portal>
  );
}

export function VouchToastProvider({ children }: { children: React.ReactNode }) {
  return (
    <BaseToast.Provider toastManager={toastManager} timeout={4500} limit={3}>
      {children}
      <ToastList />
    </BaseToast.Provider>
  );
}
