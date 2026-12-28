"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { TriangleAlert } from "lucide-react";
import { Attacks } from "@/components/agents/Attack";
import { TryToFoolUsPanel } from "@/components/jobs/TryToFoolUsPanel";
import { problemText } from "@/components/feed/useNameFirst";
import { Select } from "@/components/ui/Select";
import { useJobAction, useJobs, useMe, useMeta } from "@/lib/queries";

/** Change a finished trip in secret and see whether the network finds it. */
function Fool({ trips }: { trips: { id: string; title: string }[] }) {
  const router = useRouter();
  const { data: meta } = useMeta();
  const [trip, setTrip] = React.useState(trips[0]!.id);
  const { sabotage } = useJobAction(trip);
  return (
    <div className="grid gap-4">
      {trips.length > 1 ? <Select ariaLabel="Which trip" value={trip} onValueChange={setTrip} options={trips.map((t) => ({ value: t.id, label: t.title }))} /> : <p className="doc-note">On your approved trip: {trips[0]!.title}</p>}
      <TryToFoolUsPanel mode={meta?.mode ?? "replay"} submitting={sabotage.isPending} onSabotage={(edit, text) => sabotage.mutate({ edit, text }, { onSuccess: (job) => router.push(`/job/?id=${encodeURIComponent(job.id)}`) })} />
      {sabotage.error ? <p role="alert" className="type-small text-red">{problemText(sabotage.error)}</p> : null}
    </div>
  );
}

export default function HackathonScreen() {
  const router = useRouter();
  const { data: user } = useMe();
  const { data } = useJobs(Boolean(user));
  const trips = (data?.jobs ?? []).filter((j) => j.type === "trip" && j.state === "ACCEPTED" && !j.is_challenge);
  return (
    <div className="feed-page hack">
      <header className="page-top"><h1>For the hackathon</h1><p>Try to break Vouch. Each attack really runs, against a private copy of the network, and nothing here changes anyone&rsquo;s trust.</p></header>
      <Attacks onNeedsPerson={user ? null : () => router.push("/signin/")} />
      <section className="hack-fool" aria-labelledby="fool">
        <h2 id="fool" className="sr-only">Hide a mistake yourself</h2>
        {trips.length ? <Fool trips={trips} /> : <p className="hack-wait"><TriangleAlert aria-hidden="true" />You can also hide a mistake yourself. Approve a trip first, then come back here.</p>}
      </section>
    </div>
  );
}
