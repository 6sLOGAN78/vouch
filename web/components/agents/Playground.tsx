"use client";

import * as React from "react";
import { advance, asleep, hop, newBody, transformOf, type Body } from "@/lib/bodies";
import type { Tool } from "@/lib/face";
import { useCalm } from "@/lib/motion";
import { cn } from "@/lib/cn";
import { Face, useGaze } from "./Face";

export interface Player { name: string; tool?: Tool; size: number; at: number }

const flat = () => 1;

/** Agents with weight. They drop in, bump, stack and hop now and then. Anyone can pick one up and throw it. */
export function Playground({ players, floor = flat, jumpers, dropFrom = 260, className }: {
  players: Player[]; floor?: (share: number) => number; jumpers?: string; dropFrom?: number; className?: string;
}) {
  const box = React.useRef<HTMLDivElement>(null);
  const live = React.useRef<{ bodies: Body[]; wake: () => void } | null>(null);
  const [calm] = useCalm();
  useGaze(box);

  React.useEffect(() => {
    const el = box.current;
    if (!el) return;
    const bodies = players.map((p, i) => newBody(0, 0, (p.size * (0.94 - (i % 2) * 0.02)) / 2));
    const seats = [...el.querySelectorAll<HTMLElement>(".player")];
    const shades = [...el.querySelectorAll<HTMLElement>(".player-shade")];
    const world = { width: 0, floor: (_: number) => 0 };
    const paint = () => bodies.forEach((b, i) => {
      const size = players[i]?.size ?? b.r * 2, off = b.r - size / 2, seat = seats[i], shade = shades[i];
      if (seat) seat.style.transform = `translate(${off}px, ${off}px) ${transformOf(b)}`;
      const ground = world.floor(b.x), high = Math.max(0, ground - b.y - b.r);
      if (shade) {
        shade.style.transform = `translate3d(${(b.x - size / 2).toFixed(1)}px, ${(ground - size * 0.09).toFixed(1)}px, 0) scale(${(1 + b.squash - Math.min(0.5, high / 500)).toFixed(3)})`;
        shade.style.opacity = String(Math.max(0, 1 - high / 190));
      }
    });
    const place = () => {
      const { offsetWidth: w, offsetHeight: h } = el;
      const from = world.width || w;
      world.width = w; world.floor = (x) => floor(x / w) * h;
      for (const b of bodies) b.x *= w / from;
    };
    place();
    bodies.forEach((b, i) => { b.x = Math.max(b.r, Math.min(world.width - b.r, (players[i]?.at ?? 0.5) * world.width)); b.y = world.floor(b.x) - b.r; });
    if (calm) { paint(); el.dataset.ready = ""; return; }

    let frame = 0, last = 0, spare = 0, onScreen = false, dropped = false, page = scrollY, pageSpeed = 0;
    const loop = (now: number) => {
      const seconds = last ? (now - last) / 1000 : 0;
      last = now;
      // A sudden scroll lifts them, like people in a lift.
      const speed = scrollY - page, jolt = speed - pageSpeed;
      page = scrollY; pageSpeed = speed;
      if (jolt > 9) for (const b of bodies) if (b.grounded) { b.vy -= Math.min(460, jolt * 11) * (0.7 + (b.r % 7) / 16); b.grounded = false; }
      spare = advance(bodies, world, seconds + spare);
      paint();
      frame = onScreen && (bodies.some((b) => !asleep(b)) || Math.abs(speed) > 0) ? requestAnimationFrame(loop) : 0;
    };
    const wake = () => { if (!frame && onScreen) { last = 0; frame = requestAnimationFrame(loop); } };
    const watch = new IntersectionObserver(([e]) => {
      onScreen = Boolean(e?.isIntersecting);
      if (!onScreen) { dropped = false; delete el.dataset.ready; } // gone from view: they fall again next time
      else if (!dropped && e && (e.intersectionRatio >= 0.75 || e.intersectionRect.height > innerHeight * 0.55)) {
        dropped = true;
        bodies.forEach((b, i) => {
          b.x = Math.max(b.r, Math.min(world.width - b.r, (players[i]?.at ?? 0.5) * world.width));
          b.y = world.floor(b.x) - b.r - dropFrom * (1.1 + ((i * 7) % players.length) * 0.4);
          b.vx = ((i * 53) % 90) - 45; b.vy = 0; b.turn = ((i * 31) % 10) / 10 - 0.5; b.grounded = false;
        });
        paint();
        el.dataset.ready = "";
      }
      wake();
    }, { threshold: [0, 0.25, 0.5, 0.75, 1] });
    watch.observe(el);
    const resized = new ResizeObserver(() => { place(); wake(); });
    resized.observe(el);
    addEventListener("scroll", wake, { passive: true });
    const fidget = setInterval(() => { const b = bodies[Math.floor(Math.random() * bodies.length)]; if (b && onScreen && !document.hidden) { hop(b); wake(); } }, 1900);

    // The page may scale this box, so pointer places are turned back into the box's own measures.
    const inside = (e: PointerEvent) => { const r = el.getBoundingClientRect(), k = el.offsetWidth / r.width; return { x: (e.clientX - r.left) * k, y: (e.clientY - r.top) * k }; };
    let holding: Body | null = null, moved = 0;
    const grab = (e: PointerEvent) => {
      const i = seats.findIndex((s) => s.contains(e.target as Node));
      if (i < 0 || !bodies[i]) return;
      holding = bodies[i]; holding.held = inside(e); moved = 0;
      if (seats[i]) { seats[i].dataset.held = ""; seats[i].setPointerCapture(e.pointerId); }
      wake();
    };
    const drag = (e: PointerEvent) => { if (holding) { holding.held = inside(e); moved += Math.hypot(e.movementX, e.movementY); wake(); } };
    const drop = () => {
      if (!holding) return;
      const b = holding;
      holding = null; b.held = null;
      for (const s of seats) delete s.dataset.held;
      if (moved < 6) { b.grounded = true; hop(b); }
      wake();
    };
    el.addEventListener("pointerdown", grab); el.addEventListener("pointermove", drag);
    el.addEventListener("pointerup", drop); el.addEventListener("pointercancel", drop);
    live.current = { bodies, wake };
    return () => {
      cancelAnimationFrame(frame); clearInterval(fidget); watch.disconnect(); resized.disconnect(); removeEventListener("scroll", wake);
      el.removeEventListener("pointerdown", grab); el.removeEventListener("pointermove", drag); el.removeEventListener("pointerup", drop); el.removeEventListener("pointercancel", drop);
      live.current = null;
    };
  }, [players, floor, dropFrom, calm]);

  React.useEffect(() => {
    const now = live.current;
    if (!now || !jumpers) return;
    const names = jumpers.split(" ");
    players.forEach((p, i) => { const b = now.bodies[i]; if (b && names.includes(p.name)) hop(b); });
    now.wake();
  }, [jumpers, players]);

  return (
    <div ref={box} className={cn("playground", className)} aria-hidden="true">
      {players.map((p) => <i key={p.name} className="player-shade" style={{ width: p.size, height: p.size * 0.18 }} />)}
      {players.map((p) => <span key={p.name} className="player"><Face name={p.name} tool={p.tool} size={p.size} /></span>)}
    </div>
  );
}
