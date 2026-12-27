"use client";

import * as React from "react";
import Link from "next/link";
import { Briefcase, ChevronRight, FlaskConical, LogIn, Plus } from "lucide-react";
import { useJobs, useMe, useMeta, useSignInDemo } from "@/lib/queries";
import { describeJobState, formatRelativeTime, isJobUnfinished } from "@/lib/format";
import { isApiError } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { Status } from "@/components/ui/Status";
import { Tabs } from "@/components/ui/Tabs";
import { Skeleton } from "@/components/ui/Skeleton";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { showToast } from "@/components/ui/Toast";
import { NewTripDialog } from "@/components/jobs/NewTripDialog";

type JobFilter = "all" | "needs_you" | "active" | "finished";

export default function JobsPage() {
  const [filter, setFilter] = React.useState<JobFilter>("all");
  const [newTripOpen, setNewTripOpen] = React.useState(false);

  const { data: meta } = useMeta();
  const { data: user, isLoading: meLoading } = useMe();
  const signInDemo = useSignInDemo();

  const {
    data: jobsData,
    isLoading: jobsLoading,
    error: jobsError,
    refetch,
  } = useJobs(Boolean(user));

  const jobs = jobsData?.jobs ?? [];

  const counts = React.useMemo(() => {
    let needsYou = 0;
    let active = 0;
    let finished = 0;
    for (const j of jobs) {
      if (j.needs_you) needsYou += 1;
      if (isJobUnfinished(j.state)) active += 1;
      else finished += 1;
    }
    return { all: jobs.length, needs_you: needsYou, active, finished };
  }, [jobs]);

  const filtered = React.useMemo(() => {
    switch (filter) {
      case "needs_you":
        return jobs.filter((j) => j.needs_you);
      case "active":
        return jobs.filter((j) => isJobUnfinished(j.state));
      case "finished":
        return jobs.filter((j) => !isJobUnfinished(j.state));
      default:
        return jobs;
    }
  }, [jobs, filter]);

  const handleDemoSignIn = () => {
    signInDemo.mutate(undefined, {
      onSuccess: () => showToast({ title: "Signed in as demo user", tone: "good" }),
      onError: (err) =>
        showToast({
          title: isApiError(err) ? err.problem.title : "Could not sign in",
          description: isApiError(err) ? err.problem.detail : "Try again.",
          tone: "bad",
        }),
    });
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="max-w-[60ch]">
          <h1 className="type-page-title text-ink">Your jobs</h1>
          <p className="type-body text-ink-soft mt-2">
            Track each trip from confirmed brief to independent checks, fixes, and final certificate.
          </p>
        </div>

        {user ? (
          <Button
            variant="primary"
            disabled={Boolean(meta?.stopped)}
            onClick={() => setNewTripOpen(true)}
            className="self-start sm:self-auto"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            New trip request
          </Button>
        ) : null}
      </div>

      {meLoading ? (
        <div className="rounded-[18px] border border-edge bg-surface p-6 space-y-4">
          <Skeleton className="h-7 w-48" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : !user ? (
        <Empty
          icon={<LogIn className="h-5 w-5" aria-hidden="true" />}
          title="Sign in to view your jobs"
          description="Each account sees only its own trips, approvals, and connected apps."
          action={
            meta?.local_demo ? (
              <Button variant="primary" loading={signInDemo.isPending} onClick={handleDemoSignIn}>
                Continue as demo user
              </Button>
            ) : (
              <Link
                href="/signin/"
                className="vouch-pressable inline-flex min-h-11 items-center gap-2 rounded-[10px] border border-metal bg-metal px-4 text-[0.9375rem] font-medium text-on-fill hover:bg-metal-hover"
              >
                Sign in
              </Link>
            )
          }
        />
      ) : jobsError ? (
        <ErrorPanel error={jobsError} onRetry={() => void refetch()} />
      ) : (
        <>
          <Tabs<JobFilter>
            value={filter}
            onValueChange={setFilter}
            ariaLabel="Filter jobs"
            items={[
              { value: "all", label: "All jobs", count: counts.all },
              { value: "needs_you", label: "Needs you", count: counts.needs_you },
              { value: "active", label: "In progress", count: counts.active },
              { value: "finished", label: "Finished", count: counts.finished },
            ]}
          />

          {jobsLoading ? (
            <div className="rounded-[18px] border border-edge bg-surface divide-y divide-edge">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="p-5 flex items-center justify-between gap-4">
                  <div className="space-y-2 flex-1">
                    <Skeleton className="h-5 w-64 max-w-full" />
                    <Skeleton className="h-4 w-40" />
                  </div>
                  <Skeleton className="h-7 w-28" />
                </div>
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <Empty
              icon={<Briefcase className="h-5 w-5" aria-hidden="true" />}
              title={filter === "all" ? "No trips yet" : "No jobs in this view"}
              description={
                filter === "all"
                  ? "Start the example Jaipur family trip to watch three independent agents plan, check, and fix an itinerary."
                  : "Switch to All jobs or start a new Jaipur trip request."
              }
              action={
                <Button variant="primary" onClick={() => setNewTripOpen(true)}>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Start Jaipur trip
                </Button>
              }
            />
          ) : (
            <section
              aria-label="Jobs list"
              className="rounded-[18px] border border-edge bg-surface overflow-hidden"
            >
              <ul className="divide-y divide-edge">
                {filtered.map((job) => {
                  const stateInfo = describeJobState(job.state);
                  const unfinished = isJobUnfinished(job.state);
                  return (
                    <li key={job.id}>
                      <Link
                        href={`/job/?id=${encodeURIComponent(job.id)}`}
                        className="group flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-5 py-4 transition-colors duration-150 hover:bg-surface-subtle/60"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-[1.0625rem] font-semibold text-ink group-hover:text-metal transition-colors duration-150">
                              {job.title}
                            </span>
                            {job.is_challenge ? (
                              <span className="inline-flex items-center gap-1 rounded-[5px] border border-organic/30 bg-organic-tint px-2 py-0.5 type-caption font-medium text-organic-deep">
                                <FlaskConical className="h-3 w-3" aria-hidden="true" />
                                Challenge
                              </span>
                            ) : null}
                          </div>

                          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 type-caption text-ink-soft tabular-nums">
                            <span>Updated {formatRelativeTime(job.updated_at)}</span>
                            <span>ID: {job.id}</span>
                          </div>
                        </div>

                        <div className="flex items-center justify-between sm:justify-end gap-3 shrink-0">
                          <Status
                            tone={stateInfo.tone}
                            label={stateInfo.label}
                            spinning={unfinished && job.state !== "AWAITING_HUMAN"}
                          />
                          <ChevronRight
                            className="h-4 w-4 text-ink-soft group-hover:text-ink transition-transform duration-150 group-hover:translate-x-0.5"
                            aria-hidden="true"
                          />
                        </div>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </>
      )}

      <NewTripDialog open={newTripOpen} onOpenChange={setNewTripOpen} />
    </div>
  );
}
