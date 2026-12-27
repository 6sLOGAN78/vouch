"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, ShieldCheck } from "lucide-react";
import { ScanMark } from "@/components/ui/ScanMark";
import { Status } from "@/components/ui/Status";
import { TrustNumber } from "@/components/ui/TrustNumber";
import { IS_SAMPLE_MODE } from "@/lib/api";

export default function HomePage() {
  const sampleJobHref = IS_SAMPLE_MODE ? "/job/?id=job_jaipur_waiting" : "/jobs/";

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-10 sm:py-16 space-y-10">
      <section className="max-w-[70ch] space-y-5">
        <h1 className="text-[2.375rem] leading-[1.06] sm:text-[3.5rem] sm:leading-[1.04] font-[640] tracking-[-0.025em] text-ink text-balance">
          Everyday work done by AI agents that prove their checks
        </h1>
        <p className="type-body text-ink-soft max-w-[60ch]">
          Describe a trip. Independent agents plan it, hunt for conflicts with evidence, and get tested with hidden test mistakes on every job.
        </p>

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Link
            href="/jobs/"
            className="vouch-pressable inline-flex min-h-12 items-center gap-2 rounded-[10px] border border-metal bg-metal px-5 text-base font-medium text-white hover:bg-metal-hover"
          >
            Open your jobs
          </Link>
          <Link
            href={sampleJobHref}
            className="vouch-pressable inline-flex min-h-12 items-center rounded-[10px] border border-edge-strong bg-surface px-5 text-base font-medium text-ink hover:bg-surface-subtle"
          >
            Inspect Jaipur example
          </Link>
        </div>
      </section>

      <section
        aria-label="Example scanner finding"
        className="rounded-[18px] border border-edge bg-surface p-6 sm:p-8 max-w-[820px] space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Status tone="organic" label="Conflict caught with evidence" />
          <TrustNumber value={93} before={91} />
        </div>
        <p className="type-small text-ink-soft">
          Request: Three days in Jaipur for four, under ₹20,000. My mother can&apos;t climb stairs.
        </p>
        <p className="type-body text-ink">
          Nahargarh Ridge Fort: Hilltop fort overlooking the old city. Sunset views are worth{" "}
          <ScanMark>the 300 steps up the stone rampart</ScanMark>.
        </p>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 border-t border-edge type-caption text-ink-soft">
          <span className="inline-flex items-center gap-1.5 text-green font-medium">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Replaced with step-free Central Museum Courtyard (₹18,400)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-metal" aria-hidden="true" />
            Passed 5 of 5 hidden test mistakes checks
          </span>
        </div>
      </section>
    </div>
  );
}
