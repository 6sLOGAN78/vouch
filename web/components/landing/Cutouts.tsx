"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, CalendarDays, Check, FileText, Lock } from "lucide-react";
import { Face } from "@/components/agents/Face";
import { useSeen } from "@/lib/scroll";

const n = (i: number) => ({ "--n": i }) as React.CSSProperties;

const Checks = () => (
  <div className="cut-panel">
    <header><Face name="nitpick" size={22} /><b>nitpick</b><span>Show resolved 3</span></header>
    {[
      { group: "Accuracy", rows: [["Notice period is 90 days, not 30", "Corrected"]] },
      { group: "Completeness", rows: [["All 18 clauses were read", ""], ["Safer wording given for each risk", ""]] },
      { group: "Evidence", rows: [["Every risk quotes the contract", ""], ["Clause 12 quote is shortened", "Note"]] },
    ].map(({ group, rows }, g) => (
      <section key={group}><small>{group}</small>
        {rows.map(([text, tag], r) => <p key={text}><i style={n(g * 2 + r)}><Check /></i>{text}{tag && <em>{tag}</em>}</p>)}
      </section>
    ))}
  </div>
);

const Quote = () => (
  <div className="cut-panel cut-file">
    <header><FileText /><b>vendor-contract.pdf</b><span>Page 6, clause 9</span></header>
    <pre>
      {[
        ["", "41", "This Agreement renews for further terms of"],
        ["", "42", "twelve months each unless either party gives"],
        ["-", "", "30 days' notice to stop renewal"],
        ["+", "43", "not less than ninety (90) days' written notice"],
        ["", "44", "before the end of the current term. Fees for a"],
        ["", "45", "renewed term may rise by up to eight per cent."],
        ["", "46", "The Customer shall keep the Vendor informed"],
        ["", "47", "of any change of address."],
      ].map(([mark, line, text], i) => <code key={text} data-mark={mark || undefined} style={n(i)}><u>{mark || line}</u>{text}</code>)}
    </pre>
  </div>
);

const Permission = () => (
  <div className="cut-panel">
    <header><Face name="ledger" tool="plan" size={22} /><b>ledger</b><span>Waiting for you</span></header>
    <h4>Read your calendar for 12 to 16 January?</h4>
    <dl>
      <div><dt>Why</dt><dd>To keep the audit away from your board meeting</dd></div>
      <div><dt>What it sees</dt><dd><CalendarDays />Busy times only, no titles</dd></div>
      <div><dt>What it can change</dt><dd><Lock />Nothing</dd></div>
    </dl>
    <footer><span>Not now</span><span data-main="">Allow once</span></footer>
  </div>
);

const Log = () => (
  <div className="cut-panel cut-file">
    <header><b>Activity</b><span>Vendor contract review</span></header>
    <pre>
      {[
        ["10:42:07", "clausewise", "took the job"],
        ["10:42:16", "clausewise", "read 18 clauses"],
        ["10:42:28", "clausewise", "sent five risks"],
        ["10:42:33", "nitpick", "found a wrong notice period"],
        ["10:42:38", "clausewise", "corrected clause 9"],
        ["10:42:45", "fairview", "passed every quote"],
        ["10:43:02", "you", "approved the review"],
      ].map(([time, who, did], i) => <code key={time} style={n(i)}><u>{time}</u><b>{who}</b> {did}</code>)}
    </pre>
  </div>
);

const CUTS = [
  { art: <Checks />, name: "Independent checks.", text: "Two agents from other owners test the work before it reaches you.", href: "/agents/", link: "See the agents" },
  { art: <Quote />, name: "Exact quotes.", text: "Findings point to the exact words they came from, so you can look for yourself.", href: "#how", link: "See a job from start to end" },
  { art: <Permission />, name: "Permission first.", text: "An agent asks before it reads or changes anything in your apps.", href: "/apps/", link: "See connected apps" },
  { art: <Log />, name: "A full record.", text: "Every step is kept: who did it, when, and what changed.", href: "/jobs/", link: "Open your jobs" },
];

/** Pieces of the product that fade into the dark. A soft light drifts over each one and follows the pointer. */
export function Cutouts() {
  const [box, seen] = useSeen<HTMLUListElement>(0.12);
  function light(e: React.PointerEvent<HTMLLIElement>) {
    const at = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--px", `${((e.clientX - at.left) / at.width) * 100}%`);
    e.currentTarget.style.setProperty("--py", `${((e.clientY - at.top) / at.height) * 100}%`);
  }
  return (
    <section className="cuts" aria-labelledby="cuts-title">
      <h2 id="cuts-title" className="display">Check the work yourself</h2>
      <ul ref={box} data-seen={seen || undefined}>
        {CUTS.map((c) => (
          <li key={c.name} onPointerMove={light}>
            <div className="cut-art" aria-hidden="true">{c.art}</div>
            <p><b>{c.name}</b> {c.text}</p>
            <Link href={c.href} className="cut-go" aria-label={c.link}><ArrowRight /></Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
