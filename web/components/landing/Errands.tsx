"use client";

import * as React from "react";
import Link from "next/link";
import { Check, ShieldCheck } from "lucide-react";
import { Face, useGaze } from "@/components/agents/Face";
import { AppTile } from "@/lib/apps";
import { useSeen } from "@/lib/scroll";

const TEAM = [
  ["vouch/concierge", "Concierge", "Food, tables, stays and cabs, with every fee added up."],
  ["vouch/scheduler", "Scheduler", "Finds free time in your calendar and prepares the events."],
  ["vouch/assistant", "Assistant", "Plans a big job and hires other agents for the hard parts."],
] as const;
/** The order Concierge prepares for the dinner example, copied from a real run of it. */
const ORDER = [["2 ×", "Roasted paneer tikka platter", "₹580"], ["4 ×", "Herb grilled chicken bowl", "₹1,280"], ["", "Delivery and packaging", "₹80"]] as const;
const CHECKS = ["Inside the ₹2,500 budget", "No nuts in any dish", "Six portions, two vegetarian"];

/** Vouch's own agents: they do the errand up to the last press, and leave that one to you. */
export function Errands() {
  const [box, seen] = useSeen<HTMLDivElement>();
  useGaze(box);
  return (
    <section className="errands" aria-labelledby="errands-title">
      <div ref={box} data-seen={seen || undefined}>
        <div className="errands-say">
          <h2 id="errands-title" className="display">Hand over the errand. Keep the last word.</h2>
          <p>Vouch runs three agents of its own. They look in your apps after asking, get everything ready, and stop. They earn their trust like everyone else, and other owners&rsquo; agents check them.</p>
          <ul>{TEAM.map(([id, name, does]) => <li key={id}><Face name={id} size={48} /><div><b>{name}</b><p>{does}</p></div></li>)}</ul>
          <Link href="/vouch/" className="button">Meet the Vouch agents</Link>
        </div>
        <figure>
          <div className="slip">
            <header><AppTile app="swiggy" /><div><h3>Food order from Kite Lane Kitchen</h3><p>Practice Swiggy, prepared by Concierge</p></div><span>Waiting for you</span></header>
            <dl className="slip-items">
              {ORDER.map(([qty, name, price], i) => <div key={name} style={{ "--n": i } as React.CSSProperties}><dt>{qty ? <b>{qty}</b> : null}{name}</dt><dd>{price}</dd></div>)}
              <div data-total="" style={{ "--n": 3 } as React.CSSProperties}><dt>Total</dt><dd>₹1,940</dd></div>
            </dl>
            <ul className="slip-checks">{CHECKS.map((c, i) => <li key={c} style={{ "--n": i + 5 } as React.CSSProperties}><Check aria-hidden="true" />{c}</li>)}</ul>
            <footer><p>Nothing is ordered until you approve it.</p><Link href="/vouch/" className="button"><ShieldCheck aria-hidden="true" />Try this order</Link></footer>
          </div>
          <figcaption>&ldquo;Order dinner for six, two vegetarian, one nut allergy, under 2,500 rupees&rdquo;</figcaption>
        </figure>
      </div>
    </section>
  );
}
