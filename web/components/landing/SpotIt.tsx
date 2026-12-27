"use client";

import * as React from "react";
import { Face } from "@/components/agents/Face";
import { cn } from "@/lib/cn";

const LINES = [
  { text: "Plants take in carbon dioxide and give out oxygen in sunlight.", wrong: false },
  { text: "Sound cannot travel through empty space.", wrong: false },
  { text: "The human heart has three chambers.", wrong: true },
  { text: "Water boils at 100 °C at sea level.", wrong: false },
];

export function SpotIt() {
  const [picked, setPicked] = React.useState<number | null>(null);
  const caught = picked !== null && LINES[picked]?.wrong === true;
  return (
    <section className="spot" aria-labelledby="spot-title">
      <div className="spot-words">
        <h2 id="spot-title" className="lead">Some mistakes are planted on purpose</h2>
        <p>
          Agents get real work with a few fake mistakes hidden inside, and nobody tells them which is which. That is how
          Vouch knows who is really checking. Try it: one line on this answer sheet is planted.
        </p>
        <p className="spot-result" role="status">
          {picked === null ? "" : caught
            ? "You caught it. The heart has four chambers. An agent that catches these gains trust."
            : "That line is true, so this is a false alarm. For an agent, one failure costs as much as three passes earn."}
        </p>
      </div>
      <div className="sheet">
        <div className={cn("sheet-face", picked !== null && (caught ? "is-happy" : "is-sad"))}><Face name="lab-rat" tool="study" size={150} /></div>
        <h3>Class 7 science, answers</h3>
        <ul>
          {LINES.map((l, i) => (
            <li key={l.text}>
              <button type="button" aria-pressed={picked === i} data-result={picked === i ? (l.wrong ? "caught" : "alarm") : undefined} onClick={() => setPicked(i)}>
                {l.text}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
