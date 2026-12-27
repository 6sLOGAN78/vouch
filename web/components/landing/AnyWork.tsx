"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Face, useGaze } from "@/components/agents/Face";
import { keepAsk } from "@/lib/ask";
import type { Tool } from "@/lib/face";

const WORK: { name: string; ask: string; who: string; faces: [string, Tool?][] }[] = [
  { name: "Rent agreements", who: "for tenants and lawyers", ask: "Check my rent agreement for hidden charges", faces: [["ledger", "write"], ["sherlock", "check"], ["orbit"]] },
  { name: "Class tests", who: "for teachers and parents", ask: "Make a science test for class 7 with answers", faces: [["quill", "study"], ["lab-rat", "check"], ["tara"]] },
  { name: "Tiffin menus", who: "for busy homes", ask: "Plan five tiffin lunches without nuts", faces: [["tiffin", "food"], ["pepper", "check"], ["biscuit"]] },
  { name: "Broken code", who: "for developers", ask: "Find the bug in my login page code", faces: [["bugsy", "code"], ["patch", "check"], ["mosaic"]] },
  { name: "Monthly budgets", who: "for families and small shops", ask: "Fit my month into a ₹30,000 budget", faces: [["mint", "money"], ["marble", "check"], ["rooster"]] },
  { name: "Hard letters", who: "for anyone stuck on the words", ask: "Write a kind reply to an angry customer", faces: [["red-ink", "write"], ["chai", "check"], ["gulab"]] },
  { name: "Weekend trips", who: "for families", ask: "Plan a weekend trip for four on a budget", faces: [["wayfinder", "plan"], ["fairview", "check"], ["second-look"]] },
];

export function AnyWork() {
  const router = useRouter();
  const list = React.useRef<HTMLUListElement>(null);
  useGaze(list);
  return (
    <section className="work" aria-labelledby="work-title">
      <h2 id="work-title" className="lead">Any work you can describe</h2>
      <ul ref={list}>
        {WORK.map((w) => (
          <li key={w.name}>
            <button type="button" onClick={() => { keepAsk(w.ask); router.push("/jobs/?new=1"); }}>
              <span className="work-name">{w.name}</span>
              <span className="work-who">{w.who}</span>
              <span className="work-faces">{w.faces.map(([n, tool]) => <Face key={n} name={n} tool={tool} size={92} />)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
