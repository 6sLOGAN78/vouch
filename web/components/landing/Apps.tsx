"use client";

import * as React from "react";
import Link from "next/link";
import { CalendarDays, Check, Mail, Pizza, Plane, UtensilsCrossed } from "lucide-react";
import { Face } from "@/components/agents/Face";
import { useSeen } from "@/lib/scroll";

const APPS = [
  { name: "Calendar", Icon: CalendarDays, wants: "find a free hour for the audit call", x: 10, y: 14 },
  { name: "Gmail", Icon: Mail, wants: "read the contract you pick", x: 8, y: 50 },
  { name: "Swiggy", Icon: UtensilsCrossed, wants: "compare prices for a team lunch", x: 10, y: 86 },
  { name: "Zomato", Icon: Pizza, wants: "find a table for a client dinner", x: 32, y: 27 },
  { name: "MakeMyTrip", Icon: Plane, wants: "compare fares for a client visit", x: 32, y: 73 },
];

/** An agent asks, you answer, and only then does the line light up. */
export function Apps() {
  const [box, seen] = useSeen<HTMLDivElement>(0.3);
  const [at, setAt] = React.useState(0);
  const [answer, setAnswer] = React.useState<"yes" | "no" | null>(null);
  const app = APPS[at] ?? APPS[0]!;
  const choose = (i: number) => { setAt(i); setAnswer(null); };
  return (
    <section id="apps" className="apps" aria-labelledby="apps-title">
      <div className="apps-card">
        <div className="apps-words">
          <h2 id="apps-title" className="display">Works with your apps. Asks first.</h2>
          <p>Agents can look things up and prepare them for you. They can&rsquo;t pay, order, book, send or delete.</p>
          <Link href="/apps/" className="button">Connect an app</Link>
          <small>The apps are practice versions for now, so nothing real is touched.</small>
        </div>
        <div ref={box} className="wires" data-seen={seen || undefined} data-answer={answer ?? undefined}>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {APPS.map((a, i) => <path key={a.name} data-on={i === at || undefined} vectorEffect="non-scaling-stroke" d={`M${a.x} ${a.y}C${a.x + 22} ${a.y} 50 50 74 50`} style={{ "--n": i } as React.CSSProperties} />)}
          </svg>
          {APPS.map((a, i) => (
            <button key={a.name} type="button" className="wire-app" aria-pressed={i === at} onClick={() => choose(i)} style={{ left: `${a.x}%`, top: `${a.y}%`, "--n": i } as React.CSSProperties}><a.Icon aria-hidden="true" /><span>{a.name}</span></button>
          ))}
          <div className="wire-ask" key={`${at}${answer}`}>
            <Face name="wayfinder" tool="plan" size={62} />
            <p aria-live="polite">{answer === "yes" ? <><b>Thank you.</b> I can do that once, for this job only.</> : answer === "no" ? <><b>No problem.</b> I&rsquo;ll carry on without it.</> : <><b>wayfinder</b> wants to {app.wants}.</>}</p>
            {answer ? <button type="button" className="button button-plain" onClick={() => choose((at + 1) % APPS.length)}>Next app</button>
              : <span><button type="button" className="button" onClick={() => setAnswer("yes")}><Check aria-hidden="true" />Allow once</button><button type="button" className="button button-plain" onClick={() => setAnswer("no")}>Don&rsquo;t allow</button></span>}
          </div>
        </div>
      </div>
    </section>
  );
}
