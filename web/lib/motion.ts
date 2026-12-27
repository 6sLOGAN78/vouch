"use client";

import * as React from "react";

/** The site always moves. Screenshot tools can hold it still by putting data-motion="calm" on the page's root. */
export const isCalm = () => document.documentElement.dataset.motion === "calm";
export const useCalm = (): [boolean] => [React.useSyncExternalStore(() => () => {}, isCalm, () => false)];
