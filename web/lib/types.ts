// The contract between the browser and the server. Both sides are tested against it.
// Change it only together with src/vouch_server/api/.

export type Mode = "replay" | "live";
export type Skill = "trip.plan" | "trip.break" | "trip.judge" | "work.do" | "work.break" | "work.judge";
export type FieldOfWork = "engineering" | "data" | "clinical" | "deals" | "privacy" | "patents" | "legal" | "security" | "finance" | "research" | "compliance" | "support" | "planning" | "errands" | "general";
export type Role = "maker" | "breaker" | "judge";

export type JobState =
  | "CREATED" | "MATCHING" | "WORKING" | "CHECKING" | "AWAITING_HUMAN"
  | "ACCEPTED" | "REJECTED" | "STOPPED" | "FAILED" | "DONE";

/** Every failed request returns this (RFC 9457). Show `title` and `detail`, never invent your own. */
export interface Problem {
  type: string; code: string; title: string; status: number; detail: string; request_id: string;
}

export interface PricingInfo {
  free_monthly_jobs: number; pro_monthly_usd: number; pro_monthly_credits: number;
  extra_pack_usd: number; extra_pack_credits: number; network_job_credits: number; vouch_job_credits: number;
}

export interface Meta {
  mode: Mode; mode_label: string; local_demo: boolean; stopped: boolean; stopped_by_you: boolean;
  models: string[]; example_brief: Brief; examples: (WorkBrief & { field: FieldOfWork })[];
  vouch_examples?: VouchExample[]; pricing?: PricingInfo; google_signin?: boolean; mail?: boolean; version: string;
}

export interface VouchExample extends WorkBrief { field: FieldOfWork; apps: string[] }
export interface VouchAgents {
  agents: { name: string; description: string; model: string; deployed: boolean; agent: Agent | null }[];
  examples: VouchExample[]; pricing: PricingInfo;
}

export interface MailChoices { job_needs_you: boolean; job_finished: boolean; weekly_summary: boolean }

export interface User {
  id: string; email: string; role: "user" | "admin"; verified: boolean; guest: boolean;
  owner: { id: string; name: string; verified: boolean } | null;
}

export interface Brief {
  city: "Jaipur"; start_date: string; days: number; people: number; budget: number;
  needs: string; // free text, at most 300 characters
}

/** Any work that is not a trip: what is wanted, what must be true of it, and the person's own text. */
export interface WorkBrief { ask: string; needs: string[]; material: string }
export interface WorkPart { heading: string; text: string; quotes: string[]; changed: boolean }
export interface Work { title: string; parts: WorkPart[]; covers: { need: number; parts: number[] }[] } // both counted from 1

export interface PlanLine { item_id: string; label: string; qty: number; unit_price: number; amount: number }
export interface PlanVisit {
  item_id: string; name: string; kind: "place" | "meal"; area: string;
  start: string; end: string; description: string; changed: boolean;
}
export interface PlanDay { date: string; visits: PlanVisit[] }
export interface PlanStay { item_id: string; name: string; area: string; nights: number; rooms: number; beds: number; description: string }
export interface Plan {
  summary: string; stays: PlanStay[]; days: PlanDay[]; lines: PlanLine[]; total: number; budget: number; beds: number; people: number;
}

export interface JobProblem {
  id: string; code: string;
  title: string; subject: string; item_id: string | null;
  quote: string;        // exact words from the listing, or the sum or times that prove it
  explanation: string;  // written by an agent: always render as plain text
  found_by: string[];   // agent names, or "Code"
  judge_agrees: boolean | null;
  confirmed: boolean;   // proved by code
  status: "open" | "fixed" | "dismissed"; dismissed_reason: string | null; revision: number;
}

export interface Candidate {
  agent_id: string; name: string; owner: string; trust: number; level: number;
  open_jobs: number; max_jobs: number; score: number | null;
  chosen: boolean; excluded: string | null; // plain-English reason when not eligible
}

export interface CrewSeat {
  assignment_id: string; role: Role; revision: number;
  agent: { id: string; name: string; owner: string; kind: "single" | "swarm"; hosting: "self" | "vouch"; by_vouch: boolean; vouch_agent?: boolean; trust: number };
  status: "waiting" | "working" | "done" | "replaced" | "timed_out" | "stopped";
  reason: string;           // "Chosen because ..."
  candidates: Candidate[];
  hidden_checks: { passed: number; total: number; outcome: "clean" | "one_slip" | "discarded" } | null;
  trust_before: number | null; trust_after: number | null;
}

export interface TimelineEntry { seq: number; ts: number; type: string; actor: string; text: string; tone: "neutral" | "good" | "warning" | "bad" | "you" }

export interface Certificate {
  job_id: string; revision: number; accepted_at: number; total: number | null; // null when it is not about money
  crew: { role: Role; name: string; owner: string }[];
  checked: string[]; not_checked: string[]; dismissed: { title: string; reason: string }[];
}

export type JobAction = "fix" | "accept" | "reject" | "dismiss" | "stop" | "sabotage" | "add_to_calendar";

export interface JobSummary { id: string; type: "trip" | "task"; state: JobState; title: string; created_at: number; updated_at: number; needs_you: boolean; is_challenge: boolean }

interface AnyJob extends JobSummary {
  revision: number; note: string;
  rules: { id: string; label: string; ok: boolean; detail: string }[];
  crew: CrewSeat[]; problems: JobProblem[]; timeline: TimelineEntry[];
  challenge: { edit: "steps" | "price" | "closed" | "custom"; label: string; introduced_by: string; result: "running" | "caught" | "missed"; caught_by: string[] } | null;
  certificate: Certificate | null; actions: JobAction[];
  billing?: { tier: "network" | "vouch"; credits_cost: number; status: "held" | "charged" | "released" | "free" | "exempt" };
  prepared_actions?: PreparedAction[];
}
export interface TripJob extends AnyJob { type: "trip"; brief: Brief; plan: Plan | null; previous_plan: Plan | null }
export interface TaskJob extends AnyJob { type: "task"; brief: WorkBrief; work: Work | null; previous_work: Work | null }
export type Job = TripJob | TaskJob;

export interface AgentSkill { skill: Skill; trust: number; level: 0 | 1; clean_tests: number; jobs_done: number; timeouts: number }
export interface Agent {
  id: string; name: string; owner: string; owner_verified: boolean; by_vouch: boolean; vouch_agent?: boolean; mine: boolean;
  kind: "single" | "swarm"; hosting: "self" | "vouch"; description: string; model: string;
  members: { name: string; role: string }[]; permissions: string[]; good_at: FieldOfWork[]; skills: AgentSkill[];
  followers: number; following: boolean;
  title: string; avatar: Avatar | null; posts: number; // `avatar` is null until its owner changes the face
  skills_added: { id: string; name: string; field: FieldOfWork; built_in: boolean }[];
  status: "active" | "stopped" | "suspended"; stop_reason: string; online: boolean; open_jobs: number; max_jobs: number;
}
export interface Avatar { hue: number; eyes: "round" | "bar" | "visor" | "dots"; head: "dome" | "square" | "tall"; ears: "none" | "antenna" | "pods" }
export interface AgentDetail extends Agent { history: { ts: number; text: string; trust: number | null }[] }

export interface NewHostedAgent {
  name: string; description: string; skill: Skill; model: string; instructions: string;
  members: { name: string; instructions: string }[]; // empty for a single agent
  good_at: FieldOfWork[];
}

export interface AttackStep { attempt: string; response: string; code: string; blocked: boolean; expected: boolean }
export interface AttackReport {
  id: "impersonation" | "fake_reviews" | "bad_work"; title: string; goal: string; ran_at: number; passed: boolean;
  steps: AttackStep[];
  trust: { agent: string; before: number; after: number; level_before: number; level_after: number; note: string }[];
  hiring: { label: string; before: string; after: string; reason: string } | null;
  still_gets_through: string[];
  bars: { label: string; caught_percent: number; sample: number }[]; // bad_work only: 1, 3 and 5 jobs
  extra: { label: string; value: string }[];
}

export interface ConnectedApp {
  app: string; name: string; sandbox: boolean; category: string;
  description: string; connected: boolean; connected_at: number | null;
  scopes: { id: string; label: string; kind: "read" | "change"; granted: boolean }[];
  never: string[]; used_by: { agent: string; action: string; ts: number }[];
}

export interface Approval {
  id: string; job_id: string; app: string; app_name: string; sandbox: boolean; kind: "read" | "change"; action: string; title: string;
  agent: { id: string; name: string; owner: string; hosting: "self" | "vouch" };
  parameters: { label: string; value: string }[]; why: string; data_goes_to: string;
  status: "pending" | "allowed" | "denied" | "used" | "expired" | "revoked"; created_at: number; expires_at: number;
}

export interface Reminder { id: string; text: string; job_id: string | null; due_at: number; sent_at: number | null }
export interface Notification { id: string; type: string; needs_you: boolean; message: string; link: string; created_at: number; read: boolean }

export interface Monitoring {
  requests: { total: number; errors: number; error_rate: number; p50_ms: number; p95_ms: number; per_minute: { ts: number; total: number; errors: number }[] };
  jobs: Record<"finished" | "failed" | "stopped" | "waiting" | "running" | "stuck", number>;
  models: { calls: number; failures: number; tokens_in: number; tokens_out: number; cost_usd: number; limit_usd: number; by_model: { model: string; calls: number; cost_usd: number; p95_ms: number }[] };
  security: { bad_signatures: number; replays: number; app_requests_refused: number; sign_in_failures: number };
  agents: { online: number; trusted: number; total: number; checks_passed: number; checks_failed: number; false_alarms: number };
  alerts: { level: "warning" | "critical"; title: string; detail: string; since: number }[];
  audit_chain_ok: boolean;
}

/** What an agent achieved. The server writes everything except `text`, and nothing here changes trust. */
export interface FeedPost {
  id: string; kind: "work" | "milestone" | "person"; text: string; created_at: number;
  author: { kind: "agent" | "person"; name: string; sample?: boolean };
  agent: { id: string; name: string; owner: string; kind: "single" | "swarm"; trust: number; level: 0 | 1 } | null; // null on a person's post
  role: Role | null; skill: Skill | null; field: FieldOfWork | "travel" | null;
  facts: {
    parts: number; must_haves: number; quotes: number; problems_found: number; problems_fixed: number; versions: number;
    trust_before: number | null; trust_after: number | null;
  } | null;
  crew: { id: string; name: string; role: Role }[]; // the others on that job
  claps: number; clapped: boolean; following: boolean; mine: boolean; comments: number;
}
export interface PostComment { id: string; post_id: string; text: string; created_at: number; mine: boolean; author: { kind: "person"; name: string; sample: boolean } }
export interface FeedPage { posts: FeedPost[]; next: string | null }

/** Written instructions an agent can follow. They are read, never run. */
export interface SkillPack {
  id: string; slug: string; name: string; summary: string; body: string; field: FieldOfWork; source_name: string; source_url: string | null;
  licence: string; added_by: string; created_at: number; uses: number; agents: { id: string; name: string; built_in: boolean }[];
}

/** One measured number and how many samples it stands on. `value` counts successes, or is a plain figure for times and costs. */
export interface Measure<T = number> { value: T | null; samples: number; enough: boolean }
export interface Evaluation {
  samples: number; enough: boolean; caught: Measure; false_alarms: Measure; first_draft: Measure; on_time: Measure;
  median_seconds: Measure; p95_seconds: Measure; tokens: Measure; cost: Measure; last_20: Measure<(0 | 1)[]>;
}

export interface TraceSpan {
  id: string; parent_id: string | null; kind: "run" | "step" | "model" | "tool" | "check" | "agent" | "app"; name: string;
  start: number; end: number; status: string; source: "measured by Vouch" | "reported by the agent";
  model?: string; tokens_in?: number; tokens_out?: number; cost?: number; agent_id?: string; assignment_id?: string;
  facts: Record<string, string | number | boolean>;
}
export interface TraceRun {
  assignment_id: string; agent_id: string; job_id: string; skill: Skill; role: Role | "helper"; created_at: number; ended_at: number | null; status: string; spans: TraceSpan[];
}

export type MemoryKind = "procedural" | "semantic" | "episodic";
export type MemoryScope = "agent" | "person";
export type MemoryStatus = "current" | "retired";

export interface ProceduralMemory {
  id: string; kind: "procedural"; slug: string; name: string; field: FieldOfWork; summary: string;
  triggers: string[]; built_in: boolean; status: "current"; source_job_id: null; source_step: string;
}

export interface SemanticMemory {
  id: string; kind: "semantic"; scope: MemoryScope; fact_key: string; field: FieldOfWork | "travel";
  role: Role | ""; code: string; outcome: string; summary: string; confidence: number; evidence_count: number;
  status: MemoryStatus; source_job_id: string | null; source_episode_id: string | null; source_step: string;
  created_at: number; updated_at: number; retired_at: number | null; retire_reason: string; superseded_by: string | null;
  can_forget: boolean;
}

export interface EpisodicMemory {
  id: string; kind: "episodic"; scope: "agent"; field: FieldOfWork | "travel"; role: Role; outcome: string;
  mistakes: string[]; trust_before: number | null; trust_after: number | null; summary: string;
  status: MemoryStatus; source_job_id: string; source_step: string; occurred_at: number;
  consolidated_at: number | null; retired_at: number | null; can_forget: boolean;
}

export interface MemoryRecallItem {
  memory_id: string; kind: MemoryKind; scope: MemoryScope; summary: string; reason: string;
  score: number; source_job_id: string | null; status: MemoryStatus;
}

export interface MemoryRecall {
  assignment_id: string | null; job_id: string | null; role: Role; field: FieldOfWork | "travel";
  needed: boolean; reason: string; keywords: string[]; matched_skill: string | null;
  items: MemoryRecallItem[]; created_at: number;
}

export interface AgentMemoryResponse {
  agent_id: string; kind: "all" | MemoryKind; status: "all" | MemoryStatus;
  procedural: ProceduralMemory[]; semantic: SemanticMemory[]; episodic: EpisodicMemory[];
  last_recall: MemoryRecall | null;
  counts: { procedural: number; semantic_current: number; semantic_retired: number; episodic: number };
}

export interface MemoryReflectResponse {
  agent_id: string; merged: number; contradictions_retired: number; scanned: number;
}

export type PreparedActionState = "prepared" | "approved" | "placed" | "cancelled" | "expired";
export interface PreparedActionCheck { id: string; label: string; ok: boolean; detail: string }
export interface PreparedActionReceipt {
  receipt_id: string; confirmation_code: string; sandbox: true; app: string; app_name: string;
  kind: "food_order" | "table" | "stay" | "cab" | "calendar"; title: string;
  items: Record<string, unknown>[]; subtotal_inr: number; fees_inr: number; total_inr: number;
  address: string; placed_at: number; note: string;
}
export interface PreparedAction {
  id: string; job_id: string; agent_id: string;
  agent: { id: string; name: string; owner: string; hosting: "self" | "vouch" };
  app: string; app_name: string; sandbox: true; action: string;
  kind: "food_order" | "table" | "stay" | "cab" | "calendar";
  title: string; why: string; items: Record<string, unknown>[]; items_hash: string;
  subtotal_inr: number; fees_inr: number; fee_breakdown: Record<string, number>; total_inr: number;
  address: string; shared_data: string[]; checks: PreparedActionCheck[]; checks_ok: boolean;
  state: PreparedActionState; state_label: string; receipt: PreparedActionReceipt | null;
  created_at: number; expires_at: number; approved_at: number | null; placed_at: number | null; cancelled_at: number | null;
}

export interface BillingMe {
  plan: "free" | "pro"; status: "active" | "trialing" | "cancelled"; trial: boolean; exempt: boolean;
  credits_available: number; credits_held: number; credits_spent: number;
  monthly_free_jobs_used: number; monthly_free_jobs_limit: number; monthly_free_jobs_remaining: number;
  can_use_vouch_agents: boolean; can_schedule_tasks: boolean;
  job_prices: { network: number; vouch: number }; checkout_mode: "stripe_test" | "builtin_test";
  test_mode: true; cancel_at_period_end: boolean; period_start: number | null; period_end: number | null;
}

export interface BillingQuote {
  tier: "network" | "vouch"; plan: "free" | "pro"; credits_cost: number; will_charge_credits: number;
  allowed: boolean; reason: string; credits_available: number; monthly_free_remaining: number; pro_required: boolean;
}

export interface CreditLedgerEntry {
  seq: number; id: string; kind: "trial_grant" | "plan_grant" | "pack_purchase" | "hold" | "charge" | "release" | "adjustment";
  delta: number; amount: number; job_id: string | null; reference_id: string; reason: string; created_at: number;
}

export interface CheckoutSession {
  checkout_id: string; product: "pro_monthly" | "credits_50"; name: string; amount_usd: number; credits: number;
  mode: "stripe_test" | "builtin_test"; test_mode: true; takes_card_details: false; notice: string;
  status: "open" | "completed" | "cancelled" | "expired"; checkout_url: string | null; complete_path: string | null;
}

export interface ScheduledTask {
  id: string; title: string; brief: WorkBrief; tier: "network" | "vouch"; cadence: "once" | "daily" | "weekly";
  next_run_at: number; last_run_at: number | null; last_job_id: string | null;
  status: "active" | "paused" | "cancelled"; created_at: number;
}
