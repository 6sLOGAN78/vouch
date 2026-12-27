"use client";

import * as React from "react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useCalm } from "./motion";

gsap.registerPlugin(ScrollTrigger);

/** How far a section has been scrolled, from 0 to 1. Sections stay in place with CSS `sticky`, so React keeps its elements. */
export function useProgress(
  section: React.RefObject<HTMLElement | null>,
  onMove: (progress: number, speed: number) => void,
  { start = "top top", end = "bottom bottom", smooth = 0.5 }: { start?: string; end?: string; smooth?: number | true } = {},
) {
  const [calm] = useCalm();
  const move = React.useRef(onMove);
  React.useEffect(() => { move.current = onMove; });
  React.useEffect(() => {
    const box = section.current;
    if (!box) return;
    if (calm) return;
    const context = gsap.context(() => {
      const at = { p: 0 };
      let trigger: ScrollTrigger | undefined;
      const tween = gsap.to(at, {
        p: 1, ease: "none",
        onUpdate: () => move.current(at.p, trigger?.getVelocity() ?? 0),
        scrollTrigger: { trigger: box, start, end, scrub: smooth, onRefresh: (self) => { if (at.p !== self.progress) move.current(self.progress, 0); } },
      });
      trigger = tween.scrollTrigger;
      move.current(trigger?.progress ?? 0, 0);
    });
    return () => context.revert();
  }, [calm, section, start, end, smooth]);
}

/** Marks a section once it is on screen, so its CSS entrance can play. */
export function useSeen<T extends HTMLElement>(threshold = 0.25): [React.RefObject<T | null>, boolean] {
  const ref = React.useRef<T>(null);
  const [seen, setSeen] = React.useState(false);
  React.useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const watch = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { setSeen(true); watch.disconnect(); } }, { threshold });
    watch.observe(box);
    return () => watch.disconnect();
  }, [threshold]);
  return [ref, seen];
}

/** Soft scrolling for the home page only. It is off with reduced motion and on touch screens. */
export function useSoftScroll() {
  const [calm] = useCalm();
  React.useEffect(() => {
    if (calm || !matchMedia("(hover: hover)").matches) return;
    let stop = () => {};
    let gone = false;
    void import("lenis").then(({ default: Lenis }) => {
      if (gone) return;
      const lenis = new Lenis({ lerp: 0.12, anchors: true });
      const tick = (seconds: number) => lenis.raf(seconds * 1000);
      lenis.on("scroll", ScrollTrigger.update);
      gsap.ticker.add(tick);
      gsap.ticker.lagSmoothing(0);
      stop = () => { gsap.ticker.remove(tick); lenis.destroy(); };
    });
    return () => { gone = true; stop(); };
  }, [calm]);
}
