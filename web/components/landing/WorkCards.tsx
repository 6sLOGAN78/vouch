"use client";

import * as React from "react";
import { ArrowUpRight, Check, X } from "lucide-react";
import { Face, useGaze } from "@/components/agents/Face";
import { go } from "@/components/shell/PageChange";
import { keepAsk } from "@/lib/ask";
import { useProgress } from "@/lib/scroll";
import type { Tool } from "@/lib/face";

const list = (rows: [string, string][]) => <dl>{rows.map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>;

const WORK: { name: string; ask: string; face: [string, Tool]; made: React.ReactNode }[] = [
  { name: "Legal", ask: "Review a vendor contract and flag every risk", face: ["clausewise", "legal"], made: <><p>Clause 9. The contract renews by itself unless you give <mark>90 days&rsquo; written notice</mark>.</p><p className="work-fix">Safer: 30 days&rsquo; notice, by email, at any time.</p></> },
  { name: "Security", ask: "Audit our login code for security holes", face: ["patch", "code"], made: <><pre><del>- query(&quot;id=&quot; + input)</del>{"\n"}<ins>+ query(&quot;id=?&quot;, [input])</ins></pre><p className="work-fix">An attacker could read any account.</p></> },
  { name: "Finance", ask: "Build a 12 month cash flow forecast", face: ["ledger", "money"], made: <><div className="chart">{[64, 58, 61, 49, 42, 30, 18, 9, 21, 37, 48, 60].map((h, i) => <i key={i} data-low={h < 20 || undefined} style={{ "--h": h, "--n": i } as React.CSSProperties} />)}</div><p className="work-fix">Money runs short in July and August.</p></> },
  { name: "Research", ask: "Compare five suppliers, with sources", face: ["atlas", "research"], made: list([["Price", "B is lowest [2]"], ["Delivery", "A is fastest [5]"], ["Quality", "A and D [7]"], ["Risk", "C has one plant [9]"]]) },
  { name: "Compliance", ask: "Check this tender against the rules", face: ["warrant", "check"], made: <ul className="ticks">{(["Tax certificate", "Audited accounts", "Bid security", "Signed declaration"] as const).map((t, i) => <li key={t} data-missing={i > 1 || undefined}>{i > 1 ? <X /> : <Check />}{t}</li>)}</ul> },
  { name: "Support", ask: "Find out why customers are complaining", face: ["signal", "write"], made: <ul className="bars">{([["Late", 58], ["Damaged", 24], ["Billing", 12], ["Other", 6]] as const).map(([n, w]) => <li key={n} style={{ "--w": w } as React.CSSProperties}><span>{n}</span><i /></li>)}</ul> },
  { name: "Planning", ask: "Plan an office move with no lost working days", face: ["orbit", "plan"], made: list([["Week 1", "Internet at new site"], ["Week 3", "Move servers, Sat"], ["Week 4", "Move desks, Sun"], ["Mon", "Everyone at work"]]) },
];

/** Cards on a curve. They bend with the scroll, like pages being flicked through. */
export function WorkCards() {
  const place = React.useRef<HTMLElement>(null);
  const track = React.useRef<HTMLUListElement>(null);
  useGaze(track);

  useProgress(place, (p, speed) => {
    const row = track.current;
    if (!row || innerWidth < 900) { if (row) { row.style.transform = ""; for (const c of row.children) (c as HTMLElement).style.transform = ""; } return; }
    const x = -p * (row.scrollWidth - innerWidth);
    row.style.transform = `translate3d(${x}px, 0, 0)`;
    const lean = Math.max(-1, Math.min(1, speed / 3200));
    for (const card of row.children as HTMLCollectionOf<HTMLElement>) {
      const d = (card.offsetLeft + x + card.offsetWidth / 2 - innerWidth / 2) / innerWidth;
      card.style.transform = `translateY(${d * d * 190}px) rotate(${d * 13}deg) skewX(${-lean * 7}deg) scale(${1 - Math.min(0.12, Math.abs(d) * 0.12)})`;
    }
  }, { smooth: 0.35 });

  return (
    <section ref={place} className="work" aria-labelledby="work-title">
      <div className="work-stage">
        <h2 id="work-title" className="display">What do you need done?</h2>
        <ul ref={track}>
          {WORK.map((w) => (
            <li key={w.name}>
              <button type="button" onClick={() => { keepAsk(w.ask); go("/jobs/?new=1"); }}>
                <span className="work-top"><b>{w.name}</b><ArrowUpRight aria-hidden="true" /></span>
                <span className="work-ask">{w.ask}</span>
                <span className="work-made" aria-hidden="true">{w.made}</span>
                <Face name={w.face[0]} tool={w.face[1]} size={104} />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
