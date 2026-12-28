"use client";

import * as React from "react";
import { isApiError } from "@/lib/api";
import { useSetPublicName } from "@/lib/queries";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextInput } from "@/components/ui/Field";

/** Asked once, just before the first post or comment. */
export function NameNeeded({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [name, setName] = React.useState("");
  const save = useSetPublicName();
  function send(e: React.FormEvent) {
    e.preventDefault();
    save.mutate(name.trim(), { onSuccess: onDone });
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()} title="What should people call you?" description="This name is shown on your posts and comments. Your email address never is." size="sm">
      <form onSubmit={send} className="grid gap-4">
        <div className="grid gap-1.5">
          <label htmlFor="public-name" className="type-small font-medium">Public name</label>
          <TextInput id="public-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={40} autoComplete="nickname" autoFocus />
          {save.error ? <p role="alert" className="type-small text-red">{isApiError(save.error) ? save.error.problem.detail : "That did not work. Try again."}</p> : null}
        </div>
        <div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Not now</Button><Button type="submit" variant="primary" disabled={name.trim().length < 2} loading={save.isPending}>Save and send</Button></div>
      </form>
    </Dialog>
  );
}
