"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";
import { isCalm } from "@/lib/motion";

let start: ((href: string) => void) | null = null;

/** Goes to a page with the scribble when it crosses between the home page and the app. */
export function go(href: string) {
  if (start) start(href);
  else location.assign(href);
}

const isHome = (path: string) => path === "/";
const LINE = "M-160 210C260-40 620 60 900 110S1560 20 1740 190 1180 420 700 400-140 480 60 620s760-30 1180-20 560 170 260 270-820 40-1180 90-420 180-120 210";

/** One thick line scribbles over the whole screen, our eye blinks, and the line runs out again over the new page. */
export function PageChange() {
  const router = useRouter();
  const pathname = usePathname() ?? "/";
  const cover = React.useRef<HTMLDivElement>(null);
  const line = React.useRef<SVGPathElement>(null);
  const waiting = React.useRef(false);

  const draw = React.useCallback((from: number, to: number) => line.current?.animate(
    { strokeDashoffset: [from, to] }, { duration: 620, easing: "cubic-bezier(0.6, 0, 0.3, 1)", fill: "forwards" },
  ).finished, []);

  React.useEffect(() => {
    const leave = async (href: string) => {
      const to = new URL(href, location.href);
      if (isCalm() || waiting.current || isHome(to.pathname) === isHome(location.pathname)) { router.push(href); return; }
      waiting.current = true;
      router.prefetch(href);
      if (cover.current) cover.current.dataset.on = "";
      await draw(1, 0);
      router.push(href);
    };
    start = (href) => void leave(href);
    const click = (e: MouseEvent) => {
      const link = (e.target as Element | null)?.closest?.("a");
      if (!link || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      if (link.target || link.origin !== location.origin || isHome(link.pathname) === isHome(location.pathname)) return;
      e.preventDefault();
      e.stopPropagation();
      void leave(link.pathname + link.search + link.hash);
    };
    document.addEventListener("click", click, true);
    return () => { start = null; document.removeEventListener("click", click, true); };
  }, [router, draw]);

  React.useEffect(() => {
    if (!waiting.current) return;
    const uncover = setTimeout(async () => {
      await draw(0, -1);
      waiting.current = false;
      if (cover.current) delete cover.current.dataset.on;
    }, 260);
    return () => clearTimeout(uncover);
  }, [pathname, draw]);

  return (
    <div ref={cover} className="page-change" aria-hidden="true">
      <svg viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice"><path ref={line} d={LINE} pathLength={1} /></svg>
      <span className="wordmark-eye"><i /></span>
    </div>
  );
}
