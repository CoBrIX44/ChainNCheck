"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, RotateCcw, Save, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { SeverityBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import { ErrorText, Input, Label, Select } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import { api, unwrap } from "@/lib/api/client";
import type { DryRun, RuleInfo, Severity } from "@/lib/api/types";
import { cn, km } from "@/lib/format";
import { useMe, useProjects, useRules } from "@/lib/hooks";

export function RulesAdmin() {
  return (
    <AppShell crumb="Rules">
      <RulesView />
    </AppShell>
  );
}

function RulesView() {
  const rules = useRules();
  const me = useMe();
  const isAdmin = me.data?.role === "admin";
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const list = useMemo(() => {
    const n = q.trim().toLowerCase();
    return (rules.data ?? []).filter((r) => !n || `${r.id} ${r.title} ${r.category}`.toLowerCase().includes(n));
  }, [rules.data, q]);
  const current = list.find((r) => r.id === selected) ?? list[0] ?? null;

  if (rules.isPending) return <p className="p-8 text-sm text-muted">Loading rules…</p>;
  if (rules.isError) return <p role="alert" className="p-8 text-sm text-sev-critical">{rules.error.message}</p>;
  return (
    <div className="grid min-h-0 flex-1 grid-cols-[minmax(460px,1fr)_minmax(420px,44%)]">
      <section className="flex min-h-0 flex-col border-r border-border" aria-label="Rule catalogue">
        <div className="flex items-center gap-3 border-b border-border bg-surface p-3">
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter rules…" className="w-64" aria-label="Filter rules" />
          <span className="text-xs text-muted">
            {list.length} rules · {(rules.data ?? []).filter((r) => r.overridden).length} overridden
            {!isAdmin && " · read-only (admins can change rules)"}
          </span>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-bg text-left text-xs text-muted">
              <tr>
                <th className="px-3 py-2 font-medium">Rule</th>
                <th className="px-3 py-2 font-medium">Severity</th>
                <th className="px-3 py-2 font-medium">State</th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.id} onClick={() => setSelected(r.id)} aria-selected={r.id === current?.id}
                    className={cn("cursor-pointer border-t border-border", r.id === current?.id ? "bg-primary/10" : "hover:bg-bg")}>
                  <td className="px-3 py-2">
                    <span className="font-mono text-xs text-muted">{r.id}</span>
                    <span className="block">{r.title}</span>
                  </td>
                  <td className="px-3 py-2"><SeverityBadge severity={r.severity as Severity} /></td>
                  <td className="px-3 py-2 text-xs">
                    {!r.enabled ? <span className="text-muted line-through">disabled</span> : <span className="text-accent">on</span>}
                    {r.overridden && <span className="ml-2 rounded bg-primary/10 px-1.5 py-0.5 text-primary">override</span>}
                    {r.verify && <ShieldAlert aria-label="threshold to verify" className="ml-2 inline size-3.5 text-sev-minor" />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="min-h-0 overflow-y-auto" aria-label="Rule detail">
        {current ? <RuleDetail key={current.id + current.version} rule={current} isAdmin={isAdmin} /> : null}
      </section>
    </div>
  );
}

function RuleDetail({ rule: r, isAdmin }: { rule: RuleInfo; isAdmin: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const projects = useProjects();
  const [enabled, setEnabled] = useState(r.enabled);
  const [severity, setSeverity] = useState(r.severity);
  const [params, setParams] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(r.params).map(([k, v]) => [k, String(v)])));
  const [projectId, setProjectId] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const pid = projectId || projects.data?.find((p) => p.status === "reviewed")?.id || "";

  function proposal() {
    const changed: Record<string, number> = {};
    for (const [k, v] of Object.entries(params)) {
      const n = Number(v);
      if (Number.isNaN(n)) throw new Error(`${k} must be a number`);
      if (n !== r.default_params[k]) changed[k] = n;
    }
    return {
      enabled: enabled === r.default_enabled ? undefined : enabled,
      severity: severity === r.default_severity ? undefined : (severity as Severity),
      params: Object.keys(changed).length ? changed : undefined,
    };
  }

  const dry = useMutation({
    mutationFn: () => unwrap(api.POST("/rules/{rule_id}/dry-run", {
      params: { path: { rule_id: r.id } }, body: { project_id: pid, ...proposal() },
    })),
    onError: (e) => setError(e.message),
  });
  const save = useMutation({
    mutationFn: () => unwrap(api.PUT("/rules/{rule_id}/override", { params: { path: { rule_id: r.id } }, body: proposal() })),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["rules"] }); toast.show({ text: `${r.id} saved — applies on the next check run` }); },
    onError: (e) => setError(e.message),
  });
  const reset = useMutation({
    mutationFn: () => unwrap(api.DELETE("/rules/{rule_id}/override", { params: { path: { rule_id: r.id } } })),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["rules"] }); toast.show({ text: `${r.id} reset to defaults` }); },
  });

  return (
    <article className="space-y-5 p-5">
      <header>
        <p className="font-mono text-xs text-muted">{r.id} · {r.category} · check <code>{r.check}</code></p>
        <h2 className="mt-1 text-base font-semibold">{r.title}</h2>
        <p className="mt-1 text-xs text-muted">Reference: {r.reference || "—"}</p>
        {r.verify && (
          <p className="mt-2 flex items-center gap-1.5 text-xs text-sev-minor">
            <ShieldAlert className="size-3.5" /> Thresholds are defaults to verify against the licensed code edition.
          </p>
        )}
      </header>
      <dl className="space-y-2 text-sm">
        <div><dt className="text-xs text-muted">Finding message</dt><dd className="font-mono text-xs">{r.message}</dd></div>
        <div><dt className="text-xs text-muted">Suggested comment</dt><dd className="font-mono text-xs">{r.comment}</dd></div>
      </dl>

      <fieldset disabled={!isAdmin} className="space-y-3 rounded-md border border-border p-4">
        <legend className="px-1 text-xs font-semibold uppercase tracking-wide text-muted">Settings</legend>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          Enabled {r.default_enabled !== enabled && <span className="text-xs text-primary">(changed)</span>}
        </label>
        <div>
          <Label htmlFor="sev">Severity (default {r.default_severity})</Label>
          <Select id="sev" value={severity} onChange={(e) => setSeverity(e.target.value)} className="w-48">
            {["critical", "major", "minor", "info"].map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        </div>
        {Object.keys(r.default_params).length > 0 ? Object.entries(r.default_params).map(([k, def]) => (
          <div key={k}>
            <Label htmlFor={`p-${k}`}>{k.replaceAll("_", " ")} (default {String(def)})</Label>
            <Input id={`p-${k}`} value={params[k] ?? ""} onChange={(e) => setParams({ ...params, [k]: e.target.value })}
                   className="w-48 font-mono" inputMode="decimal" />
          </div>
        )) : (
          <p className="text-xs text-muted">This rule&apos;s thresholds come from the knowledge base (kb/*.yaml), not rule parameters.</p>
        )}
      </fieldset>

      {isAdmin && (
        <div className="space-y-3 rounded-md border border-border p-4">
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label htmlFor="dry-project">Dry run on project</Label>
              <Select id="dry-project" value={pid} onChange={(e) => setProjectId(e.target.value)} className="w-72">
                {(projects.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </div>
            <Button onClick={() => { setError(null); try { dry.mutate(); } catch (e) { setError((e as Error).message); } }}
                    disabled={!pid || dry.isPending}>
              <FlaskConical className="size-4" /> {dry.isPending ? "Running…" : "Dry run"}
            </Button>
            <Button variant="primary" onClick={() => { setError(null); try { save.mutate(); } catch (e) { setError((e as Error).message); } }}
                    disabled={save.isPending}>
              <Save className="size-4" /> Save
            </Button>
            {r.overridden && (
              <Button variant="ghost" onClick={() => reset.mutate()} disabled={reset.isPending}>
                <RotateCcw className="size-4" /> Reset to defaults
              </Button>
            )}
          </div>
          <ErrorText>{error}</ErrorText>
          {dry.data && <DryRunResult d={dry.data} />}
        </div>
      )}
    </article>
  );
}

function DryRunResult({ d }: { d: DryRun }) {
  const same = d.current.length - d.removed.length - d.changed.length;
  return (
    <div className="text-sm" aria-live="polite">
      <p className="mb-2">
        Current <b className="font-mono">{d.current.length}</b> → proposed <b className="font-mono">{d.proposed.length}</b> findings:{" "}
        <span className="text-sev-major">+{d.added.length} new</span>, <span className="text-accent">−{d.removed.length} gone</span>,{" "}
        {d.changed.length} changed, {Math.max(0, same)} unchanged. Nothing is saved by a dry run.
      </p>
      {([["New", d.added], ["Gone", d.removed], ["Changed", d.changed]] as const).map(([label, items]) =>
        items.length ? (
          <div key={label} className="mb-2">
            <p className="text-xs font-semibold text-muted">{label}</p>
            <ul className="space-y-1">
              {items.slice(0, 12).map((f, i) => (
                <li key={i} className="flex gap-2 text-xs">
                  <SeverityBadge severity={f.severity} compact />
                  <span>{f.chainage_from !== null && <span className="font-mono text-muted">{km(f.chainage_from)} </span>}{f.message}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null)}
    </div>
  );
}
