"use client";

import * as React from "react";
import { OctagonX, Play } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { HoldButton } from "@/components/ui/HoldButton";
import { Dialog } from "@/components/ui/Dialog";
import { showToast } from "@/components/ui/Toast";
import { useResumeAll, useStopAll } from "@/lib/queries";
import { isApiError } from "@/lib/api";

/** An admin stops the whole network. Everyone else stops all of their own work. */
export function StopAllControl({ stopped, admin }: { stopped: boolean; admin: boolean }) {
  const [confirmOpen, setConfirmOpen] = React.useState(false);
  const stopAll = useStopAll();
  const resumeAll = useResumeAll();

  const handleStopAll = () => {
    stopAll.mutate(undefined, {
      onSuccess: () => {
        setConfirmOpen(false);
        showToast({
          title: admin ? "All work stopped" : "All your work stopped",
          description: admin ? "Unfinished jobs were halted and new work is refused until resumed." : "Your unfinished jobs were halted. Nothing new starts until you resume.",
          tone: "warning",
        });
      },
      onError: (err) => {
        showToast({
          title: isApiError(err) ? err.problem.title : "Could not stop the work",
          description: isApiError(err) ? err.problem.detail : "Try again.",
          tone: "bad",
        });
      },
    });
  };

  const handleResume = () => {
    resumeAll.mutate(undefined, {
      onSuccess: () => {
        showToast({ title: admin ? "Network resumed" : "Your work can run again", description: "New jobs can run again.", tone: "good" });
      },
      onError: (err) => {
        showToast({
          title: isApiError(err) ? err.problem.title : "Could not resume",
          description: isApiError(err) ? err.problem.detail : "Try again.",
          tone: "bad",
        });
      },
    });
  };

  if (stopped) {
    return (
      <Button variant="secondary" size="sm" loading={resumeAll.isPending} onClick={handleResume}>
        <Play className="h-3.5 w-3.5 text-green" aria-hidden="true" />
        {admin ? "Resume network" : "Resume"}
      </Button>
    );
  }

  return (
    <>
      <HoldButton busy={stopAll.isPending} onHold={handleStopAll} onTap={() => setConfirmOpen(true)}>
        <OctagonX className="h-4 w-4" aria-hidden="true" />
        <span>Stop<span className="stop-long"> everything</span></span>
      </HoldButton>

      <Dialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title={admin ? "Stop all network work?" : "Stop all your work?"}
        description={admin ? "This immediately cancels every unfinished job and refuses new work until an admin resumes the network." : "This cancels every unfinished job of yours at once. Nothing new starts for you until you press Resume. Other people's work goes on."}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmOpen(false)}>
              Keep running
            </Button>
            <Button variant="danger" loading={stopAll.isPending} onClick={handleStopAll}>
              Stop everything now
            </Button>
          </>
        }
      >
        <ul className="space-y-2 type-small text-ink-soft list-disc pl-5">
          <li>Hosted agents stop making model calls immediately.</li>
          <li>Self-hosted agents have late results refused and logged.</li>
          <li>Stopping never changes any agent's trust score.</li>
        </ul>
      </Dialog>
    </>
  );
}
