"use client";

import { useCallback, useEffect, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { api, isApiError } from "@/lib/api";
import { keepLooks } from "@/lib/looks";
import { isJobUnfinished } from "@/lib/format";
import type { AttackReport, Brief, Avatar, ConnectedApp, CheckoutSession, FeedPage, FeedPost, Job, NewHostedAgent, PreparedAction, ScheduledTask, User, WorkBrief } from "@/lib/types";

export const queryKeys = {
  meta: ["meta"] as const,
  me: ["auth", "me"] as const,
  jobs: ["jobs"] as const,
  job: (id: string) => ["jobs", id] as const,
  agents: ["agents"] as const,
  agent: (id: string) => ["agents", id] as const,
  connections: ["connections"] as const,
  approvals: (jobId?: string) => ["approvals", jobId ?? "all"] as const,
  notifications: ["notifications"] as const,
  monitoring: ["monitoring"] as const,
  feed: ["feed"] as const,
  comments: (post: string) => ["comments", post] as const,
  packs: ["packs"] as const,
  trace: (job: string) => ["trace", job] as const,
  publicName: ["public-name"] as const,
  vouchAgents: ["vouch-agents"] as const,
  prepared: (jobId: string) => ["prepared", jobId] as const,
  billing: ["billing"] as const,
  schedules: ["schedules"] as const,
  reminders: ["reminders"] as const,
};

/** Tracks browser tab visibility so background tabs never poll. */
export function useDocumentVisible(): boolean {
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const update = () => {
      setVisible(document.visibilityState === "visible");
    };
    update();
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);

  return visible;
}

export function useMeta() {
  return useQuery({
    queryKey: queryKeys.meta,
    queryFn: ({ signal }) => api.getMeta(signal),
    staleTime: 30_000,
  });
}

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: async ({ signal }) => {
      try {
        return await api.getMe(signal);
      } catch (error) {
        if (isApiError(error) && error.status === 401) {
          return null;
        }
        throw error;
      }
    },
    staleTime: 30_000,
    retry: false,
  });
}

export function useJobs(enabled = true) {
  const visible = useDocumentVisible();
  return useQuery({
    queryKey: queryKeys.jobs,
    queryFn: ({ signal }) => api.listJobs(signal),
    enabled,
    refetchInterval: (query) => {
      if (!visible) return false;
      const hasActive = query.state.data?.jobs.some((j) => isJobUnfinished(j.state)) ?? false;
      return hasActive ? 2000 : false;
    },
    refetchIntervalInBackground: false,
  });
}

/** Polls every 1 second only while the job is unfinished and the tab is visible. */
export function useJob(id: string | null) {
  const visible = useDocumentVisible();
  return useQuery({
    queryKey: queryKeys.job(id ?? ""),
    queryFn: ({ signal }) => api.getJob(id!, signal),
    enabled: Boolean(id),
    refetchInterval: (query) => {
      if (!visible) return false;
      const state = query.state.data?.state;
      if (!state) return false;
      return isJobUnfinished(state) ? 1000 : false;
    },
    refetchIntervalInBackground: false,
  });
}

export function useApprovals(jobId?: string, enabled = true, poll = false) {
  const visible = useDocumentVisible();
  return useQuery({
    queryKey: queryKeys.approvals(jobId),
    queryFn: ({ signal }) => api.listApprovals(jobId, signal),
    enabled,
    refetchInterval: visible && poll ? 2000 : false,
    refetchIntervalInBackground: false,
  });
}

export function useNotifications(enabled = true) {
  const visible = useDocumentVisible();
  return useQuery({
    queryKey: queryKeys.notifications,
    queryFn: ({ signal }) => api.listNotifications(signal),
    enabled,
    refetchInterval: visible ? 5000 : false,
    refetchIntervalInBackground: false,
  });
}

export function useAgents(enabled = true) {
  return useQuery({
    queryKey: queryKeys.agents,
    queryFn: async ({ signal }) => { const found = await api.listAgents(signal); keepLooks(found.agents); return found; },
    enabled,
  });
}

export function useAgent(id: string | null) {
  return useQuery({
    queryKey: queryKeys.agent(id ?? ""),
    queryFn: async ({ signal }) => { const found = await api.getAgent(id!, signal); keepLooks([found]); return found; },
    enabled: Boolean(id),
  });
}

export function useConnections(enabled = true) {
  return useQuery({
    queryKey: queryKeys.connections,
    queryFn: ({ signal }) => api.listConnections(signal),
    enabled,
  });
}

export function useMonitoring(enabled = true) {
  const visible = useDocumentVisible();
  return useQuery({
    queryKey: queryKeys.monitoring,
    queryFn: ({ signal }) => api.getMonitoring(signal),
    enabled,
    refetchInterval: visible ? 5000 : false,
    refetchIntervalInBackground: false,
  });
}

// Mutations

/** Another person is here now, or nobody. Everything read for the last one is forgotten. Only the public facts about the server stay. */
export function useNewPerson() {
  const qc = useQueryClient();
  return useCallback((user: User | null) => {
    qc.setQueryData(queryKeys.me, user);
    const kept = new Set<unknown>([queryKeys.me[0], queryKeys.meta[0]]);
    void qc.resetQueries({ predicate: (q) => !kept.has(q.queryKey[0]) });
    void qc.invalidateQueries({ queryKey: queryKeys.meta }); // it also says whether this person stopped their own work
  }, [qc]);
}

export function useSignInDemo() {
  const change = useNewPerson();
  return useMutation({ mutationFn: () => api.signInDemo(), onSuccess: change });
}

export function useSignOut() {
  const change = useNewPerson();
  return useMutation({ mutationFn: () => api.signOut(), onSuccess: () => change(null) });
}

export function useStopAll() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.stopAll(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.meta });
      void qc.invalidateQueries({ queryKey: queryKeys.jobs });
      void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useResumeAll() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.resumeAll(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.meta });
    },
  });
}

export function useCreateJob() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { brief: Brief; challenge?: "steps" }) => api.createJob(body),
    onSuccess: (job) => {
      qc.setQueryData(queryKeys.job(job.id), job);
      void qc.invalidateQueries({ queryKey: queryKeys.jobs });
    },
  });
}

export function useCreateWork() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ tier, ...brief }: WorkBrief & { tier?: "vouch" }) => api.createWork(brief, tier),
    onSuccess: (job) => {
      qc.setQueryData(queryKeys.job(job.id), job);
      void qc.invalidateQueries({ queryKey: queryKeys.jobs });
    },
  });
}

function syncJobCache(qc: ReturnType<typeof useQueryClient>, job: Job) {
  qc.setQueryData(queryKeys.job(job.id), job);
  void qc.invalidateQueries({ queryKey: queryKeys.jobs });
  void qc.invalidateQueries({ queryKey: queryKeys.notifications });
}

export function useJobAction(jobId: string) {
  const qc = useQueryClient();

  const fix = useMutation({
    mutationFn: () => api.fixJob(jobId),
    onSuccess: (job) => syncJobCache(qc, job),
  });

  const accept = useMutation({
    mutationFn: () => api.acceptJob(jobId),
    onSuccess: (job) => syncJobCache(qc, job),
  });

  const reject = useMutation({
    mutationFn: () => api.rejectJob(jobId),
    onSuccess: (job) => syncJobCache(qc, job),
  });

  const stop = useMutation({
    mutationFn: () => api.stopJob(jobId),
    onSuccess: (job) => syncJobCache(qc, job),
  });

  const dismiss = useMutation({
    mutationFn: (body: { problem_id: string; reason: string }) => api.dismissProblem(jobId, body),
    onSuccess: (job) => syncJobCache(qc, job),
  });

  const sabotage = useMutation({
    mutationFn: (body: { edit: "steps" | "price" | "closed" | "custom"; text?: string }) =>
      api.sabotageJob(jobId, body),
    onSuccess: (challengeJob) => {
      qc.setQueryData(queryKeys.job(challengeJob.id), challengeJob);
      void qc.invalidateQueries({ queryKey: queryKeys.jobs });
    },
  });

  const proposeCalendar = useMutation({
    mutationFn: () => api.proposeCalendar(jobId),
    onSuccess: (job) => {
      syncJobCache(qc, job);
      void qc.invalidateQueries({ queryKey: queryKeys.approvals(jobId) });
    },
  });

  return { fix, accept, reject, stop, dismiss, sabotage, proposeCalendar };
}

export function useApprovalDecision(jobId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "allow" | "deny" }) =>
      decision === "allow" ? api.allowApproval(id) : api.denyApproval(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.approvals(jobId) });
      void qc.invalidateQueries({ queryKey: queryKeys.notifications });
      if (jobId) {
        void qc.invalidateQueries({ queryKey: queryKeys.job(jobId) });
      }
    },
  });
}

export function useMarkNotificationsRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids: string[]) => api.markNotificationsRead(ids),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.notifications });
    },
  });
}

export function useRunAttack() {
  return useMutation({
    mutationFn: (id: AttackReport["id"]) => api.runAttack(id),
  });
}

export function useAgentControl() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: "stop" | "resume" }) =>
      action === "stop" ? api.stopAgent(id) : api.resumeAgent(id),
    onSuccess: (agent) => {
      void qc.invalidateQueries({ queryKey: queryKeys.agents });
      void qc.invalidateQueries({ queryKey: queryKeys.agent(agent.id) });
    },
  });
}

export function useCreateHostedAgent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NewHostedAgent) => api.createHostedAgent(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.agents });
    },
  });
}

export function useConnectionControl() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (
      args: { app: ConnectedApp["app"]; action: "connect"; scopes: string[] } | { app: ConnectedApp["app"]; action: "disconnect" }
    ) =>
      args.action === "connect"
        ? api.connectApp(args.app, { scopes: args.scopes })
        : api.disconnectApp(args.app),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.connections });
    },
  });
}

// ---------------------------------------------------------------- feed

/** Older pages load as the reader nears the end. New posts are fetched when the page is opened again, never under the reader's eyes. */
export function useFeed(show: "all" | "following", agentId = "") {
  return useInfiniteQuery({
    queryKey: [...queryKeys.feed, show, agentId],
    queryFn: ({ pageParam, signal }) => api.getFeed(show, pageParam, agentId, signal),
    initialPageParam: "",
    getNextPageParam: (last) => last.next,
    staleTime: 20_000,
  });
}

export function usePost(id: string | null) {
  return useQuery({ queryKey: [...queryKeys.feed, "one", id], queryFn: ({ signal }) => api.getPost(id!, signal), enabled: Boolean(id) });
}

type Stored = InfiniteData<FeedPage> | FeedPost | undefined;

/** Changes a post in every list that shows it, and says how to undo that. */
function changePosts(qc: ReturnType<typeof useQueryClient>, change: (p: FeedPost) => FeedPost | null) {
  const before = qc.getQueriesData<Stored>({ queryKey: queryKeys.feed });
  qc.setQueriesData<Stored>({ queryKey: queryKeys.feed }, (old) => {
    if (!old) return old;
    if ("pages" in old) return { ...old, pages: old.pages.map((page) => ({ ...page, posts: page.posts.flatMap((p) => change(p) ?? []) })) };
    return change(old) ?? undefined;
  });
  return () => before.forEach(([key, data]) => qc.setQueryData(key, data));
}

/** Claps, follows and deletes show at once, and are taken back if the server refuses. */
export function usePostActions() {
  const qc = useQueryClient();
  const clap = useMutation({
    mutationFn: (post: FeedPost) => api.clap(post.id, !post.clapped),
    onMutate: (post) => changePosts(qc, (p) => (p.id === post.id ? { ...p, clapped: !post.clapped, claps: post.claps + (post.clapped ? -1 : 1) } : p)),
    onError: (_e, _p, undo) => undo?.(),
    onSuccess: (now, post) => { changePosts(qc, (p) => (p.id === post.id ? { ...p, ...now } : p)); },
  });
  const follow = useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) => api.follow(id, on),
    onMutate: ({ id, on }) => changePosts(qc, (p) => (p.agent?.id === id ? { ...p, following: on } : p)),
    onError: (_e, _p, undo) => undo?.(),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: [...queryKeys.feed, "following"] }); },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.removePost(id),
    onMutate: (id) => changePosts(qc, (p) => (p.id === id ? null : p)),
    onError: (_e, _p, undo) => undo?.(),
  });
  return { clap, follow, remove };
}

export function useWritePost() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.writePost, onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.feed }) });
}

export function useComments(post: string) {
  return useInfiniteQuery({
    queryKey: queryKeys.comments(post),
    queryFn: ({ pageParam, signal }) => api.listComments(post, pageParam, signal),
    initialPageParam: "",
    getNextPageParam: (last) => last.next,
  });
}

export function useCommentActions(post: string) {
  const qc = useQueryClient();
  const settle = (by: number) => () => {
    changePosts(qc, (p) => (p.id === post ? { ...p, comments: Math.max(0, p.comments + by) } : p));
    return qc.invalidateQueries({ queryKey: queryKeys.comments(post) });
  };
  const write = useMutation({ mutationFn: (text: string) => api.writeComment(post, text), onSuccess: settle(1) });
  const remove = useMutation({ mutationFn: (id: string) => api.removeComment(id), onSuccess: settle(-1) });
  return { write, remove };
}

/** The name other people see. An email address is never shown. */
export function usePublicName(enabled: boolean) {
  return useQuery({ queryKey: queryKeys.publicName, queryFn: ({ signal }) => api.getPublicName(signal), enabled, staleTime: 60_000 });
}

export function useSetPublicName() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: api.setPublicName, onSuccess: (now) => { qc.setQueryData(queryKeys.publicName, now); void qc.invalidateQueries({ queryKey: ["comments"] }); } });
}

// ---------------------------------------------------------------- agent pages, skills and traces

export function useEditAgent(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { title?: string; description?: string; avatar?: Avatar }) => api.editAgent(id, body),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: queryKeys.agents }); void qc.invalidateQueries({ queryKey: queryKeys.feed }); },
  });
}

/** Follows from a list or a profile. The feed has its own, because it also changes posts already on the page. */
export function useFollowAgent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) => api.follow(id, on),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: queryKeys.agents }); void qc.invalidateQueries({ queryKey: queryKeys.feed }); },
  });
}

export function useEvaluation(id: string) {
  return useQuery({ queryKey: [...queryKeys.agent(id), "evaluation"], queryFn: ({ signal }) => api.getEvaluation(id, signal) });
}

export function useMemory(id: string) {
  return useQuery({ queryKey: [...queryKeys.agent(id), "memory"], queryFn: ({ signal }) => api.getMemory(id, signal) });
}

export function useMemoryActions(id: string) {
  const qc = useQueryClient();
  const onSuccess = () => void qc.invalidateQueries({ queryKey: [...queryKeys.agent(id), "memory"] });
  return {
    forget: useMutation({ mutationFn: (item: string) => api.forgetMemory(id, item), onSuccess }),
    reflect: useMutation({ mutationFn: () => api.tidyMemory(id), onSuccess }),
  };
}

export function useRuns(id: string) {
  return useQuery({ queryKey: [...queryKeys.agent(id), "runs"], queryFn: ({ signal }) => api.listTraces(id, signal) });
}

export function useTrace(job: string, live: boolean) {
  const visible = useDocumentVisible();
  return useQuery({ queryKey: queryKeys.trace(job), queryFn: ({ signal }) => api.getTrace(job, signal), refetchInterval: visible && live ? 1500 : false });
}

export function usePacks() {
  return useQuery({ queryKey: queryKeys.packs, queryFn: ({ signal }) => api.listPacks(signal), staleTime: 60_000 });
}

export function usePackActions() {
  const qc = useQueryClient();
  const settle = () => { void qc.invalidateQueries({ queryKey: queryKeys.packs }); void qc.invalidateQueries({ queryKey: queryKeys.agents }); };
  const add = useMutation({ mutationFn: api.addPack, onSuccess: settle });
  const remove = useMutation({ mutationFn: (id: string) => api.removePack(id), onSuccess: settle });
  const use = useMutation({ mutationFn: ({ agent, pack, on }: { agent: string; pack: string; on: boolean }) => api.usePack(agent, pack, on), onSuccess: settle });
  return { add, remove, use };
}

export function useAttack() {
  return useMutation({ mutationFn: (id: AttackReport["id"]) => api.runAttack(id) });
}

// ---------------------------------------------------------------- Vouch's own agents, orders, repeating jobs, plan

export function useVouchAgents() {
  return useQuery({ queryKey: queryKeys.vouchAgents, queryFn: ({ signal }) => api.getVouchAgents(signal) });
}

/** What the agents prepared for this job. It changes when an agent prepares something or a person decides. */
export function usePrepared(jobId: string, enabled: boolean, poll: boolean) {
  const visible = useDocumentVisible();
  return useQuery({ queryKey: queryKeys.prepared(jobId), queryFn: ({ signal }) => api.listPrepared(jobId, signal), enabled, refetchInterval: visible && poll ? 1500 : false });
}

export function usePreparedDecision(jobId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ action, yes }: { action: PreparedAction; yes: boolean }) => (yes ? api.approvePrepared(action) : api.cancelPrepared(action.id)),
    onSettled: () => { void qc.invalidateQueries({ queryKey: queryKeys.prepared(jobId) }); void qc.invalidateQueries({ queryKey: queryKeys.job(jobId) }); },
  });
}

export function useBilling(enabled: boolean) {
  return useQuery({ queryKey: queryKeys.billing, queryFn: ({ signal }) => api.getBilling(signal), enabled });
}

/** The built-in test checkout: no card, no real money. With Stripe's test mode the person goes to Stripe's own page. */
export function useCheckout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (product: CheckoutSession["product"]) => {
      const checkout = await api.startCheckout(product);
      if (checkout.checkout_url) window.location.assign(checkout.checkout_url);
      else await api.finishCheckout(checkout.checkout_id);
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: queryKeys.billing }),
  });
}

export function useSchedules(enabled: boolean) {
  return useQuery({ queryKey: queryKeys.schedules, queryFn: ({ signal }) => api.listSchedules(signal), enabled });
}

export function useScheduleControl() {
  const qc = useQueryClient();
  const done = { onSuccess: () => void qc.invalidateQueries({ queryKey: queryKeys.schedules }) };
  return {
    add: useMutation({ mutationFn: ({ brief, cadence }: { brief: WorkBrief; cadence: ScheduledTask["cadence"] }) => api.addSchedule({ title: brief.ask.slice(0, 120), brief, cadence, tier: "vouch" }), ...done }),
    cancel: useMutation({ mutationFn: (id: string) => api.cancelSchedule(id), ...done }),
  };
}

export function useReminders(enabled: boolean) {
  const visible = useDocumentVisible();
  return useQuery({ queryKey: queryKeys.reminders, queryFn: ({ signal }) => api.listReminders(signal), enabled, refetchInterval: visible ? 5000 : false });
}

export function useReminderControl() {
  const qc = useQueryClient();
  const done = { onSuccess: () => void qc.invalidateQueries({ queryKey: queryKeys.reminders }) };
  return { add: useMutation({ mutationFn: api.addReminder, ...done }), remove: useMutation({ mutationFn: api.removeReminder, ...done }) };
}
