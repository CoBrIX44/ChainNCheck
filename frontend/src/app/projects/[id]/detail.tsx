"use client";

import { Check, RotateCcw, ShieldAlert, X } from "lucide-react";
import { useState } from "react";

import { SeverityBadge, StatusPill } from "@/components/ui/badges";
import { Button, Kbd } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import type { Finding } from "@/lib/api/types";
import { cn, kmRange, where } from "@/lib/format";
import { useUpdateFinding } from "@/lib/hooks";

import { EvidenceViewer } from "./evidence";

const ROLE_LABEL: Record<string, string> = {
  reported: "Reported",
  conflicting: "Conflicting",
  reference: "Reference",
  context: "Context",
};

export function FindingDetail({ projectId, finding: f, canDecide, onDecide }: {
  projectId: string;
  finding: Finding;
  canDecide: boolean;
  onDecide: (f: Finding, next: "accepted" | "rejected" | "open", reason?: string) => void;
}) {
  const update = useUpdateFinding(projectId);
  const toast = useToast();
  const [comment, setComment] = useState(f.final_comment ?? f.suggested_comment ?? "");
  const [reason, setReason] = useState("");
  const [active, setActive] = useState(0);
  const dirty = comment !== (f.final_comment ?? f.suggested_comment ?? "");
  const info = f.severity === "info";
  const computed = Object.entries(f.computed ?? {});

  function saveComment() {
    update.mutate({ id: f.id, patch: { final_comment: comment } }, {
      onSuccess: () => toast.show({ text: "Comment saved" }),
      onError: (e) => toast.show({ text: e.message, tone: "error" }),
    });
  }

  return (
    <article className="flex min-h-0 flex-1 flex-col">
      {/* header + actions keep a bounded height; the evidence viewer below gets the rest */}
      <div className="max-h-[50%] shrink-0 overflow-y-auto">
      <header className="border-b border-border bg-surface px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge severity={f.severity} />
          <span className="font-mono text-xs text-muted">{f.rule_id ?? "manual"}</span>
          <StatusPill status={f.status} />
          {f.origin === "llm" && <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[11px] text-primary">LLM · cited</span>}
          {f.verify && (
            <span className="flex items-center gap-1 text-[11px] text-sev-minor" title="Threshold is a default to verify against the licensed code edition">
              <ShieldAlert className="size-3.5" /> threshold to verify
            </span>
          )}
          {f.chainage_from !== null && (
            <span className="ml-auto font-mono text-xs">{kmRange(f.chainage_from, f.chainage_to)}</span>
          )}
        </div>
        <h2 className="mt-2 text-base font-semibold">{f.title}</h2>
        <p className="mt-1 text-sm leading-relaxed">{f.message}</p>
        {f.reference && <p className="mt-1 text-xs text-muted">Reference: {f.reference}</p>}
        {computed.length > 0 && (
          <dl className="mt-3 grid w-fit grid-cols-[auto_auto] gap-x-6 gap-y-0.5 rounded-md border border-border px-3 py-2 font-mono text-xs">
            {computed.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted">{k.replaceAll("_", " ")}</dt>
                <dd className="tabular-nums">{String(v)}</dd>
              </div>
            ))}
          </dl>
        )}
      </header>

      {!info && (
        <section className="border-b border-border px-5 py-4" aria-label="Reviewer comment">
          <label htmlFor="final-comment" className="mb-1 flex items-center gap-2 text-xs font-medium text-muted">
            Comment to consultant {canDecide && <Kbd>e</Kbd>}
          </label>
          <Textarea id="final-comment" rows={3} value={comment} onChange={(e) => setComment(e.target.value)}
                    readOnly={!canDecide} />
          {canDecide && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {f.status !== "accepted" && (
                <Button variant="accept" onClick={() => {
                  if (dirty) update.mutate({ id: f.id, patch: { final_comment: comment } });
                  onDecide(f, "accepted");
                }}>
                  <Check className="size-4" /> Accept <Kbd>a</Kbd>
                </Button>
              )}
              {dirty && <Button onClick={saveComment} disabled={update.isPending}>Save comment</Button>}
              {f.status !== "open" && (
                <Button variant="ghost" onClick={() => onDecide(f, "open", "reopened")}>
                  <RotateCcw className="size-4" /> Reopen
                </Button>
              )}
              {f.status !== "rejected" && (
                <form className="ml-auto flex items-center gap-2" onSubmit={(e) => {
                  e.preventDefault();
                  if (!reason.trim()) return;
                  onDecide(f, "rejected", reason.trim());
                  setReason("");
                }}>
                  <Input id="reject-reason" value={reason} onChange={(e) => setReason(e.target.value)}
                         placeholder="Reason (e.g. not applicable)" className="h-9 w-56" aria-label="Reason for rejecting" />
                  <Button variant="danger" type="submit" disabled={!reason.trim()}>
                    <X className="size-4" /> Reject <Kbd>r</Kbd>
                  </Button>
                </form>
              )}
            </div>
          )}
        </section>
      )}

      </div>
      <section className="flex min-h-0 flex-1 flex-col" aria-label="Evidence">
        {f.evidence.length === 0 ? (
          <p className="p-5 text-sm text-muted">
            {info ? "Nothing to show: this check could not be evaluated with the extracted data." : "No evidence attached."}
          </p>
        ) : (
          <>
            <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-border px-3 pt-2">
              {f.evidence.map((e, i) => (
                <button key={i} role="tab" aria-selected={i === active} onClick={() => setActive(i)}
                        className={cn("whitespace-nowrap rounded-t-md border border-b-0 px-3 py-1.5 text-xs",
                          i === active ? "border-border bg-surface font-medium" : "border-transparent text-muted hover:text-text")}>
                  <span className="mr-1 text-muted">{ROLE_LABEL[e.role] ?? e.role}:</span>
                  {where(e)}
                </button>
              ))}
            </div>
            <EvidenceViewer projectId={projectId} evidence={f.evidence} active={active} />
          </>
        )}
      </section>
    </article>
  );
}
