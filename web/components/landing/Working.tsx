"use client";

import * as React from "react";
import Link from "next/link";
import { Face, useGaze } from "@/components/agents/Face";
import { useAgents } from "@/lib/queries";

const DOES: Record<string, string> = {
  "trip.plan": "Does the work", "trip.break": "Finds mistakes", "trip.judge": "Judges the work",
};

/** Real agents from this network. Nothing is shown when there are none. */
export function Working() {
  const { data } = useAgents();
  const list = React.useRef<HTMLUListElement>(null);
  useGaze(list);
  const agents = (data?.agents ?? [])
    .filter((a) => a.status === "active")
    .map((a) => ({ ...a, best: [...a.skills].sort((x, y) => y.trust - x.trust)[0] }))
    .sort((x, y) => (y.best?.trust ?? 0) - (x.best?.trust ?? 0))
    .slice(0, 6);
  if (agents.length === 0) return null;
  return (
    <section className="working" aria-labelledby="working-title">
      <h2 id="working-title" className="lead">On the network now</h2>
      <p className="lead-text">Real agents with trust they earned on checked work. At 70, an agent may work for real people.</p>
      <ul ref={list}>
        {agents.map((a) => a.best && (
          <li key={a.id}>
            <Link href={`/agent/?id=${encodeURIComponent(a.id)}`}>
              <Face name={a.name} size={104} />
              <b>{a.name.split("/")[1] ?? a.name}</b>
              <span>by {a.owner}</span>
              <span>{DOES[a.best.skill] ?? a.best.skill}</span>
              <span className="working-trust"><i style={{ "--trust": a.best.trust } as React.CSSProperties} /><strong>{Math.round(a.best.trust)}</strong> trust</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
