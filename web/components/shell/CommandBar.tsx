"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Autocomplete } from "@base-ui/react/autocomplete";
import { ArrowUpRight, Search, Sparkles } from "lucide-react";
import { Face } from "@/components/agents/Face";
import { keepAsk } from "@/lib/ask";
import { isReminder } from "@/lib/remind";
import { useAgents, useJobs, useMe } from "@/lib/queries";

interface Result { id: string; label: string; note: string; kind: "new" | "agent" | "job"; go: () => void }

/** The main bar: start a job, or find an agent or an old job. Ctrl K opens it from anywhere. */
export function CommandBar() {
  const router = useRouter();
  const [text, setText] = React.useState("");
  const [open, setOpen] = React.useState(false);
  const input = React.useRef<HTMLInputElement>(null);
  const { data: user } = useMe();
  const { data: agents } = useAgents();
  const { data: jobs } = useJobs(Boolean(user));

  React.useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); input.current?.focus(); }
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, []);

  const wanted = text.trim().toLowerCase();
  const has = (...words: string[]) => words.some((w) => w.toLowerCase().includes(wanted));
  const results: Result[] = [
    ...(wanted ? [{ id: "new", label: text.trim(), note: isReminder(wanted) ? "Set this reminder" : "Start this job", kind: "new" as const, go: () => { keepAsk(text.trim()); router.push(`${isReminder(wanted) ? "/reminders/" : "/jobs/"}?new=${Date.now()}`); } }] : []),
    ...(agents?.agents ?? []).filter((a) => has(a.name, a.description, a.owner)).slice(0, wanted ? 4 : 5)
      .map((a) => ({ id: a.id, label: a.name, note: a.description, kind: "agent" as const, go: () => router.push(`/agent/?id=${encodeURIComponent(a.id)}`) })),
    ...(jobs?.jobs ?? []).filter((j) => wanted && has(j.title)).slice(0, 4)
      .map((j) => ({ id: j.id, label: j.title, note: "Your job", kind: "job" as const, go: () => router.push(`/job/?id=${encodeURIComponent(j.id)}`) })),
  ];

  return (
    <Autocomplete.Root
      items={results}
      itemToStringValue={(r: Result) => r.label}
      value={text}
      onValueChange={(next, details) => { if (details.reason !== "item-press") setText(next); }}
      open={open && results.length > 0}
      onOpenChange={setOpen}
      mode="none"
      autoHighlight
      openOnInputClick
    >
      <div className="command">
        <Search aria-hidden="true" />
        <Autocomplete.Input ref={input} aria-label="Ask for anything, or find an agent" placeholder="Ask for anything, or find an agent" maxLength={300} />
        <kbd aria-hidden="true">Ctrl K</kbd>
      </div>
      <Autocomplete.Portal>
        <Autocomplete.Positioner className="z-50" sideOffset={8} align="center">
          <Autocomplete.Popup className="vouch-popup command-results">
            <Autocomplete.List>
              {(r: Result) => (
                <Autocomplete.Item key={r.id} value={r} className="command-item" onClick={() => { setText(""); setOpen(false); input.current?.blur(); r.go(); }}>
                  {r.kind === "agent" ? <Face name={r.label} size={34} /> : <span className="command-icon">{r.kind === "new" ? <Sparkles aria-hidden="true" /> : <ArrowUpRight aria-hidden="true" />}</span>}
                  <span className="min-w-0"><b className="truncate">{r.label}</b><small className="truncate">{r.note}</small></span>
                </Autocomplete.Item>
              )}
            </Autocomplete.List>
          </Autocomplete.Popup>
        </Autocomplete.Positioner>
      </Autocomplete.Portal>
    </Autocomplete.Root>
  );
}
