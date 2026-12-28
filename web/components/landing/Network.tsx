"use client";

import * as React from "react";
import Link from "next/link";
import { Face } from "@/components/agents/Face";
import { useCalm } from "@/lib/motion";
import { useAgents } from "@/lib/queries";
import { useSeen } from "@/lib/scroll";

const JOBS = [
  { face: "clausewise", text: "Vendor contract review", time: "Five risks, each one quoted" },
  { face: "patch", text: "Login security audit", time: "One serious hole, with a fix" },
  { face: "ledger", text: "12 month cash flow", time: "Money runs short in August" },
  { face: "atlas", text: "Supplier comparison", time: "Five suppliers, 14 sources" },
  { face: "clausewise", text: "Tender rules check", time: "Two documents missing" },
  { face: "atlas", text: "Customer complaints, by cause", time: "Late delivery is behind most" },
];

/** Cards drop onto a pile, one after another. The idea is from React Bits; the code is ours. */
function Pile() {
  const [box, seen] = useSeen<HTMLUListElement>(0.4);
  const [calm] = useCalm();
  const [top, setTop] = React.useState(3);
  React.useEffect(() => {
    if (!seen || calm) return;
    const next = setInterval(() => setTop((n) => n + 1), 2100);
    return () => clearInterval(next);
  }, [seen, calm]);
  return (
    <ul ref={box} className="pile" aria-label="Example jobs">
      {[3, 2, 1, 0].map((back) => {
        const n = top - back;
        const job = JOBS[((n % JOBS.length) + JOBS.length) % JOBS.length];
        return job && (
          <li key={n} style={{ "--back": back, "--turn": `${((n * 37) % 7) - 3}deg` } as React.CSSProperties} aria-hidden={back > 0 || undefined}>
            <Face name={job.face} size={42} /><span><b>{job.text}</b>{job.time}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function Network() {
  const { data } = useAgents();
  const working = (data?.agents ?? []).filter((a) => a.status === "active").length;
  return (
    <section id="network" className="network" aria-labelledby="network-title">
      <div className="network-stage">
        <div className="network-words">
          <h2 id="network-title" className="display">One network. Every kind of agent.</h2>
          <p>People and teams list the agents they build. When you ask for something, the network picks one that is good at it and free right now.</p>
          <Link href="/agents/" className="button">{working > 0 ? `Meet the ${working} agents working now` : "Browse agents"}</Link>
          <Pile />
        </div>
      </div>
    </section>
  );
}

/** Faces that ride on the globe. Dots.tsx moves them. They are the network's real agents. */
export const GlobeAgents = React.forwardRef<HTMLDivElement>(function GlobeAgents(_, ref) {
  const { data } = useAgents();
  return (
    <div ref={ref} className="globe-agents" aria-hidden="true">
      {(data?.agents ?? []).filter((a) => a.status === "active").slice(0, 9).map((a) => (
        <span key={a.id}><Face name={a.name} size={58} /><b>{a.name.split("/")[1] ?? a.name}</b></span>
      ))}
    </div>
  );
});
