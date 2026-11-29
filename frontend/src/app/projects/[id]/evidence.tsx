"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { SquareDashedMousePointer, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorText, Input, Select, Textarea } from "@/components/ui/field";
import { useToast } from "@/components/ui/toast";
import { api, unwrap } from "@/lib/api/client";
import type { Evidence, SheetWindow } from "@/lib/api/types";
import { cn } from "@/lib/format";
import { qk, useMe, usePage } from "@/lib/hooks";

export function EvidenceViewer({ projectId, evidence, active }: {
  projectId: string;
  evidence: Evidence[];
  active: number;
}) {
  const e = evidence[active];
  if (!e) return null;
  if (e.sheet && e.document_id) return <SheetView docId={e.document_id} sheet={e.sheet} cell={e.cell} />;
  if (e.page_no && e.document_id) {
    // highlight every evidence box on this page; the active one strongest
    const boxes = evidence
      .map((x, i) => ({ x, i }))
      .filter(({ x }) => x.document_id === e.document_id && x.page_no === e.page_no && x.bbox)
      .map(({ x, i }) => ({ bbox: x.bbox as number[], active: i === active, quote: x.quote }));
    return <PageView projectId={projectId} docId={e.document_id} pageNo={e.page_no} boxes={boxes} quote={e.quote} />;
  }
  return (
    <p className="p-5 text-sm text-muted">
      Refers to {e.filename ?? "the submission"} as a whole (e.g. a required chapter or drawing that was not found).
    </p>
  );
}

// ---------------------------------------------------------------- PDF page with highlights
type Box = { bbox: number[]; active: boolean; quote: string | null };

function PageView({ projectId, docId, pageNo, boxes, quote }: {
  projectId: string; docId: string; pageNo: number; boxes: Box[]; quote: string | null;
}) {
  const page = usePage(docId, pageNo);
  const me = useMe();
  const [zoom, setZoom] = useState(1);
  const [marking, setMarking] = useState(false);
  const [draft, setDraft] = useState<number[] | null>(null); // [x0,y0,x1,y1] in % of page
  const activeRef = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const w = page.data?.width ?? 595;
  const h = page.data?.height ?? 842;
  const canMark = me.data?.role === "reviewer" || me.data?.role === "admin";

  // bring the active highlight into view by scrolling ONLY the page viewport (scrollIntoView would also
  // scroll the surrounding detail pane and hide the finding header and actions)
  useEffect(() => {
    const el = activeRef.current, box = scroller.current;
    if (!el || !box) return;
    const r = el.getBoundingClientRect(), b = box.getBoundingClientRect();
    const top = box.scrollTop + r.top - b.top - (box.clientHeight - r.height) / 2;
    const left = box.scrollLeft + r.left - b.left - (box.clientWidth - r.width) / 2;
    box.scrollTo({ top: Math.max(0, top), left: Math.max(0, left), behavior: "smooth" });
  }, [docId, pageNo, boxes, zoom, page.data]);

  function pct(ev: React.PointerEvent<HTMLDivElement>) {
    const r = ev.currentTarget.getBoundingClientRect();
    return { x: ((ev.clientX - r.left) / r.width) * 100, y: ((ev.clientY - r.top) / r.height) * 100 };
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center gap-2 border-b border-border bg-surface px-3 py-1.5 text-xs">
        <span className="text-muted">
          Page {pageNo}{page.data?.section && <> · <span className="capitalize">{page.data.section.replaceAll("_", " ")}</span></>}
          {page.data?.is_ocr && <> · OCR {Math.round((page.data.ocr_confidence ?? 0) * 100)}%</>}
        </span>
        {quote && <span className="truncate font-mono text-muted" title={quote}>“{quote}”</span>}
        <div className="ml-auto flex items-center gap-1">
          {canMark && (
            <Button size="sm" variant={marking ? "primary" : "ghost"} onClick={() => { setMarking((v) => !v); setDraft(null); }}
                    title="Draw a box on the page to add a manual observation">
              <SquareDashedMousePointer className="size-3.5" /> {marking ? "Drawing…" : "Add observation"}
            </Button>
          )}
          <Button size="sm" variant="ghost" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
            <ZoomOut className="size-3.5" />
          </Button>
          <span className="w-10 text-center font-mono">{Math.round(zoom * 100)}%</span>
          <Button size="sm" variant="ghost" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(3, z + 0.25))}>
            <ZoomIn className="size-3.5" />
          </Button>
        </div>
      </div>
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto bg-bg p-4">
        <div
          className={cn("relative mx-auto bg-white shadow-sm", marking && "cursor-crosshair")}
          style={{ width: `${zoom * 100}%`, maxWidth: zoom === 1 ? Math.max(720, (w / h) * 1000) : undefined, aspectRatio: `${w} / ${h}` }}
          onPointerDown={(ev) => {
            if (!marking) return;
            ev.currentTarget.setPointerCapture(ev.pointerId);
            drag.current = pct(ev);
            setDraft(null);
          }}
          onPointerMove={(ev) => {
            if (!marking || !drag.current) return;
            const p = pct(ev);
            const s = drag.current;
            setDraft([Math.min(s.x, p.x), Math.min(s.y, p.y), Math.max(s.x, p.x), Math.max(s.y, p.y)]);
          }}
          onPointerUp={() => { drag.current = null; }}
        >
          {/* page image rendered by the backend (works for digital and scanned PDFs alike) */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/api/documents/${docId}/pages/${pageNo}/image`} alt={`Page ${pageNo}`} draggable={false}
               className="absolute inset-0 size-full select-none" />
          {boxes.map((b, i) => (
            <div key={i} ref={b.active ? activeRef : undefined} title={b.quote ?? undefined}
                 className={cn("pointer-events-none absolute rounded-sm border-2",
                   b.active ? "border-primary bg-primary/25" : "border-primary/50 bg-primary/10")}
                 style={{
                   left: `${(b.bbox[0] / w) * 100}%`, top: `${(b.bbox[1] / h) * 100}%`,
                   width: `${((b.bbox[2] - b.bbox[0]) / w) * 100}%`, height: `${((b.bbox[3] - b.bbox[1]) / h) * 100}%`,
                 }} />
          ))}
          {draft && (
            <div className="pointer-events-none absolute border-2 border-dashed border-sev-major bg-sev-major/10"
                 style={{ left: `${draft[0]}%`, top: `${draft[1]}%`, width: `${draft[2] - draft[0]}%`, height: `${draft[3] - draft[1]}%` }} />
          )}
        </div>
      </div>
      {marking && draft && (draft[2] - draft[0] > 0.5) && (
        <ManualObservation projectId={projectId} docId={docId} pageNo={pageNo}
                           bbox={[draft[0] * w / 100, draft[1] * h / 100, draft[2] * w / 100, draft[3] * h / 100]}
                           onDone={() => { setMarking(false); setDraft(null); }} />
      )}
    </div>
  );
}

function ManualObservation({ projectId, docId, pageNo, bbox, onDone }: {
  projectId: string; docId: string; pageNo: number; bbox: number[]; onDone: () => void;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="grid grid-cols-[1fr_140px] gap-2 border-t border-border bg-surface p-3"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            try {
              await unwrap(api.POST("/projects/{project_id}/findings", {
                params: { path: { project_id: projectId } },
                body: {
                  title: String(f.get("title")), message: String(f.get("message")),
                  severity: String(f.get("severity")) as "major", category: "manual", document_id: docId, page_no: pageNo,
                  bbox: bbox.map((v) => Math.round(v * 10) / 10),
                },
              }));
              qc.invalidateQueries({ queryKey: qk.findings(projectId) });
              qc.invalidateQueries({ queryKey: qk.summary(projectId) });
              toast.show({ text: "Manual observation added (accepted)" });
              onDone();
            } catch (err) {
              setError((err as Error).message);
            }
          }}>
      <Input name="title" required placeholder="Observation title" aria-label="Observation title" autoFocus />
      <Select name="severity" defaultValue="major" aria-label="Severity">
        <option value="critical">Critical</option>
        <option value="major">Major</option>
        <option value="minor">Minor</option>
      </Select>
      <Textarea name="message" required rows={2} placeholder="Comment to consultant" aria-label="Comment to consultant"
                className="col-span-2" />
      <div className="col-span-2 flex gap-2">
        <Button variant="primary" type="submit">Add observation</Button>
        <Button type="button" onClick={onDone}>Cancel</Button>
        <ErrorText>{error}</ErrorText>
      </div>
    </form>
  );
}

// ---------------------------------------------------------------- workbook cell in context
function SheetView({ docId, sheet, cell }: { docId: string; sheet: string; cell: string | null }) {
  const box = useRef<HTMLDivElement>(null);
  const win = useQuery({
    queryKey: ["sheet", docId, sheet, cell],
    staleTime: Infinity,
    queryFn: async () => {
      const r = await fetch(`/api/documents/${docId}/sheets/${encodeURIComponent(sheet)}?cell=${cell ?? ""}&radius=8`,
        { credentials: "include" });
      if (!r.ok) throw new Error(`Sheet not available (${r.status})`);
      return (await r.json()) as SheetWindow;
    },
  });
  // bring the evidence cell into view horizontally and vertically (only this container scrolls)
  useEffect(() => {
    const c = box.current, hit = c?.querySelector<HTMLElement>("[data-hit]");
    if (!c || !hit) return;
    const r = hit.getBoundingClientRect(), b = c.getBoundingClientRect();
    c.scrollTo({ left: c.scrollLeft + r.left - b.left - (c.clientWidth - r.width) / 2,
                 top: c.scrollTop + r.top - b.top - (c.clientHeight - r.height) / 2, behavior: "smooth" });
  }, [win.data, cell]);
  if (win.isPending) return <p className="p-5 text-sm text-muted">Loading sheet…</p>;
  if (win.isError) return <p className="p-5 text-sm text-sev-critical">{win.error.message}</p>;
  const cols = Math.max(...win.data.rows.map((r) => r.cells.length), win.data.header.length);
  return (
    <div ref={box} className="min-h-0 flex-1 overflow-auto p-4">
      <p className="mb-2 text-xs text-muted">Sheet <span className="font-mono">{sheet}</span>, cell <span className="font-mono">{cell}</span></p>
      <table className="border-collapse font-mono text-xs">
        <tbody>
          {win.data.rows.map((r) => (
            <tr key={r.row}>
              <th className="border border-border bg-bg px-2 text-right text-muted">{r.row}</th>
              {Array.from({ length: cols }, (_, i) => {
                const c = r.cells[i];
                const hit = c?.ref === cell;
                return (
                  <td key={i} data-hit={hit || undefined} className={cn("max-w-80 truncate border border-border px-2 py-1",
                    typeof c?.value === "number" && "text-right tabular-nums",
                    hit && "bg-primary/20 font-semibold outline outline-2 outline-primary")}
                      title={c ? `${c.ref}: ${c.value ?? ""}` : undefined}>
                    {c?.value === null || c?.value === undefined ? "" :
                      typeof c.value === "number" ? c.value.toLocaleString("en-IN") : String(c.value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
