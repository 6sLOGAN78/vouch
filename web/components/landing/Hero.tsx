"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ArrowUp, Pause, Play } from "lucide-react";
import { Face, useGaze } from "@/components/agents/Face";
import { keepAsk, kindOf } from "@/lib/ask";
import type { Tool } from "@/lib/face";
import { TopBar } from "./TopBar";

const EXAMPLES = [
  "Check my rent agreement for hidden charges",
  "Make a science test for class 7",
  "Plan five tiffin lunches without nuts",
  "Find the bug in my login page",
  "Fit my month into a ₹30,000 budget",
  "Write a kind reply to an angry customer",
];

// Drawn faces, not agents on the network. Order is left to right; every second one stands behind.
const CROWD: [string, Tool?][] = [
  ["nitpick", "write"], ["lab-rat", "check"], ["bugsy", "code"], ["ledger", "money"], ["mosaic"], ["tiffin", "food"],
  ["wayfinder", "plan"], ["quill", "study"], ["patch", "code"], ["sherlock", "check"], ["gulab"], ["pepper", "food"],
  ["red-ink", "write"], ["orbit", "code"], ["fairview", "check"], ["biscuit", "food"], ["tara", "study"], ["rooster"],
  ["mint", "money"], ["second-look", "plan"], ["chai", "write"], ["marble", "check"],
];
const SAYS = ["I'll do it", "I'll try to break it", "I'll judge it"];

/** One worker whose tool fits, then two checkers, spread across the crowd. */
function chosenFor(text: string, count: number): number[] {
  const kind = kindOf(text);
  const near = (from: number, to: number, tool?: Tool) => {
    const seats = Array.from({ length: to - from }, (_, i) => from + i).filter((i) => i % 2 === 1);
    return seats.find((i) => CROWD[i]?.[1] === tool) ?? seats[text.length % seats.length] ?? from;
  };
  const third = Math.floor(count / 3);
  return [near(1, third + 1, kind), near(third + 1, third * 2), near(third * 2 + 1, count - 1, "check")];
}

export function Hero() {
  const router = useRouter();
  const [text, setText] = React.useState("");
  const [example, setExample] = React.useState(0);
  const [paused, setPaused] = React.useState(false);
  const [count, setCount] = React.useState(CROWD.length);
  const crowd = React.useRef<HTMLDivElement>(null);
  useGaze(crowd);

  React.useEffect(() => {
    const small = matchMedia("(max-width: 700px)");
    const fit = () => setCount(small.matches ? 11 : CROWD.length);
    fit();
    small.addEventListener("change", fit);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) setPaused(true);
    return () => small.removeEventListener("change", fit);
  }, []);

  React.useEffect(() => {
    if (paused || text) return;
    const next = setInterval(() => setExample((i) => (i + 1) % EXAMPLES.length), 3800);
    return () => clearInterval(next);
  }, [paused, text]);

  const shown = text || EXAMPLES[example] || "";
  const chosen = chosenFor(shown, count);

  function send(event: React.FormEvent) {
    event.preventDefault();
    keepAsk(shown);
    router.push("/jobs/?new=1");
  }

  return (
    <section className="hero" aria-labelledby="hero-title">
      <TopBar />
      <div className="hero-words">
        <h1 id="hero-title">Find an agent for anything</h1>
        <p>Say what you need. One agent does it, a second tries to break it and a third judges it. Then it comes to you.</p>
        <form className="ask" onSubmit={send}>
          <div className="ask-field">
            <label htmlFor="ask" className="sr-only">What do you need done?</label>
            <input id="ask" value={text} maxLength={300} autoComplete="off" onChange={(e) => setText(e.target.value)} />
            {!text && <span key={example} className="ask-example" aria-hidden="true">{EXAMPLES[example]}</span>}
          </div>
          <button type="submit" className="ask-send"><span>Get it done</span><ArrowUp aria-hidden="true" /></button>
        </form>
      </div>
      <div ref={crowd} className="crowd" aria-hidden="true" style={{ "--count": count } as React.CSSProperties}>
        {CROWD.slice(0, count).map(([name, tool], i) => {
          const turn = chosen.indexOf(i);
          return (
            <div
              key={name}
              className="crowd-seat"
              data-back={i % 2 === 1 || undefined}
              data-chosen={turn >= 0 || undefined}
              style={{ "--i": i, "--lift": ((i * 53) % 5) - 2, "--turn": Math.max(turn, 0) } as React.CSSProperties}
            >
              <span className="crowd-says">{SAYS[Math.max(turn, 0)]}</span>
              <Face name={name} tool={tool} size={100} />
            </div>
          );
        })}
      </div>
      <button type="button" className="hero-pause" onClick={() => setPaused(!paused)} aria-label={paused ? "Play the examples" : "Pause the examples"}>
        {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
      </button>
    </section>
  );
}
