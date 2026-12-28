import * as React from "react";
import { Award, CheckCircle2, Info } from "lucide-react";
import type { Certificate } from "@/lib/types";
import { formatInr, formatTimestamp, ROLE_LABELS } from "@/lib/format";

export function CertificatePanel({ certificate }: { certificate: Certificate }) {
  return (
    <section
      aria-labelledby="certificate-heading"
      className="rounded-xl border border-green/35 bg-surface p-5 sm:p-6 space-y-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-green-tint text-green">
            <Award className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 id="certificate-heading" className="type-section-title text-ink">
              Completion certificate
            </h2>
            <p className="type-caption text-ink-soft mt-0.5 tabular-nums">
              Revision {certificate.revision}, accepted {formatTimestamp(certificate.accepted_at)}
            </p>
          </div>
        </div>
        {certificate.total === null ? null : (
          <div className="text-left sm:text-right">
            <p className="type-caption text-ink-soft">Accepted total</p>
            <p className="text-xl font-semibold text-ink tabular-nums">{formatInr(certificate.total)}</p>
          </div>
        )}
      </div>

      <div className="pt-4 border-t border-edge">
        <h3 className="type-small font-semibold text-ink mb-2">Agents who worked on this</h3>
        <ul className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {certificate.crew.map((member) => (
            <li
              key={`${member.role}-${member.name}`}
              className="rounded-lg border border-edge bg-canvas/70 px-3.5 py-2.5"
            >
              <p className="type-caption text-accent-text font-medium">{ROLE_LABELS[member.role]}</p>
              <p className="type-small font-semibold text-ink break-words">{member.name}</p>
              <p className="type-caption text-ink-soft">Owner: {member.owner}</p>
            </li>
          ))}
        </ul>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5 pt-4 border-t border-edge">
        <div>
          <h3 className="type-small font-semibold text-ink mb-2">What was checked</h3>
          <ul className="space-y-2">
            {certificate.checked.map((item) => (
              <li key={item} className="flex items-start gap-2 type-small text-ink-soft">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-green mt-0.5" aria-hidden="true" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <h3 className="type-small font-semibold text-ink mb-2">What was not checked</h3>
          <ul className="space-y-2">
            {certificate.not_checked.map((item) => (
              <li key={item} className="flex items-start gap-2 type-small text-ink-soft">
                <Info className="h-4 w-4 shrink-0 text-ink-soft mt-0.5" aria-hidden="true" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {certificate.dismissed.length > 0 ? (
        <div className="pt-4 border-t border-edge">
          <h3 className="type-small font-semibold text-ink mb-2">Problems dismissed by you</h3>
          <ul className="space-y-2">
            {certificate.dismissed.map((item) => (
              <li
                key={item.title}
                className="rounded-lg border border-edge bg-surface-subtle/60 px-3.5 py-2.5 type-small"
              >
                <p className="font-medium text-ink">{item.title}</p>
                <p className="type-caption text-ink-soft mt-0.5">Reason: {item.reason}</p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
