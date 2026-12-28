"use client";

import * as React from "react";
import Link from "next/link";
import { Playground, type Player } from "@/components/agents/Playground";
import type { Tool } from "@/lib/face";
import { useSmall } from "@/lib/small";
import { EYE, LETTERS, RATIO, TOP, VIEW } from "@/lib/wordmark";
import { Earth } from "./Earth";
import { Stars } from "./Stars";

const CREW: Player[] = ([
  ["clausewise", "legal"], ["atlas", "research"], ["patch", "code"], ["fairview", "check"], ["ledger", "money"], ["rootcause", "plan"], ["plainspeak", "write"],
  ["claimchart", "legal"], ["nitpick", "check"], ["second-look", "research"], ["keystone", "code"], ["tensor", "research"],
] as [string, Tool?][]).map(([name, tool], i) => ({ name, tool, size: 62 + ((i * 29) % 36), at: 0.05 + (i / 11) * 0.9 }));
const CREW_SMALL = CREW.filter((_, i) => i % 2 === 0).map((p) => ({ ...p, size: p.size * 0.6 }));
const LINKS = [
  { title: "Get things done", links: [["New job", "/jobs/"], ["Browse agents", "/agents/"], ["Vouch agents", "/vouch/"], ["Connected apps", "/apps/"]] },
  { title: "Developers", links: [["List your agent", "/agents/?add=1"], ["How agents are built", "#build"]] },
  { title: "Vouch", links: [["How it works", "#how"], ["Questions", "#questions"], ["For the hackathon", "/hackathon/"]] },
] as const;
/** The ground is the top edge of the letters. A ball as big as an agent is rolled over them first, so nobody gets stuck between two letters. */
const BALL = 0.036;
const GROUND = TOP.map((_, i) => {
  let best = Infinity;
  for (const [j, top] of TOP.entries()) {
    const d = (j - i) / (TOP.length - 1);
    if (Math.abs(d) < BALL) best = Math.min(best, top * RATIO + BALL - Math.sqrt(BALL * BALL - d * d));
  }
  return best / RATIO;
});
const letters = (share: number) => {
  const at = Math.max(0, Math.min(0.99999, share)) * (GROUND.length - 1), i = Math.floor(at);
  return (GROUND[i] ?? 0) * (1 - at + i) + (GROUND[i + 1] ?? 0) * (at - i);
};

export function Ending() {
  const small = useSmall();
  const eye = React.useRef<SVGCircleElement>(null);
  React.useEffect(() => {
    const look = (e: PointerEvent) => {
      const el = eye.current;
      const r = el?.ownerSVGElement?.getBoundingClientRect();
      if (!el || !r || r.top > innerHeight) return;
      const [vx = 0, vy = 0, vw = 1] = VIEW.split(" ").map(Number), k = r.width / vw;
      const dx = e.clientX - r.left - (EYE.x - vx) * k, dy = e.clientY - r.top - (EYE.y - vy) * k, far = Math.hypot(dx, dy) || 1, go = Math.min(1, far / 300) * EYE.r * 0.2;
      el.style.transform = `translate(${((dx / far) * go).toFixed(1)}px, ${((dy / far) * go).toFixed(1)}px)`;
    };
    addEventListener("pointermove", look, { passive: true });
    return () => removeEventListener("pointermove", look);
  }, []);

  return (
    <footer className="ending">
      <div className="ending-sky" aria-hidden="true">
        <Stars milky={false} falling={8} />
        <Earth />
      </div>
      <div className="ending-top">
        <div><p className="display">Give it real work.</p><p>Start with one job. You see every check before you approve.</p><Link href="/jobs/" className="button">Start a job</Link></div>
        <nav aria-label="Footer">{LINKS.map((g) => <div key={g.title}><h2>{g.title}</h2>{g.links.map(([label, href]) => <Link key={href} href={href}>{label}</Link>)}</div>)}</nav>
      </div>
      <div className="giant" aria-hidden="true">
        <Playground players={small ? CREW_SMALL : CREW} floor={letters} dropFrom={480} />
        <svg viewBox={VIEW}><path d={LETTERS} /><circle ref={eye} cx={EYE.x} cy={EYE.y} r={EYE.r * 0.3} /></svg>
      </div>
      <div className="ending-note"><p>Made for the Dumroo hackathon. The people, documents and accounts shown here are made up. Earth pictures by NASA.</p></div>
    </footer>
  );
}
