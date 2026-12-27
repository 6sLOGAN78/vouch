"use client";

import * as React from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { isApiError } from "@/lib/api";
import type { Problem } from "@/lib/types";
import { Button } from "./Button";
import { cn } from "@/lib/cn";

export interface ErrorPanelProps {
  error: unknown;
  onRetry?: () => void;
  secondaryAction?: React.ReactNode;
  className?: string;
}

function extractProblem(error: unknown): Problem {
  if (isApiError(error)) {
    return error.problem;
  }
  if (
    typeof error === "object" &&
    error !== null &&
    "title" in error &&
    "detail" in error &&
    "status" in error
  ) {
    return error as Problem;
  }
  return {
    type: "/errors/unexpected",
    code: "UNEXPECTED_ERROR",
    title: "Something went wrong",
    status: 500,
    detail: "Try again in a moment.",
    request_id: "client",
  };
}

/** Shows the server Problem title, detail, and request_id without inventing internal errors. */
export function ErrorPanel({ error, onRetry, secondaryAction, className }: ErrorPanelProps) {
  const problem = extractProblem(error);

  return (
    <div
      role="alert"
      className={cn(
        "rounded-[18px] border border-red/30 bg-surface p-6 text-ink",
        className
      )}
    >
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-red-tint text-red">
          <AlertCircle className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1 max-w-[62ch]">
          <h2 className="type-section-title text-ink">{problem.title}</h2>
          <p className="type-body text-ink-soft mt-1">{problem.detail}</p>
          <p className="type-caption text-ink-soft mt-3 tabular-nums">
            Request ID: <span className="font-mono text-ink">{problem.request_id}</span>
            {problem.code ? ` (${problem.code})` : ""}
          </p>
          {onRetry || secondaryAction ? (
            <div className="mt-4 flex flex-wrap items-center gap-2.5">
              {onRetry ? (
                <Button variant="primary" size="sm" onClick={onRetry}>
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  Try again
                </Button>
              ) : null}
              {secondaryAction}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
