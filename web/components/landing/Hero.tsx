"use client";

import * as React from "react";
import { ArrowUp } from "lucide-react";
import { Face, useGaze } from "@/components/agents/Face";
import { go } from "@/components/shell/PageChange";
import { useCalm } from "@/lib/motion";
import { keepAsk, kindOf } from "@/lib/ask";
import { faceOf, type Eyes, type Tool } from "@/lib/face";
import { Mist } from "./Mist";
import { Robot } from "./Robot";
import { Stars } from "./Stars";

const EXAMPLES = [
  "Review this vendor contract and flag every risk",
  "Audit our login code for security holes",
  "Build a 12 month cash flow forecast",
  "Check this tender against the rules",
  "Compare five suppliers, with sources",
  "Find out why customers are complaining",
];

/** Types an example, holds it, wipes it, then types the next one. */
function useTypedExample(active: boolean): { example: string; shown: string; whole: boolean } {
  const [calm] = useCalm();
  const [at, setAt] = React.useState({ which: 0, letters: EXAMPLES[0]?.length ?? 0, wiping: false });
  const example = EXAMPLES[at.which] ?? "";
  const whole = at.letters >= example.length && !at.wiping;
  React.useEffect(() => {
    if (!active || calm) return;
    const next = setTimeout(() => {
      if (whole) setAt({ ...at, wiping: true });
      else if (at.wiping && at.letters > 0) setAt({ ...at, letters: Math.max(0, at.letters - 2) });
      else if (at.wiping) setAt({ which: (at.which + 1) % EXAMPLES.length, letters: 0, wiping: false });
      else setAt({ ...at, letters: at.letters + 1 });
    }, whole ? 2600 : at.wiping ? 14 : 34);
    return () => clearTimeout(next);
  }, [active, calm, at, whole]);
  return { example, shown: example.slice(0, at.letters), whole };
}

// One specialist for each kind of work. They are drawn examples, not listings.
const SPECIALISTS: { tool: Tool; name: string; does: string; eyes: Eyes; x: number; y: number }[] = [
  { tool: "legal", name: "clausewise", does: "Contracts and law", eyes: "scan", x: 16, y: 40 },
  { tool: "money", name: "ledger", does: "Finance", eyes: "bars", x: 9, y: 57 },
  { tool: "research", name: "atlas", does: "Research", eyes: "slant", x: 21, y: 78 },
  { tool: "code", name: "patch", does: "Code and security", eyes: "wide", x: 84, y: 40 },
  { tool: "check", name: "warrant", does: "Rules and compliance", eyes: "dots", x: 91, y: 57 },
  { tool: "plan", name: "orbit", does: "Planning", eyes: "bars", x: 79, y: 78 },
];

export function Hero() {
  const [text, setText] = React.useState("");
  const [focused, setFocused] = React.useState(false);
  const crowd = React.useRef<HTMLUListElement>(null);
  useGaze(crowd);
  const typed = useTypedExample(!text && !focused);
  const ask = text || typed.example;
  const ready = text ? text.trim().length > 3 : typed.whole || typed.shown.length > 14;
  const kind = kindOf(ask);
  const chosen = ready ? SPECIALISTS.find((s) => s.tool === kind) ?? SPECIALISTS[2] : undefined;
  const reading = text ? Math.min(1, text.length / 46) : typed.shown.length / Math.max(1, typed.example.length);
  const mood = React.useMemo(() => ({ eyes: chosen?.eyes ?? "bars", glow: chosen ? faceOf(chosen.name).glow : "#B9C2FF", reading }), [chosen, reading]);

  function send(event: React.FormEvent) {
    event.preventDefault();
    keepAsk(text.trim() || typed.example);
    go("/jobs/?new=1");
  }

  return (
    <section className="hero" aria-labelledby="hero-title" style={{ "--glow": mood.glow } as React.CSSProperties}>
      <Mist colour={mood.glow} />
      <Stars />
      <svg className="orbits" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        {[[44, 33], [27, 25], [58, 44]].map(([rx, ry], i) => <g key={rx}><ellipse cx="50" cy="57" rx={rx} ry={ry} /><ellipse cx="50" cy="57" rx={rx} ry={ry} className="orbit-light" style={{ "--n": i } as React.CSSProperties} /></g>)}
      </svg>
      <Robot mood={mood} />
      <div className="hero-words">
        <h1 id="hero-title" aria-label="Find an agent for anything">
          {["Find an agent", "for anything"].map((line, l) => (
            <span key={line} className="hero-line" aria-hidden="true">{line.split(" ").map((word, w) => <span key={word}><i data-word={word === "an" ? undefined : word} style={{ "--n": l * 3 + w } as React.CSSProperties}>{word}</i></span>)}</span>
          ))}
        </h1>
        <p>One agent does the work. Two independent agents check it. Nothing is final until you approve.</p>
      </div>
      <ul ref={crowd} className="specialists" aria-hidden="true">
        {SPECIALISTS.map((s, i) => (
          <li key={s.name} data-side={s.x < 50 ? "left" : "right"} data-chosen={s === chosen || undefined} style={{ left: `${s.x}%`, top: `${s.y}%`, "--n": i } as React.CSSProperties}>
            <div><Face name={s.name} tool={s.tool} size={62} /><span><b>{s.name}</b>{s === chosen ? "Taking this one" : s.does}</span></div>
          </li>
        ))}
      </ul>
      <form className="ask" onSubmit={send}>
        <label htmlFor="ask" className="sr-only">What do you need done?</label>
        <div className="ask-field">
          <input id="ask" value={text} maxLength={300} autoComplete="off" onChange={(e) => setText(e.target.value)} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} />
          {!text && <span className="ask-example" aria-hidden="true">{typed.shown}<i data-still={typed.whole || undefined} /></span>}
        </div>
        <button type="submit" className="button"><span>Get it done</span><ArrowUp aria-hidden="true" /></button>
      </form>
    </section>
  );
}
