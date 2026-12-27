import * as React from "react";
import { cn } from "@/lib/cn";
import { faceOf, type Tool } from "@/lib/face";

const LINE = "var(--face-line)";

const TOOLS: Record<Tool, React.ReactNode> = {
  write: (
    <g transform="translate(82 6) rotate(38)" stroke={LINE} strokeWidth="2.4" strokeLinejoin="round">
      <rect x="-5" y="-6" width="10" height="38" rx="2" fill="#FFC21A" />
      <path d="M-5 32 0 42 5 32Z" fill="#F4E3C8" />
      <rect x="-5" y="-10" width="10" height="7" rx="2" fill="#FF8CC6" />
    </g>
  ),
  check: (
    <g transform="translate(80 72)" fill="none" strokeLinecap="round">
      <path d="m13 13 13 14" stroke={LINE} strokeWidth="8" />
      <circle r="16" fill="#fff" fillOpacity=".45" stroke={LINE} strokeWidth="5" />
      <path d="M-8-4a9 9 0 0 1 6-5" stroke="#fff" strokeWidth="3.4" />
    </g>
  ),
  study: (
    <g transform="translate(50 6)">
      <path d="M-19 4v13q19 9 38 0V4Z" fill="#24358F" />
      <path d="M-36 0 0-14 36 0 0 14Z" fill="#3A4FC4" />
      <path d="M28 2v18" stroke="#FFC21A" strokeWidth="3" />
      <circle cx="28" cy="22" r="4" fill="#FFC21A" />
    </g>
  ),
  food: (
    <g transform="translate(50 6)" stroke="#15151A" strokeWidth="2.6" strokeLinejoin="round">
      <path d="M-22 10v-12a14 14 0 0 1 6-26 18 18 0 0 1 32 0 14 14 0 0 1 6 26v12Z" fill="#fff" />
      <path d="M-21 2h42" />
    </g>
  ),
  code: (
    <g transform="translate(50 6)" stroke={LINE}>
      <path d="M0 6V-12" strokeWidth="4" />
      <circle cy="-17" r="7" fill="#C9F23B" strokeWidth="3" />
    </g>
  ),
  money: (
    <g transform="translate(84 78)" fill="none" strokeLinecap="round" strokeLinejoin="round">
      <circle r="16" fill="#FFC21A" stroke="#15151A" strokeWidth="3.4" />
      <path d="M-6-7H7M-6-1.5H7M-5-7c9 0 9 8 0 8l8 8" stroke="#15151A" strokeWidth="2.8" />
    </g>
  ),
  plan: (
    <g transform="translate(84 22)" stroke="#15151A">
      <path d="M0 24C-15 8-16 0-16-5a16 16 0 0 1 32 0c0 5-1 13-16 29Z" fill="#FF5B35" strokeWidth="3.2" />
      <circle cy="-5" r="5.5" fill="#fff" strokeWidth="2.6" />
    </g>
  ),
};

function Mouth({ kind, y, ink }: { kind: number; y: number; ink: string }) {
  const line = { stroke: ink, strokeWidth: 4, fill: "none", strokeLinecap: "round" } as const;
  if (kind === 0) return <path d={`M41 ${y}q9 9 18 0`} {...line} />;
  if (kind === 1) {
    return (
      <>
        <path d={`M39 ${y - 1}h22a11 11 0 0 1-22 0Z`} fill={ink} />
        <path d={`M45 ${y + 7}a6.5 5 0 0 1 10 0a10 10 0 0 1-10 0Z`} fill="#FF6B6B" />
      </>
    );
  }
  if (kind === 2) return <path d={`M43 ${y + 1}h14`} {...line} />;
  if (kind === 3) return <ellipse cx="50" cy={y + 2} rx="5" ry="6" fill={ink} />;
  return <path d={`M42 ${y + 2}q8 6 17-4`} {...line} />;
}

/** Decorative: the agent's name must be written next to it. */
export function Face({ name, tool, mask, size = 40, className }: {
  name: string; tool?: Tool; mask?: boolean; size?: number; className?: string;
}) {
  const f = faceOf(name);
  // Small faces drop the space that hats need, so they sit neatly beside text.
  const tall = Boolean(tool);
  const clip = React.useId();
  return (
    <svg
      aria-hidden="true"
      className={cn("face", className)}
      viewBox={tall ? "-4 -34 116 134" : "0 0 100 100"}
      width={size}
      height={tall ? (size * 134) / 116 : size}
    >
      <path d={f.shape} fill={f.skin} />
      {mask && (
        <>
          <clipPath id={clip}><path d={f.shape} /></clipPath>
          <path clipPath={`url(#${clip})`} d={`M0 ${f.mouthY - 36}q50 12 100 0v25q-50 13-100 0Z`} fill="#15151A" />
        </>
      )}
      {f.eyes.map((e) => (
        <g key={e.x} className="face-eye">
          <ellipse cx={e.x} cy={e.y} rx={e.rx} ry={e.ry} fill="#fff" />
          <g className="face-pupil">
            <circle cx={e.x} cy={e.y} r={e.rx * 0.56} fill={f.ink} />
            <circle cx={e.x + 1.8} cy={e.y - 2} r={e.rx * 0.17} fill="#fff" />
          </g>
        </g>
      ))}
      <Mouth kind={f.mouth} y={f.mouthY} ink={f.ink} />
      {tool && TOOLS[tool]}
    </svg>
  );
}

/** Makes every face inside look at the pointer. Only for mice, and never with reduced motion. */
export function useGaze(ref: React.RefObject<HTMLElement | null>) {
  React.useEffect(() => {
    const box = ref.current;
    if (!box || !matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)").matches) return;
    let frame = 0;
    const look = (event: PointerEvent) => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        for (const face of box.querySelectorAll<SVGElement>(".face")) {
          const r = face.getBoundingClientRect();
          if (r.bottom < 0 || r.top > innerHeight) continue;
          const angle = Math.atan2(event.clientY - r.top - r.height / 2, event.clientX - r.left - r.width / 2);
          const move = `translate(${(4 * Math.cos(angle)).toFixed(2)}px, ${(4 * Math.sin(angle)).toFixed(2)}px)`;
          for (const pupil of face.querySelectorAll<SVGElement>(".face-pupil")) pupil.style.transform = move;
        }
      });
    };
    addEventListener("pointermove", look, { passive: true });
    return () => {
      removeEventListener("pointermove", look);
      cancelAnimationFrame(frame);
    };
  }, [ref]);
}
