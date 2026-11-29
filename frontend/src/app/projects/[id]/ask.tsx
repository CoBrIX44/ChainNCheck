"use client";

import { useMutation } from "@tanstack/react-query";
import { MessageSquareText, Search } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorText, Input } from "@/components/ui/field";
import { api, unwrap } from "@/lib/api/client";
import type { AskResult, Evidence } from "@/lib/api/types";
import { cn } from "@/lib/format";

import { EvidenceViewer } from "./evidence";

const EXAMPLES = [
  "What is the design traffic in msa?",
  "What is the total project cost?",
  "How many minor bridges are proposed?",
  "What is the status of forest clearance?",
  "What design speed is adopted in rolling terrain?",
];

export function AskPanel({ projectId }: { projectId: string }) {
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Evidence | null>(null);
  const asking = useMutation({
    mutationFn: (question: string) =>
      unwrap(api.POST("/projects/{project_id}/ask", { params: { path: { project_id: projectId } }, body: { question } })),
    onSuccess: (r) => setSelected(firstEvidence(r)),
  });
  const r = asking.data;

  function submit(question: string) {
    const t = question.trim();
    if (t.length < 3) return;
    setQ(t);
    asking.mutate(t);
  }

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[minmax(420px,1fr)_minmax(420px,48%)]">
      <section className="flex min-h-0 flex-col border-r border-border" aria-label="Ask the DPR">
        <form className="flex gap-2 border-b border-border bg-surface p-3" onSubmit={(e) => { e.preventDefault(); submit(q); }}>
          <div className="relative flex-1">
            <Search aria-hidden className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about this DPR…" className="pl-9"
                   aria-label="Question about the DPR" autoFocus />
          </div>
          <Button variant="primary" type="submit" disabled={asking.isPending || q.trim().length < 3}>
            {asking.isPending ? "Searching…" : "Ask"}
          </Button>
        </form>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          <ErrorText>{asking.error?.message}</ErrorText>
          {!r && !asking.isPending && (
            <div className="text-sm text-muted">
              <p className="mb-2">Answers come only from this DPR, always with the page they were found on. Try:</p>
              <ul className="space-y-1">
                {EXAMPLES.map((e) => (
                  <li key={e}>
                    <button className="text-left text-primary hover:underline" onClick={() => submit(e)}>{e}</button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r && <Results r={r} selected={selected} onSelect={setSelected} />}
        </div>
      </section>
      <section className="flex min-h-0 flex-col" aria-label="Source">
        {selected ? (
          <EvidenceViewer projectId={projectId} evidence={[selected]} active={0} />
        ) : (
          <p className="p-6 text-sm text-muted">Select a passage or fact to see its source page.</p>
        )}
      </section>
    </div>
  );
}

function passageEvidence(p: AskResult["passages"][number] | AskResult["citations"][number]): Evidence {
  return { document_id: p.document_id, filename: p.doc, page_no: p.page, sheet: null, cell: null, bbox: null,
           quote: "quote" in p ? p.quote : null, role: "reference", fact_id: null };
}

function factEvidence(f: AskResult["facts"][number]): Evidence {
  return { document_id: f.document_id, filename: f.filename, page_no: f.page_no, sheet: f.sheet, cell: f.cell,
           bbox: f.bbox, quote: f.quote, role: "reported", fact_id: null };
}

function firstEvidence(r: AskResult): Evidence | null {
  if (r.citations[0]) return passageEvidence(r.citations[0]);
  if (r.facts[0]) return factEvidence(r.facts[0]);
  if (r.passages[0]) return passageEvidence(r.passages[0]);
  return null;
}

function same(a: Evidence | null, b: Evidence) {
  return !!a && a.document_id === b.document_id && a.page_no === b.page_no && a.cell === b.cell && a.bbox === b.bbox;
}

function Results({ r, selected, onSelect }: { r: AskResult; selected: Evidence | null; onSelect: (e: Evidence) => void }) {
  return (
    <div className="space-y-5">
      {r.mode === "llm" && r.answer ? (
        <div className="rounded-md border border-primary/40 bg-primary/5 p-3">
          <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-primary">
            <MessageSquareText className="size-3.5" /> Answer (LLM, verified citations)
          </p>
          <p className="text-sm leading-relaxed">{r.answer}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {r.citations.map((c, i) => (
              <button key={i} onClick={() => onSelect(passageEvidence(c))}
                      className="rounded border border-border bg-surface px-2 py-0.5 font-mono text-[11px] hover:border-primary">
                {c.doc} p.{c.page}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="rounded-md border border-border bg-bg p-3 text-xs text-muted">
          {r.insufficient
            ? "The relevant pages do not answer this question."
            : r.llm
              ? "No answer could be verified against the pages, so the most relevant passages and facts are shown instead."
              : "No LLM is configured: showing the most relevant passages and extracted facts. Every item links to its page."}
        </p>
      )}

      {r.facts.length > 0 && (
        <div>
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Extracted facts</h3>
          <ul className="divide-y divide-border rounded-md border border-border">
            {r.facts.map((f, i) => {
              const ev = factEvidence(f);
              return (
                <li key={i}>
                  <button onClick={() => onSelect(ev)} className={cn("grid w-full grid-cols-[1fr_auto] gap-3 px-3 py-2 text-left text-sm hover:bg-bg",
                    same(selected, ev) && "bg-primary/10")}>
                    <span className="font-mono text-xs">{f.key}{f.entity && <span className="text-primary"> · {f.entity}</span>}
                      <span className="block font-sans text-[11px] text-muted">{f.where}</span>
                    </span>
                    <span className="font-mono">{String(f.value)}{f.unit && <span className="ml-1 text-xs text-muted">{f.unit}</span>}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div>
        <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Relevant passages</h3>
        {r.passages.length === 0 ? <p className="text-sm text-muted">Nothing in the DPR matches this question.</p> : (
          <ul className="space-y-2">
            {r.passages.map((p, i) => {
              const ev = passageEvidence(p);
              return (
                <li key={i}>
                  <button onClick={() => onSelect(ev)} className={cn("w-full rounded-md border border-border p-2.5 text-left hover:border-primary",
                    same(selected, ev) && "border-primary bg-primary/5")}>
                    <span className="flex justify-between text-[11px] text-muted">
                      <span className="font-mono">{p.doc} · p.{p.page}{p.section && ` · ${p.section.replaceAll("_", " ")}`}</span>
                      <span>score {p.score}</span>
                    </span>
                    <span className="mt-1 line-clamp-3 block text-sm">{p.snippet}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
