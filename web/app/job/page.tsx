"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Briefcase, OctagonX, Plus, TriangleAlert } from "lucide-react";
import {
  useApprovalDecision,
  useApprovals,
  useJob,
  useJobAction,
  useMe,
  useMeta,
} from "@/lib/queries";
import { isJobUnfinished } from "@/lib/format";
import { isApiError } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { Empty } from "@/components/ui/Empty";
import { ErrorPanel } from "@/components/ui/ErrorPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import { showToast } from "@/components/ui/Toast";
import { JobProgressBar } from "@/components/jobs/JobProgressBar";
import { JobActionBanner } from "@/components/jobs/JobActionBanner";
import { ProblemsPanel } from "@/components/jobs/ProblemsPanel";
import { ApprovalCard } from "@/components/jobs/ApprovalCard";
import { ItineraryPanel } from "@/components/jobs/ItineraryPanel";
import { CrewPanel } from "@/components/jobs/CrewPanel";
import { CertificatePanel } from "@/components/jobs/CertificatePanel";
import { TryToFoolUsPanel } from "@/components/jobs/TryToFoolUsPanel";
import { ActivityLogPanel } from "@/components/jobs/ActivityLogPanel";
import { NewTripDialog } from "@/components/jobs/NewTripDialog";

function JobLoadingSkeleton() {
  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-8 space-y-6">
      <Skeleton className="h-6 w-36" />
      <div className="rounded-[18px] border border-edge bg-surface p-6 space-y-4">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-10 w-full" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)] gap-6">
        <div className="space-y-6">
          <div className="rounded-[18px] border border-edge bg-surface p-6 space-y-4">
            <Skeleton className="h-6 w-44" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        </div>
        <div className="rounded-[18px] border border-edge bg-surface p-6 space-y-4">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
      </div>
    </div>
  );
}

function JobWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const jobId = searchParams.get("id");
  const [newTripOpen, setNewTripOpen] = React.useState(false);

  const { data: meta } = useMeta();
  const { data: user } = useMe();
  const { data: job, isLoading, error, refetch } = useJob(jobId);

  const pollApprovals = Boolean(job && (isJobUnfinished(job.state) || job.state === "ACCEPTED"));
  const { data: approvalsData } = useApprovals(
    jobId ?? undefined,
    Boolean(jobId && user),
    pollApprovals
  );

  const actions = useJobAction(jobId ?? "");
  const approvalMutation = useApprovalDecision(jobId ?? undefined);

  const busyAction: string | null = actions.fix.isPending
    ? "fix"
    : actions.accept.isPending
      ? "accept"
      : actions.reject.isPending
        ? "reject"
        : actions.stop.isPending
          ? "stop"
          : actions.proposeCalendar.isPending
            ? "calendar"
            : null;

  const showErrorToast = (fallbackTitle: string, err: unknown) => {
    showToast({
      title: isApiError(err) ? err.problem.title : fallbackTitle,
      description: isApiError(err) ? err.problem.detail : "Try again.",
      tone: "bad",
    });
  };

  if (!jobId) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-10">
        <Empty
          icon={<Briefcase className="h-5 w-5" aria-hidden="true" />}
          title="No job selected"
          description="Pick a trip from your jobs list or start a new Jaipur trip request."
          action={
            <Link
              href="/jobs/"
              className="vouch-pressable inline-flex min-h-11 items-center rounded-[10px] border border-metal bg-metal px-4 text-[0.9375rem] font-medium text-white hover:bg-metal-hover"
            >
              Go to your jobs
            </Link>
          }
        />
      </div>
    );
  }

  if (isLoading) {
    return <JobLoadingSkeleton />;
  }

  if (error || !job) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-10">
        <ErrorPanel
          error={error}
          onRetry={() => void refetch()}
          secondaryAction={
            <Link
              href="/jobs/"
              className="vouch-pressable inline-flex min-h-11 sm:min-h-9 items-center rounded-[10px] border border-edge-strong bg-surface px-3.5 text-sm font-medium text-ink hover:bg-surface-subtle"
            >
              Back to your jobs
            </Link>
          }
        />
      </div>
    );
  }

  const approvals = approvalsData?.approvals ?? [];
  const pendingApprovals = approvals.filter((a) => a.status === "pending");
  const resolvedApprovals = approvals.filter((a) => a.status !== "pending");
  const canDismiss = job.actions.includes("dismiss");
  const canSabotage = job.actions.includes("sabotage");

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-6 sm:py-8 space-y-6">
      <JobProgressBar
        job={job}
        stopping={actions.stop.isPending}
        onStop={() =>
          actions.stop.mutate(undefined, {
            onSuccess: () =>
              showToast({
                title: "Job stopped",
                description: "Hosted model calls stopped and trust scores remain unchanged.",
                tone: "warning",
              }),
            onError: (err) => showErrorToast("Could not stop job", err),
          })
        }
      />

      {/* Stopped or failed terminal banners */}
      {job.state === "STOPPED" ? (
        <section
          role="status"
          className="rounded-[18px] border border-red/30 bg-red-tint/60 p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <OctagonX className="h-5 w-5 shrink-0 text-red mt-0.5" aria-hidden="true" />
            <div className="max-w-[62ch]">
              <h2 className="type-section-title text-ink">This job was stopped</h2>
              <p className="type-small text-ink-soft mt-1">
                No replacement agents were hired and no certificate was issued. Any late agent results are ignored and logged below.
              </p>
            </div>
          </div>
          <Button variant="secondary" onClick={() => setNewTripOpen(true)} className="shrink-0">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Start a new trip
          </Button>
        </section>
      ) : null}

      {job.state === "FAILED" ? (
        <section
          role="alert"
          className="rounded-[18px] border border-red/35 bg-surface p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <TriangleAlert className="h-5 w-5 shrink-0 text-red mt-0.5" aria-hidden="true" />
            <div className="max-w-[62ch]">
              <h2 className="type-section-title text-ink">This job stopped safely after a check failure</h2>
              <p className="type-small text-ink-soft mt-1">
                {job.note || "No eligible replacement agent was available, so unchecked work was not released."}
              </p>
            </div>
          </div>
          <Button variant="primary" onClick={() => setNewTripOpen(true)} className="shrink-0">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Start a new trip
          </Button>
        </section>
      ) : null}

      {/* Main two-column workspace: Needs-you + Itinerary on left/middle (first on mobile), Crew on right */}
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)] gap-6 items-start">
        <div className="space-y-6 min-w-0">
          {/* What needs you FIRST in DOM & visual order on both mobile and desktop */}
          <JobActionBanner
            job={job}
            busyAction={busyAction}
            onFix={() =>
              actions.fix.mutate(undefined, {
                onSuccess: () =>
                  showToast({
                    title: "Fix requested",
                    description: "The Maker prepared a revised itinerary.",
                    tone: "good",
                  }),
                onError: (err) => showErrorToast("Could not request a fix", err),
              })
            }
            onAccept={() =>
              actions.accept.mutate(undefined, {
                onSuccess: () =>
                  showToast({
                    title: "Trip accepted",
                    description: "Completion certificate issued below.",
                    tone: "good",
                  }),
                onError: (err) => showErrorToast("Could not accept trip", err),
              })
            }
            onReject={() =>
              actions.reject.mutate(undefined, {
                onSuccess: () =>
                  showToast({ title: "Trip rejected", tone: "neutral" }),
                onError: (err) => showErrorToast("Could not reject trip", err),
              })
            }
            onAddCalendar={() =>
              actions.proposeCalendar.mutate(undefined, {
                onSuccess: () =>
                  showToast({
                    title: "Calendar event proposed",
                    description: "Review and approve the exact details below.",
                    tone: "neutral",
                  }),
                onError: (err) => showErrorToast("Could not propose calendar event", err),
              })
            }
          />

          {/* Pending app approvals (permission screen) */}
          {pendingApprovals.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              pending={approvalMutation.isPending}
              onDecision={(id, decision) =>
                approvalMutation.mutate(
                  { id, decision },
                  {
                    onSuccess: () =>
                      showToast({
                        title: decision === "allow" ? "Action allowed once" : "Action refused",
                        description:
                          decision === "allow"
                            ? `Completed on ${approval.app_name}.`
                            : `No change was made to ${approval.app_name}.`,
                        tone: decision === "allow" ? "good" : "neutral",
                      }),
                    onError: (err) => showErrorToast("Could not record decision", err),
                  }
                )
              }
            />
          ))}

          {/* Findings with ScanMark evidence */}
          <ProblemsPanel
            problems={job.problems}
            canDismiss={canDismiss}
            dismissing={actions.dismiss.isPending}
            onDismiss={(problemId, reason) =>
              actions.dismiss.mutate(
                { problem_id: problemId, reason },
                {
                  onSuccess: () =>
                    showToast({
                      title: "Problem dismissed",
                      description: "Your reason has been recorded.",
                      tone: "neutral",
                    }),
                  onError: (err) => showErrorToast("Could not dismiss problem", err),
                }
              )
            }
          />

          {/* Completion certificate when accepted */}
          {job.certificate ? <CertificatePanel certificate={job.certificate} /> : null}

          {/* Brief, before/after diff, itinerary by day, costs, beds, and five hard rules */}
          <ItineraryPanel
            brief={job.brief}
            plan={job.plan}
            previousPlan={job.previous_plan}
            revision={job.revision}
            rules={job.rules}
            problems={job.problems}
          />

          {/* Resolved app approvals history if any */}
          {resolvedApprovals.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              pending={false}
              onDecision={() => {}}
            />
          ))}

          {/* Bonus: Try to fool us on accepted trips */}
          {canSabotage ? (
            <TryToFoolUsPanel
              mode={meta?.mode ?? "replay"}
              submitting={actions.sabotage.isPending}
              onSabotage={(edit, text) =>
                actions.sabotage.mutate(
                  { edit, text },
                  {
                    onSuccess: (challengeJob) => {
                      showToast({
                        title: "Challenge round created",
                        description: "Opening the sabotage check results.",
                        tone: "good",
                      });
                      router.push(`/job/?id=${encodeURIComponent(challengeJob.id)}`);
                    },
                    onError: (err) => showErrorToast("Could not start challenge round", err),
                  }
                )
              }
            />
          ) : null}
        </div>

        {/* Right column: Crew and hiring reasons */}
        <aside className="min-w-0 lg:sticky lg:top-20">
          <CrewPanel crew={job.crew} />
        </aside>
      </div>

      {/* Activity log below */}
      <ActivityLogPanel timeline={job.timeline} />

      <NewTripDialog open={newTripOpen} onOpenChange={setNewTripOpen} />
    </div>
  );
}

export default function JobPage() {
  return (
    <React.Suspense fallback={<JobLoadingSkeleton />}>
      <JobWorkspace />
    </React.Suspense>
  );
}
