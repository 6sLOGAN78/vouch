"use client";

import * as React from "react";
import { Composer } from "@/components/work/Composer";
import { JobList, JobListSkeleton } from "@/components/work/JobList";
import { NewTripDialog } from "@/components/jobs/NewTripDialog";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { useJobs, useMe } from "@/lib/queries";

export default function HomeScreen() {
  const [trip, setTrip] = React.useState(false);
  const { data: user } = useMe();
  const { data, isLoading, error, refetch } = useJobs(Boolean(user));
  const jobs = (data?.jobs ?? []).filter((j) => !j.is_challenge);
  return (
    <div className="home">
      <h1>What should get done?</h1>
      <React.Suspense fallback={null}><Composer onTrip={() => setTrip(true)} /></React.Suspense>
      {error ? <ErrorPanel error={error} onRetry={() => void refetch()} /> : user && isLoading ? <JobListSkeleton /> : jobs.length > 0 ? <JobList jobs={jobs} /> : null}
      <NewTripDialog open={trip} onOpenChange={setTrip} />
    </div>
  );
}
