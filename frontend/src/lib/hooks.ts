"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api/client";
import type { Fact, Finding } from "./api/types";

export const qk = {
  me: ["me"] as const,
  projects: ["projects"] as const,
  project: (id: string) => ["project", id] as const,
  status: (id: string) => ["status", id] as const,
  documents: (id: string) => ["documents", id] as const,
  findings: (id: string) => ["findings", id] as const,
  summary: (id: string) => ["summary", id] as const,
  facts: (id: string, q: string) => ["facts", id, q] as const,
  page: (doc: string, n: number) => ["page", doc, n] as const,
};

export const useMe = () =>
  useQuery({ queryKey: qk.me, queryFn: () => unwrap(api.GET("/auth/me")), retry: false, staleTime: 60_000 });

export const useProjects = () => useQuery({ queryKey: qk.projects, queryFn: () => unwrap(api.GET("/projects")) });

export const useProject = (id: string) =>
  useQuery({
    queryKey: qk.project(id),
    queryFn: () => unwrap(api.GET("/projects/{project_id}", { params: { path: { project_id: id } } })),
  });

export const useStatus = (id: string, poll: boolean) =>
  useQuery({
    queryKey: qk.status(id),
    queryFn: () => unwrap(api.GET("/projects/{project_id}/status", { params: { path: { project_id: id } } })),
    refetchInterval: poll ? 1500 : false,
  });

export const useDocuments = (id: string) =>
  useQuery({
    queryKey: qk.documents(id),
    queryFn: () => unwrap(api.GET("/projects/{project_id}/documents", { params: { path: { project_id: id } } })),
  });

export const useFindings = (id: string, enabled = true) =>
  useQuery({
    queryKey: qk.findings(id),
    enabled,
    queryFn: () =>
      unwrap(
        api.GET("/projects/{project_id}/findings", {
          params: { path: { project_id: id }, query: { include_info: true } },
        }),
      ),
  });

export const useSummary = (id: string, enabled = true) =>
  useQuery({
    queryKey: qk.summary(id),
    enabled,
    queryFn: () =>
      unwrap(api.GET("/projects/{project_id}/findings/summary", { params: { path: { project_id: id } } })),
  });

export const usePage = (doc: string | null, n: number | null) =>
  useQuery({
    queryKey: qk.page(doc ?? "", n ?? 0),
    enabled: !!doc && !!n,
    staleTime: Infinity,
    queryFn: () =>
      unwrap(
        api.GET("/documents/{document_id}/pages/{page_no}", {
          params: { path: { document_id: doc!, page_no: n! } },
        }),
      ),
  });

export const useFacts = (id: string, query: { key?: string; flagged_only?: boolean }, enabled = true) =>
  useQuery({
    queryKey: qk.facts(id, JSON.stringify(query)),
    enabled,
    queryFn: () =>
      unwrap(
        api.GET("/projects/{project_id}/facts", {
          params: { path: { project_id: id }, query: { ...query, limit: 5000 } },
        }),
      ),
  });

type FindingPatch = { status?: "open" | "accepted" | "rejected"; final_comment?: string; reason?: string };

/** Optimistic finding update (accept / reject / edit comment). */
export function useUpdateFinding(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: FindingPatch }) =>
      unwrap(api.PATCH("/findings/{finding_id}", { params: { path: { finding_id: id } }, body: patch })),
    onMutate: async ({ id, patch }) => {
      await qc.cancelQueries({ queryKey: qk.findings(projectId) });
      const prev = qc.getQueryData<Finding[]>(qk.findings(projectId));
      qc.setQueryData<Finding[]>(qk.findings(projectId), (xs) =>
        xs?.map((f) =>
          f.id === id
            ? {
                ...f,
                status: patch.status ?? (patch.final_comment !== undefined && f.status === "open" ? "edited" : f.status),
                final_comment: patch.final_comment ?? f.final_comment,
              }
            : f,
        ),
      );
      return { prev };
    },
    onError: (_e, _v, ctx) => ctx?.prev && qc.setQueryData(qk.findings(projectId), ctx.prev),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: qk.findings(projectId) });
      qc.invalidateQueries({ queryKey: qk.summary(projectId) });
      qc.invalidateQueries({ queryKey: ["overview", projectId] });
    },
  });
}

/** Correct a fact; the server re-runs checks, so findings are refetched afterwards. */
export function useEditFact(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ fact, value, reason }: { fact: Fact; value: number | string; reason?: string }) =>
      unwrap(api.PATCH("/facts/{fact_id}", { params: { path: { fact_id: fact.id } }, body: { value, reason } })),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["facts", projectId] });
      qc.invalidateQueries({ queryKey: qk.findings(projectId) });
      qc.invalidateQueries({ queryKey: qk.summary(projectId) });
      qc.invalidateQueries({ queryKey: ["overview", projectId] });
    },
  });
}

export const useOverview = (id: string) =>
  useQuery({
    queryKey: ["overview", id],
    queryFn: () => unwrap(api.GET("/projects/{project_id}/overview", { params: { path: { project_id: id } } })),
  });

export const useRules = () => useQuery({ queryKey: ["rules"], queryFn: () => unwrap(api.GET("/rules")) });
