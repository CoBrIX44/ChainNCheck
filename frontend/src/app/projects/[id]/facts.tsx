"use client";

import { Pencil } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import type { Evidence, Fact } from "@/lib/api/types";
import { cn, kmRange, where } from "@/lib/format";
import { useEditFact, useFacts, useMe } from "@/lib/hooks";

import { EvidenceViewer } from "./evidence";

const GROUPS: [string, string][] = [
  ["project.", "Project"], ["design.", "Design standards"], ["segment.", "Homogeneous sections"],
  ["curve.", "Horizontal curves"], ["grade.", "Gradients"], ["structure.", "Structures list"],
  ["gad.", "GAD drawings"], ["pp_sheet.", "Plan & profile sheets"], ["tcs.", "Cross sections"],
  ["traffic.", "Traffic"], ["station.", "Count stations"], ["pavement.", "Pavement design"],
  ["soil_sample.", "Soil samples"], ["cost.", "Cost"], ["boq_item.", "BOQ items"], ["boq.", "BOQ totals"],
  ["clearance.", "Clearances"], ["land.", "Land acquisition"], ["mention.", "Mentions"],
];

const LOW = 0.7;

export function FactsPanel({ projectId }: { projectId: string }) {
  const [group, setGroup] = useState("project.");
  const [q, setQ] = useState("");
  const [onlyIssues, setOnlyIssues] = useState(false);
  const [canonical, setCanonical] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const facts = useFacts(projectId, { key: group });
  const me = useMe();
  const canEdit = me.data?.role === "reviewer" || me.data?.role === "admin";

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (facts.data ?? [])
      .filter((f) => !canonical || f.is_canonical)
      .filter((f) => !onlyIssues || f.flags.length > 0 || f.confidence < LOW || f.edited_value !== null)
      .filter((f) => !needle || `${f.key} ${f.entity ?? ""} ${f.value} ${f.label ?? ""}`.toLowerCase().includes(needle));
  }, [facts.data, q, onlyIssues, canonical]);
  const current = rows.find((f) => f.id === selected) ?? null;

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[minmax(560px,1fr)_minmax(380px,45%)]">
      <section className="flex min-h-0 flex-col border-r border-border" aria-label="Extracted facts">
        <div className="flex flex-wrap items-center gap-2 border-b border-border bg-surface p-2">
          <Select value={group} onChange={(e) => { setGroup(e.target.value); setSelected(null); }} className="w-52"
                  aria-label="Fact group">
            {GROUPS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </Select>
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter…" className="w-48" aria-label="Filter facts" />
          <label className="flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} />
            Needs attention
          </label>
          <label className="flex items-center gap-1.5 text-xs" title="Show only the value chosen for each fact; untick to see every source">
            <input type="checkbox" checked={canonical} onChange={(e) => setCanonical(e.target.checked)} />
            Main value only
          </label>
          <span className="ml-auto text-xs text-muted">{rows.length} facts</span>
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          {facts.isPending ? <p className="p-6 text-sm text-muted">Loading…</p> : (
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-bg text-left text-xs text-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">Fact</th>
                  <th className="px-3 py-2 font-medium">Value</th>
                  <th className="px-3 py-2 font-medium">Source</th>
                  <th className="px-3 py-2 font-medium">Conf.</th>
                  <th className="px-3 py-2"><span className="sr-only">Edit</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr><td colSpan={5} className="p-6 text-center text-muted">
                    {onlyIssues ? "No facts in this group need attention." : "No facts were extracted for this group."}
                  </td></tr>
                )}
                {rows.map((f) => (
                  <FactRow key={f.id} fact={f} projectId={projectId} selected={f.id === selected}
                           onSelect={() => setSelected(f.id)} canEdit={canEdit} />
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
      <section className="flex min-h-0 flex-col" aria-label="Fact source">
        {current ? (
          <EvidenceViewer projectId={projectId} evidence={[toEvidence(current)]} active={0} />
        ) : (
          <p className="p-6 text-sm text-muted">Select a fact to see where it was read.</p>
        )}
      </section>
    </div>
  );
}

function toEvidence(f: Fact): Evidence {
  return {
    document_id: f.document_id, filename: f.filename, page_no: f.page_no, sheet: f.sheet, cell: f.cell,
    bbox: f.bbox, quote: f.quote, role: "reported", fact_id: f.id,
  };
}

function FactRow({ fact: f, projectId, selected, onSelect, canEdit }: {
  fact: Fact; projectId: string; selected: boolean; onSelect: () => void; canEdit: boolean;
}) {
  const edit = useEditFact(projectId);
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(String(f.edited_value ?? f.value ?? ""));
  const shown = f.edited_value ?? f.value;
  const issue = f.flags.length > 0 || f.confidence < LOW;

  function save() {
    const v = typeof f.value === "number" ? Number(value) : value;
    if (typeof f.value === "number" && Number.isNaN(v)) return toast.show({ text: "Enter a number", tone: "error" });
    edit.mutate({ fact: f, value: v, reason: "reviewer correction" }, {
      onSuccess: () => { setEditing(false); toast.show({ text: "Fact corrected — checks re-run" }); },
      onError: (e) => toast.show({ text: e.message, tone: "error" }),
    });
  }

  return (
    <tr onClick={onSelect} className={cn("cursor-pointer border-t border-border align-top", selected ? "bg-primary/10" : "hover:bg-bg")}>
      <td className="px-3 py-2">
        <div className="font-mono text-xs">{f.key.split(".").slice(1).join(".")}{f.entity && <span className="text-primary"> · {f.entity}</span>}</div>
        {f.label && <div className="text-xs text-muted">{f.label}</div>}
        {f.chainage_from !== null && <div className="font-mono text-[11px] text-muted">{kmRange(f.chainage_from, f.chainage_to)}</div>}
      </td>
      <td className="px-3 py-2" onClick={(e) => editing && e.stopPropagation()}>
        {editing ? (
          <form className="flex gap-1" onSubmit={(e) => { e.preventDefault(); save(); }}>
            <Input value={value} onChange={(e) => setValue(e.target.value)} className="h-7 w-32 font-mono text-xs" autoFocus
                   aria-label={`New value for ${f.key}`} />
            <Button size="sm" variant="primary" type="submit" disabled={edit.isPending}>Save</Button>
            <Button size="sm" type="button" onClick={() => setEditing(false)}>Cancel</Button>
          </form>
        ) : (
          <div>
            <span className={cn("font-mono", f.edited_value !== null && "text-primary")}>{String(shown)}</span>
            {f.unit && <span className="ml-1 text-xs text-muted">{f.unit}</span>}
            {f.edited_value !== null && <div className="text-[11px] text-muted line-through">{String(f.value)}</div>}
          </div>
        )}
      </td>
      <td className="px-3 py-2 text-xs text-muted">{where(f)}</td>
      <td className="px-3 py-2">
        <span className={cn("font-mono text-xs", issue ? "text-sev-major" : "text-muted")}
              title={f.flags.join(", ") || `${f.extractor}`}>
          {Math.round(f.confidence * 100)}%{f.flags.length > 0 && " ⚑"}
        </span>
      </td>
      <td className="px-2 py-2">
        {canEdit && !editing && (
          <Button size="sm" variant="ghost" aria-label={`Correct ${f.key}`}
                  onClick={(e) => { e.stopPropagation(); setEditing(true); }}>
            <Pencil className="size-3.5" />
          </Button>
        )}
      </td>
    </tr>
  );
}
