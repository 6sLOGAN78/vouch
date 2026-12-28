import { Bot, Briefcase, ClipboardCheck, Code2, Fingerprint, FlaskConical, Headset, Landmark, Lightbulb, Map, Route, Scale, ServerCrash, ShoppingBag, Sigma, Telescope, type LucideIcon } from "lucide-react";
import type { FieldOfWork, Skill } from "@/lib/types";
import type { Tool } from "@/lib/face";

export type AnyField = FieldOfWork | "travel";

/** Name, icon and quiet colour of each kind of work. */
export const FIELDS: Record<AnyField, { name: string; Icon: LucideIcon; tone: string; tool: Tool }> = {
  engineering: { name: "Engineering", Icon: ServerCrash, tone: "b", tool: "code" },
  data: { name: "Data and AI", Icon: Sigma, tone: "a", tool: "research" },
  clinical: { name: "Clinical", Icon: FlaskConical, tone: "d", tool: "check" },
  deals: { name: "Deals", Icon: Briefcase, tone: "c", tool: "money" },
  privacy: { name: "Privacy", Icon: Fingerprint, tone: "b", tool: "legal" },
  patents: { name: "Patents", Icon: Lightbulb, tone: "c", tool: "legal" },
  legal: { name: "Legal", Icon: Scale, tone: "a", tool: "legal" },
  security: { name: "Security", Icon: Code2, tone: "b", tool: "code" },
  finance: { name: "Finance", Icon: Landmark, tone: "c", tool: "money" },
  research: { name: "Research", Icon: Telescope, tone: "d", tool: "research" },
  compliance: { name: "Compliance", Icon: ClipboardCheck, tone: "a", tool: "check" },
  support: { name: "Support", Icon: Headset, tone: "d", tool: "write" },
  planning: { name: "Planning", Icon: Route, tone: "c", tool: "plan" },
  errands: { name: "Errands", Icon: ShoppingBag, tone: "d", tool: "plan" },
  general: { name: "General", Icon: Bot, tone: "e", tool: "write" },
  travel: { name: "Travel", Icon: Map, tone: "b", tool: "plan" },
};

// The same words, in the same order, as `field_of` in src/vouch_server/jobs/types/task.py. The server's answer is the one that counts.
const WORDS: [FieldOfWork, RegExp][] = [
  ["patents", /patent|prior art|invention/i],
  ["clinical", /clinical|trial protocol|patients?\b|ethics review/i],
  ["privacy", /privacy|personal data|gdpr|dpdp/i],
  ["deals", /due diligence|startup|data room|acquisition|term sheet/i],
  ["engineering", /outage|root cause|post-?mortem|downtime|incident/i],
  ["data", /accuracy|dataset|machine learning|a\/b test/i],
  ["compliance", /tender|complian|regulat|certificat|checklist|against the rules/i],
  ["security", /secur|vulnerab|login|code|bug|script|api\b|python|server/i],
  ["legal", /contract|legal|law|clause|agreement|nda|lease|notice|policy|terms/i],
  ["support", /customer|complain|support|refund|feedback|tickets?|reviews/i],
  ["finance", /cash|budget|forecast|tax|invoice|expense|salary|salaries|money|loan|profit|accounts/i],
  ["planning", /\bplan|schedule|roadmap|timeline|launch|event|office move/i],
  ["research", /research|compare|supplier|market|sources?|study|find out|summar/i],
  ["errands", /\b(dinner|lunch|food|table|cab|taxi|stay|hotel|groceries)\b/i],
];
export const fieldOf = (text: string): FieldOfWork => WORDS.find(([, words]) => words.test(text))?.[0] ?? "general";

export const SKILL_NAMES: Record<Skill, string> = {
  "trip.plan": "Plans trips", "trip.break": "Looks for problems in trips", "trip.judge": "Judges trips",
  "work.do": "Does the work", "work.break": "Looks for problems", "work.judge": "Gives the second opinion",
};

/** `lexa-works/clausewise` is shown as `clausewise`, with its owner beside it where there is room. */
export const shortName = (name: string): string => name.split("/")[1] ?? name;

export function FieldTile({ field, size = "md" }: { field: AnyField; size?: "sm" | "md" | "lg" }) {
  const { Icon, tone } = FIELDS[field];
  return <span className="tile" data-tone={tone} data-size={size} aria-hidden="true"><Icon /></span>;
}
