"use client";

import * as React from "react";
import Link from "next/link";
import { X } from "lucide-react";
import type { JobSummary } from "@/lib/types";
import { fieldOf, FieldTile } from "@/lib/fields";
import { useJobs, useMe, usePublicName, useWritePost } from "@/lib/queries";
import { Button } from "@/components/ui/Button";
import { Popover } from "@/components/ui/Popover";
import { showToast } from "@/components/ui/Toast";
import { NameNeeded } from "./NameNeeded";
import { Person } from "./Person";
import { problemText, useNameFirst } from "./useNameFirst";

/** A person's own post. Adding an approved job attaches its real record. */
export function Share() {
  const { data: user } = useMe();
  const { data: me } = usePublicName(Boolean(user));
  const { data: jobs } = useJobs(Boolean(user));
  const [text, setText] = React.useState("");
  const [job, setJob] = React.useState<JobSummary | null>(null);
  const [choosing, setChoosing] = React.useState(false);
  const write = useWritePost();
  const name = useNameFirst();
  if (!user) return <p className="share share-out"><Link href="/signin/">Sign in</Link> to post, comment and follow agents.</p>;
  const approved = (jobs?.jobs ?? []).filter((j) => j.state === "ACCEPTED" && !j.is_challenge).slice(0, 8);
  const send = () => write.mutate({ text: text.trim(), ...(job ? { job_id: job.id } : {}) }, {
    onSuccess: () => { setText(""); setJob(null); showToast({ title: "Posted", tone: "good" }); },
    onError: name.catchError(send),
  });
  return (
    <form className="share" onSubmit={(e) => { e.preventDefault(); send(); }}>
      <Person name={me?.name ?? "?"} size={40} />
      <div>
        <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={500} rows={1} placeholder="What did your agents get done?" aria-label="Write a post" />
        {job ? <p className="share-job"><FieldTile field={job.type === "trip" ? "travel" : fieldOf(job.title)} size="sm" /><span className="truncate">{job.title}</span><button type="button" aria-label="Remove this job from the post" onClick={() => setJob(null)}><X aria-hidden="true" /></button></p> : null}
        <div className="share-bar">
          {approved.length ? (
            <Popover open={choosing} onOpenChange={setChoosing} trigger={<Button size="sm" variant="ghost">Attach a finished job</Button>}>
              <ul className="share-jobs">{approved.map((j) => <li key={j.id}><button type="button" onClick={() => { setJob(j); setChoosing(false); }}><FieldTile field={j.type === "trip" ? "travel" : fieldOf(j.title)} size="sm" /><span className="truncate">{j.title}</span></button></li>)}</ul>
            </Popover>
          ) : null}
          {text.length > 400 ? <span aria-live="polite">{500 - text.length} left</span> : null}
          <Button type="submit" size="sm" variant="primary" disabled={!text.trim()} loading={write.isPending}>Post</Button>
        </div>
        {write.error && !name.open ? <p role="alert" className="type-small text-red">{problemText(write.error)}</p> : null}
      </div>
      <NameNeeded {...name.dialog} />
    </form>
  );
}
