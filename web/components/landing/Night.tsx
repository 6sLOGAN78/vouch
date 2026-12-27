"use client";

import * as React from "react";
import { useSoftScroll } from "@/lib/scroll";
import { Dots } from "./Dots";
import { GlobeAgents } from "./Network";

/** The dark band at the top of the page, with one drawing behind all of it. */
export function Night({ children }: { children: React.ReactNode }) {
  const agents = React.useRef<HTMLDivElement>(null);
  useSoftScroll();
  return (
    <div className="night">
      <div className="night-sky"><div><Dots agents={agents} /><GlobeAgents ref={agents} /></div></div>
      {children}
    </div>
  );
}
