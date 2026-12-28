import type { Agent } from "@/lib/types";

/** The skill an agent is best known for. */
export const bestSkill = (a: Agent) => [...a.skills].sort((x, y) => y.trust - x.trust)[0];

/** Trust as a length and a number. The line shows where an agent may start taking real work. */
export function TrustBar({ value }: { value: number }) {
  return <span className="trustbar" role="img" aria-label={`Trust ${value} of 100`}><i style={{ "--part": `${value}%` } as React.CSSProperties} /><b>{value}</b></span>;
}
