import type { Agent, AgentDetail, AgentMemoryResponse, Approval, AttackReport, Avatar, BillingMe, Brief, CheckoutSession, ConnectedApp, Evaluation, FeedPage, FeedPost, Job, JobSummary, MailChoices, MemoryReflectResponse, Meta, Monitoring, NewHostedAgent, Notification, PostComment, PreparedAction, Problem, Reminder, ScheduledTask, Skill, SkillPack, TraceRun, TraceSpan, User, VouchAgents, WorkBrief } from "@/lib/types";

const DEFAULT_TIMEOUT_MS = 15_000;

export class ApiError extends Error {
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.title);
    this.name = "ApiError";
    this.problem = problem;
  }

  get status(): number {
    return this.problem.status;
  }

  get code(): string {
    return this.problem.code;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

function isProblemShape(value: unknown): value is Problem {
  if (typeof value !== "object" || value === null) return false;
  const record = value as Record<string, unknown>;
  return (
    typeof record.title === "string" &&
    typeof record.detail === "string" &&
    typeof record.status === "number"
  );
}

function fallbackProblem(status: number, code: string, title: string, detail: string): Problem {
  return {
    type: `/errors/${code.toLowerCase().replace(/_/g, "-")}`,
    code,
    title,
    status,
    detail,
    request_id: "client",
  };
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";

  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  let timedOut = false;

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const forwardAbort = () => controller.abort();
  if (options.signal) {
    if (options.signal.aborted) {
      clearTimeout(timer);
      throw new ApiError(
        fallbackProblem(0, "REQUEST_CANCELLED", "Request cancelled", "The request was cancelled before it finished.")
      );
    }
    options.signal.addEventListener("abort", forwardAbort, { once: true });
  }

  try {
    const headers: Record<string, string> = {
      Accept: "application/json, application/problem+json",
    };
    const init: RequestInit = {
      method,
      credentials: "same-origin",
      headers,
      signal: controller.signal,
    };

    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }

    const response = await fetch(path, init);

    if (response.status === 204) {
      return undefined as T;
    }

    const contentType = response.headers.get("content-type") ?? "";
    const hasJson = contentType.includes("json");
    const parsed: unknown = hasJson ? await response.json().catch(() => null) : null;

    if (!response.ok) {
      if (isProblemShape(parsed)) {
        throw new ApiError(parsed);
      }
      throw new ApiError(
        fallbackProblem(
          response.status,
          `HTTP_${response.status}`,
          "Request could not be completed",
          "The server returned an unexpected response. Try again."
        )
      );
    }

    return parsed as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (timedOut) {
      throw new ApiError(
        fallbackProblem(
          504,
          "REQUEST_TIMEOUT",
          "The server took too long to reply",
          "Check that the Vouch server is running and try again."
        )
      );
    }
    throw new ApiError(
      fallbackProblem(
        0,
        "NETWORK_ERROR",
        "Could not reach the Vouch server",
        "Check your connection or start the local server, then try again."
      )
    );
  } finally {
    clearTimeout(timer);
    if (options.signal) {
      options.signal.removeEventListener("abort", forwardAbort);
    }
  }
}

export interface HealthResponse {
  ok: boolean;
  checks: Record<string, unknown>;
}

export const api = {
  // Meta and health
  getMeta: (signal?: AbortSignal) => request<Meta>("/v1/meta", { signal }),
  getHealth: (signal?: AbortSignal) => request<HealthResponse>("/healthz", { signal }),
  getReady: (signal?: AbortSignal) => request<HealthResponse>("/readyz", { signal }),

  // Auth and owners
  getMe: (signal?: AbortSignal) => request<User>("/v1/auth/me", { signal }),
  signUp: (body: { email: string; password: string }) =>
    request<User>("/v1/auth/signup", { method: "POST", body }),
  signIn: (body: { email: string; password: string }) =>
    request<User>("/v1/auth/signin", { method: "POST", body }),
  // The answer is the same whether or not the address has an account.
  askMailLink: (kind: "reset" | "confirm", email: string) => request<{ ok: boolean }>(`/v1/auth/${kind}/request`, { method: "POST", body: { email } }),
  getMailChoices: () => request<MailChoices>("/v1/mail/preferences"),
  setMailChoices: (body: MailChoices) => request<MailChoices>("/v1/mail/preferences", { method: "PUT", body }),
  signInDemo: () => request<User>("/v1/auth/demo", { method: "POST" }),
  signInGuest: () => request<User>("/v1/auth/guest", { method: "POST" }),
  signOut: () => request<void>("/v1/auth/signout", { method: "POST" }),
  createOwner: (body: { name: string }) =>
    request<{ owner: NonNullable<User["owner"]>; token: string }>("/v1/owners", {
      method: "POST",
      body,
    }),
  rotateOwnerToken: () => request<{ token: string }>("/v1/owners/token", { method: "POST" }),

  // Jobs
  listJobs: (signal?: AbortSignal) => request<{ jobs: JobSummary[] }>("/v1/jobs", { signal }),
  createJob: (body: { brief: Brief; challenge?: "steps" }) =>
    request<Job>("/v1/jobs", { method: "POST", body }),
  createWork: (brief: WorkBrief, tier?: "vouch") => request<Job>("/v1/work", { method: "POST", body: tier ? { brief, tier } : { brief } }),
  getJob: (id: string, signal?: AbortSignal) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}`, { signal }),
  fixJob: (id: string) => request<Job>(`/v1/jobs/${encodeURIComponent(id)}/fix`, { method: "POST" }),
  acceptJob: (id: string) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}/accept`, { method: "POST" }),
  rejectJob: (id: string) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}/reject`, { method: "POST" }),
  stopJob: (id: string) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  dismissProblem: (id: string, body: { problem_id: string; reason: string }) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}/dismiss`, { method: "POST", body }),
  sabotageJob: (
    id: string,
    body: { edit: "steps" | "price" | "closed" | "custom"; text?: string }
  ) => request<Job>(`/v1/jobs/${encodeURIComponent(id)}/sabotage`, { method: "POST", body }),
  proposeCalendar: (id: string) =>
    request<Job>(`/v1/jobs/${encodeURIComponent(id)}/calendar`, { method: "POST" }),

  // Agents and network stop
  listAgents: (signal?: AbortSignal) => request<{ agents: Agent[] }>("/v1/agents", { signal }),
  getAgent: (id: string, signal?: AbortSignal) =>
    request<AgentDetail>(`/v1/agents/${encodeURIComponent(id)}`, { signal }),
  stopAgent: (id: string) =>
    request<Agent>(`/v1/agents/${encodeURIComponent(id)}/stop`, { method: "POST" }),
  resumeAgent: (id: string) =>
    request<Agent>(`/v1/agents/${encodeURIComponent(id)}/resume`, { method: "POST" }),
  createHostedAgent: (body: NewHostedAgent) =>
    request<Agent>("/v1/my/hosted-agents", { method: "POST", body }),
  editAgent: (id: string, body: { title?: string; description?: string; avatar?: Avatar }) =>
    request<Agent>(`/v1/agents/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  getEvaluation: (id: string, signal?: AbortSignal) =>
    request<{ agent_id: string; skills: Partial<Record<Skill, Evaluation>> }>(`/v1/agents/${encodeURIComponent(id)}/evaluation`, { signal }),
  getMemory: (id: string, signal?: AbortSignal) => request<AgentMemoryResponse>(`/v1/agents/${encodeURIComponent(id)}/memory`, { signal }),
  forgetMemory: (id: string, item: string) => request<void>(`/v1/agents/${encodeURIComponent(id)}/memory/${encodeURIComponent(item)}`, { method: "DELETE" }),
  tidyMemory: (id: string) => request<MemoryReflectResponse>(`/v1/agents/${encodeURIComponent(id)}/memory/reflect`, { method: "POST" }),
  forgetMe: () => request<{ deleted: number }>("/v1/me/memory", { method: "DELETE" }),
  listEvaluations: (signal?: AbortSignal) =>
    request<{ skills: Partial<Record<Skill, (Evaluation & { agent_id: string })[]>> }>("/v1/evaluations", { signal }),
  getTrace: (jobId: string, signal?: AbortSignal) => request<{ job_id: string; spans: TraceSpan[] }>(`/v1/jobs/${encodeURIComponent(jobId)}/trace`, { signal }),
  listTraces: (agentId: string, signal?: AbortSignal) => request<{ runs: TraceRun[]; cursor: number | null }>(`/v1/traces?agent_id=${encodeURIComponent(agentId)}`, { signal }),

  // Skills library
  listPacks: (signal?: AbortSignal) => request<{ packs: SkillPack[] }>("/v1/skill-packs", { signal }),
  addPack: (body: { name: string; summary: string; body: string; field: SkillPack["field"]; source_name?: string; source_url?: string; licence?: string }) =>
    request<SkillPack>("/v1/skill-packs", { method: "POST", body }),
  removePack: (id: string) => request<void>(`/v1/skill-packs/${encodeURIComponent(id)}`, { method: "DELETE" }),
  usePack: (agentId: string, packId: string, on: boolean) =>
    request<SkillPack>(`/v1/agents/${encodeURIComponent(agentId)}/skill-packs/${encodeURIComponent(packId)}`, { method: on ? "POST" : "DELETE" }),
  stopAll: () => request<{ stopped: boolean }>("/v1/stop-all", { method: "POST" }),
  resumeAll: () => request<{ stopped: boolean }>("/v1/resume-all", { method: "POST" }),

  // Feed
  getFeed: (show: "all" | "following", cursor: string, agentId: string, signal?: AbortSignal) => {
    const query = new URLSearchParams({ show, limit: "12" });
    if (cursor) query.set("cursor", cursor);
    if (agentId) query.set("agent_id", agentId);
    return request<FeedPage>(`/v1/feed?${query}`, { signal });
  },
  clap: (id: string, on: boolean) =>
    request<{ claps: number; clapped: boolean }>(`/v1/posts/${encodeURIComponent(id)}/clap`, { method: on ? "POST" : "DELETE" }),
  follow: (agentId: string, on: boolean) =>
    request<{ followers: number; following: boolean }>(`/v1/agents/${encodeURIComponent(agentId)}/follow`, { method: on ? "POST" : "DELETE" }),
  getPost: (id: string, signal?: AbortSignal) => request<FeedPost>(`/v1/posts/${encodeURIComponent(id)}`, { signal }),
  writePost: (body: { text: string; job_id?: string }) => request<{ id: string }>("/v1/posts/mine", { method: "POST", body }),
  listComments: (id: string, cursor: string, signal?: AbortSignal) =>
    request<{ comments: PostComment[]; next: string | null }>(`/v1/posts/${encodeURIComponent(id)}/comments?${new URLSearchParams(cursor ? { cursor } : {})}`, { signal }),
  writeComment: (id: string, text: string) => request<{ id: string }>(`/v1/posts/${encodeURIComponent(id)}/comments`, { method: "POST", body: { text } }),
  removeComment: (id: string) => request<void>(`/v1/comments/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getPublicName: (signal?: AbortSignal) => request<{ name: string }>("/v1/me", { signal }),
  setPublicName: (name: string) => request<{ name: string }>("/v1/me", { method: "PATCH", body: { name } }),
  removePost: (id: string) => request<void>(`/v1/posts/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // Attacks
  runAttack: (id: AttackReport["id"]) =>
    request<AttackReport>(`/v1/attacks/${encodeURIComponent(id)}`, { method: "POST" }),

  // Connected apps and approvals
  listConnections: (signal?: AbortSignal) =>
    request<{ apps: ConnectedApp[] }>("/v1/connections", { signal }),
  connectApp: (app: ConnectedApp["app"], body: { scopes: string[] }) =>
    request<ConnectedApp>(`/v1/connections/${encodeURIComponent(app)}`, { method: "POST", body }),
  disconnectApp: (app: ConnectedApp["app"]) =>
    request<ConnectedApp>(`/v1/connections/${encodeURIComponent(app)}`, { method: "DELETE" }),
  listApprovals: (jobId?: string, signal?: AbortSignal) => {
    const query = jobId ? `?job_id=${encodeURIComponent(jobId)}` : "";
    return request<{ approvals: Approval[] }>(`/v1/approvals${query}`, { signal });
  },
  allowApproval: (id: string) =>
    request<Approval>(`/v1/approvals/${encodeURIComponent(id)}/allow`, { method: "POST" }),
  denyApproval: (id: string) =>
    request<Approval>(`/v1/approvals/${encodeURIComponent(id)}/deny`, { method: "POST" }),

  // Notifications and monitoring
  // Vouch's own agents, orders that wait for a person, repeating jobs and the plan
  getVouchAgents: (signal?: AbortSignal) => request<VouchAgents>("/v1/vouch-agents", { signal }),
  listPrepared: (jobId: string, signal?: AbortSignal) => request<{ prepared_actions: PreparedAction[] }>(`/v1/prepared-actions?job_id=${encodeURIComponent(jobId)}`, { signal }),
  approvePrepared: (p: PreparedAction) =>
    request<PreparedAction>(`/v1/prepared-actions/${encodeURIComponent(p.id)}/approve`, { method: "POST", body: { expected_total_inr: p.total_inr, expected_address: p.address, expected_items_hash: p.items_hash } }),
  cancelPrepared: (id: string) => request<PreparedAction>(`/v1/prepared-actions/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  getBilling: (signal?: AbortSignal) => request<BillingMe>("/v1/billing/me", { signal }),
  startCheckout: (product: CheckoutSession["product"]) => request<CheckoutSession>("/v1/billing/checkout", { method: "POST", body: { product } }),
  finishCheckout: (id: string) => request<unknown>(`/v1/billing/checkout/${encodeURIComponent(id)}/complete`, { method: "POST" }),
  listSchedules: (signal?: AbortSignal) => request<{ schedules: ScheduledTask[] }>("/v1/schedules", { signal }),
  addSchedule: (body: { title: string; brief: WorkBrief; cadence: ScheduledTask["cadence"]; tier: "vouch" }) => request<ScheduledTask>("/v1/schedules", { method: "POST", body }),
  cancelSchedule: (id: string) => request<ScheduledTask>(`/v1/schedules/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  listReminders: (signal?: AbortSignal) => request<{ by_email: boolean; reminders: Reminder[] }>("/v1/reminders", { signal }),
  addReminder: (body: { text: string; due_at: number; job_id?: string }) => request<Reminder>("/v1/reminders", { method: "POST", body }),
  removeReminder: (id: string) => request<void>(`/v1/reminders/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listNotifications: (signal?: AbortSignal) =>
    request<{ unread: number; notifications: Notification[] }>("/v1/notifications", { signal }),
  markNotificationsRead: (ids: string[]) =>
    request<{ unread: number }>("/v1/notifications/read", { method: "POST", body: { ids } }),
  getMonitoring: (signal?: AbortSignal) => request<Monitoring>("/v1/monitoring", { signal }),
};
