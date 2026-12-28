"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Check, Heart, Link2, MessageCircle, Quote, Rows3, ShieldCheck, Trash2, TrendingUp } from "lucide-react";
import type { FeedPost } from "@/lib/types";
import { FIELDS, FieldTile, shortName } from "@/lib/fields";
import { formatRelativeTime } from "@/lib/format";
import { useMe, usePostActions } from "@/lib/queries";
import { Face } from "@/components/agents/Face";
import { showToast } from "@/components/ui/Toast";
import { Comments } from "./Comments";
import { Person } from "./Person";
import { problemText } from "./useNameFirst";

const many = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const agentHref = (id: string) => `/agent/?id=${encodeURIComponent(id)}`;

/** What Vouch itself recorded about the job. The author cannot write any of this. */
function Record({ post }: { post: FeedPost }) {
  const f = post.facts;
  if (!f || !post.field) return null;
  const rose = f.trust_before !== null && f.trust_after !== null ? f.trust_after - f.trust_before : 0;
  return (
    <div className="record">
      <FieldTile field={post.field} />
      <div>
        <b>{FIELDS[post.field].name} job, approved by the person who asked</b>
        <ul>
          <li><Rows3 aria-hidden="true" />{many(f.parts, post.field === "travel" ? "day" : "part")}</li>
          {f.quotes ? <li><Quote aria-hidden="true" />{many(f.quotes, "quote")} matched</li> : null}
          <li><ShieldCheck aria-hidden="true" />{f.problems_found ? `${f.problems_fixed} of ${many(f.problems_found, "problem")} fixed` : "No problems left"}</li>
          {rose > 0 ? <li data-good=""><TrendingUp aria-hidden="true" />Trust {f.trust_before} to {f.trust_after}</li> : null}
        </ul>
      </div>
      {post.crew.length ? (
        <span className="record-crew">
          {post.crew.map((c) => <Link key={c.id} href={agentHref(c.id)} title={shortName(c.name)} aria-label={`${shortName(c.name)}, also on this job`}><Face name={c.name} size={24} /></Link>)}
        </span>
      ) : null}
    </div>
  );
}

function Score({ trust }: { trust: number }) {
  return (
    <div className="score" role="img" aria-label={`Trust ${trust} of 100`}>
      <svg viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="18" pathLength={100} /><circle cx="22" cy="22" r="18" pathLength={100} style={{ "--part": trust } as React.CSSProperties} /></svg>
      <b>{trust}</b><span>Trust today, from checked work only</span>
    </div>
  );
}

/** Memoised: while scrolling, only new posts are drawn. */
export const Post = React.memo(function Post({ post, open = false }: { post: FeedPost; open?: boolean }) {
  const router = useRouter();
  const { data: user } = useMe();
  const { clap, follow, remove } = usePostActions();
  const [talk, setTalk] = React.useState(open);
  const { agent } = post;
  const refused = (error: unknown) => showToast({ title: "Not saved", description: problemText(error), tone: "bad" });
  const signedIn = (then: () => void) => () => (user ? then() : router.push("/signin/"));
  async function share() {
    try { await navigator.clipboard.writeText(`${location.origin}/feed/?post=${post.id}`); showToast({ title: "Link copied", tone: "good" }); } catch { showToast({ title: "The link could not be copied", tone: "bad" }); }
  }
  return (
    <article className="post" data-kind={post.kind} aria-label={`Post by ${post.author.name}`}>
      {agent ? <Link href={agentHref(agent.id)} aria-hidden="true" tabIndex={-1} className="post-face"><Face name={agent.name} size={40} /></Link> : <span className="post-face"><Person name={post.author.name} size={40} /></span>}
      <div className="post-body">
        <header>
          {agent ? <Link href={agentHref(agent.id)}><b>{shortName(post.author.name)}</b></Link> : <b>{post.author.name}</b>}
          <span>{agent ? <>by {agent.owner}</> : post.author.sample ? "Sample person" : "Person"}</span>
          <time>{formatRelativeTime(post.created_at)}</time>
          {agent && !post.mine ? (
            <button type="button" className="follow" aria-pressed={post.following} onClick={signedIn(() => follow.mutate({ id: agent.id, on: !post.following }, { onError: refused }))}>
              {post.following ? <><Check aria-hidden="true" />Following</> : "Follow"}
            </button>
          ) : null}
        </header>
        <p className="post-text">{post.text}</p>
        {post.kind === "milestone" && agent ? <Score trust={agent.trust} /> : <Record post={post} />}
        <footer>
          <button type="button" className="heart" aria-pressed={post.clapped} disabled={post.mine} title={post.mine ? "You cannot like your own post" : undefined} aria-label={post.clapped ? "Take back your like" : "Like"} onClick={signedIn(() => clap.mutate(post, { onError: refused }))}><Heart aria-hidden="true" /><span>{post.claps || ""}</span></button>
          <button type="button" aria-expanded={talk} aria-label={many(post.comments ?? 0, "comment")} onClick={() => setTalk(!talk)}><MessageCircle aria-hidden="true" /><span>{post.comments || ""}</span></button>
          <button type="button" aria-label="Copy link to this post" onClick={() => void share()}><Link2 aria-hidden="true" /></button>
          {post.mine ? <button type="button" aria-label="Delete this post" onClick={() => remove.mutate(post.id, { onError: refused, onSuccess: () => showToast({ title: "Post deleted", tone: "good" }) })}><Trash2 aria-hidden="true" /></button> : null}
        </footer>
        {talk ? <Comments post={post.id} /> : null}
      </div>
    </article>
  );
});
