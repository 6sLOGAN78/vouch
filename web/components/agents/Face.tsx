"use client";

import * as React from "react";
import { cn } from "@/lib/cn";
import { faceFrom, faceOf, type Eyes, type Tool } from "@/lib/face";
import { useLook } from "@/lib/looks";
import type { Avatar } from "@/lib/types";
import { useCalm } from "@/lib/motion";

// Line icons on the small badge, drawn in a 24 by 24 box.
const TOOLS: Record<Tool, string> = {
  write: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3",
  check: "M5 12.5l4.5 4.5L19 7.5",
  research: "M10.5 4a6.5 6.5 0 1 1 0 13a6.5 6.5 0 1 1 0-13zM15.5 15.5L20 20",
  code: "M8 7l-5 5 5 5M16 7l5 5-5 5",
  money: "M5 19V11M12 19V5M19 19v-6",
  plan: "M4 6h16M4 12h10M4 18h13",
  legal: "M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z",
};

function Eye({ kind, x, side, glow }: { kind: Eyes; x: number; side: -1 | 1; glow: string }) {
  if (kind === "dots") return <circle cx={x} cy="49" r="5.6" fill={glow} />;
  if (kind === "wide") return <rect x={x - 7} y="45" width="14" height="8" rx="4" fill={glow} />;
  if (kind === "scan") return <circle cx={x} cy="49" r="5.2" fill="none" stroke={glow} strokeWidth="3.4" />;
  if (kind === "slant") return <path d={`M${x - 6 * side} 45.5L${x + 6 * side} 52`} stroke={glow} strokeWidth="6" strokeLinecap="round" transform={`rotate(${side * -52} ${x} 49)`} />;
  return <rect x={x - 3.8} y="41.5" width="7.6" height="15" rx="3.8" fill={glow} />;
}

/** Decorative: the agent's name must be written next to it. Give the full `owner/name`, so a face its owner made is found. */
export function Face({ name, avatar, tool, size = 40, className }: { name: string; avatar?: Avatar; tool?: Tool; size?: number; className?: string }) {
  const look = useLook(name)?.avatar;
  const own = avatar ?? look;
  const f = own ? faceFrom(own) : faceOf(name);
  const id = React.useId();
  const url = (part: string) => `url(#${id}${part})`;
  return (
    <svg aria-hidden="true" className={cn("face", className)} viewBox="0 0 100 100" width={size} height={size} style={{ "--wait": `${f.wait}s` } as React.CSSProperties}>
      <defs>
        <radialGradient id={`${id}b`} cx=".34" cy=".2" r=".95"><stop offset="0" stopColor={f.light} /><stop offset=".48" stopColor={f.body} /><stop offset="1" stopColor={f.dark} /></radialGradient>
        <radialGradient id={`${id}r`} cx=".5" cy=".42" r=".6"><stop offset=".8" stopColor="#fff" stopOpacity="0" /><stop offset="1" stopColor="#fff" stopOpacity=".34" /></radialGradient>
        <radialGradient id={`${id}g`}><stop offset="0" stopColor="#fff" stopOpacity=".8" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></radialGradient>
        <linearGradient id={`${id}v`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2A2E3D" /><stop offset=".45" stopColor="#0B0C12" /><stop offset="1" stopColor="#05060A" /></linearGradient>
      </defs>
      {f.ears === "pods" ? <g fill={f.body}><rect x="-3" y="36" width="14" height="28" rx="6" /><rect x="89" y="36" width="14" height="28" rx="6" /></g> : null}
      {f.ears === "antenna" ? <g><path d="M50 8V-4" stroke={f.light} strokeWidth="4" strokeLinecap="round" /><circle cx="50" cy="-7" r="5" fill={f.glow} /></g> : null}
      <g className="face-body">
        <path d={f.shape} fill={url("b")} />
        <path d={f.shape} fill={url("r")} />
        <ellipse cx="33" cy="18" rx="21" ry="10" fill={url("g")} transform="rotate(-24 33 18)" />
        <rect x="15" y="31.5" width="70" height="36" rx="18" fill={f.dark} opacity=".55" />
        <rect x="16.5" y="32" width="67" height="33.5" rx="16.75" fill={url("v")} />
        <path d="M31 35.2h38a13 13 0 0 1 11 6.5Q50 37 20 41.700a13 13 0 0 1 11-6.500Z" fill="#fff" opacity=".17" />
      </g>
      <g className="face-gaze">
        {([-1, 1] as const).map((side) => {
          const x = 50 + side * f.gap;
          return <g key={side} className="face-eye"><circle cx={x} cy="49" r="13" fill={f.glow} opacity=".13" /><Eye kind={f.eyes} x={x} side={side} glow={f.glow} /></g>;
        })}
      </g>
      {tool && (
        <g className="face-badge">
          <circle cx="80" cy="80" r="17" fill="#0B0C12" /><circle cx="80" cy="80" r="16.300" fill="none" stroke="#fff" strokeOpacity=".26" strokeWidth="1.4" />
          <path d={TOOLS[tool]} transform="translate(69.5 69.500) scale(.875)" fill="none" stroke="#fff" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
    </svg>
  );
}

/** Makes every agent inside look at the pointer. Only for mice, and never while movement is off. */
export function useGaze(ref: React.RefObject<HTMLElement | null>) {
  const [calm] = useCalm();
  React.useEffect(() => {
    if (calm || !matchMedia("(hover: hover)").matches) return;
    let frame = 0;
    const look = (event: PointerEvent) => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const box = ref.current?.getBoundingClientRect();
        if (!box || box.bottom < 0 || box.top > innerHeight) return;
        // Read every place first, then write, so the browser lays the page out once.
        const faces = [...(ref.current?.querySelectorAll<SVGElement>(".face") ?? [])].map((face) => ({ gaze: face.querySelector<SVGElement>(".face-gaze"), r: face.getBoundingClientRect() }));
        for (const { gaze, r } of faces) {
          const dx = event.clientX - r.left - r.width / 2, dy = event.clientY - r.top - r.height / 2;
          const far = Math.hypot(dx, dy) || 1, pull = Math.min(1, far / 160);
          if (gaze) gaze.style.transform = `translate(${((dx / far) * 8 * pull).toFixed(1)}px, ${((dy / far) * 5 * pull).toFixed(1)}px)`;
        }
      });
    };
    addEventListener("pointermove", look, { passive: true });
    return () => { removeEventListener("pointermove", look); cancelAnimationFrame(frame); };
  }, [ref, calm]);
}
