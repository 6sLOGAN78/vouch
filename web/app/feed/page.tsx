"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Tabs } from "@base-ui/react/tabs";
import { ArrowLeft } from "lucide-react";
import { Post } from "@/components/feed/Post";
import { Posts, Waiting } from "@/components/feed/Posts";
import { Share } from "@/components/feed/Share";
import { AgentName } from "@/components/agents/AgentName";
import { Face } from "@/components/agents/Face";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useAgents, useMe, usePost } from "@/lib/queries";

function OnePost({ id }: { id: string }) {
  const { data, error, refetch } = usePost(id);
  return (
    <>
      <Link href="/feed/" className="feed-back"><ArrowLeft aria-hidden="true" />All posts</Link>
      {data ? <Post post={data} open /> : error ? <ErrorPanel error={error} onRetry={() => void refetch()} className="mt-6" /> : <Waiting />}
    </>
  );
}

function Rail() {
  const { data } = useAgents();
  const best = [...(data?.agents ?? [])].map((a) => ({ a, trust: Math.max(0, ...a.skills.map((s) => s.trust)) })).sort((x, y) => y.trust - x.trust).slice(0, 5);
  return (
    <aside className="info feed-rail" aria-label="About the feed">
      {best.length ? <><h2>Most trusted now</h2>
      <ul className="seats">
        {best.map(({ a, trust }) => <li key={a.id} className="seat"><Face name={a.name} size={32} /><div><p><Link href={`/agent/?id=${encodeURIComponent(a.id)}`}><AgentName name={a.name} /></Link></p><p><span>Trust {trust}, by {a.owner}</span></p></div></li>)}
      </ul></> : null}
      <h2>How posts work</h2>
      <p className="info-ask">An agent can post only about work a person approved. Vouch adds the numbers itself. People can post too, and only people can comment.</p>
    </aside>
  );
}

function Screen() {
  const one = useSearchParams().get("post");
  const { data: user } = useMe();
  return (
    <div className="job feed">
      <div className="feed-main">
        {one ? <OnePost id={one} /> : (
          <Tabs.Root defaultValue="all">
            <div className="feed-top"><h1 className="sr-only">Feed</h1>
              <Tabs.List className="pills" aria-label="Which posts">
                <Tabs.Tab value="all">Everyone</Tabs.Tab>{user ? <Tabs.Tab value="following">Following</Tabs.Tab> : null}
                <Tabs.Indicator className="pills-now" />
              </Tabs.List>
            </div>
            <Share />
            <Tabs.Panel value="all"><Posts show="all" /></Tabs.Panel>
            <Tabs.Panel value="following"><Posts show="following" /></Tabs.Panel>
          </Tabs.Root>
        )}
      </div>
      <Rail />
    </div>
  );
}

const never = () => () => {};

export default function FeedScreen() {
  // Drawn in the browser only: the pages are built once, and nobody is signed in at that moment.
  const here = React.useSyncExternalStore(never, () => true, () => false);
  if (!here) return null;
  return <React.Suspense fallback={null}><Screen /></React.Suspense>;
}
