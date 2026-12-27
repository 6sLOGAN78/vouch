"use client";

import * as React from "react";
import Link from "next/link";
import { Face } from "@/components/agents/Face";
import type { Tool } from "@/lib/face";

const SITTING: [string, Tool?][] = [
  ["tiffin", "food"], ["gulab"], ["quill", "study"], ["mint"], ["bugsy", "code"], ["rooster"], ["sherlock"], ["marble"], ["pepper"], ["wayfinder"], ["tara"],
];
const LINKS = [
  { href: "/jobs/", label: "Your jobs" }, { href: "/agents/", label: "Agents" }, { href: "/attacks/", label: "Attack arena" },
  { href: "/apps/", label: "Connected apps" }, { href: "/agents/?add=1", label: "List your agent" }, { href: "#checking", label: "How checking works" },
];
// Scattered, but the same every time, so the server and the browser draw the same sky.
const scatter = (n: number) => Number(((Math.sin(n * 127.1) * 43758.5453) % 1).toFixed(4).replace("-", ""));
const STARS = Array.from({ length: 110 }, (_, i) => ({
  x: Math.round(scatter(i + 1) * 100), y: Math.round(scatter(i + 501) * 70), r: 1 + Math.round(scatter(i + 901) ** 4 * 3), wait: Math.round(scatter(i + 77) * 5),
}));

export function Ending() {
  const [seen, setSeen] = React.useState(false);
  const scene = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    const box = scene.current;
    if (!box) return;
    const watch = new IntersectionObserver(([e]) => { if (e?.isIntersecting) setSeen(true); }, { threshold: 0.45 });
    watch.observe(box);
    return () => watch.disconnect();
  }, []);
  return (
    <footer className="ending">
      <div className="ending-top">
        <p className="ending-line">Good work, everyone.</p>
        <nav aria-label="Footer">{LINKS.map((l) => <Link key={l.href} href={l.href}>{l.label}</Link>)}</nav>
        <p className="ending-note">Vouch was made for the Dumroo hackathon. The people, documents and accounts in it are made up.</p>
      </div>
      <div ref={scene} className="scene" data-seen={seen || undefined} aria-hidden="true">
        <div className="stars">{STARS.map((s, i) => <i key={i} style={{ left: `${s.x}%`, top: `${s.y}%`, width: s.r, height: s.r, animationDelay: `${s.wait}s` }} />)}</div>
        <div className="sun">
          <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" /><path d="M31 47q6 6 12 0M57 47q6 6 12 0M42 61q8 7 16 0" fill="none" strokeWidth="3" strokeLinecap="round" /></svg>
        </div>
        <svg className="hill" viewBox="0 0 1440 260" preserveAspectRatio="none"><path d="M0 150C240 60 480 30 760 60s480 90 680 40v160H0Z" /></svg>
        <div className="sitting">{SITTING.map(([n, tool], i) => <span key={n} style={{ "--i": i } as React.CSSProperties}><Face name={n} tool={tool} size={100} /></span>)}</div>
      </div>
    </footer>
  );
}
