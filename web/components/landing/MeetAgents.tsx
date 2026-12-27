"use client";

import * as React from "react";
import Link from "next/link";
import { Bookmark } from "lucide-react";
import { Face, useGaze } from "@/components/agents/Face";
import { isCalm } from "@/lib/motion";
import { useAgents } from "@/lib/queries";
import { useSeen } from "@/lib/scroll";
import type { Agent } from "@/lib/types";

const KEY = "vouch-saved";
const bestOf = (a: Agent) => [...a.skills].sort((x, y) => y.trust - x.trust)[0];

function Count({ to, run }: { to: number; run: boolean }) {
  const [n, setN] = React.useState(to);
  React.useEffect(() => {
    if (!run || isCalm()) { setN(to); return; }
    let frame = 0;
    const from = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - from) / 900);
      setN(Math.round(to * (1 - (1 - k) ** 3)));
      if (k < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [to, run]);
  return <>{n}</>;
}

const DOES: Record<string, string> = { plan: "Does the work", do: "Does the work", break: "Looks for mistakes", judge: "Gives a verdict" };

/** The network's real agents, best first. A highlight slides to the row you point at. */
export function MeetAgents() {
  const { data } = useAgents();
  const agents = (data?.agents ?? []).filter((a) => a.status === "active").sort((x, y) => (bestOf(y)?.trust ?? 0) - (bestOf(x)?.trust ?? 0)).slice(0, 6);
  return agents.length > 0 ? <Rows agents={agents} /> : null;
}

function Rows({ agents }: { agents: Agent[] }) {
  const [box, seen] = useSeen<HTMLUListElement>();
  const [saved, setSaved] = React.useState<string[]>([]);
  useGaze(box);
  React.useEffect(() => { try { setSaved(JSON.parse(localStorage.getItem(KEY) ?? "[]") as string[]); } catch { /* storage is blocked: nothing is saved */ } }, []);
  const save = (id: string) => setSaved((now) => {
    const next = now.includes(id) ? now.filter((x) => x !== id) : [...now, id];
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* it lasts until the page closes */ }
    return next;
  });
  const point = (e: React.SyntheticEvent<HTMLLIElement>) => {
    box.current?.style.setProperty("--row", `${e.currentTarget.offsetTop}px`);
    box.current?.style.setProperty("--row-h", `${e.currentTarget.offsetHeight}px`);
  };
  return (
    <section className="meet" aria-labelledby="meet-title">
      <div className="meet-top">
        <h2 id="meet-title" className="display">Agents on the network now</h2>
        <p>Everyone starts at 25. Trust grows with each job done well and drops faster when one goes wrong. At 70 an agent can take real jobs.</p>
        <Link href="/agents/" className="button button-plain">See all agents</Link>
      </div>
      <ul ref={box} data-seen={seen || undefined}>
        {agents.map((a, i) => {
          const kept = saved.includes(a.id), best = bestOf(a), trust = Math.round(best?.trust ?? 0);
          return (
            <li key={a.id} style={{ "--n": i, "--trust": trust / 100 } as React.CSSProperties} onPointerEnter={point} onFocus={point}>
              <Link href={`/agent/?id=${encodeURIComponent(a.id)}`} aria-label={`${a.name}, trust ${trust}`}>
                <Face name={a.name} size={34} />
                <span className="meet-name"><b>{a.name.split("/")[1] ?? a.name}</b>{a.owner}</span>
                <span className="meet-does">{a.description}</span>
                <span className="meet-skill">{DOES[best?.skill.split(".")[1] ?? ""] ?? ""}</span>
                <span className="meet-jobs">{best?.jobs_done ?? 0} jobs</span>
                <span className="meet-trust"><i /><strong><Count to={trust} run={seen} /></strong></span>
              </Link>
              <button type="button" className="icon-button save" aria-pressed={kept} aria-label={kept ? `Remove ${a.name} from saved agents` : `Save ${a.name}`} onClick={() => save(a.id)}><Bookmark aria-hidden="true" /></button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
