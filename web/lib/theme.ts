"use client";

import * as React from "react";

export type Theme = "light" | "dark";

const read = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

function watch(changed: () => void): () => void {
  const seen = new MutationObserver(changed);
  seen.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return () => seen.disconnect();
}

/** The theme on screen now. public/theme.js sets it before the first paint. */
export function useTheme(): [Theme, (next: Theme) => void] {
  const theme = React.useSyncExternalStore(watch, read, () => "light" as Theme);
  const choose = React.useCallback((next: Theme) => {
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("vouch-theme", next); } catch { /* storage is blocked: it lasts until the page closes */ }
  }, []);
  return [theme, choose];
}
