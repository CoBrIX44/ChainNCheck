"use client";

import { useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, FileText, Play, RefreshCw, Upload } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { ErrorText } from "@/components/ui/field";
import { api, unwrap, uploadFiles } from "@/lib/api/client";
import type { DocumentInfo, ProjectStatus } from "@/lib/api/types";
import { cn } from "@/lib/format";
import { qk, useDocuments, useMe, useProject, useStatus } from "@/lib/hooks";

import { ReviewWorkspace } from "./review";

const BUSY = new Set(["queued", "processing"]);

export function ProjectWorkspace() {
  const { id } = useParams<{ id: string }>();
  const project = useProject(id);
  const [started, setStarted] = useState(false);
  const projectBusy = BUSY.has(project.data?.status ?? "");
  // poll while the pipeline runs (SSE is the primary channel; polling is the fallback)
  const status = useStatus(id, started || projectBusy);
  const [showSetup, setShowSetup] = useState(false);
  const s = status.data?.status ?? project.data?.status;
  const busy = !!s && BUSY.has(s);
  const reviewed = s === "reviewed" || s === "extracted";

  return (
    <AppShell
      crumb={
        <span className="flex items-center gap-2">
          <Link href="/" className="text-muted hover:text-text">Projects</Link>
          <span className="text-muted">/</span>
          <span className="truncate font-medium">{project.data?.name ?? "…"}</span>
          {project.data?.nh_number && <span className="font-mono text-xs text-muted">{project.data.nh_number}</span>}
        </span>
      }
      actions={reviewed && !busy && <Button size="sm" onClick={() => setShowSetup((v) => !v)}>
        <Upload className="size-3.5" /> {showSetup ? "Back to review" : "Documents"}
      </Button>}
    >
      {project.isError ? (
        <div role="alert" className="mx-auto max-w-lg p-10 text-center">
          <h1 className="text-lg font-semibold">
            {(project.error as { status?: number }).status === 404 ? "Project not found" : "Could not load the project"}
          </h1>
          <p className="mt-2 text-sm text-muted">
            {(project.error as { status?: number }).status === 404
              ? "It does not exist, or you are not a member of it. Ask the project owner to add you."
              : project.error.message}
          </p>
          <Link href="/" className="mt-4 inline-block text-sm font-medium text-primary hover:underline">Back to projects</Link>
        </div>
      ) : !s ? (
        <p className="p-8 text-sm text-muted">Loading project…</p>
      ) : busy ? (
        <PipelineProgress projectId={id} status={status.data} />
      ) : reviewed && !showSetup ? (
        <ReviewWorkspace projectId={id} />
      ) : (
        <Setup projectId={id} status={s} onStarted={() => { setShowSetup(false); setStarted(true); }} />
      )}
    </AppShell>
  );
}

// ---------------------------------------------------------------- setup: upload + start
function Setup({ projectId, status, onStarted }: { projectId: string; status: string; onStarted: () => void }) {
  const docs = useDocuments(projectId);
  const me = useMe();
  const qc = useQueryClient();
  const [pct, setPct] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const canWrite = me.data?.role !== "approver";

  async function upload(files: File[]) {
    const ok = files.filter((f) => /\.(pdf|xlsx|xlsm)$/i.test(f.name));
    if (ok.length !== files.length) setError("Only PDF and Excel (.xlsx) files are accepted; others were skipped.");
    else setError(null);
    if (!ok.length) return;
    setPct(0);
    try {
      await uploadFiles(projectId, ok, setPct);
      qc.invalidateQueries({ queryKey: qk.documents(projectId) });
      qc.invalidateQueries({ queryKey: qk.status(projectId) });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPct(null);
    }
  }

  async function start() {
    setError(null);
    try {
      await unwrap(api.POST("/projects/{project_id}/process", { params: { path: { project_id: projectId } } }));
      qc.setQueryData(qk.status(projectId), { status: "queued", progress: { stage: "queued" } });
      onStarted();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const list = docs.data ?? [];
  return (
    <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-8">
      {status === "failed" && (
        <div role="alert" className="mb-4 rounded-md border border-sev-critical/40 bg-sev-critical/10 p-3 text-sm">
          Processing failed for every document. Check the errors below (damaged or password-protected PDFs are
          common causes), replace the files and start again.
        </div>
      )}
      <h1 className="text-xl font-semibold tracking-tight">DPR package</h1>
      <p className="mb-6 text-sm text-muted">
        Upload the report volumes, drawings (PDF, digital or scanned) and the BOQ / estimate workbook (.xlsx).
      </p>
      {canWrite && (
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); upload(Array.from(e.dataTransfer.files)); }}
          className={cn(
            "flex flex-col items-center justify-center gap-3 rounded-md border-2 border-dashed px-6 py-10 text-center",
            drag ? "border-primary bg-primary/5" : "border-border bg-surface",
          )}
        >
          <Upload aria-hidden className="size-6 text-muted" />
          <p className="text-sm">Drop files here, or</p>
          <Button onClick={() => input.current?.click()} disabled={pct !== null}>Choose files</Button>
          <input ref={input} type="file" multiple accept=".pdf,.xlsx,.xlsm" className="sr-only" aria-label="Choose DPR files"
                 onChange={(e) => { upload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
          {pct !== null && (
            <div className="w-64" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-1.5 overflow-hidden rounded bg-border">
                <div className="h-full bg-primary transition-all" style={{ width: `${pct}%` }} />
              </div>
              <p className="mt-1 text-xs text-muted">Uploading… {pct}%</p>
            </div>
          )}
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <DocumentTable docs={list} />
      <div className="mt-6 flex items-center gap-3">
        {canWrite && (
          <Button variant="primary" onClick={start} disabled={!list.length || pct !== null}>
            {status === "reviewed" ? <RefreshCw className="size-4" /> : <Play className="size-4" />}
            {status === "reviewed" ? "Re-process package" : "Start review"}
          </Button>
        )}
        <span className="text-xs text-muted">
          {list.length ? `${list.length} file(s)` : "No files yet"} · parsing, OCR, extraction and 46 checks run on
          the server.
        </span>
      </div>
    </main>
  );
}

function DocumentTable({ docs }: { docs: DocumentInfo[] }) {
  if (!docs.length) return null;
  return (
    <table className="mt-6 w-full rounded-md border border-border bg-surface text-sm">
      <thead className="bg-bg text-left text-xs text-muted">
        <tr>
          <th className="px-4 py-2 font-medium">File</th>
          <th className="px-4 py-2 font-medium">Pages</th>
          <th className="px-4 py-2 font-medium">Status</th>
        </tr>
      </thead>
      <tbody>
        {docs.map((d) => (
          <tr key={d.id} className="border-t border-border">
            <td className="flex items-center gap-2 px-4 py-2">
              {d.kind === "xlsx" ? <FileSpreadsheet className="size-4 text-accent" /> : <FileText className="size-4 text-primary" />}
              {d.filename}
            </td>
            <td className="px-4 py-2 font-mono text-xs">{d.page_count ?? "—"}</td>
            <td className="px-4 py-2">
              {d.status === "failed" ? (
                <span className="text-sev-critical" title={d.error ?? ""}>Failed: {d.error}</span>
              ) : (
                <span className="capitalize text-muted">{d.status}</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- live pipeline progress
type Progress = {
  stage?: string;
  docs?: Record<string, { stage: string | null; done: number; total: number }>;
  findings?: number;
};

function PipelineProgress({ projectId, status }: { projectId: string; status?: ProjectStatus }) {
  const qc = useQueryClient();

  useEffect(() => {
    // Server-sent events; if the stream fails (proxy buffering, network), the status query polls instead.
    const es = new EventSource(`/api/projects/${projectId}/events`, { withCredentials: true });
    const onMsg = (e: MessageEvent) => {
      // SSE pushes into the same query cache the status poll fills, so either channel drives the view
      qc.setQueryData(qk.status(projectId), JSON.parse(e.data) as ProjectStatus);
    };
    es.addEventListener("progress", onMsg);
    es.addEventListener("end", (e) => {
      onMsg(e as MessageEvent);
      es.close();
      qc.invalidateQueries({ queryKey: qk.documents(projectId) });
      qc.invalidateQueries({ queryKey: qk.project(projectId) });
    });
    es.onerror = () => es.close();
    return () => es.close();
  }, [projectId, qc]);

  const p = (status?.progress ?? {}) as Progress;
  const stages = ["queued", "parsing", "building model", "running checks", "done"];
  const idx = Math.max(0, stages.indexOf(p.stage ?? "queued"));
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-6 py-10">
      <h1 className="text-xl font-semibold tracking-tight">Reviewing the package…</h1>
      <p className="mb-6 text-sm text-muted">Parsing and OCR, section classification, fact extraction, then the rule checks.</p>
      <ol className="mb-8 flex gap-2" aria-label="Pipeline stages">
        {stages.slice(1).map((st, i) => (
          <li key={st} className={cn("flex-1 rounded-md border px-3 py-2 text-xs capitalize",
            i + 1 < idx ? "border-accent text-accent" : i + 1 === idx ? "border-primary text-primary" : "border-border text-muted")}>
            {st}
          </li>
        ))}
      </ol>
      <ul className="space-y-3">
        {Object.entries(p.docs ?? {}).map(([name, d]) => {
          const pct = d.total ? Math.round((d.done / d.total) * 100) : d.stage === "done" ? 100 : 0;
          return (
            <li key={name} className="rounded-md border border-border bg-surface p-3">
              <div className="mb-1 flex justify-between text-sm">
                <span>{name}</span>
                <span className={cn("text-xs", d.stage === "failed" ? "text-sev-critical" : "text-muted")}>
                  {d.stage}{d.total > 1 ? ` · ${d.done}/${d.total} pages` : ""}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded bg-border">
                <div className={cn("h-full transition-all", d.stage === "failed" ? "bg-sev-critical" : "bg-primary")}
                     style={{ width: `${pct}%` }} />
              </div>
            </li>
          );
        })}
      </ul>
    </main>
  );
}
