"use client";

import * as React from "react";
import { useCalm } from "@/lib/motion";

const COLOURS = ["#ffffff", "#ffffff", "#dfe6ff", "#b9c8ff", "#9fb4ff", "#c9cede", "#aeb6cc"];
/** The same numbers every time, so the sky never jumps when the window changes size. */
function dice(seed: number) {
  let s = seed;
  return () => { s = Math.imul(s ^ (s >>> 15), s | 1); s ^= s + Math.imul(s ^ (s >>> 7), s | 61); return ((s ^ (s >>> 14)) >>> 0) / 4294967296; };
}
/** Around 0, and rarely far from it. */
const bell = (roll: () => number) => (roll() + roll() + roll() + roll() - 2) / 2;

/** A night sky: faint stars gather in a band, bright ones glint, and now and then one falls. */
export function Stars({ milky = true, falling = 1 }: { milky?: boolean; falling?: number }) {
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const [calm] = useCalm();
  React.useEffect(() => {
    const el = canvas.current, pen = el?.getContext("2d");
    if (!el || !pen) return;
    const still = document.createElement("canvas"), ink = still.getContext("2d");
    if (!ink) return;
    let w = 1, h = 1, k = 1, bright: { x: number; y: number; r: number; c: string; speed: number; at: number }[] = [];
    const paint = () => {
      w = el.clientWidth || 1; h = el.clientHeight || 1; k = Math.min(devicePixelRatio, 1.5);
      el.width = still.width = w * k; el.height = still.height = h * k;
      const roll = dice(0x5eed1), long = Math.hypot(w, h), turn = -0.5;
      const spot = (x: number, y: number, r: number, c: string, o: number) => { ink.globalAlpha = o; ink.fillStyle = c; ink.beginPath(); ink.arc(x * k, y * k, r * k, 0, 7); ink.fill(); };
      const pick = () => COLOURS[Math.floor(roll() * COLOURS.length)] ?? "#fff";
      const inBand = (wide: number) => { const a = (roll() - 0.5) * long * 1.15, b = bell(roll) * h * wide; return [w / 2 + a * Math.cos(turn) - b * Math.sin(turn), h * 0.36 + a * Math.sin(turn) + b * Math.cos(turn)] as const; };
      if (milky) {
        for (let i = 0; i < 46; i++) { // the dust the band glows with
          const [x, y] = inBand(0.34), r = (90 + roll() * 190) * k, g = ink.createRadialGradient(x * k, y * k, 0, x * k, y * k, r);
          g.addColorStop(0, ["rgba(96,118,220,.085)", "rgba(150,130,210,.07)", "rgba(140,150,190,.05)"][i % 3] ?? "#0000"); g.addColorStop(1, "rgba(0,0,0,0)");
          ink.globalAlpha = 1; ink.fillStyle = g; ink.fillRect(x * k - r, y * k - r, r * 2, r * 2);
        }
        for (let i = 0; i < (w * h) / 460; i++) { const [x, y] = inBand(0.4); spot(x, y, 0.25 + roll() * 0.5, pick(), 0.15 + roll() * 0.6); }
      }
      for (let i = 0; i < (w * h) / 1500; i++) spot(roll() * w, roll() * h, 0.3 + roll() ** 4 * 0.9, pick(), 0.2 + roll() * 0.65);
      bright = Array.from({ length: Math.round(Math.min(64, w / 20)) }, () => ({ x: roll() * w, y: roll() * h, r: 0.8 + roll() ** 3 * 1.5, c: pick(), speed: 0.4 + roll() * 1.3, at: roll() * 7 }));
    };
    let frame = 0, onScreen = true, last = 0;
    // Each one waits, falls, then starts again somewhere else.
    const drop = (after: number) => ({ from: after, x: 0.2 + Math.random() * 0.9, y: Math.random() * (falling > 1 ? 0.5 : 0.28), far: 0.6 + Math.random() * 0.9, takes: 0.8 + Math.random() * 0.7, thick: 0.9 + Math.random() * 1.1 });
    const drops = Array.from({ length: falling }, (_, i) => drop(performance.now() / 1000 + 0.6 + i * 0.7));
    const draw = (ms: number) => {
      frame = onScreen && !document.hidden && !calm ? requestAnimationFrame(draw) : 0;
      const t = ms / 1000;
      if (ms - last < 30 && !calm && !drops.some((d) => t >= d.from && t < d.from + d.takes)) return; // twinkling needs only 30 frames a second
      last = ms;
      pen.globalAlpha = 1; pen.clearRect(0, 0, el.width, el.height); pen.drawImage(still, 0, 0);
      for (const s of bright) {
        const o = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * s.speed + s.at)), x = s.x * k, y = s.y * k, r = s.r * k;
        pen.fillStyle = s.c; pen.globalAlpha = o * 0.13; pen.beginPath(); pen.arc(x, y, r * 4.5, 0, 7); pen.fill();
        pen.globalAlpha = o; pen.beginPath(); pen.arc(x, y, r, 0, 7); pen.fill();
        if (s.r > 1.35) { const ray = r * (5 + 4 * o); pen.globalAlpha = o * 0.55; pen.fillRect(x - ray, y - k * 0.3, ray * 2, k * 0.6); pen.fillRect(x - k * 0.3, y - ray, k * 0.6, ray * 2); }
      }
      for (const [i, d] of drops.entries()) {
        const age = (t - d.from) / d.takes;
        if (age > 1) drops[i] = drop(t + (falling > 1 ? 0.4 + Math.random() * 3.4 : 5.6));
        else if (age >= 0) {
          const go = 1 - (1 - age) ** 2, light = Math.sin(Math.PI * age), x = (d.x * w - go * 460 * d.far) * k, y = (d.y * h + go * 208 * d.far) * k, tail = 190 * d.far * k * light;
          const g = pen.createLinearGradient(x, y, x + tail * 0.91, y - tail * 0.41);
          g.addColorStop(0, "#fff"); g.addColorStop(1, "rgba(160,185,255,0)");
          pen.globalAlpha = light; pen.strokeStyle = g; pen.lineWidth = d.thick * k; pen.lineCap = "round"; pen.beginPath(); pen.moveTo(x, y); pen.lineTo(x + tail * 0.91, y - tail * 0.41); pen.stroke();
        }
      }
    };
    const wake = () => { if (!frame) frame = requestAnimationFrame(draw); };
    const resized = new ResizeObserver(() => { paint(); last = 0; wake(); });
    resized.observe(el);
    const watch = new IntersectionObserver(([e]) => { onScreen = Boolean(e?.isIntersecting); wake(); });
    watch.observe(el);
    document.addEventListener("visibilitychange", wake);
    return () => { cancelAnimationFrame(frame); frame = 1; resized.disconnect(); watch.disconnect(); document.removeEventListener("visibilitychange", wake); };
  }, [calm, milky, falling]);
  return <canvas ref={canvas} className="stars" aria-hidden="true" />;
}
