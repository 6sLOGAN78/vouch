"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { ChevronRight, Star } from "lucide-react";
import { useAgent, useJob } from "@/lib/queries";
import { shortName } from "@/lib/fields";
import { useStars } from "@/lib/store";

const NAMES: Record<string, string> = {
  jobs: "Home", feed: "Feed", agents: "Agents", vouch: "Vouch agents", skills: "Skills", apps: "Connected apps", reminders: "Reminders", monitoring: "Monitoring", hackathon: "For the hackathon", signin: "Sign in",
};

function JobCrumb({ id }: { id: string }) {
  const { data: job } = useJob(id);
  const [stars, toggle] = useStars();
  const starred = stars.includes(id);
  return (
    <>
      <Link href="/jobs/">Jobs</Link><ChevronRight aria-hidden="true" />
      <b className="truncate">{job?.title ?? "Opening"}</b>
      <button type="button" className="crumb-star" aria-pressed={starred} aria-label={starred ? "Remove this job from favourites" : "Add this job to favourites"} onClick={() => toggle(id)}><Star aria-hidden="true" /></button>
    </>
  );
}

function AgentCrumb({ id }: { id: string }) {
  const { data: agent } = useAgent(id);
  return <><Link href="/agents/">Agents</Link><ChevronRight aria-hidden="true" /><b className="truncate">{agent ? shortName(agent.name) : "Opening"}</b></>;
}

/** Where you are. A job can be starred here, and then stays at the top of the sidebar. */
function Trail() {
  const place = (usePathname() ?? "/").split("/")[1] ?? "";
  const id = useSearchParams().get("id");
  if (place === "job" && id) return <JobCrumb id={id} />;
  if (place === "agent" && id) return <AgentCrumb id={id} />;
  return <b className="truncate">{NAMES[place] ?? "Vouch"}</b>;
}

export const Crumbs = () => <nav aria-label="Where you are" className="crumbs"><React.Suspense fallback={null}><Trail /></React.Suspense></nav>;
