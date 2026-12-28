// "Remind me to call the bank tomorrow at 9" becomes words and a time. It runs here because only the browser
// knows the person's time zone. The person sees and can change both before anything is saved.
const DAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];
const START = /^\s*(?:please\s+)?remind me\b\s*(?:(?:to|about|that)\b\s*)?/i;
const AFTER = /\bin (an?|\d{1,3}) (min(?:ute)?|h(?:ou)?r|day|week)s?\b/i;
const DAY = new RegExp(`\\b(?:(?:on|next|this) )?(today|tonight|tomorrow|${DAYS.join("|")})\\b`, "i");
// "at 5" is a time only when the sentence or the clause ends there, so "look at 5 invoices" keeps its number.
const TIME = /\bat (\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?(?=\s*(?:$|[,.!?]|(?:to|about|that|and|for)\b))/i;
const MINUTES: Record<string, number> = { m: 1, h: 60, d: 1440, w: 10080 };

export const isReminder = (text: string) => /^\s*(?:please\s+)?remind me\b/i.test(text);

export function readReminder(text: string, now = new Date()): { text: string; due: Date | null } {
  let words = text.replace(START, "");
  const take = (pattern: RegExp) => {
    const found = pattern.exec(words);
    if (found) words = words.replace(found[0], " ");
    return found;
  };
  let due: Date | null = null;
  const after = take(AFTER);
  if (after) {
    const count = /^an?$/i.test(after[1]!) ? 1 : Number(after[1]);
    due = new Date(now.getTime() + count * MINUTES[after[2]![0]!.toLowerCase()]! * 60_000);
  } else {
    const day = take(DAY)?.[1]?.toLowerCase();
    const time = take(TIME);
    let hour = time ? Number(time[1]) : day === "tonight" ? 20 : 9;
    const half = time?.[3]?.toLowerCase();
    if (half) hour = (hour % 12) + (half === "pm" ? 12 : 0);
    // "at 6" with nothing else usually means the evening. "at 9" means the morning, unless it is tonight.
    else if (time && hour >= 1 && (hour < 7 || (day === "tonight" && hour < 12))) hour += 12;
    if ((day || time) && hour < 24 && Number(time?.[2] ?? 0) < 60) {
      due = new Date(now);
      due.setHours(hour, Number(time?.[2] ?? 0), 0, 0);
      if (day === "tomorrow") due.setDate(due.getDate() + 1);
      const weekday = DAYS.indexOf(day ?? "");
      if (weekday >= 0) due.setDate(due.getDate() + ((weekday - now.getDay() + 7) % 7));
      if (due <= now) due.setDate(due.getDate() + (weekday >= 0 ? 7 : 1));
    }
  }
  words = words.replace(/\s+/g, " ").replace(/^\s*(?:to|about|that)\s+/i, "").replace(/\s+([.,!?])/g, "$1").replace(/[\s,.]+$/, "").trim();
  return { text: words.charAt(0).toUpperCase() + words.slice(1, 200), due };
}

/** The value a date and time box takes, in the person's own time. */
export function forInput(d: Date): string {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}
