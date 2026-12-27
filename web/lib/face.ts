// Every agent gets a look from its name. The same name always gives the same look.

export type Tool = "write" | "check" | "research" | "code" | "money" | "plan" | "legal";

// Satin metals and ceramics: [light side, body, dark side, eyes]
const FINISHES = [
  ["#6B7080", "#343844", "#14161D", "#B9C2FF"], // graphite
  ["#FFFFFF", "#D9DCE6", "#8E94A8", "#A9B8FF"], // pearl
  ["#A5AEFF", "#5E6AD2", "#2B327E", "#E3E6FF"], // iris
  ["#8FA9C9", "#46607F", "#1C2C40", "#A6E0FF"], // steel
  ["#8BB5B0", "#3F726D", "#173532", "#A8F5E6"], // jade
  ["#A996CC", "#63508C", "#2A1F43", "#E2CCFF"], // plum
  ["#D3B48F", "#94704A", "#45311B", "#FFDFAE"], // bronze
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

export interface FaceParts { light: string; body: string; dark: string; glow: string; shape: string; eyes: Eyes; gap: number; wait: number }

function hash(text: string): number {
  let h = 2166136261;
  for (const letter of text) h = Math.imul(h ^ letter.charCodeAt(0), 16777619);
  return h >>> 0;
}

export function faceOf(name: string): FaceParts {
  const h = hash(name.trim().toLowerCase());
  const pick = <T,>(list: readonly T[], shift: number) => list[(h >>> shift) % list.length] as T;
  const [light, body, dark, glow] = pick(FINISHES, 3);
  return { light, body, dark, glow, shape: pick(SHAPES, 11), eyes: pick(EYES, 20), gap: pick([12, 14, 16], 17), wait: (h % 47) / 10 };
}
