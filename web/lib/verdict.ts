import type { Job, JobProblem, Role } from "@/lib/types";
import { formatInr } from "@/lib/format";
import { shortName } from "@/lib/fields";

export type Tone = "busy" | "problem" | "good" | "stopped";
export interface Verdict { tone: Tone; title: string; detail: string }

export const openProblems = (job: Job): JobProblem[] => job.problems.filter((p) => p.status === "open");

/** Who sits in a seat now. Agents that were replaced do not count. */
export const seatOf = (job: Job, role: Role) => job.crew.findLast((s) => s.role === role && s.status !== "replaced" && s.status !== "timed_out");
export const nameOf = (job: Job, role: Role, otherwise: string) => {
  const seat = seatOf(job, role);
  return seat ? shortName(seat.agent.name) : otherwise;
};

/** One sentence that says where the job is and what it needs from the person. */
export function verdict(job: Job): Verdict {
  const maker = nameOf(job, "maker", "An agent");
  const trip = job.type === "trip";
  if (job.challenge && job.challenge.result !== "running") {
    const caught = job.challenge.result === "caught";
    return {
      tone: caught ? "good" : "problem",
      title: caught ? "Caught. You could not fool them" : "You fooled them",
      detail: `${job.challenge.label}. ${caught ? `Caught by ${job.challenge.caught_by.map(shortName).join(" and ")}. ` : ""}These rounds never change an agent's trust.`,
    };
  }
  // A plan changed on purpose has no maker at work: the checkers start on it straight away.
  switch (job.challenge && job.state === "WORKING" ? "CHECKING" : job.state) {
    case "CREATED":
    case "MATCHING":
      return { tone: "busy", title: "Choosing the agents", detail: "Vouch compares trust, free time and owners. No owner gets two seats." };
    case "WORKING":
      return { tone: "busy", title: `${maker} is ${job.revision > 1 ? "fixing it" : trip ? "planning the trip" : "doing the work"}`, detail: "Plain code checks the result before anyone else sees it." };
    case "CHECKING":
      return {
        tone: "busy",
        title: job.challenge ? "Can they find your change?" : "Two agents are trying to prove it wrong",
        detail: `${nameOf(job, "breaker", "One")} and ${nameOf(job, "judge", "another")} work separately, and both get hidden test mistakes.`,
      };
    case "AWAITING_HUMAN": {
      const [first, ...more] = openProblems(job);
      if (first) return { tone: "problem", title: `${first.title}: ${first.subject}`, detail: `${more.length > 0 ? `And ${more.length} more. ` : ""}Ask ${maker} for a fix, or keep it and give a reason.` };
      const fixed = job.problems.filter((p) => p.status === "fixed").length;
      const detail = job.type === "trip" && job.plan
        ? `${formatInr(job.plan.total)} in total, ${formatInr(job.plan.budget - job.plan.total)} under your budget.`
        : fixed > 0 ? `${fixed === 1 ? "One problem was" : `${fixed} problems were`} found and fixed before you saw it.` : "Two agents read every part and found nothing wrong.";
      return { tone: "good", title: "Ready for you", detail };
    }
    case "ACCEPTED":
      return { tone: "good", title: "You approved this", detail: "The certificate says who worked on it, what was checked and what was not." };
    case "DONE":
      return { tone: "good", title: "Finished", detail: job.note };
    case "REJECTED":
      return { tone: "stopped", title: "You rejected this", detail: "That is your choice, so nobody's trust changed." };
    case "STOPPED":
      return { tone: "stopped", title: "This job was stopped", detail: "Nobody was hired after that, and late work is refused." };
    case "FAILED":
      return { tone: "problem", title: "This work was not released", detail: job.note || "No other trusted agent was free, and Vouch does not show unchecked work." };
  }
}
