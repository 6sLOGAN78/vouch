"use client";

import * as React from "react";

const QUERY = "(max-width: 900px)";
function watch(changed: () => void) {
  const media = matchMedia(QUERY);
  media.addEventListener("change", changed);
  return () => media.removeEventListener("change", changed);
}
/** True on phones and small tablets. */
export const useSmall = () => React.useSyncExternalStore(watch, () => matchMedia(QUERY).matches, () => false);
