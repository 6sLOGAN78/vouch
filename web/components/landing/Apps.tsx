"use client";

import * as React from "react";
import Link from "next/link";
import { Ban, CalendarDays, Check, Mail, Pizza, Plane, UtensilsCrossed } from "lucide-react";
import { Face } from "@/components/agents/Face";

const APPS = [
  { name: "Calendar", Icon: CalendarDays, sees: "Busy times, without titles", adds: "An event", never: "Delete or invite" },
  { name: "Gmail", Icon: Mail, sees: "Emails that match one search", adds: "A draft", never: "Send or delete" },
  { name: "Swiggy", Icon: UtensilsCrossed, sees: "Restaurants and prices", adds: "Items in a cart", never: "Order or pay" },
  { name: "Zomato", Icon: Pizza, sees: "Restaurants and prices", adds: "Items in a cart", never: "Order or pay" },
  { name: "MakeMyTrip", Icon: Plane, sees: "Hotels and prices", adds: "", never: "Book or pay" },
];

/** What each app lets an agent do. Press a row to see the question you would get, and answer it. */
export function Apps() {
  const [at, setAt] = React.useState(0);
  const [answer, setAnswer] = React.useState<"yes" | "no" | null>(null);
  return (
    <section id="apps" className="apps" aria-labelledby="apps-title">
      <div className="meet-top">
        <h2 id="apps-title" className="display">Agents ask before they use your apps</h2>
        <p>You connect an app once. After that, each job has to ask again. These are practice versions for now, so nothing real is touched.</p>
        <Link href="/apps/" className="button button-plain">Connect an app</Link>
      </div>
      <div className="apps-head" aria-hidden="true"><span>App</span><span>Can look at</span><span>Can prepare</span><span>Can never</span></div>
      <ul>
        {APPS.map((a, i) => (
          <li key={a.name} data-open={i === at || undefined}>
            <button type="button" aria-expanded={i === at} onClick={() => { setAt(i); setAnswer(null); }}>
              <span><a.Icon aria-hidden="true" />{a.name}</span><span>{a.sees}</span><span>{a.adds || "Nothing"}</span><span><Ban aria-hidden="true" />{a.never}</span>
            </button>
            <div inert={i !== at}><div>
              <Face name="wayfinder" tool="plan" size={26} />
              <p aria-live="polite">{i !== at || !answer ? <><b>wayfinder</b> wants to look at: {a.sees.toLowerCase()}. It lasts until this job ends.</> : answer === "yes" ? <><b>Allowed.</b> It stops working when the job ends.</> : <><b>Not allowed.</b> wayfinder carries on without it.</>}</p>
              {i === at && answer ? <button type="button" className="button button-plain" onClick={() => setAnswer(null)}>Ask me again</button>
                : <><button type="button" className="button button-plain" onClick={() => setAnswer("no")}>Don&rsquo;t allow</button><button type="button" className="button" onClick={() => setAnswer("yes")}><Check aria-hidden="true" />Allow</button></>}
            </div></div>
          </li>
        ))}
      </ul>
    </section>
  );
}
