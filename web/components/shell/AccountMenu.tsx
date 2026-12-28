"use client";

import * as React from "react";
import Link from "next/link";
import { Activity, Brain, LogIn, LogOut, Mail, ShieldCheck } from "lucide-react";
import { Face } from "@/components/agents/Face";
import { EmailChoices } from "@/components/shell/EmailChoices";
import { Popover } from "@/components/ui/Popover";
import { Button } from "@/components/ui/Button";
import { showToast } from "@/components/ui/Toast";
import { useSignInDemo, useSignOut } from "@/lib/queries";
import { api, isApiError } from "@/lib/api";
import type { Meta, User } from "@/lib/types";

export function AccountMenu({ user, meta }: { user: User | null | undefined; meta: Meta | undefined }) {
  const [open, setOpen] = React.useState(false);
  const [mailOpen, setMailOpen] = React.useState(false);
  const signInDemo = useSignInDemo();
  const signOut = useSignOut();

  const handleDemo = () => {
    signInDemo.mutate(undefined, {
      onSuccess: (u) => {
        showToast({ title: "Signed in as demo user", description: u.email, tone: "good" });
        setOpen(false);
      },
      onError: (err) => {
        showToast({
          title: isApiError(err) ? err.problem.title : "Could not sign in",
          description: isApiError(err) ? err.problem.detail : "Try again.",
          tone: "bad",
        });
      },
    });
  };

  const handleSignOut = () => {
    signOut.mutate(undefined, {
      onSuccess: () => {
        showToast({ title: "Signed out", tone: "neutral" });
        setOpen(false);
      },
    });
  };

  const handleForget = async () => {
    try {
      const { deleted } = await api.forgetMe();
      showToast({ title: deleted ? "Forgotten" : "Agents know nothing about you", description: deleted ? `${deleted} ${deleted === 1 ? "note" : "notes"} deleted.` : undefined, tone: "good" });
      setOpen(false);
    } catch (e) {
      showToast({ title: "Nothing was deleted", description: isApiError(e) ? e.problem.detail : "Try again.", tone: "bad" });
    }
  };

  if (!user) {
    return (
      <div className="flex items-center gap-2">
        {meta?.local_demo ? (
          <Button variant="primary" size="sm" loading={signInDemo.isPending} onClick={handleDemo}>
            Continue as demo user
          </Button>
        ) : (
          <Link
            href="/signin/"
            className="vouch-pressable inline-flex min-h-11 sm:min-h-9 items-center gap-1.5 rounded-lg border border-accent bg-accent px-3.5 text-sm font-medium text-on-accent hover:bg-accent-hover"
          >
            <LogIn className="h-4 w-4" aria-hidden="true" />
            Sign in
          </Link>
        )}
      </div>
    );
  }

  return (
    <>
    {meta?.mail && !user.guest ? <EmailChoices user={user} open={mailOpen} onOpenChange={setMailOpen} /> : null}
    <Popover
      open={open}
      onOpenChange={setOpen}
      align="start"
      className="w-72 p-2"
      side="top"
      trigger={
        <button type="button" aria-label={`${user.email.split("@")[0]}, account menu`} className="side-link min-w-0 flex-1 cursor-pointer">
          <Face name={user.email} size={28} />
          <span className="truncate">{user.email.split("@")[0]}</span>
        </button>
      }
    >
      <div className="px-2.5 py-2 border-b border-edge">
        <p className="type-small font-medium text-ink truncate">{user.guest ? "Your own guest account" : user.email}</p>
        <div className="mt-1 flex flex-wrap items-center gap-2 type-caption text-ink-soft">
          {user.role === "admin" ? (
            <span className="inline-flex items-center gap-1 text-accent-text font-medium">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Admin
            </span>
          ) : (
            <span>{user.guest ? "No email or password. It ends when you sign out." : "Member"}</span>
          )}
          {user.owner ? <span>Owner: {user.owner.name}</span> : null}
        </div>
      </div>

      <div className="mt-1.5 flex flex-col gap-0.5">
        {user.role === "admin" ? (
          <Link
            href="/monitoring/"
            onClick={() => setOpen(false)}
            className="flex min-h-10 items-center gap-2.5 rounded-[8px] px-2.5 py-2 text-sm text-ink hover:bg-surface-subtle"
          >
            <Activity className="h-4 w-4 text-ink-soft" aria-hidden="true" />
            Monitoring
          </Link>
        ) : null}
        {meta?.mail && !user.guest ? (
          <button
            type="button"
            onClick={() => { setOpen(false); setMailOpen(true); }}
            className="flex min-h-10 w-full items-center gap-2.5 rounded-[8px] px-2.5 py-2 text-left text-sm text-ink hover:bg-surface-subtle cursor-pointer"
          >
            <Mail className="h-4 w-4 text-ink-soft" aria-hidden="true" />
            Emails from Vouch
          </button>
        ) : null}
        <button
          type="button"
          onClick={handleForget}
          className="flex min-h-10 w-full items-center gap-2.5 rounded-[8px] px-2.5 py-2 text-left text-sm text-ink hover:bg-surface-subtle cursor-pointer"
        >
          <Brain className="h-4 w-4 text-ink-soft" aria-hidden="true" />
          Forget what agents know about me
        </button>
        <button
          type="button"
          onClick={handleSignOut}
          disabled={signOut.isPending}
          className="flex min-h-10 w-full items-center gap-2.5 rounded-[8px] px-2.5 py-2 text-left text-sm text-ink hover:bg-surface-subtle cursor-pointer disabled:opacity-50"
        >
          <LogOut className="h-4 w-4 text-ink-soft" aria-hidden="true" />
          Sign out
        </button>
      </div>
    </Popover>
    </>
  );
}
