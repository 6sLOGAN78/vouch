"use client";

import * as React from "react";
import { CircleCheck, TriangleAlert } from "lucide-react";
import type { JobProblem } from "@/lib/types";
import { shortName } from "@/lib/fields";
import { Face } from "@/components/agents/Face";
import { Button } from "@/components/ui/Button";
import { Textarea } from "@/components/ui/Field";

/** What a checker found, in the place it is about. The person can keep it as it is, with a reason. */
export function Problem({ problem, busy, onKeep }: { problem: JobProblem; busy: boolean; onKeep: ((reason: string) => void) | null }) {
  const [asking, setAsking] = React.useState(false);
  const [reason, setReason] = React.useState("");
  const id = React.useId();
  const agents = problem.found_by.filter((n) => n !== "Code");
  const open = problem.status === "open";
  const Icon = open ? TriangleAlert : CircleCheck;
  return (
    <div className="problem" data-status={problem.status}>
      <div className="problem-top">
        <Icon aria-hidden="true" />
        <b>{problem.title}</b>
        <span>{open ? "Open" : problem.status === "fixed" ? "Fixed" : "You kept it"}</span>
      </div>
      {problem.quote ? <blockquote>{problem.quote}</blockquote> : null}
      <p>{problem.explanation}</p>
      <div className="problem-by">
        {agents.map((n) => <Face key={n} name={shortName(n)} size={20} />)}
        <span>
          {agents.length === 0 ? "Found by plain code." : agents.length > 1 ? `Found by ${agents.map(shortName).join(" and ")}, who worked separately.` : `Found by ${shortName(agents[0] ?? "")}.`}
          {problem.judge_agrees === true && agents.length === 1 ? " The second checker agrees." : problem.judge_agrees === false ? " The second checker does not agree." : ""}
          {problem.confirmed ? " Code confirmed it." : ""}
        </span>
        {open && onKeep && !asking ? <button type="button" onClick={() => setAsking(true)}>Keep it as it is</button> : null}
      </div>
      {problem.dismissed_reason ? <p className="problem-reason">Your reason: {problem.dismissed_reason}</p> : null}
      {asking && onKeep ? (
        <form className="problem-keep" onSubmit={(e) => { e.preventDefault(); if (reason.trim().length > 3) { onKeep(reason.trim()); setAsking(false); } }}>
          <label htmlFor={id}>Why is this fine for you? Your reason goes on the certificate.</label>
          <Textarea id={id} autoFocus value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} />
          <div><Button size="sm" variant="primary" type="submit" loading={busy} disabled={reason.trim().length < 4}>Keep it</Button><Button size="sm" variant="ghost" onClick={() => setAsking(false)}>Cancel</Button></div>
        </form>
      ) : null}
    </div>
  );
}
