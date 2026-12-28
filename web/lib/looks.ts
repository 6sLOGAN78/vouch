"use client";

import * as React from "react";
import type { Agent, Avatar } from "@/lib/types";

interface Look { title: string; avatar: Avatar | null }
// Names and faces that owners chose, by full agent name. Any list of agents that loads fills it in, for every screen.
const looks = new Map<string, Look>();
const readers = new Set<() => void>();
const listen = (tell: () => void) => { readers.add(tell); return () => { readers.delete(tell); }; };

export function keepLooks(agents: Pick<Agent, "name" | "title" | "avatar">[]): void {
  for (const a of agents) looks.set(a.name, { title: a.title, avatar: a.avatar });
  readers.forEach((tell) => tell());
}

/** Nothing is shown for a name without its owner, so one agent can never borrow another's face. */
export const useLook = (name: string): Look | undefined => React.useSyncExternalStore(listen, () => looks.get(name), () => undefined);
