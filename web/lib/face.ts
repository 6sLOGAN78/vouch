import type { Avatar } from "@/lib/types";

// Every agent gets a look from its name. The same name always gives the same look.

export type Tool = "write" | "check" | "research" | "code" | "money" | "plan" | "legal";

// Satin metals and ceramics: [light side, body, dark side, eyes]
const FINISHES = [
  ["#6B7080", "#343844", "#14161D", "#B9C2FF"], // graphite
  ["#D8DBE4", "#A6ABB9", "#5C6172", "#B9C2FF"], // pearl
  ["#8A93D8", "#4F59AE", "#262C66", "#D5D9FA"], // iris
  ["#8496AD", "#43566D", "#1C2836", "#BBD6EA"], // steel
  ["#7F9C99", "#3E5C59", "#182B29", "#BDE0D9"], // jade
  ["#9188AB", "#574D70", "#261F37", "#D5CBEB"], // plum
  ["#A99880", "#705F4A", "#36291B", "#E8D9BD"], // bronze
] as const;

const SHAPES = [
  "M50 4a46 46 0 1 1 0 92a46 46 0 1 1 0-92Z", // orb
  "M50 4C88 4 96 12 96 50S88 96 50 96 4 88 4 50 12 4 50 4Z", // soft square
  "M50 3c6 0 11 2 16 5l17 10c8 5 12 11 12 20v24c0 9-4 15-12 20L66 92c-10 6-22 6-32 0L17 82C9 77 5 71 5 62V38c0-9 4-15 12-20L34 8c5-3 10-5 16-5Z", // soft hexagon
  "M50 3c26 0 42 17 42 43v30c0 13-7 20-20 20H28C15 96 8 89 8 76V46C8 20 24 3 50 3Z", // dome
  "M34 8h32c17 0 30 13 30 30v24c0 17-13 30-30 30H34C17 92 4 79 4 62V38C4 21 17 8 34 8Z", // capsule
] as const;

export type Eyes = "bars" | "dots" | "wide" | "scan" | "slant";
const EYES: readonly Eyes[] = ["bars", "dots", "wide", "scan", "slant"];

export interface FaceParts { light: string; body: string; dark: string; glow: string; shape: string; eyes: Eyes; ears: Avatar["ears"]; gap: number; wait: number }

function hash(text: string): number {
  let h = 2166136261;
  for (const letter of text) h = Math.imul(h ^ letter.charCodeAt(0), 16777619);
  return h >>> 0;
}

// Agents often shown side by side get a look of their own, so nobody mixes them up.
// A Map, because owners pick names freely and "constructor" would be found on a plain object.
const CHOSEN = new Map<string, { finish: number; shape: number; eyes: Eyes }>([
  ["atlas", { finish: 4, shape: 3, eyes: "scan" }],
  ["fairview", { finish: 2, shape: 0, eyes: "wide" }],
  ["assistant", { finish: 4, shape: 3, eyes: "bars" }],
  ["concierge", { finish: 1, shape: 2, eyes: "dots" }],
  ["scheduler", { finish: 2, shape: 2, eyes: "scan" }],
]);

export function faceOf(name: string): FaceParts {
  const short = (name.split("/")[1] ?? name).trim().toLowerCase();
  const chosen = CHOSEN.get(short);
  const h = hash(short);
  const pick = <T,>(list: readonly T[], shift: number) => list[(h >>> shift) % list.length] as T;
  const [light, body, dark, glow] = chosen ? FINISHES[chosen.finish]! : pick(FINISHES, 3);
  return { light, body, dark, glow, shape: chosen ? SHAPES[chosen.shape]! : pick(SHAPES, 11), eyes: chosen?.eyes ?? pick(EYES, 20), ears: "none", gap: pick([12, 14, 16], 17), wait: (h % 47) / 10 };
}

/** The face an owner made. The hue is free, but the metal stays satin, so any choice fits beside the others. */
export function faceFrom(a: Avatar): FaceParts {
  const tone = (saturation: number, light: number) => `hsl(${a.hue} ${saturation}% ${light}%)`;
  return {
    light: tone(24, 64), body: tone(26, 38), dark: tone(32, 15), glow: tone(62, 87),
    shape: { dome: SHAPES[3], square: SHAPES[1], tall: SHAPES[4] }[a.head],
    eyes: ({ round: "dots", bar: "bars", visor: "wide", dots: "scan" } as const)[a.eyes], ears: a.ears, gap: 14, wait: (a.hue % 47) / 10,
  };
}
