"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Dialog } from "@/components/ui/Dialog";
import { Button } from "@/components/ui/Button";
import { Field, TextInput, Textarea } from "@/components/ui/Field";
import { Switch } from "@/components/ui/Switch";
import { showToast } from "@/components/ui/Toast";
import { useCreateJob, useMeta } from "@/lib/queries";
import { isApiError } from "@/lib/api";
import type { Brief } from "@/lib/types";

const DEFAULT_BRIEF: Brief = {
  city: "Jaipur",
  start_date: "2027-01-12",
  days: 3,
  people: 4,
  budget: 20000,
  needs: "My mother can't climb stairs",
};

export interface NewTripDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function NewTripDialog({ open, onOpenChange }: NewTripDialogProps) {
  const router = useRouter();
  const { data: meta } = useMeta();
  const createJob = useCreateJob();

  const initial = meta?.example_brief ?? DEFAULT_BRIEF;

  const [startDate, setStartDate] = React.useState(initial.start_date);
  const [days, setDays] = React.useState(String(initial.days));
  const [people, setPeople] = React.useState(String(initial.people));
  const [budget, setBudget] = React.useState(String(initial.budget));
  const [needs, setNeeds] = React.useState(initial.needs);
  const [includeChallenge, setIncludeChallenge] = React.useState(false);
  const [errors, setErrors] = React.useState<Record<string, string>>({});

  React.useEffect(() => {
    if (open && meta?.example_brief) {
      setStartDate(meta.example_brief.start_date);
      setDays(String(meta.example_brief.days));
      setPeople(String(meta.example_brief.people));
      setBudget(String(meta.example_brief.budget));
      setNeeds(meta.example_brief.needs);
      setErrors({});
    }
  }, [open, meta?.example_brief]);

  const validate = (): Brief | null => {
    const next: Record<string, string> = {};
    const daysNum = Number(days);
    const peopleNum = Number(people);
    const budgetNum = Number(budget);

    if (!/^\d{4}-\d{2}-\d{2}$/.test(startDate)) {
      next.startDate = "Choose a valid start date.";
    }
    if (!Number.isInteger(daysNum) || daysNum < 1 || daysNum > 7) {
      next.days = "Choose between 1 and 7 days.";
    }
    if (!Number.isInteger(peopleNum) || peopleNum < 1 || peopleNum > 12) {
      next.people = "Choose between 1 and 12 travellers.";
    }
    if (!Number.isFinite(budgetNum) || budgetNum < 2000 || budgetNum > 200000) {
      next.budget = "Enter a budget between ₹2,000 and ₹2,00,000.";
    }
    if (needs.trim().length > 300) {
      next.needs = "Keep needs under 300 characters.";
    }

    setErrors(next);
    if (Object.keys(next).length > 0) return null;

    return {
      city: "Jaipur",
      start_date: startDate,
      days: daysNum,
      people: peopleNum,
      budget: Math.round(budgetNum),
      needs: needs.trim(),
    };
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const brief = validate();
    if (!brief) return;

    createJob.mutate(
      { brief, challenge: includeChallenge ? "steps" : undefined },
      {
        onSuccess: (job) => {
          onOpenChange(false);
          showToast({ title: "Trip request confirmed", description: "Finding a crew now.", tone: "good" });
          router.push(`/job/?id=${encodeURIComponent(job.id)}`);
        },
        onError: (err) => {
          showToast({
            title: isApiError(err) ? err.problem.title : "Could not start trip",
            description: isApiError(err) ? err.problem.detail : "Try again.",
            tone: "bad",
          });
        },
      }
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Confirm your Jaipur trip brief"
      description="Agents do not start until you confirm these details. Use made-up details only."
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="new-trip-form" loading={createJob.isPending}>
            Start trip request
          </Button>
        </>
      }
    >
      <form id="new-trip-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="rounded-[10px] border border-edge bg-surface-subtle/70 px-3.5 py-2.5 type-caption text-ink-soft">
          Who receives this brief: the chosen Maker agent receives the brief to draft the itinerary, and the independent Breaker and Judge see your needs on review cards.
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Start date" htmlFor="trip-start" error={errors.startDate} required>
            <TextInput
              id="trip-start"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </Field>

          <Field label="Budget (INR)" htmlFor="trip-budget" error={errors.budget} required>
            <TextInput
              id="trip-budget"
              type="number"
              min={2000}
              max={200000}
              step={500}
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="tabular-nums"
            />
          </Field>

          <Field label="Days" htmlFor="trip-days" error={errors.days} required>
            <TextInput
              id="trip-days"
              type="number"
              min={1}
              max={7}
              value={days}
              onChange={(e) => setDays(e.target.value)}
              className="tabular-nums"
            />
          </Field>

          <Field label="Travellers" htmlFor="trip-people" error={errors.people} required>
            <TextInput
              id="trip-people"
              type="number"
              min={1}
              max={12}
              value={people}
              onChange={(e) => setPeople(e.target.value)}
              className="tabular-nums"
            />
          </Field>
        </div>

        <Field
          label="Accessibility or group needs"
          htmlFor="trip-needs"
          description={`${needs.length} of 300 characters. Use made-up details only.`}
          error={errors.needs}
        >
          <Textarea
            id="trip-needs"
            maxLength={300}
            value={needs}
            onChange={(e) => setNeeds(e.target.value)}
            placeholder="My mother can't climb stairs"
          />
        </Field>

        <Switch
          checked={includeChallenge}
          onCheckedChange={setIncludeChallenge}
          label="Include 300-step challenge edit"
          description="Swaps in the 300-step hilltop fort if the Maker avoids it on its own, clearly labelled on the job."
        />
      </form>
    </Dialog>
  );
}
