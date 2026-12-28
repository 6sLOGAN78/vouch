"use client";

import * as React from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Switch } from "@/components/ui/Switch";
import { api } from "@/lib/api";
import type { MailChoices, User } from "@/lib/types";

const CHOICES: [keyof MailChoices, string, string][] = [
  ["job_needs_you", "A job needs you", "When something waits for your yes or no."],
  ["job_finished", "A job has finished", "One email for each finished job."],
  ["weekly_summary", "Weekly summary", "On Mondays, how many jobs you started."],
];

export function EmailChoices({ user, open, onOpenChange }: { user: User; open: boolean; onOpenChange: (open: boolean) => void }) {
  const [choices, setChoices] = React.useState<MailChoices | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [asked, setAsked] = React.useState(false);
  const [error, setError] = React.useState<unknown>(null);

  React.useEffect(() => {
    if (open && user.verified) api.getMailChoices().then(setChoices, setError);
  }, [open, user.verified]);

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await work(); } catch (e) { setError(e); } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="sm" title="Emails from Vouch" description={user.verified ? `Sent to ${user.email}. All of them are off until you turn them on.` : "Confirm your address first, so we never write to the wrong person."}>
      {error ? <ErrorPanel error={error} /> : null}
      {user.verified ? (
        CHOICES.map(([key, label, description]) => (
          <Switch key={key} label={label} description={description} checked={choices?.[key] ?? false} disabled={!choices || busy}
            onCheckedChange={(on) => { if (choices) void run(async () => setChoices(await api.setMailChoices({ ...choices, [key]: on }))); }} />
        ))
      ) : asked ? (
        <p role="status" className="type-small text-ink-soft">Check your inbox for the link. It works for one day.</p>
      ) : (
        <Button variant="primary" loading={busy} onClick={() => void run(async () => { await api.askMailLink("confirm", user.email); setAsked(true); })}>Send me the link</Button>
      )}
    </Dialog>
  );
}
