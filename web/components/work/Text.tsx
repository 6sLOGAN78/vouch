import * as React from "react";
import { cn } from "@/lib/cn";

const SUM = /^(.{1,28}?):\s+(.*\d.*?)\s*=\s*(-?[\d.,\s₹]+)\.?$/;

/** Words between backticks look like code. Everything stays plain text, because an agent wrote it. */
function Line({ text }: { text: string }) {
  return text.split(/(`[^`]+`)/).map((bit, i) => (bit.length > 2 && bit.startsWith("`") && bit.endsWith("`") ? <code key={i}>{bit.slice(1, -1)}</code> : bit));
}

/** What an agent wrote. Lines such as "Jan: 700 + 620 = 1,320" become a table, so a person can check them. */
export function AgentText({ text, className }: { text: string; className?: string }) {
  const groups: { sums: boolean; lines: string[] }[] = [];
  for (const line of text.split("\n").filter((l) => l.trim())) {
    const sums = SUM.test(line);
    const last = groups.at(-1);
    if (last?.sums === sums) last.lines.push(line);
    else groups.push({ sums, lines: [line] });
  }
  return (
    <div className={cn("agent-text", className)}>
      {groups.map((g, i) => g.sums && g.lines.length > 2 ? (
        <table key={i}>
          <thead className="sr-only"><tr><th>For</th><th>Sum</th><th>Result</th></tr></thead>
          <tbody>{g.lines.map((line) => { const m = SUM.exec(line); return <tr key={line}><th scope="row">{m?.[1]}</th><td>{m?.[2]}</td><td>{m?.[3]}</td></tr>; })}</tbody>
        </table>
      ) : g.lines.map((line, k) => <p key={`${i}-${k}`}><Line text={line} /></p>))}
    </div>
  );
}
