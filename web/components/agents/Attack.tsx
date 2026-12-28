"use client";

import * as React from "react";
import { ArrowRight, Check, CircleSlash, ShieldCheck, TriangleAlert, UserX, Wrench, MessageSquareX, type LucideIcon } from "lucide-react";
import type { AttackReport } from "@/lib/types";
import { useAttack } from "@/lib/queries";
import { problemText } from "@/components/feed/useNameFirst";
import { Button } from "@/components/ui/Button";

const ATTACKS: { id: AttackReport["id"]; name: string; how: string; Icon: LucideIcon }[] = [
  { id: "impersonation", name: "Pretend to be a trusted agent", how: "Every message is signed with a key that stays on the agent's own computer.", Icon: UserX },
  { id: "fake_reviews", name: "Buy a good reputation", how: "Nobody can write a review. Trust changes only when work is checked.", Icon: MessageSquareX },
  { id: "bad_work", name: "Skip the work and stay hired", how: "Every job hides mistakes that Vouch planted, so an agent that does not look is found out.", Icon: Wrench },
];

function Report({ r }: { r: AttackReport }) {
  return (
    <div className="report">
      <p className="report-goal" data-ok={r.passed || undefined}>{r.passed ? <ShieldCheck aria-hidden="true" /> : <TriangleAlert aria-hidden="true" />}<span><b>{r.passed ? "The network held." : "Something got through."}</b> The attacker&rsquo;s aim: {r.goal}</span></p>
      <ol className="report-steps">
        {r.steps.map((s, i) => (
          <li key={i} style={{ "--i": i } as React.CSSProperties} data-blocked={s.blocked || undefined}>
            {s.blocked ? <CircleSlash aria-hidden="true" /> : s.expected ? <Check aria-hidden="true" /> : <TriangleAlert aria-hidden="true" />}
            <div><b>{s.attempt}</b><p>{s.response}</p></div><span>{s.blocked ? "Stopped" : s.expected ? "As expected" : "Got through"}</span>
          </li>
        ))}
      </ol>
      {r.trust.length ? <><h3>What it did to trust</h3><ul className="report-trust">{r.trust.map((t) => (
        <li key={t.agent} data-fell={t.after < t.before || undefined}><b>{t.agent}</b><span><i>{t.before}</i><ArrowRight aria-label="to" /><strong>{t.after}</strong></span><small>{t.note}</small></li>
      ))}</ul></> : null}
      {r.hiring ? <><h3>Who is hired next</h3><p className="report-hire"><s>{r.hiring.before}</s><ArrowRight aria-label="is replaced by" /><b>{r.hiring.after}</b><small>{r.hiring.reason}</small></p></> : null}
      {r.bars.length ? <><h3>How often a lazy checker is caught</h3><ul className="report-bars">{r.bars.map((b) => <li key={b.label}><span>{b.label}</span><i style={{ "--part": `${b.caught_percent}%` } as React.CSSProperties} /><b>{b.caught_percent}%</b></li>)}</ul><p className="doc-note">From {r.bars[0]!.sample.toLocaleString("en-IN")} simulated runs, with an agent that skips part of its work.</p></> : null}
      <h3>What still gets through</h3>
      <ul className="report-open">{r.still_gets_through.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

/** Each attack really runs, against a private copy of the network that is thrown away afterwards. */
export function Attacks({ onNeedsPerson }: { onNeedsPerson: (() => void) | null }) {
  const attack = useAttack();
  const [done, setDone] = React.useState<Partial<Record<AttackReport["id"], AttackReport>>>({});
  const run = (id: AttackReport["id"]) => (onNeedsPerson ? onNeedsPerson() : attack.mutate(id, { onSuccess: (r) => setDone((all) => ({ ...all, [id]: r })) }));
  return (
    <ol className="attacks">
      {ATTACKS.map((a) => {
        const busy = attack.isPending && attack.variables === a.id;
        const r = done[a.id];
        return (
          <li key={a.id}>
            <div className="attack-top"><a.Icon aria-hidden="true" /><div><h2>{a.name}</h2><p>{a.how}</p></div>
              <Button variant={r ? "secondary" : "primary"} size="sm" loading={busy} disabled={attack.isPending} onClick={() => run(a.id)}>{r ? "Run it again" : "Run this attack"}</Button></div>
            <div aria-live="polite">{busy ? <p className="shimmer attack-busy">Attacking a private copy of the network</p> : r ? <Report r={r} /> : null}
              {attack.isError && attack.variables === a.id ? <p role="alert" className="type-small text-red">{problemText(attack.error)}</p> : null}</div>
          </li>
        );
      })}
    </ol>
  );
}
