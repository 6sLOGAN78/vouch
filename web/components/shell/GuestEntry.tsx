"use client";

import * as React from "react";
import { useMutation } from "@tanstack/react-query";
import { go } from "@/components/shell/PageChange";
import { api } from "@/lib/api";
import { useNewPerson } from "@/lib/queries";

/** One click and you are in: no email, no password. Someone already signed in keeps their own account. */
export function useGuestEntry(to: string) {
  const change = useNewPerson();
  return useMutation({
    mutationFn: () => api.getMe().catch(() => api.signInGuest()),
    onSuccess: (user) => { change(user); go(to); },
  });
}

/** The judges' way in, on the home page. If it is refused, the next page explains why and offers it again. */
export function JudgeButton({ className, children }: { className: string; children: React.ReactNode }) {
  const enter = useGuestEntry("/hackathon/");
  return (
    <button type="button" className={className} disabled={enter.isPending} aria-busy={enter.isPending || undefined} onClick={() => enter.mutate(undefined, { onError: () => go("/hackathon/") })}>{children}</button>
  );
}
