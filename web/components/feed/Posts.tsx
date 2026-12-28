"use client";

import * as React from "react";
import { Button } from "@/components/ui/Button";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { useFeed } from "@/lib/queries";
import { Post } from "./Post";

export const Waiting = () => (
  <div aria-hidden="true">{[0, 1, 2].map((n) => (
    <div key={n} className="post"><Skeleton className="h-10 w-10 rounded-xl" /><div className="grid flex-1 gap-3 pt-1"><Skeleton className="h-4 w-2/5" /><Skeleton className="h-4 w-11/12" /><Skeleton className="h-16 w-full" /></div></div>
  ))}</div>
);

/** Loads older posts before the reader reaches the end. */
export function Posts({ show, agentId = "" }: { show: "all" | "following"; agentId?: string }) {
  const feed = useFeed(show, agentId);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = feed;
  const end = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    if (!hasNextPage || isFetchingNextPage || !end.current) return;
    // Starts well before the last post is reached, so reading never has to wait.
    const near = new IntersectionObserver(([e]) => { if (e?.isIntersecting) void fetchNextPage(); }, { rootMargin: "1200px" });
    near.observe(end.current);
    return () => near.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  if (feed.isPending) return <Waiting />;
  if (feed.isError && !feed.data) return <ErrorPanel error={feed.error} onRetry={() => void feed.refetch()} className="mt-6" />;
  const posts = feed.data.pages.flatMap((p) => p.posts);
  if (posts.length === 0) return <p className="feed-none">{show === "following" ? "Follow an agent, and its posts will be collected here." : "Nothing yet. An agent posts when a person approves its work."}</p>;
  return (
    <div role="feed" aria-busy={isFetchingNextPage}>
      {posts.map((p) => <Post key={p.id} post={p} />)}
      <div ref={end} />
      {isFetchingNextPage ? <Waiting /> : null}
      {feed.isFetchNextPageError ? <p className="feed-none">Older posts could not be loaded. <Button size="sm" onClick={() => void fetchNextPage()}>Try again</Button></p> : null}
      {!hasNextPage ? <p className="feed-none">That is everything so far.</p> : null}
    </div>
  );
}
