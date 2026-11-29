"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Download, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { SeverityIcon, StatusPill } from "@/components/ui/badges";
import { Button, Kbd } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import { api, unwrap } from "@/lib/api/client";
import type { Finding, Severity } from "@/lib/api/types";
import { SEVERITY_ORDER, cn, isTyping, kmRange } from "@/lib/format";
import { qk, useFindings, useMe, useSummary, useUpdateFinding } from "@/lib/hooks";

import { AskPanel } from "./ask";
import { FindingDetail } from "./detail";
import { FactsPanel } from "./facts";
import { OverviewPanel } from "./overview";

type Tab = "overview" | "findings" | "facts" | "ask";
const TABS: Tab[] = ["overview", "findings", "facts", "ask"];
type StatusFilter = "todo" | "accepted" | "rejected" | "all";

export function ReviewWorkspace({ projectId }: { projectId: string }) {
  // deep links to a finding (?f=) open on the Findings tab; otherwise start with the overview
  const [tab, setTab] = useState<Tab>(() =>
    typeof window !== "undefined" && new URLSearchParams(window.location.search).get("f") ? "findings" : "overview");
  function openFinding(id: string) {
    const u = new URL(window.location.href);
    u.searchParams.set("f", id);
    window.history.replaceState(null, "", u);
    setTab("findings");
  }
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <SummaryBar projectId={projectId} tab={tab} setTab={setTab} />
      {tab === "overview" && <OverviewPanel projectId={projectId} onOpenFinding={openFinding} />}
      {tab === "findings" && <FindingsView projectId={projectId} />}
      {tab === "facts" && <FactsPanel projectId={projectId} />}
      {tab === "ask" && <AskPanel projectId={projectId} />}
    </div>
  );
}

// ---------------------------------------------------------------- summary + actions
function SummaryBar({ projectId, tab, setTab }: { projectId: string; tab: Tab; setTab: (t: Tab) => void }) {
  const summary = useSummary(projectId);
  const qc = useQueryClient();
  const toast = useToast();
  const me = useMe();
  const [rerunning, setRerunning] = useState(false);
  const s = summary.data;
  const sev = s?.by_severity ?? {};
  const decided = (s?.by_status.accepted ?? 0) + (s?.by_status.rejected ?? 0) + (s?.by_status.edited ?? 0);

  async function rerun() {
    setRerunning(true);
    try {
      const r = await unwrap(api.POST("/projects/{project_id}/checks", { params: { path: { project_id: projectId } } }));
      const res = r as { new: number; removed: number; stale: number };
      toast.show({ text: `Checks re-run: ${res.new} new, ${res.removed} resolved, ${res.stale} stale` });
      qc.invalidateQueries({ queryKey: qk.findings(projectId) });
      qc.invalidateQueries({ queryKey: qk.summary(projectId) });
    } catch (e) {
      toast.show({ text: (e as Error).message, tone: "error" });
    } finally {
      setRerunning(false);
    }
  }

  return (
    <div className="flex shrink-0 flex-wrap items-center gap-x-6 gap-y-2 border-b border-border bg-surface px-4 py-2">
      <div role="tablist" className="flex gap-1">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                  className={cn("rounded-md px-3 py-1.5 text-sm font-medium capitalize",
                    tab === t ? "bg-primary/10 text-primary" : "text-muted hover:text-text")}>
            {t}
          </button>
        ))}
      </div>
      <dl className="flex gap-5 text-sm">
        {(["critical", "major", "minor"] as Severity[]).map((k) => (
          <div key={k} className="flex items-center gap-1.5">
            <SeverityIcon severity={k} />
            <dt className="sr-only capitalize">{k}</dt>
            <dd className="font-mono tabular-nums">{sev[k] ?? 0}</dd>
          </div>
        ))}
        <div className="flex items-center gap-1.5 text-muted">
          <dt>Reviewed</dt>
          <dd className="font-mono tabular-nums text-text">{decided}/{s?.total ?? 0}</dd>
        </div>
        <div className="flex items-center gap-1.5 text-muted">
          <dt>Open critical+major</dt>
          <dd className="font-mono tabular-nums text-text">{s?.open_blocking ?? 0}</dd>
        </div>
      </dl>
      <div className="ml-auto flex items-center gap-2">
        {me.data?.role !== "approver" && (
          <Button size="sm" onClick={rerun} disabled={rerunning}>
            <RefreshCw className={cn("size-3.5", rerunning && "animate-spin")} /> Re-run checks
          </Button>
        )}
        <ExportMenu projectId={projectId} />
      </div>
    </div>
  );
}

function ExportMenu({ projectId }: { projectId: string }) {
  const [open, setOpen] = useState(false);
  const [includeOpen, setIncludeOpen] = useState(false);
  const href = (fmt: string) => `/api/projects/${projectId}/export?fmt=${fmt}${includeOpen ? "&include_open=true" : ""}`;
  return (
    <div className="relative">
      <Button size="sm" variant="primary" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        <Download className="size-3.5" /> Comment matrix
      </Button>
      {open && (
        <div className="absolute right-0 z-20 mt-1 w-64 rounded-md border border-border bg-surface p-3 text-sm shadow-lg">
          <p className="mb-2 text-xs text-muted">Accepted and edited observations, plus manual ones.</p>
          <label className="mb-3 flex items-center gap-2 text-xs">
            <input type="checkbox" checked={includeOpen} onChange={(e) => setIncludeOpen(e.target.checked)} />
            Also include open findings (draft)
          </label>
          <div className="flex gap-2">
            <a className="flex-1 rounded-md border border-border px-2 py-1.5 text-center hover:bg-bg" href={href("xlsx")}
               onClick={() => setOpen(false)}>Excel</a>
            <a className="flex-1 rounded-md border border-border px-2 py-1.5 text-center hover:bg-bg" href={href("pdf")}
               onClick={() => setOpen(false)}>PDF</a>
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- findings: filters | list | detail
function FindingsView({ projectId }: { projectId: string }) {
  const findings = useFindings(projectId);
  const update = useUpdateFinding(projectId);
  const toast = useToast();
  const me = useMe();
  const canDecide = me.data?.role === "reviewer" || me.data?.role === "admin";
  const [severities, setSeverities] = useState<Set<Severity>>(new Set(["critical", "major", "minor"]));
  const [category, setCategory] = useState<string>("all");
  const [status, setStatus] = useState<StatusFilter>("todo");
  const [q, setQ] = useState("");
  // selection lives in the URL (?f=<id>) so a finding can be linked; the list renders only after data loads,
  // so reading window here cannot cause a hydration mismatch
  const [selected, setSelected] = useState<string | null>(() =>
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("f"));
  const searchRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const select = useCallback((id: string | null) => {
    setSelected(id);
    const u = new URL(window.location.href);
    if (id) u.searchParams.set("f", id);
    else u.searchParams.delete("f");
    window.history.replaceState(null, "", u);
  }, []);

  const all = useMemo(() => findings.data ?? [], [findings.data]);
  const categories = useMemo(() => {
    const m = new Map<string, number>();
    for (const f of all) if (f.severity !== "info") m.set(f.category, (m.get(f.category) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [all]);

  const visible = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return all
      .filter((f) => severities.has(f.severity))
      .filter((f) => category === "all" || f.category === category)
      .filter((f) =>
        status === "all" ? true
          : status === "todo" ? f.status === "open" || f.status === "edited"
          : status === "accepted" ? f.status === "accepted" || f.status === "edited"
          : f.status === "rejected" || f.status === "stale")
      .filter((f) => !needle || `${f.rule_id} ${f.title} ${f.message}`.toLowerCase().includes(needle))
      .sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity)
        || (a.chainage_from ?? 1e9) - (b.chainage_from ?? 1e9));
  }, [all, severities, category, status, q]);

  // effective selection: the chosen finding if it passes the filters, else the first visible one —
  // the detail pane never shows something the list doesn't
  const current = visible.find((f) => f.id === selected) ?? visible[0] ?? null;
  const currentId = current?.id ?? null;

  const decide = useCallback((f: Finding, next: "accepted" | "rejected" | "open", reason?: string) => {
    const prev = f.status;
    update.mutate({ id: f.id, patch: { status: next, reason } }, {
      onError: (e) => toast.show({ text: e.message, tone: "error" }),
    });
    if (next !== "open") {
      toast.show({
        text: `${f.rule_id ?? "Observation"} ${next}`,
        undo: () => update.mutate({ id: f.id, patch: { status: prev === "stale" ? "open" : (prev as "open"), reason: "undo" } }),
      });
      // move on to the next item in the list
      const i = visible.findIndex((x) => x.id === f.id);
      const nxt = visible[i + 1] ?? visible[i - 1];
      if (nxt && status === "todo") select(nxt.id);
    }
  }, [update, toast, visible, select, status]);

  // keyboard: j/k move, a accept, r reject, e edit comment, / search
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (isTyping(e.target)) {
        if (e.key === "Escape") (e.target as HTMLElement).blur();
        return;
      }
      const i = visible.findIndex((f) => f.id === currentId);
      if (e.key === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        const n = visible[Math.min(visible.length - 1, i + 1)];
        if (n) select(n.id);
      } else if (e.key === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        const n = visible[Math.max(0, i - 1)];
        if (n) select(n.id);
      } else if (e.key === "/") {
        e.preventDefault();
        searchRef.current?.focus();
      } else if (e.key === "a" && current && canDecide && current.severity !== "info") {
        decide(current, "accepted");
      } else if (e.key === "r" && current && canDecide) {
        e.preventDefault();
        document.getElementById("reject-reason")?.focus();
      } else if (e.key === "e" && current && canDecide) {
        e.preventDefault();
        document.getElementById("final-comment")?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, currentId, current, select, decide, canDecide]);

  useEffect(() => {
    listRef.current?.querySelector(`[data-id="${currentId}"]`)?.scrollIntoView({ block: "nearest" });
  }, [currentId]);

  if (findings.isPending) return <p className="p-8 text-sm text-muted">Loading findings…</p>;
  if (findings.isError) return <p role="alert" className="p-8 text-sm text-sev-critical">{findings.error.message}</p>;

  const notEvaluated = all.filter((f) => f.severity === "info").length;
  return (
    <div className="grid min-h-0 flex-1 grid-cols-[200px_minmax(300px,380px)_1fr]">
      {/* filters */}
      <aside className="min-h-0 overflow-y-auto border-r border-border bg-surface p-3 text-sm" aria-label="Filters">
        <FilterGroup title="Status">
          {([["todo", "To review"], ["accepted", "Accepted"], ["rejected", "Rejected / stale"], ["all", "All"]] as const).map(([k, label]) => (
            <FilterRadio key={k} name="status" checked={status === k} onChange={() => setStatus(k)}>{label}</FilterRadio>
          ))}
        </FilterGroup>
        <FilterGroup title="Severity">
          {(SEVERITY_ORDER as readonly Severity[]).map((s) => (
            <label key={s} className="flex cursor-pointer items-center gap-2 py-0.5 capitalize">
              <input type="checkbox" checked={severities.has(s)} onChange={() => {
                const n = new Set(severities);
                if (n.has(s)) n.delete(s); else n.add(s);
                setSeverities(n);
              }} />
              <SeverityIcon severity={s} />
              {s === "info" ? `Not evaluated (${notEvaluated})` : s}
            </label>
          ))}
        </FilterGroup>
        <FilterGroup title="Category">
          <FilterRadio name="cat" checked={category === "all"} onChange={() => setCategory("all")}>All</FilterRadio>
          {categories.map(([c, n]) => (
            <FilterRadio key={c} name="cat" checked={category === c} onChange={() => setCategory(c)}>
              <span className="capitalize">{c}</span> <span className="ml-auto font-mono text-xs text-muted">{n}</span>
            </FilterRadio>
          ))}
        </FilterGroup>
        <div className="mt-4 space-y-1 border-t border-border pt-3 text-xs text-muted">
          <p><Kbd>j</Kbd>/<Kbd>k</Kbd> next / previous</p>
          {canDecide && <p><Kbd>a</Kbd> accept · <Kbd>r</Kbd> reject · <Kbd>e</Kbd> edit</p>}
          <p><Kbd>/</Kbd> search</p>
        </div>
      </aside>

      {/* list */}
      <section className="flex min-h-0 flex-col border-r border-border" aria-label="Findings">
        <div className="relative border-b border-border p-2">
          <Search aria-hidden className="absolute left-4 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input ref={searchRef} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search rule, text…"
                 className="pl-8" aria-label="Search findings" />
        </div>
        <p className="border-b border-border px-3 py-1.5 text-xs text-muted">{visible.length} shown of {all.length - notEvaluated}</p>
        <ul ref={listRef} className="min-h-0 flex-1 overflow-y-auto" role="listbox" aria-label="Findings list">
          {visible.length === 0 && (
            <li className="p-6 text-center text-sm text-muted">
              {status === "todo" ? "Nothing left to review with these filters." : "No findings match these filters."}
            </li>
          )}
          {visible.map((f) => (
            <li key={f.id} data-id={f.id} role="option" aria-selected={f.id === currentId}
                onClick={() => select(f.id)}
                className={cn("cursor-pointer border-b border-border px-3 py-2.5",
                  f.id === currentId ? "bg-primary/10" : "hover:bg-bg")}>
              <div className="flex items-center gap-2">
                <SeverityIcon severity={f.severity} />
                <span className="font-mono text-xs text-muted">{f.rule_id ?? "manual"}</span>
                <span className="ml-auto"><StatusPill status={f.status} /></span>
              </div>
              <p className="mt-1 line-clamp-2 text-sm">{f.message}</p>
              <p className="mt-1 flex gap-3 font-mono text-[11px] text-muted">
                {f.chainage_from !== null && <span>{kmRange(f.chainage_from, f.chainage_to)}</span>}
                <span>{f.evidence.length} evidence</span>
                {f.origin === "llm" && <span className="text-primary">LLM</span>}
              </p>
            </li>
          ))}
        </ul>
      </section>

      {/* detail */}
      <section className="flex min-h-0 flex-col overflow-hidden" aria-label="Finding detail">
        {current ? (
          <FindingDetail key={current.id} projectId={projectId} finding={current} canDecide={canDecide} onDecide={decide} />
        ) : (
          <p className="p-8 text-sm text-muted">Select a finding.</p>
        )}
      </section>
    </div>
  );
}

function FilterGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="mb-4">
      <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{title}</legend>
      {children}
    </fieldset>
  );
}

function FilterRadio({ name, checked, onChange, children }: {
  name: string; checked: boolean; onChange: () => void; children: React.ReactNode;
}) {
  return (
    <label className={cn("flex cursor-pointer items-center gap-2 rounded px-1 py-0.5", checked && "text-primary")}>
      <input type="radio" name={name} checked={checked} onChange={onChange} className="sr-only" />
      <span aria-hidden className={cn("size-1.5 rounded-full", checked ? "bg-primary" : "bg-border")} />
      {children}
    </label>
  );
}
