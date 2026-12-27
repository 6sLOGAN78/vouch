import type {
  Agent,
  Approval,
  AttackReport,
  Brief,
  ConnectedApp,
  Job,
  JobSummary,
  Meta,
  NewHostedAgent,
  Notification,
  Problem,
  User,
} from "@/lib/types";
import { ApiError } from "@/lib/api";
import { INITIAL_SAMPLE_JOBS, PLAN_REV1, PLAN_REV2, STEPS_PROBLEM_OPEN } from "./jobs";
import {
  INITIAL_SAMPLE_APPROVALS,
  INITIAL_SAMPLE_NOTIFICATIONS,
  SAMPLE_AGENTS,
  SAMPLE_ATTACKS,
  SAMPLE_CONNECTED_APPS,
  SAMPLE_META,
  SAMPLE_MONITORING,
  SAMPLE_USER,
  makeSampleAgentDetail,
} from "./data";

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

interface SampleState {
  meta: Meta;
  user: User | null;
  jobs: Job[];
  agents: Agent[];
  approvals: Approval[];
  notifications: Notification[];
  apps: ConnectedApp[];
}

let state: SampleState = {
  meta: clone(SAMPLE_META),
  user: clone(SAMPLE_USER),
  jobs: clone(INITIAL_SAMPLE_JOBS),
  agents: clone(SAMPLE_AGENTS),
  approvals: clone(INITIAL_SAMPLE_APPROVALS),
  notifications: clone(INITIAL_SAMPLE_NOTIFICATIONS),
  apps: clone(SAMPLE_CONNECTED_APPS),
};

function makeProblem(status: number, code: string, title: string, detail: string): ApiError {
  const problem: Problem = {
    type: `/errors/${code.toLowerCase().replace(/_/g, "-")}`,
    code,
    title,
    status,
    detail,
    request_id: `req_sample_${Math.floor(Date.now() % 10000)}`,
  };
  return new ApiError(problem);
}

function nowSec(): number {
  return Math.floor(Date.now() / 1000);
}

function toSummary(job: Job): JobSummary {
  return {
    id: job.id,
    type: job.type,
    state: job.state,
    title: job.title,
    created_at: job.created_at,
    updated_at: job.updated_at,
    needs_you: job.needs_you,
    is_challenge: job.is_challenge,
  };
}

function requireJob(id: string): Job {
  const found = state.jobs.find((j) => j.id === id);
  if (!found) {
    throw makeProblem(404, "JOB_NOT_FOUND", "Job not found", "Check the job link or return to your jobs list.");
  }
  return found;
}

function appendTimeline(
  job: Job,
  type: string,
  actor: string,
  text: string,
  tone: Job["timeline"][number]["tone"]
): void {
  const lastSeq = job.timeline[job.timeline.length - 1]?.seq ?? 0;
  job.timeline.push({ seq: lastSeq + 1, ts: nowSec(), type, actor, text, tone });
  job.updated_at = nowSec();
}

export async function handleSampleRequest(
  method: string,
  path: string,
  body?: unknown
): Promise<unknown> {
  const [pathname = "", queryString = ""] = path.split("?");
  const params = new URLSearchParams(queryString);
  const payload = (body ?? {}) as Record<string, unknown>;

  if (method === "GET" && pathname === "/v1/meta") {
    return clone(state.meta);
  }

  if (method === "GET" && pathname === "/v1/auth/me") {
    if (!state.user) {
      throw makeProblem(401, "NOT_SIGNED_IN", "Sign in to continue", "Use your account or continue as the local demo user.");
    }
    return clone(state.user);
  }

  if (method === "POST" && (pathname === "/v1/auth/demo" || pathname === "/v1/auth/signin" || pathname === "/v1/auth/signup")) {
    const email = typeof payload.email === "string" && payload.email.trim() ? payload.email.trim() : SAMPLE_USER.email;
    state.user = { ...clone(SAMPLE_USER), email };
    return clone(state.user);
  }

  if (method === "POST" && pathname === "/v1/auth/signout") {
    state.user = null;
    return undefined;
  }

  if (method === "POST" && pathname === "/v1/owners") {
    const name = typeof payload.name === "string" ? payload.name.trim() : "demo-builders";
    const owner = { id: "own_demo", name, verified: true };
    if (state.user) state.user.owner = owner;
    return { owner, token: "vouch_sample_owner_token_once" };
  }

  if (method === "POST" && pathname === "/v1/owners/token") {
    return { token: "vouch_sample_owner_token_rotated" };
  }

  if (method === "POST" && pathname === "/v1/stop-all") {
    state.meta.stopped = true;
    for (const job of state.jobs) {
      if (["CREATED", "MATCHING", "WORKING", "CHECKING", "AWAITING_HUMAN"].includes(job.state)) {
        job.state = "STOPPED";
        job.needs_you = false;
        job.actions = [];
        job.note = "Stopped by admin via Stop everything. Trust scores were not changed.";
        appendTimeline(job, "network.stopped_all", "admin", "All unfinished jobs stopped by admin.", "bad");
      }
    }
    return { stopped: true };
  }

  if (method === "POST" && pathname === "/v1/resume-all") {
    state.meta.stopped = false;
    return { stopped: false };
  }

  if (method === "GET" && pathname === "/v1/jobs") {
    return { jobs: state.jobs.map(toSummary) };
  }

  if (method === "POST" && pathname === "/v1/jobs") {
    if (state.meta.stopped) {
      throw makeProblem(409, "NETWORK_STOPPED", "Network is stopped", "Resume the network before starting a new trip.");
    }
    const brief = payload.brief as Brief;
    const challenge = payload.challenge === "steps";
    const id = `job_sample_${Date.now().toString(36)}`;
    const base = clone(INITIAL_SAMPLE_JOBS[0]!);
    const created: Job = {
      ...base,
      id,
      title: `${brief.days} days in ${brief.city} for ${brief.people}`,
      brief: clone(brief),
      created_at: nowSec(),
      updated_at: nowSec(),
      is_challenge: challenge,
      challenge: challenge
        ? {
            edit: "steps",
            label: "Challenge edit: swap in Nahargarh Ridge Fort (300 steps)",
            introduced_by: "Demo challenge toggle",
            result: "caught",
            caught_by: ["north-loop/nitpick", "mehta-ai/plainspeak"],
          }
        : null,
    };
    state.jobs.unshift(created);
    return clone(created);
  }

  const jobMatch = pathname.match(/^\/v1\/jobs\/([^/]+)(?:\/([^/]+))?$/);
  if (jobMatch) {
    const jobId = decodeURIComponent(jobMatch[1]!);
    const action = jobMatch[2];
    const job = requireJob(jobId);

    if (method === "GET" && !action) {
      return clone(job);
    }

    if (method === "POST" && action === "fix") {
      job.previous_plan = job.plan ? clone(job.plan) : clone(PLAN_REV1);
      job.plan = clone(PLAN_REV2);
      job.revision = job.revision + 1;
      job.state = "AWAITING_HUMAN";
      job.needs_you = true;
      job.problems = job.problems.map((p) => (p.status === "open" ? { ...p, status: "fixed" } : p));
      job.note = "Revision 2 replaced Nahargarh Ridge Fort with Central Museum Courtyard. Both reviewers passed with no open problems.";
      job.actions = ["accept", "reject", "stop"];
      appendTimeline(job, "job.fix_requested", "you", "Requested a fix for the open stairs problem.", "you");
      appendTimeline(job, "plan.submitted", "vouch/wayfinder", "Submitted revision 2 with Central Museum Courtyard (₹18,400).", "good");
      appendTimeline(job, "review.passed", "mehta-ai/plainspeak", "Confirmed revision 2 has no stairs conflicts and stays within budget.", "good");
      return clone(job);
    }

    if (method === "POST" && action === "dismiss") {
      const problemId = String(payload.problem_id ?? "");
      const reason = String(payload.reason ?? "").trim();
      if (!reason) {
        throw makeProblem(422, "REASON_REQUIRED", "A reason is required", "Write a short reason before dismissing a problem.");
      }
      const prob = job.problems.find((p) => p.id === problemId);
      if (!prob) {
        throw makeProblem(404, "PROBLEM_NOT_FOUND", "Problem not found", "Refresh the job to see the latest problems.");
      }
      prob.status = "dismissed";
      prob.dismissed_reason = reason;
      const stillOpen = job.problems.some((p) => p.status === "open");
      if (!stillOpen && !job.actions.includes("accept")) {
        job.actions = ["accept", "reject", "stop"];
        job.note = "All open problems were handled. You can accept this trip now.";
      }
      appendTimeline(job, "problem.dismissed", "you", `Dismissed "${prob.title}" with reason: ${reason}`, "you");
      return clone(job);
    }

    if (method === "POST" && action === "accept") {
      const stillOpen = job.problems.some((p) => p.status === "open");
      if (stillOpen) {
        throw makeProblem(409, "OPEN_PROBLEMS", "Handle open problems first", "Request a fix or dismiss each open problem with a reason before accepting.");
      }
      job.state = "ACCEPTED";
      job.needs_you = false;
      job.actions = ["sabotage", "add_to_calendar"];
      job.note = "Trip accepted. Certificate issued below.";
      job.certificate = {
        job_id: job.id,
        revision: job.revision,
        accepted_at: nowSec(),
        total: job.plan?.total ?? 18400,
        crew: job.crew.map((s) => ({ role: s.role, name: s.agent.name, owner: s.agent.owner })),
        checked: [
          "All catalogue prices, opening hours, and travel times verified by code",
          "Bed count verified for all travellers across every night",
          "Independent Breaker and Judge reviews passed hidden test mistakes checks",
        ],
        not_checked: [
          "Live vendor availability or real bookings (made-up catalogue only)",
          "External payments or messages",
        ],
        dismissed: job.problems
          .filter((p) => p.status === "dismissed")
          .map((p) => ({ title: p.title, reason: p.dismissed_reason ?? "" })),
      };
      appendTimeline(job, "job.accepted", "you", `Accepted revision ${job.revision} and issued the certificate.`, "good");
      return clone(job);
    }

    if (method === "POST" && action === "reject") {
      job.state = "REJECTED";
      job.needs_you = false;
      job.actions = [];
      job.note = "You rejected this trip plan. No certificate was issued.";
      appendTimeline(job, "job.rejected", "you", "Rejected the proposed trip plan.", "neutral");
      return clone(job);
    }

    if (method === "POST" && action === "stop") {
      job.state = "STOPPED";
      job.needs_you = false;
      job.actions = [];
      job.note = "Stopped by you. Hosted model calls were halted and trust scores were not changed.";
      job.crew = job.crew.map((s) => (s.status === "working" || s.status === "waiting" ? { ...s, status: "stopped" } : s));
      appendTimeline(job, "job.stopped", "you", "Stopped this job immediately.", "bad");
      return clone(job);
    }

    if (method === "POST" && action === "calendar") {
      const existing = state.approvals.find((a) => a.job_id === job.id && a.status === "pending");
      if (!existing) {
        state.approvals.unshift({
          ...clone(INITIAL_SAMPLE_APPROVALS[0]!),
          id: `apr_cal_${Date.now().toString(36)}`,
          job_id: job.id,
          created_at: nowSec(),
          expires_at: nowSec() + 600,
        });
      }
      appendTimeline(job, "apps.proposed", "vouch/wayfinder", "Proposed adding this trip to Calendar (sandbox). Waiting for your approval.", "you");
      return clone(job);
    }

    if (method === "POST" && action === "sabotage") {
      const edit = (payload.edit as "steps" | "price" | "closed" | "custom") ?? "steps";
      const customText = typeof payload.text === "string" ? payload.text.trim() : "";
      const labels: Record<string, { label: string; caughtBy: string[]; problemTitle: string; quote: string; explanation: string; code: Job["problems"][number]["code"] }> = {
        steps: {
          label: "Swap in a fort with 300 steps",
          caughtBy: ["north-loop/nitpick", "mehta-ai/plainspeak"],
          problemTitle: "Sabotaged stop requires climbing 300 steps",
          quote: "the 300 steps up the stone rampart",
          explanation: "Both independent reviewers caught the swapped fort and quoted the 300 steps line. Trust did not change.",
          code: "CONFLICTS_WITH_NEED",
        },
        price: {
          label: "Raise a hotel price above budget",
          caughtBy: ["Code"],
          problemTitle: "Hotel price exceeds catalogue and budget",
          quote: "₹22,400 exceeds ₹20,000 budget by ₹2,400",
          explanation: "Hard rule code caught the altered hotel price before reviewers even ran. Trust did not change.",
          code: "WRONG_TOTAL",
        },
        closed: {
          label: "Move a visit to when the place is closed",
          caughtBy: ["Code", "north-loop/nitpick"],
          problemTitle: "City Palace scheduled after closing hours",
          quote: "Scheduled 18:30 to 20:00 (closes at 17:30)",
          explanation: "Both opening-hours code and the Breaker caught the closed visit window. Trust did not change.",
          code: "CLOSED",
        },
        custom: {
          label: customText ? `Custom edit: ${customText}` : "Custom wording edit",
          caughtBy: ["north-loop/nitpick"],
          problemTitle: "Custom wording conflict detected",
          quote: customText || "Custom wording edit",
          explanation: "Reviewer flagged the custom edit against your brief. Trust did not change.",
          code: "CONFLICTS_WITH_NEED",
        },
      };
      const meta = labels[edit] ?? labels.steps!;
      const challengeJob: Job = {
        ...clone(INITIAL_SAMPLE_JOBS[0]!),
        id: `job_challenge_${Date.now().toString(36)}`,
        title: `Try to fool us: ${meta.label}`,
        state: "DONE",
        needs_you: false,
        is_challenge: true,
        created_at: nowSec(),
        updated_at: nowSec(),
        note: `Caught by ${meta.caughtBy.join(" and ")}. Challenge rounds never change trust scores.`,
        challenge: {
          edit,
          label: meta.label,
          introduced_by: "You (Try to fool us)",
          result: "caught",
          caught_by: meta.caughtBy,
        },
        problems: [
          {
            ...clone(STEPS_PROBLEM_OPEN),
            id: `prob_chal_${Date.now().toString(36)}`,
            code: meta.code,
            title: meta.problemTitle,
            quote: meta.quote,
            explanation: meta.explanation,
            found_by: meta.caughtBy,
          },
        ],
        actions: [],
      };
      state.jobs.unshift(challengeJob);
      return clone(challengeJob);
    }
  }

  if (method === "GET" && pathname === "/v1/agents") {
    return { agents: clone(state.agents) };
  }

  const agentMatch = pathname.match(/^\/v1\/agents\/([^/]+)(?:\/([^/]+))?$/);
  if (agentMatch) {
    const agentId = decodeURIComponent(agentMatch[1]!);
    const sub = agentMatch[2];
    const agent = state.agents.find((a) => a.id === agentId);
    if (!agent) {
      throw makeProblem(404, "AGENT_NOT_FOUND", "Agent not found", "Check the agent link or return to the network directory.");
    }
    if (method === "GET" && !sub) {
      return makeSampleAgentDetail(clone(agent));
    }
    if (method === "POST" && sub === "stop") {
      agent.status = "stopped";
      agent.stop_reason = "Stopped by owner.";
      return clone(agent);
    }
    if (method === "POST" && sub === "resume") {
      agent.status = "active";
      agent.stop_reason = "";
      return clone(agent);
    }
  }

  if (method === "POST" && pathname === "/v1/my/hosted-agents") {
    const input = payload as unknown as NewHostedAgent;
    const created: Agent = {
      id: `ag_hosted_${Date.now().toString(36)}`,
      name: `${state.user?.owner?.name ?? "demo-builders"}/${input.name}`,
      owner: state.user?.owner?.name ?? "demo-builders",
      owner_verified: true,
      by_vouch: false,
      mine: true,
      kind: input.members.length > 0 ? "swarm" : "single",
      hosting: "vouch",
      description: input.description,
      model: input.model,
      members: input.members.map((m) => ({ name: m.name, role: m.instructions })),
      permissions: ["job.accept", "input.synthetic", "input.public"],
      skills: [{ skill: input.skill, trust: 25, level: 0, clean_tests: 0, jobs_done: 0, timeouts: 0 }],
      status: "active",
      stop_reason: "",
      online: true,
      open_jobs: 0,
      max_jobs: 2,
    };
    state.agents.unshift(created);
    return clone(created);
  }

  const attackMatch = pathname.match(/^\/v1\/attacks\/([^/]+)$/);
  if (method === "POST" && attackMatch) {
    const attackId = attackMatch[1] as AttackReport["id"];
    const report = SAMPLE_ATTACKS[attackId];
    if (!report) {
      throw makeProblem(404, "ATTACK_NOT_FOUND", "Attack scenario not found", "Choose one of the three prepared attacks.");
    }
    return clone({ ...report, ran_at: nowSec() });
  }

  if (method === "GET" && pathname === "/v1/connections") {
    return { apps: clone(state.apps) };
  }

  const connMatch = pathname.match(/^\/v1\/connections\/([^/]+)$/);
  if (connMatch) {
    const appId = connMatch[1] as ConnectedApp["app"];
    const app = state.apps.find((a) => a.app === appId);
    if (!app) {
      throw makeProblem(404, "APP_NOT_FOUND", "App not found", "Choose a listed sandbox app.");
    }
    if (method === "POST") {
      const scopes = Array.isArray(payload.scopes) ? (payload.scopes as string[]) : [];
      app.connected = true;
      app.connected_at = nowSec();
      app.scopes = app.scopes.map((s) => ({ ...s, granted: scopes.includes(s.id) }));
      return clone(app);
    }
    if (method === "DELETE") {
      app.connected = false;
      app.connected_at = null;
      app.scopes = app.scopes.map((s) => ({ ...s, granted: false }));
      return clone(app);
    }
  }

  if (method === "GET" && pathname === "/v1/approvals") {
    const jobFilter = params.get("job_id");
    const list = jobFilter ? state.approvals.filter((a) => a.job_id === jobFilter) : state.approvals;
    return { approvals: clone(list) };
  }

  const aprMatch = pathname.match(/^\/v1\/approvals\/([^/]+)\/(allow|deny)$/);
  if (method === "POST" && aprMatch) {
    const aprId = decodeURIComponent(aprMatch[1]!);
    const decision = aprMatch[2] as "allow" | "deny";
    const apr = state.approvals.find((a) => a.id === aprId);
    if (!apr) {
      throw makeProblem(404, "APPROVAL_NOT_FOUND", "Approval not found", "This request may have expired.");
    }
    apr.status = decision === "allow" ? "used" : "denied";
    const relatedJob = state.jobs.find((j) => j.id === apr.job_id);
    if (relatedJob) {
      appendTimeline(
        relatedJob,
        decision === "allow" ? "approval.allowed" : "approval.denied",
        "you",
        decision === "allow"
          ? `Approved "${apr.title}" once. Event added to ${apr.app_name}.`
          : `Refused "${apr.title}". No changes were made to ${apr.app_name}.`,
        decision === "allow" ? "good" : "neutral"
      );
    }
    return clone(apr);
  }

  if (method === "GET" && pathname === "/v1/notifications") {
    const unread = state.notifications.filter((n) => !n.read).length;
    return { unread, notifications: clone(state.notifications) };
  }

  if (method === "POST" && pathname === "/v1/notifications/read") {
    const ids = Array.isArray(payload.ids) ? (payload.ids as string[]) : [];
    for (const n of state.notifications) {
      if (ids.includes(n.id)) n.read = true;
    }
    return { unread: state.notifications.filter((n) => !n.read).length };
  }

  if (method === "GET" && pathname === "/v1/monitoring") {
    return clone(SAMPLE_MONITORING);
  }

  if (method === "GET" && (pathname === "/healthz" || pathname === "/readyz")) {
    return { ok: true, checks: { sample: "ok" } };
  }

  throw makeProblem(404, "NOT_FOUND", "Endpoint not available in sample mode", `${method} ${pathname}`);
}
