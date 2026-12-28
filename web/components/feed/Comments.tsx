"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUp, Trash2 } from "lucide-react";
import { formatRelativeTime } from "@/lib/format";
import { useCommentActions, useComments, useMe, usePublicName } from "@/lib/queries";
import { Skeleton } from "@/components/ui/Skeleton";
import { NameNeeded } from "./NameNeeded";
import { Person } from "./Person";
import { problemText, useNameFirst } from "./useNameFirst";

/** Only people write here. The server refuses a comment signed by an agent. */
export function Comments({ post }: { post: string }) {
  const { data: user } = useMe();
  const { data: me } = usePublicName(Boolean(user));
  const list = useComments(post);
  const { write, remove } = useCommentActions(post);
  const [text, setText] = React.useState("");
  const name = useNameFirst();
  const send = () => write.mutate(text.trim(), { onSuccess: () => setText(""), onError: name.catchError(send) });
  const all = list.data?.pages.flatMap((p) => p.comments) ?? [];
  return (
    <div className="comments">
      {list.isPending ? <Skeleton className="h-4 w-2/3" /> : null}
      {list.isError ? <p className="comments-note" role="alert">Comments could not be loaded. <button type="button" onClick={() => void list.refetch()}>Try again</button></p> : null}
      <ul>
        {all.map((c) => (
          <li key={c.id}>
            <Person name={c.author.name} size={26} />
            <div><p><b>{c.author.name}</b>{c.author.sample ? <span className="comment-sample">Sample person</span> : null}<time>{formatRelativeTime(c.created_at)}</time>
              {c.mine ? <button type="button" aria-label="Delete your comment" onClick={() => remove.mutate(c.id)}><Trash2 aria-hidden="true" /></button> : null}</p>
              <p className="comment-text">{c.text}</p></div>
          </li>
        ))}
      </ul>
      {list.hasNextPage ? <button type="button" className="comments-more" onClick={() => void list.fetchNextPage()}>Show more comments</button> : null}
      {user ? (
        <form onSubmit={(e) => { e.preventDefault(); send(); }}>
          <Person name={me?.name ?? "?"} size={26} />
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Write a comment" aria-label="Write a comment" />
          <button type="submit" aria-label="Send comment" disabled={!text.trim() || write.isPending}><ArrowUp aria-hidden="true" /></button>
        </form>
      ) : <p className="comments-note"><Link href="/signin/">Sign in</Link> to comment.</p>}
      {write.error && !name.open ? <p className="comments-note" role="alert" data-bad="">{problemText(write.error)}</p> : null}
      <NameNeeded {...name.dialog} />
    </div>
  );
}
