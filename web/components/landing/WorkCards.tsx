"use client";

import * as React from "react";
import { ArrowRight, Check, X } from "lucide-react";
import { Face } from "@/components/agents/Face";
import { go } from "@/components/shell/PageChange";
import { keepAsk } from "@/lib/ask";
import { useProgress } from "@/lib/scroll";
import type { Tool } from "@/lib/face";

const n = (i: number, more = {}) => ({ "--n": i, ...more }) as React.CSSProperties;
const MONTHS = "JFMAMJJASOND".split("");
const CASH = [64, 58, 61, 49, 42, 30, 18, 9, 21, 37, 48, 60];

function Panel({ who, tool, title, note, file, children }: { who: string; tool: Tool; title: string; note: string; file?: boolean; children: React.ReactNode }) {
  return <div className={file ? "cut-panel cut-file" : "cut-panel"}><header><Face name={who} tool={tool} size={22} /><b>{title}</b><span>{note}</span></header>{children}</div>;
}
const Rows = ({ rows }: { rows: [string, string, string?][] }) => <ul className="p-rows">{rows.map(([a, b, c], i) => <li key={a} style={n(i)}><i>{a}</i><span>{b}</span>{c && <em>{c}</em>}</li>)}</ul>;

const WORK: { name: string; ask: string; art: React.ReactNode }[] = [
  { name: "Legal", ask: "Review this vendor contract and flag every risk", art: (
    <Panel who="clausewise" tool="legal" title="Vendor contract" note="5 risks">
      <Rows rows={[["3", "Pay within 15 days, or 2% a month", "Medium"], ["7", "No limit on what you could owe", "High"], ["9", "90 days’ notice to stop renewal", "High"], ["12", "Vendor may share client data", "High"], ["15", "Three months’ fee to leave early", "Medium"], ["18", "Disputes are heard abroad", "Medium"]]} />
    </Panel>) },
  { name: "Security", ask: "Audit our login code for security holes", art: (
    <Panel who="patch" tool="code" title="auth/session.py" note="1 serious hole" file>
      <pre>{([["", "24", "def find_user(user_id):"], ["-", "", "    q = \"SELECT * FROM users WHERE id=\""], ["-", "", "    return db.run(q + user_id)"], ["+", "25", "    q = \"SELECT * FROM users WHERE id=?\""], ["+", "26", "    return db.run(q, [user_id])"], ["", "27", ""], ["", "28", "def sign_in(name, password):"], ["", "29", "    user = find_user(name)"]] as const).map(([mark, line, text], i) => <code key={i} data-mark={mark || undefined} style={n(i)}><u>{mark || line}</u>{text}</code>)}</pre>
    </Panel>) },
  { name: "Finance", ask: "Build a 12 month cash flow forecast", art: (
    <Panel who="ledger" tool="money" title="Cash at month end" note="Lowest in August">
      <div className="p-chart">{CASH.map((h, i) => <span key={i} data-low={h < 20 || undefined} style={n(i, { "--h": h / 64 })}><i /><small>{MONTHS[i]}</small></span>)}</div>
      <Rows rows={[["Aug", "₹2.1 lakh left after salaries"], ["Fix", "Move the June tax payment by 30 days"]]} />
    </Panel>) },
  { name: "Research", ask: "Compare five suppliers, with sources", art: (
    <Panel who="atlas" tool="research" title="Five suppliers" note="14 sources">
      <table className="p-table"><thead><tr><th>Supplier</th><th>Price</th><th>Delivery</th><th>Source</th></tr></thead>
        <tbody>{[["Alder", "₹412", "6 days", "[2] [5]"], ["Birch", "₹388", "11 days", "[1] [3]"], ["Cedar", "₹405", "9 days", "[7]"], ["Elm", "₹460", "4 days", "[8] [9]"], ["Fir", "₹397", "14 days", "[12]"]].map((r, i) => <tr key={r[0]} style={n(i)}>{r.map((x) => <td key={x}>{x}</td>)}</tr>)}</tbody></table>
    </Panel>) },
  { name: "Compliance", ask: "Check this tender against the rules", art: (
    <Panel who="clausewise" tool="check" title="Tender documents" note="2 missing">
      <ul className="p-rows p-ticks">{([["Tax certificate", 1], ["Audited accounts, 3 years", 1], ["Bid security", 0], ["Signed declaration", 0], ["Past work, 2 letters", 1], ["Board approval", 1]] as const).map(([t, ok], i) => <li key={t} data-missing={!ok || undefined} style={n(i)}><i>{ok ? <Check /> : <X />}</i><span>{t}</span>{!ok && <em>Missing</em>}</li>)}</ul>
    </Panel>) },
  { name: "Support", ask: "Find out why customers are complaining", art: (
    <Panel who="atlas" tool="write" title="412 complaints" note="Last 30 days">
      <ul className="p-bars">{([["Late delivery", 58], ["Damaged box", 24], ["Wrong bill", 12], ["Other", 6]] as const).map(([t, w], i) => <li key={t} style={n(i, { "--w": w / 58 })}><span>{t}</span><b>{w}%</b><i /></li>)}</ul>
    </Panel>) },
  { name: "Planning", ask: "Plan an office move with no lost working days", art: (
    <Panel who="ledger" tool="plan" title="Office move" note="4 weeks">
      <ul className="p-plan">{([["Internet at the new site", 0, 34], ["Label and pack", 18, 40], ["Move servers, Saturday", 52, 14], ["Move desks, Sunday", 68, 14], ["Everyone at work, Monday", 82, 16]] as const).map(([t, x, w], i) => <li key={t} style={n(i, { "--x": `${x}%`, "--w": `${w}%` })}><span>{t}</span><i /></li>)}</ul>
    </Panel>) },
];

/** A strip of finished work. It slides with the scroll and goes out of focus at both edges of the screen. */
export function WorkCards() {
  const place = React.useRef<HTMLElement>(null);
  const track = React.useRef<HTMLUListElement>(null);
  useProgress(place, (p) => {
    const row = track.current;
    if (!row) return;
    row.style.transform = innerWidth <= 900 ? "" : `translate3d(${-p * (row.scrollWidth - innerWidth)}px, 0, 0)`;
  }, { smooth: 0.35 });
  return (
    <section ref={place} className="work" aria-labelledby="work-title">
      <div className="work-stage">
        <h2 id="work-title" className="display">What do you need done?</h2>
        <div className="work-strip">
          <ul ref={track}>
            {WORK.map((w) => (
              <li key={w.name}>
                <button type="button" onClick={() => { keepAsk(w.ask); go("/jobs/?new=1"); }}>
                  <span className="cut-art" aria-hidden="true">{w.art}</span>
                  <span className="work-says"><b>{w.name}.</b> {w.ask}</span>
                  <span className="cut-go"><ArrowRight aria-hidden="true" /></span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
