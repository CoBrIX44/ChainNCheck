"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FolderPlus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { ErrorText, Input, Label, Select } from "@/components/ui/field";
import { api, unwrap } from "@/lib/api/client";
import { qk, useMe, useProjects } from "@/lib/hooks";

const STATUS_LABEL: Record<string, string> = {
  draft: "No documents",
  uploaded: "Ready to process",
  queued: "Queued",
  processing: "Processing",
  extracted: "Extracted",
  reviewed: "In review",
  failed: "Failed",
};

export function ProjectsPage() {
  return (
    <AppShell crumb="Projects">
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">
        <ProjectList />
      </main>
    </AppShell>
  );
}

function ProjectList() {
  const projects = useProjects();
  const me = useMe();
  const [creating, setCreating] = useState(false);
  const canCreate = me.data && me.data.role !== "approver";

  return (
    <>
      <div className="mb-6 flex items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">DPR reviews</h1>
          <p className="text-sm text-muted">Each project holds one DPR package: report volumes, drawings and BOQ.</p>
        </div>
        {canCreate && !creating && (
          <Button variant="primary" onClick={() => setCreating(true)}>
            <FolderPlus className="size-4" /> New project
          </Button>
        )}
      </div>
      {creating && <CreateProject onCancel={() => setCreating(false)} />}
      {projects.isPending ? (
        <p className="text-sm text-muted">Loading projects…</p>
      ) : projects.isError ? (
        <p role="alert" className="text-sm text-sev-critical">{projects.error.message}</p>
      ) : projects.data.length === 0 ? (
        !creating && (
          <div className="rounded-md border border-dashed border-border p-10 text-center text-sm text-muted">
            No projects yet. {canCreate ? "Create one and upload a DPR to start the review." : "Ask a reviewer to add you to a project."}
          </div>
        )
      ) : (
        <table className="w-full overflow-hidden rounded-md border border-border bg-surface text-sm">
          <thead className="bg-bg text-left text-xs text-muted">
            <tr>
              <th className="px-4 py-2 font-medium">Project</th>
              <th className="px-4 py-2 font-medium">NH</th>
              <th className="px-4 py-2 font-medium">Stage</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium">Created</th>
            </tr>
          </thead>
          <tbody>
            {projects.data.map((p) => (
              <tr key={p.id} className="border-t border-border hover:bg-bg">
                <td className="px-4 py-2.5">
                  <Link href={`/projects/${p.id}`} className="font-medium text-primary hover:underline">
                    {p.name}
                  </Link>
                </td>
                <td className="px-4 py-2.5 font-mono text-xs">{p.nh_number ?? "—"}</td>
                <td className="px-4 py-2.5 capitalize">{p.stage}</td>
                <td className="px-4 py-2.5">{STATUS_LABEL[p.status] ?? p.status}</td>
                <td className="px-4 py-2.5 text-muted">{new Date(p.created_at).toLocaleDateString("en-IN")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function CreateProject({ onCancel }: { onCancel: () => void }) {
  const qc = useQueryClient();
  const router = useRouter();
  const create = useMutation({
    mutationFn: (body: { name: string; nh_number: string | null; stage: "feasibility" | "dpr" | "revision" }) =>
      unwrap(api.POST("/projects", { body: { ...body, states: [] } })),
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: qk.projects });
      router.push(`/projects/${p.id}`);
    },
  });
  return (
    <form
      className="mb-6 grid grid-cols-1 gap-4 rounded-md border border-border bg-surface p-5 sm:grid-cols-[2fr_1fr_1fr]"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        create.mutate({
          name: String(f.get("name")),
          nh_number: String(f.get("nh") || "") || null,
          stage: String(f.get("stage")) as "dpr",
        });
      }}
    >
      <div>
        <Label htmlFor="pname">Project name</Label>
        <Input id="pname" name="name" required placeholder="Four-laning of … section of NH-…" autoFocus />
      </div>
      <div>
        <Label htmlFor="nh">NH number</Label>
        <Input id="nh" name="nh" placeholder="NH-1099" />
      </div>
      <div>
        <Label htmlFor="stage">Stage</Label>
        <Select id="stage" name="stage" defaultValue="dpr">
          <option value="feasibility">Feasibility</option>
          <option value="dpr">DPR</option>
          <option value="revision">Revision</option>
        </Select>
      </div>
      <div className="flex gap-2 sm:col-span-3">
        <Button variant="primary" type="submit" disabled={create.isPending}>
          {create.isPending ? "Creating…" : "Create project"}
        </Button>
        <Button type="button" onClick={onCancel}>Cancel</Button>
      </div>
      <ErrorText>{create.error?.message}</ErrorText>
    </form>
  );
}
