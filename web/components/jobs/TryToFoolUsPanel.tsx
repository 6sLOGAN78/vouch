"use client";

import * as React from "react";
import { FlaskConical } from "lucide-react";
import type { Mode } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/Field";
import { cn } from "@/lib/cn";

type SabotageEdit = "steps" | "price" | "closed" | "custom";

const PREPARED_EDITS: readonly {
  id: Exclude<SabotageEdit, "custom">;
  label: string;
  whoCatches: string;
}[] = [
  {
    id: "steps",
    label: "Swap in a fort with 300 steps",
    whoCatches: "Agents should catch this by reading the listing",
  },
  {
    id: "price",
    label: "Raise a hotel price above budget",
    whoCatches: "Code hard rules should catch this",
  },
  {
    id: "closed",
    label: "Move a visit to when the place is closed",
    whoCatches: "Both code and agents should catch this",
  },
];

export interface TryToFoolUsPanelProps {
  mode: Mode;
  submitting: boolean;
  onSabotage: (edit: SabotageEdit, text?: string) => void;
}

export function TryToFoolUsPanel({ mode, submitting, onSabotage }: TryToFoolUsPanelProps) {
  const [selected, setSelected] = React.useState<SabotageEdit>("steps");
  const [customText, setCustomText] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (selected === "custom" && customText.trim().length < 5) {
      setError("Describe the change you want to hide in the plan.");
      return;
    }
    setError(null);
    onSabotage(selected, selected === "custom" ? customText.trim() : undefined);
  };

  return (
    <section
      aria-labelledby="sabotage-heading"
      className="rounded-[18px] border border-edge bg-surface p-5 sm:p-6"
    >
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-organic-tint text-organic">
          <FlaskConical className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h2 id="sabotage-heading" className="type-section-title text-ink">
            Try to fool us
          </h2>
          <p className="type-small text-ink-soft mt-1 max-w-[62ch]">
            Sabotage this accepted trip and watch whether the network catches your edit with evidence. These rounds never change agent trust.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        <fieldset className="space-y-2">
          <legend className="type-small font-medium text-ink mb-2">Choose an edit</legend>
          {PREPARED_EDITS.map((opt) => {
            const checked = selected === opt.id;
            return (
              <label
                key={opt.id}
                className={cn(
                  "flex items-start gap-3 rounded-[10px] border p-3.5 cursor-pointer transition-colors duration-150",
                  checked
                    ? "border-metal bg-metal-tint/50"
                    : "border-edge bg-surface hover:bg-surface-subtle/60"
                )}
              >
                <input
                  type="radio"
                  name="sabotage-edit"
                  value={opt.id}
                  checked={checked}
                  onChange={() => {
                    setSelected(opt.id);
                    setError(null);
                  }}
                  className="mt-1 h-4 w-4 accent-metal"
                />
                <div className="min-w-0">
                  <span className="block type-small font-medium text-ink">{opt.label}</span>
                  <span className="block type-caption text-ink-soft mt-0.5">{opt.whoCatches}</span>
                </div>
              </label>
            );
          })}

          <label
            className={cn(
              "flex items-start gap-3 rounded-[10px] border p-3.5 cursor-pointer transition-colors duration-150",
              selected === "custom"
                ? "border-metal bg-metal-tint/50"
                : "border-edge bg-surface hover:bg-surface-subtle/60"
            )}
          >
            <input
              type="radio"
              name="sabotage-edit"
              value="custom"
              checked={selected === "custom"}
              onChange={() => setSelected("custom")}
              className="mt-1 h-4 w-4 accent-metal"
            />
            <div className="min-w-0">
              <span className="block type-small font-medium text-ink">
                Write your own wording edit
              </span>
              <span className="block type-caption text-ink-soft mt-0.5">
                {mode === "live"
                  ? "Live AI is active: agents will read your custom wording."
                  : "In Recorded AI replies mode, price and time edits are checked by code; custom wording checks need Live AI."}
              </span>
            </div>
          </label>
        </fieldset>

        {selected === "custom" ? (
          <Field
            label="Custom wording edit"
            htmlFor="custom-sabotage"
            error={error}
            required
          >
            <Textarea
              id="custom-sabotage"
              value={customText}
              onChange={(e) => {
                setCustomText(e.target.value);
                if (error) setError(null);
              }}
              placeholder="Example: Entry requires walking up a narrow spiral staircase with no handrail."
            />
          </Field>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <p className="type-caption text-ink-soft">
            Opens a separate challenge round without modifying your accepted trip.
          </p>
          <Button variant="primary" type="submit" loading={submitting}>
            Run sabotage check
          </Button>
        </div>
      </form>
    </section>
  );
}
