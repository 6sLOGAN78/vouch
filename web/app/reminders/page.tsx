"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Bell, BellRing } from "lucide-react";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Field, TextInput } from "@/components/ui/Field";
import { RowsLoading } from "@/components/ui/Skeleton";
import { api } from "@/lib/api";
import { takeAsk } from "@/lib/ask";
import { useJob, useMe, useMeta, useNewPerson, useReminderControl, useReminders } from "@/lib/queries";
import { forInput, readReminder } from "@/lib/remind";

const when = (ts: number) => new Date(ts * 1000).toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function NewReminder() {
  const params = useSearchParams();
  const opened = params.get("new"), jobId = params.get("job");
  const { data: job } = useJob(jobId);
  const { data: user } = useMe();
  const change = useNewPerson();
  const { add } = useReminderControl();
  const [text, setText] = React.useState("");
  const [due, setDue] = React.useState("");
  const [error, setError] = React.useState<unknown>(null);

  // A sentence typed in any ask box arrives here, already read. The time can still be changed.
  React.useEffect(() => {
    const read = readReminder(opened ? takeAsk() : "");
    if (read.text) setText(read.text);
    setDue((d) => (read.due ? forInput(read.due) : d || forInput(new Date(Date.now() + 3_600_000))));
  }, [opened]);
  React.useEffect(() => { if (job) setText((t) => t || `Look at "${job.title}"`.slice(0, 200)); }, [job]);

  const save = async () => {
    setError(null);
    try {
      if (!user) change(await api.signInGuest());
      await add.mutateAsync({ text: text.trim(), due_at: new Date(due).getTime() / 1000, ...(jobId ? { job_id: jobId } : {}) });
      setText("");
    } catch (e) { setError(e); }
  };

  return (
    <form className="remind" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <Field label="Remind me to" htmlFor="remind-text"><TextInput id="remind-text" required maxLength={200} value={text} placeholder="Send the signed contract back" onChange={(e) => setText(e.target.value)} /></Field>
      <Field label="When" htmlFor="remind-due"><TextInput id="remind-due" type="datetime-local" required value={due} onChange={(e) => setDue(e.target.value)} /></Field>
      <Button type="submit" variant="primary" loading={add.isPending} disabled={!text.trim() || !due}>Set reminder</Button>
      {error ? <p role="alert" className="type-small text-red">{problemText(error)}</p> : null}
    </form>
  );
}

export default function RemindersScreen() {
  const { data: user } = useMe();
  const { data: meta } = useMeta();
  const { data, error, refetch } = useReminders(Boolean(user));
  const { remove } = useReminderControl();
  const list = data?.reminders ?? [];
  const waiting = list.filter((r) => r.sent_at === null), sent = list.filter((r) => r.sent_at !== null);
  const where = data?.by_email ? `Reminders arrive in Vouch and at ${user?.email}.`
    : meta?.mail && user && !user.guest ? "Reminders arrive in Vouch. Confirm your address under Emails in the account menu to get them by email too."
      : meta?.mail ? "Reminders arrive in Vouch. Sign in with an email address to get them by email too." : "Reminders arrive in Vouch, under the bell.";
  const rows = (items: typeof list, sentAlready: boolean) => (
    <ul className="vouch-list">{items.map((r) => (
      <li key={r.id}>{sentAlready ? <BellRing aria-hidden="true" /> : <Bell aria-hidden="true" />}<div><b>{r.text}</b><small>{sentAlready ? `Sent ${when(r.sent_at!)}` : when(r.due_at)}</small></div>
        {r.job_id ? <Link className="text-link" href={`/job/?id=${encodeURIComponent(r.job_id)}`}>Open the job</Link> : null}
        <Button size="sm" variant="ghost" aria-label={`Remove: ${r.text}`} loading={remove.isPending && remove.variables === r.id} onClick={() => remove.mutate(r.id)}>Remove</Button></li>
    ))}</ul>
  );
  return (
    <div className="wide">
      <header className="page-top"><h1>Reminders</h1><p>{where}</p></header>
      <React.Suspense fallback={null}><NewReminder /></React.Suspense>
      {error && !data ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : user && !data ? <RowsLoading /> : (
        <>
          <section aria-labelledby="waiting-name"><h2 id="waiting-name" className="vouch-h">Coming up</h2>
            {waiting.length ? rows(waiting, false) : <Empty title={sent.length ? "Nothing coming up" : "No reminders yet"} description={'You can also type "remind me to call the bank tomorrow at 9" in any ask box. A job that waits an hour for your answer reminds you by itself.'} />}</section>
          {sent.length ? <section aria-labelledby="sent-name"><h2 id="sent-name" className="vouch-h">Sent</h2>{rows(sent, true)}</section> : null}
        </>
      )}
    </div>
  );
}
