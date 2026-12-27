"use client";

import * as React from "react";
import {
  Activity, ArrowUp, Bell, Bot, Check, ChevronDown, ChevronRight, CircleDashed, CircleStop, Ellipsis, FileText, House, Inbox, Landmark, Link2, ListChecks, Lock,
  Maximize2, MessageSquare, Plug, Plus, Scale, Search, ShieldCheck, SignalHigh, SquarePen, Star, Users,
} from "lucide-react";
import { Face } from "@/components/agents/Face";
import { Playground, type Player } from "@/components/agents/Playground";
import { useProgress } from "@/lib/scroll";
import { useSmall } from "@/lib/small";
import { cn } from "@/lib/cn";

const ASK = "List every risk, quote the exact words, and suggest safer wording.";
const RISKS = [
  { clause: "3", finding: "Pay within 15 days, or 2% a month", level: "Medium" },
  { clause: "7", finding: "No limit on what you could owe", level: "High" },
  { clause: "9", finding: "90 days’ notice to stop renewal", level: "High", was: "30 days’ notice to stop renewal" },
  { clause: "12", finding: "Vendor may share your client data", level: "High" },
  { clause: "15", finding: "Three months’ fee to leave early", level: "Medium" },
];
const NEEDS = ["Every clause read", "Exact words quoted", "Safer wording given"];
const FEED = [
  { at: 2, who: "clausewise", did: "took the job", when: "now" },
  { at: 3, who: "clausewise", did: "read 18 clauses", when: "9s" },
  { at: 4, who: "clausewise", did: "compared them with fair terms", when: "14s" },
  { at: 6, who: "clausewise", did: "listed five risks", when: "21s" },
  { at: 7, who: "nitpick", did: "found the wrong notice period in clause 9", when: "26s" },
  { at: 8, who: "clausewise", did: "corrected clause 9", when: "31s" },
  { at: 9, who: "fairview", did: "checked every quote", when: "38s" },
];
const PARTS = [{ name: "You ask", from: 0 }, { name: "Agents work", from: 2 }, { name: "Work gets checked", from: 7 }, { name: "You decide", from: 10 }];
const LAST = 11;
const LEAVE = 0.93; // after this, the window sinks into the globe
const CREW: Player[] = [
  { name: "nitpick", tool: "check", size: 76, at: 0.14 }, { name: "clausewise", tool: "legal", size: 82, at: 0.5 }, { name: "fairview", tool: "check", size: 74, at: 0.86 },
  { name: "atlas", tool: "research", size: 60, at: 0.32 }, { name: "patch", tool: "code", size: 64, at: 0.68 },
];
const CREW_SMALL = CREW.slice(0, 3).map((p) => ({ ...p, size: p.size * 0.72 }));

const Row = ({ icon, children, on }: { icon: React.ReactNode; children: React.ReactNode; on?: boolean }) => <span className="w-row" data-active={on || undefined}>{icon}{children}</span>;
const Group = ({ children }: { children: React.ReactNode }) => <small>{children}<ChevronDown /></small>;

/** A real job, played by scrolling. `beat` counts the moments; CSS does the movement between them. */
export function Show() {
  const place = React.useRef<HTMLElement>(null);
  const frame = React.useRef<HTMLDivElement>(null);
  const parts = React.useRef<HTMLDivElement>(null);
  const [beat, setBeat] = React.useState(LAST);
  const small = useSmall();

  // On the way in, the window tilts up from the dots like a lid.
  useProgress(place, (p) => {
    const shut = 1 - p;
    if (frame.current) frame.current.style.transform = `perspective(1700px) translateY(${shut * -11}vh) rotateX(${shut * 26}deg) scale(${1 - shut * 0.08})`;
  }, { start: "top 85%", end: "top top", smooth: 0.3 });

  useProgress(place, (p) => {
    const away = Math.max(0, (p - LEAVE) / (1 - LEAVE));
    if (frame.current && p > 0) {
      frame.current.style.transform = `perspective(1700px) translateY(${away * 5}vh) scale(${1 - away * 0.72})`;
      frame.current.style.opacity = String(1 - away ** 2);
    }
    if (parts.current) parts.current.style.opacity = String(Math.max(0, 1 - away * 3));
    setBeat(p <= 0.01 ? 0 : Math.min(LAST, 1 + Math.floor((p / LEAVE) * LAST)));
  });

  const part = PARTS.findLastIndex((x) => beat >= x.from);
  const on = (from: number) => (beat >= from ? "" : undefined);
  const status = beat < 2 ? "Draft" : beat < 7 ? "In progress" : beat < 10 ? "Being checked" : "Ready for you";

  function jump(from: number) {
    const box = place.current;
    if (!box) return;
    const p = Math.max(0.02, ((from === 0 ? 0.3 : from - 0.6) / LAST) * LEAVE);
    scrollTo({ top: box.offsetTop + p * (box.offsetHeight - innerHeight), behavior: "smooth" });
  }

  return (
    <section ref={place} id="how" className="show" aria-labelledby="show-title">
      <div className="show-stage">
        <h2 id="show-title" className="sr-only">How a job gets done</h2>
        <div ref={frame} className="w-frame">
          <Playground className="app-crew" players={small ? CREW_SMALL : CREW} jumpers={beat === 2 ? "clausewise" : beat === 7 ? "nitpick" : beat === 9 ? "fairview" : beat === 11 ? "clausewise nitpick fairview" : ""} />
          <div className="w" role="img" aria-label="An example job in Vouch: an agent reviews a contract and lists five risks, two agents check the list, one finding is corrected, and you approve.">
            <div className="w-rail"><span className="wordmark"><span className="wordmark-eye"><i /></span></span><b data-active=""><House /></b><b><Inbox /></b><b><Bot /></b><b><ShieldCheck /></b><b><Search /></b></div>
            <div className="w-side">
              <p>Home<span><Ellipsis /><SquarePen /></span></p>
              <Row icon={<ListChecks />}>Jobs</Row><Row icon={<FileText />}>Documents</Row><Row icon={<Bell />}>Approvals<em>{beat >= 10 ? 2 : 1}</em></Row>
              <Group>Favourites</Group>
              <Row on icon={<Scale className="tone-a" />}>Vendor contract</Row><Row icon={<Lock className="tone-b" />}>Login audit</Row><Row icon={<Landmark className="tone-c" />}>12 month cash flow</Row>
              <Group>Workspace</Group>
              <Row icon={<Users />}>Agents</Row><Row icon={<Plug />}>Connected apps</Row><Row icon={<Activity />}>Activity</Row>
              <Group>Your teams</Group>
              <Row icon={<Scale className="tone-a" />}>Legal</Row><Row icon={<Landmark className="tone-c" />}>Finance</Row><Row icon={<Lock className="tone-b" />}>Security</Row>
            </div>
            <div className="w-main">
              <div className="w-crumbs"><Scale className="tone-a" />Legal<ChevronRight /><b>Vendor contract</b><Star className="w-star" /><Ellipsis /><span><Link2 /><Bell /></span></div>
              <div className="w-tabs"><b data-active="">Overview</b><b>Contract</b><b>Checks<em>{beat >= 9 ? "2 of 2" : beat >= 7 ? "1 of 2" : "0 of 2"}</em></b><b>Activity</b><span data-on={on(2)}><CircleStop />Stop</span></div>
              <div className="w-doc">
                <i className="w-tile"><Scale /></i>
                <h3>Vendor contract review</h3>
                <p>Master services agreement with Northwind Cloud. 18 clauses.</p>
                <div className="w-props">
                  <span key={status} className={cn(beat >= 2 && beat < 10 && "shimmer")}><CircleDashed />{status}</span><span><SignalHigh />High</span>
                  {beat >= 2 && <span className="w-in"><Face name="clausewise" size={20} />clausewise</span>}
                </div>
                <h4>Risks<em>{beat >= 5 ? 5 : beat >= 4 ? 2 : 0}</em></h4>
                <ul className="w-risks">
                  {RISKS.map((r, i) => (
                    <li key={r.clause} data-on={on(i < 2 ? 4 : 5)} data-find={r.was && (beat === 7 || beat === 8) ? "" : undefined} style={{ "--n": i < 2 ? i : i - 2 } as React.CSSProperties}>
                      <div>
                        <b>{r.clause}</b>
                        <span className="swap" data-new={!r.was || beat >= 8 ? "" : undefined}>{r.was && <s data-found={beat === 7 ? "" : undefined}>{r.was}</s>}<span>{r.finding}</span></span>
                        <span className="level" data-level={r.level}>{r.level}</span>
                      </div>
                      {r.was && <div className="w-proof"><div><Face name="nitpick" size={26} /><p>The contract says &ldquo;not less than <mark>ninety (90) days&rsquo;</mark> written notice&rdquo;, not 30.</p></div></div>}
                    </li>
                  ))}
                </ul>
                <h4>Contract</h4>
                <p className="w-text">9. This Agreement renews for further terms of twelve months each unless either party gives not less than <mark data-on={on(7)}>ninety (90) days&rsquo; written notice</mark> before the end of the current term. Fees for a renewed term may rise by up to eight per cent.</p>
                <p className="w-text">10. The Customer shall keep the Vendor informed of any change of address.</p>
              </div>
              <div className="w-ready" data-on={on(10)}><span><b>Ready for you</b>One finding was corrected before you saw it.</span><i>Ask for a change</i><i data-main="" data-on={on(11)}><Check />{beat >= 11 ? "Approved" : "Approve"}</i></div>
            </div>
            <div className="w-info">
              <h4>Properties</h4>
              <dl><div><dt>Agent</dt><dd>{beat >= 2 ? <><Face name="clausewise" size={20} />clausewise</> : "Finding one"}</dd></div><div><dt>Checkers</dt><dd>{beat >= 2 ? <><Face name="nitpick" size={20} /><Face name="fairview" size={20} />2 agents</> : "Not yet"}</dd></div><div><dt>Can read</dt><dd><Lock />Only this file</dd></div></dl>
              <h4>What you asked for</h4>
              <div className="w-needs">{NEEDS.map((n, i) => <p key={n} data-on={on(9)} style={{ "--n": i } as React.CSSProperties}><i><Check /></i>{n}</p>)}</div>
              <h4>Activity</h4>
              <ol>{FEED.map((f) => <li key={f.did} data-on={on(f.at)}><Face name={f.who} size={22} /><p><b>{f.who}</b> {f.did}</p><time>{f.when}</time></li>)}</ol>
            </div>
          </div>
          <div className="w-ask" data-sent={on(2)} aria-hidden="true">
            <div><b data-active=""><SquarePen />New job</b><b><MessageSquare />Chat</b><b><FileText />Files</b><Maximize2 /></div>
            <p data-on={on(1)}><span><FileText />vendor-contract.pdf</span>{ASK.split(" ").map((w, i) => <i key={i} style={{ "--n": i } as React.CSSProperties}>{w} </i>)}</p>
            <div><b><Scale className="tone-a" />Legal<ChevronDown /></b><b><ShieldCheck />2 checkers<ChevronDown /></b><b className="w-wide"><Lock />Private<ChevronDown /></b><Plus /><strong><ArrowUp /></strong></div>
          </div>
        </div>
        <div ref={parts} className="show-parts">
          <div role="group" aria-label="Parts of the example" style={{ "--at": part } as React.CSSProperties}>
            {PARTS.map((x, i) => <button key={x.name} type="button" aria-current={part === i ? "step" : undefined} onClick={() => jump(x.from)}>{x.name}</button>)}
          </div>
        </div>
      </div>
    </section>
  );
}
