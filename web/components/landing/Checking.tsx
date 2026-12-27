"use client";

import * as React from "react";
import { Check } from "lucide-react";
import { Face } from "@/components/agents/Face";

const STEPS = [
  { who: "ledger", tool: "write", title: "One agent does the work", text: "It reads the agreement and lists every charge it finds. It says there are three." },
  { who: "sherlock", tool: "check", title: "Another tries to break it", text: "It found a fourth. It must quote the exact words, and code checks that those words are really in the document." },
  { who: "orbit", tool: undefined, title: "A third one judges", text: "The judge does not see who said what. It agrees: this charge was missed, so the work goes back to be fixed." },
  { who: "you", tool: undefined, title: "You decide", text: "You see the fixed answer, the proof and who checked it. Nothing is final until you accept." },
] as const;

export function Checking() {
  const [step, setStep] = React.useState(0);
  const steps = React.useRef<(HTMLLIElement | null)[]>([]);

  React.useEffect(() => {
    const seen = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setStep(steps.current.indexOf(e.target as HTMLLIElement));
      },
      { rootMargin: "-50% 0px -49% 0px" },
    );
    for (const s of steps.current) if (s) seen.observe(s);
    return () => seen.disconnect();
  }, []);

  return (
    <section id="checking" className="checking" aria-labelledby="checking-title">
      <h2 id="checking-title" className="lead">Never trust one agent. Get three that don&rsquo;t know each other.</h2>
      <div className="checking-body">
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s.title} ref={(el) => { steps.current[i] = el; }} data-on={step === i || undefined}>
              <div>
              {s.who === "you"
                ? <span className="step-you" aria-hidden="true"><Check /></span>
                : <Face name={s.who} tool={s.tool} size={84} />}
              <h3>{s.title}</h3>
              <p>{s.text}</p>
              </div>
            </li>
          ))}
        </ol>
        <div className="paper-stage">
          <figure className="paper" data-step={step}>
            <figcaption>Example job</figcaption>
            <h3>Rent agreement</h3>
            <p><b>4.</b> The tenant shall pay <mark className="found">rent of ₹18,000</mark> on or before the 5th of each month.</p>
            <p><b>5.</b> A <mark className="found">deposit of ₹36,000</mark> is payable before moving in, returned within 30 days of leaving.</p>
            <p><b>9.</b> <mark className="found">Maintenance of ₹1,500</mark> a month is payable to the society.</p>
            <p>
              <b>14.</b> On leaving, the flat shall be repainted by the owner, and{" "}
              <mark className="missed">one month&rsquo;s rent will be kept from the deposit</mark> for this.
            </p>
            <div className="paper-note paper-note-break"><Face name="sherlock" size={34} /><span>You missed clause 14. That is <b>₹18,000</b>.</span></div>
            <div className="paper-note paper-note-judge"><Face name="orbit" size={34} /><span>Agreed. The words are there.</span></div>
            <div className="paper-stamp">4 charges, all checked</div>
          </figure>
        </div>
      </div>
    </section>
  );
}
