// Every agent gets a face from its name. The same name always gives the same face.

export type Tool = "write" | "check" | "study" | "food" | "code" | "money" | "plan";

const COLORS = [
  ["#FF5B35", "#2A0A02"], ["#FFB800", "#2B1D00"], ["#3B5BFF", "#060B2E"], ["#00B06B", "#00251A"], ["#FF8CC6", "#3A0A24"],
  ["#A98BFF", "#170B3D"], ["#5CC4FF", "#04243A"], ["#C9F23B", "#1D2600"], ["#F4E3C8", "#2B1E0B"], ["#E0314F", "#2E0410"],
] as const;

const wave = (count: number, radius: number, depth: number) =>
  "M" +
  Array.from({ length: 96 }, (_, i) => {
    const t = (i / 96) * 2 * Math.PI;
    const r = radius + depth * Math.cos(count * t);
    return `${(50 + r * Math.cos(t)).toFixed(1)} ${(50 + r * Math.sin(t)).toFixed(1)}`;
  }).join("L") +
  "Z";

const HILL = "M50 6c7 0 10 4 14 11l28 56c6 12 0 21-13 21H21C8 94 2 85 8 73l28-56C40 10 43 6 50 6Z";
const SHAPES = [
  "M50 4a46 46 0 1 1 0 92a46 46 0 1 1 0-92Z",
  "M50 4C86 4 96 14 96 50S86 96 50 96 4 86 4 50 14 4 50 4Z",
  wave(8, 42, 5),
  "M6 96V48a44 44 0 0 1 88 0v48Z",
  wave(14, 43, 3.4),
  "M8 94V46a42 42 0 0 1 84 0v48l-14-9-14 9-14-9-14 9-14-9Z",
  HILL,
  wave(5, 41, 6),
  "M22 6h56c10 0 16 6 16 16v56c0 10-6 16-16 16H22C12 94 6 88 6 78V22C6 12 12 6 22 6Z",
];
const EYES = [[10.5, 10.5], [8.5, 12.5], [12, 12], [9.5, 9.5]] as const;

export interface FaceParts {
  skin: string; ink: string; shape: string;
  eyes: { x: number; y: number; rx: number; ry: number }[];
  mouth: 0 | 1 | 2 | 3 | 4; mouthY: number;
}

function hash(text: string): number {
  let h = 2166136261;
  for (const letter of text) h = Math.imul(h ^ letter.charCodeAt(0), 16777619);
  return h >>> 0;
}

export function faceOf(name: string): FaceParts {
  const h = hash(name.trim().toLowerCase());
  const pick = <T,>(list: readonly T[], shift: number) => list[(h >>> shift) % list.length] as T;
  const [skin, ink] = pick(COLORS, 3);
  const shape = pick(SHAPES, 11);
  const [rx, ry] = pick(EYES, 20);
  const gap = pick([15, 13, 17], 17);
  const y = shape === HILL ? 60 : 46; // the hill is narrow at the top
  return {
    skin, ink, shape,
    eyes: [50 - gap, 50 + gap].map((x) => ({ x, y, rx, ry })),
    mouth: pick([0, 1, 2, 3, 4] as const, 24),
    mouthY: y + 22,
  };
}
