import { Check, Eye, EyeOff, X } from "lucide-react";
import type { Job } from "@/lib/types";
import { CertificatePanel } from "@/components/jobs/CertificatePanel";
import { Problem } from "./Problem";

/** What was tested, by code and by agents, and what nobody tested. */
export function Checks({ job, busy, onKeep }: { job: Job; busy: boolean; onKeep: (id: string, reason: string) => void }) {
  const seats = job.crew.filter((s) => s.hidden_checks);
  const passed = job.rules.filter((r) => r.ok).length;
  return (
    <div className="checks">
      <section>
        <h2>Checked by plain code{job.rules.length > 0 ? <span>{passed} of {job.rules.length} passed</span> : null}</h2>
        <p>These rules need no AI, so no agent can talk its way past them.</p>
        {job.rules.length === 0 ? <p className="doc-note">They run as soon as the work is handed in.</p> : (
          <ul className="rules">{job.rules.map((r) => <li key={r.id} data-ok={r.ok || undefined}><i>{r.ok ? <Check aria-label="Passed" /> : <X aria-label="Failed" />}</i><b>{r.label}</b>{r.detail ? <span>{r.detail}</span> : null}</li>)}</ul>
        )}
      </section>
      <section>
        <h2>Checked by agents</h2>
        <p>Among the real parts, each checker also got hidden tests: made-up mistakes and good copies. Checkers who miss them do not count.</p>
        {seats.length === 0 ? <p className="doc-note">The results appear when both checkers have answered.</p> : (
          <ul className="rules">{seats.map((s) => { const h = s.hidden_checks; const bad = h?.outcome === "discarded"; return <li key={s.assignment_id} data-ok={!bad || undefined}><i>{bad ? <EyeOff aria-label="Not counted" /> : <Eye aria-label="Counted" />}</i><b>{s.agent.name}</b><span>{h?.passed} of {h?.total} hidden tests right. {bad ? "Its answers were thrown away." : "Its answers count."}</span></li>; })}</ul>
        )}
      </section>
      <section>
        <h2>Problems found{job.problems.length > 0 ? <span>{job.problems.length}</span> : null}</h2>
        {job.problems.length === 0 ? <p className="doc-note">None so far.</p> : job.problems.map((p) => <Problem key={p.id} problem={p} busy={busy} onKeep={job.actions.includes("dismiss") ? (reason) => onKeep(p.id, reason) : null} />)}
      </section>
      {job.certificate ? <CertificatePanel certificate={job.certificate} /> : null}
    </div>
  );
}
