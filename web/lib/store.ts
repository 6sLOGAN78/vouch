import * as React from "react";

/** A small list of ids kept on this computer, such as starred jobs or saved agents. Every reader updates together. */
export function makeList(key: string) {
  const readers = new Set<() => void>();
  const none: string[] = [];
  let list: string[] | null = null;
  const read = (): string[] => {
    if (list) return list;
    try { list = JSON.parse(localStorage.getItem(key) ?? "[]") as string[]; } catch { list = none; }
    return list;
  };
  const toggle = (id: string) => {
    const now = read();
    list = now.includes(id) ? now.filter((x) => x !== id) : [id, ...now];
    try { localStorage.setItem(key, JSON.stringify(list)); } catch { /* it lasts until the page closes */ }
    readers.forEach((tell) => tell());
  };
  const listen = (tell: () => void) => { readers.add(tell); return () => { readers.delete(tell); }; };
  return () => [React.useSyncExternalStore(listen, read, () => none), toggle] as const;
}

export const useStars = makeList("vouch-stars");
export const useSavedAgents = makeList("vouch-saved");
