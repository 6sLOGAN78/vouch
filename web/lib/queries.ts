"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isApiError } from "@/lib/api";
import { isJobUnfinished } from "@/lib/format";
import type { AttackReport, Brief, ConnectedApp, Job, NewHostedAgent, WorkBrief } from "@/lib/types";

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
    queryFn: ({ signal }) => api.listAgents(signal),
    enabled,
  });
}

export function useAgent(id: string | null) {
  return useQuery({
    queryKey: queryKeys.agent(id ?? ""),
    queryFn: ({ signal }) => api.getAgent(id!, signal),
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

export function useSignInDemo() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.signInDemo(),
    onSuccess: (user) => {
      qc.setQueryData(queryKeys.me, user);
      void qc.invalidateQueries({ queryKey: queryKeys.jobs });
      void qc.invalidateQueries({ queryKey: queryKeys.notifications });
    },
  });
}

export function useSignOut() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.signOut(),
    onSuccess: () => {
      qc.setQueryData(queryKeys.me, null);
      qc.removeQueries({ queryKey: queryKeys.jobs });
      qc.removeQueries({ queryKey: queryKeys.notifications });
      qc.removeQueries({ queryKey: ["approvals"] });
    },
  });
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
    mutationFn: (brief: WorkBrief) => api.createWork(brief),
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
