"use client";

import { CheckCircle2, CircleSlash, Minus, Plus } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Overview, Pin, Severity } from "@/lib/api/types";
import { cn, km, kmRange } from "@/lib/format";
import { useOverview } from "@/lib/hooks";

const SEV_FILL: Record<Severity, string> = {
  critical: "var(--sev-critical)",
  major: "var(--sev-major)",
  minor: "var(--sev-minor)",
  info: "var(--sev-info)",
};

export function OverviewPanel({ projectId, onOpenFinding }: { projectId: string; onOpenFinding: (id: string) => void }) {
  const ov = useOverview(projectId);
  if (ov.isPending) return <p className="p-8 text-sm text-muted">Loading overview…</p>;
  if (ov.isError) return <p role="alert" className="p-8 text-sm text-sev-critical">{ov.error.message}</p>;
  const o = ov.data;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-[1400px] space-y-6 px-6 py-6">
        <Tiles o={o} />
        <section aria-labelledby="strip-h" className="rounded-md border border-border bg-surface">
          <header className="flex items-baseline justify-between border-b border-border px-4 py-2">
            <h2 id="strip-h" className="text-sm font-semibold">Chainage strip</h2>
            <p className="text-xs text-muted">
              {o.strip.start_km !== null && o.strip.end_km !== null ? kmRange(o.strip.start_km, o.strip.end_km) : "extent unknown"}
              {" · "}click a pin to open the finding
            </p>
          </header>
          <ChainageStrip o={o} onOpenFinding={onOpenFinding} />
        </section>
        <Completeness o={o} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- tiles
function Tiles({ o }: { o: Overview }) {
  const r = o.review;
  const c = o.completeness;
  const cost = o.cost;
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
      <div className={cn("col-span-2 rounded-md border p-4 lg:col-span-1",
        r.readiness === "ready" ? "border-accent bg-accent/10" : "border-sev-major/50 bg-sev-major/10")}>
        <p className="text-xs text-muted">Readiness (indicative)</p>
        <p className={cn("mt-1 text-lg font-semibold", r.readiness === "ready" ? "text-accent" : "text-sev-major")}>
          {r.readiness === "ready" ? "Ready for approval" : "Return to consultant"}
        </p>
        <p className="mt-1 text-xs text-muted">The decision stays with the approver.</p>
      </div>
      <Tile label="Open critical / major" value={`${r.open_critical} / ${r.open_major}`}
            note={r.accepted_critical ? `${r.accepted_critical} accepted critical to be fixed` : undefined} />
      <Tile label="Reviewed" value={`${r.decided} / ${r.total}`}
            note={r.total ? `${Math.round((r.decided / r.total) * 100)}% of findings decided` : undefined} />
      <Tile label="Completeness" value={c.score !== null ? `${Math.round(c.score * 100)}%` : "—"}
            note={`${c.present} of ${c.total} checklist items found`} />
      <Tile label="Civil cost / km" value={cost ? `₹${cost.per_km_cr.toFixed(2)} cr` : "—"}
            note={cost ? (cost.band
              ? `${cost.within ? "within" : "outside"} ${cost.config} ${cost.terrain} band ₹${cost.band[0]}–${cost.band[1]} cr${cost.source === "synthetic" ? " (synthetic benchmark)" : ""}`
              : "no benchmark band") : "civil cost or length not found"}
            warn={!!cost && !!cost.band && !cost.within} />
    </div>
  );
}

function Tile({ label, value, note, warn }: { label: string; value: string; note?: string; warn?: boolean }) {
  return (
    <div className="rounded-md border border-border bg-surface p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className={cn("mt-1 font-mono text-xl tabular-nums", warn && "text-sev-major")}>{value}</p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </div>
  );
}

// ---------------------------------------------------------------- chainage strip
const LABEL_W = 120;
const ROW = { axis: 24, sections: 34, structures: 30, curves: 22, grades: 44, clearances: 18, findings: 40 };
const STRUCT_GLYPH: Record<string, { label: string; shape: "tall" | "box" | "dot" | "tri" }> = {
  major_bridge: { label: "Major bridge", shape: "tall" }, minor_bridge: { label: "Minor bridge", shape: "box" },
  box_culvert: { label: "Culvert", shape: "dot" }, vup: { label: "VUP", shape: "tri" }, lvup: { label: "LVUP", shape: "tri" },
  pup: { label: "PUP", shape: "tri" }, rob: { label: "ROB", shape: "tall" }, rub: { label: "RUB", shape: "tri" },
  flyover: { label: "Flyover", shape: "tall" },
};

function ChainageStrip({ o, onOpenFinding }: { o: Overview; onOpenFinding: (id: string) => void }) {
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState<string | null>(null);
  const s = o.strip;
  const start = s.start_km ?? 0;
  const end = Math.max(s.end_km ?? start + 1, start + 0.1);
  const span = end - start;
  const width = Math.max(900, Math.round(span * 22 * zoom));
  const x = (k: number) => LABEL_W + ((k - start) / span) * (width - LABEL_W - 16);
  const tickEvery = span / zoom > 40 ? 5 : span / zoom > 12 ? 2 : 1;

  // stack overlapping pins into lanes so each stays clickable
  const pins = useMemo(() => {
    const lanes: number[] = [];
    return [...o.pins].sort((a, b) => a.chainage_from - b.chainage_from).map((p) => {
      const x0 = x(p.chainage_from), x1 = Math.max(x(p.chainage_to), x0 + 8);
      let lane = lanes.findIndex((end) => end < x0 - 2);
      if (lane === -1) { lanes.push(x1); lane = lanes.length - 1; } else lanes[lane] = x1;
      return { p, x0, x1, lane: Math.min(lane, 3) };
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [o.pins, zoom, start, span, width]);

  let y = 0;
  const rows: Record<string, number> = {};
  for (const [k, h] of Object.entries(ROW)) { rows[k] = y; y += h; }
  const height = y + 8;
  const maxGrade = Math.max(3, ...s.grades.map((g) => Math.abs(g.gradient_pct ?? 0)));
  const ticks: number[] = [];
  for (let k = Math.ceil(start / tickEvery) * tickEvery; k <= end + 1e-9; k += tickEvery) ticks.push(k);

  const hovered = hover ? describeHover(hover, o) : null;
  return (
    <div>
      <div className="flex items-center gap-2 border-b border-border px-4 py-1.5 text-xs text-muted">
        <span>Zoom</span>
        <Button size="sm" variant="ghost" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(1, z / 2))} disabled={zoom === 1}>
          <Minus className="size-3.5" />
        </Button>
        <span className="w-8 text-center font-mono">{zoom}×</span>
        <Button size="sm" variant="ghost" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(8, z * 2))} disabled={zoom === 8}>
          <Plus className="size-3.5" />
        </Button>
        <span className="ml-4 min-h-4 truncate font-mono text-text" aria-live="polite">{hovered}</span>
      </div>
      <div className="overflow-x-auto">
        <svg width={width} height={height} role="img"
             aria-label={`Chainage strip ${km(start)} to ${km(end)}: ${s.segments.length} sections, ${s.structures.length} structures, ${o.pins.length} findings`}
             className="block select-none text-[10px]">
          <defs>
            <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="6" stroke="var(--primary)" strokeWidth="2" opacity="0.5" />
            </pattern>
          </defs>
          {/* row labels */}
          {([["sections", "Sections"], ["structures", "Structures"], ["curves", "Curves"], ["grades", "Gradient"],
            ["clearances", "Clearances"], ["findings", "Findings"]] as const).map(([k, label]) => (
            <text key={k} x={8} y={rows[k] + ROW[k] / 2 + 3} fill="var(--text-muted)" className="font-sans text-[11px]">{label}</text>
          ))}
          {/* axis */}
          <line x1={x(start)} x2={x(end)} y1={rows.axis + 16} y2={rows.axis + 16} stroke="var(--border)" />
          {ticks.map((k) => (
            <g key={k}>
              <line x1={x(k)} x2={x(k)} y1={rows.axis + 12} y2={height - 4} stroke="var(--border)" strokeDasharray="2 3" opacity="0.6" />
              <text x={x(k)} y={rows.axis + 10} textAnchor="middle" fill="var(--text-muted)" className="font-mono">{k}</text>
            </g>
          ))}
          {/* homogeneous sections */}
          {s.segments.map((sg) => (
            <g key={sg.id} onMouseEnter={() => setHover(`seg:${sg.id}`)} onMouseLeave={() => setHover(null)}>
              <rect x={x(sg.from_km)} y={rows.sections + 6} width={Math.max(1, x(sg.to_km) - x(sg.from_km))} height={ROW.sections - 12}
                    fill={sg.terrain === "plain" ? "var(--primary)" : sg.terrain === "rolling" ? "var(--accent)" : "var(--sev-minor)"}
                    opacity="0.18" stroke="var(--border)" />
              {sg.bypass && <rect x={x(sg.from_km)} y={rows.sections + 6} width={Math.max(1, x(sg.to_km) - x(sg.from_km))}
                                  height={ROW.sections - 12} fill="url(#hatch)" />}
              {(() => {
                const label = fitLabel(x(sg.to_km) - x(sg.from_km), [
                  `${sg.id} · ${sg.terrain}${sg.design_speed ? ` · ${sg.design_speed} km/h` : ""}${sg.bypass ? " · bypass" : ""}`,
                  `${sg.id} · ${sg.terrain}`, sg.id]);
                return label && (
                  <text x={x(sg.from_km) + 4} y={rows.sections + ROW.sections / 2 + 3} fill="var(--text)" className="font-mono">{label}</text>
                );
              })()}
            </g>
          ))}
          {/* structures */}
          {s.structures.map((st) => {
            const cx = x(st.chainage), cy = rows.structures + ROW.structures / 2;
            const g = STRUCT_GLYPH[st.type]?.shape ?? "dot";
            return (
              <g key={st.id} onMouseEnter={() => setHover(`str:${st.id}`)} onMouseLeave={() => setHover(null)}>
                {g === "tall" && <rect x={cx - 3} y={cy - 10} width={6} height={20} fill="var(--text)" />}
                {g === "box" && <rect x={cx - 3} y={cy - 6} width={6} height={12} fill="var(--text-muted)" />}
                {g === "dot" && <circle cx={cx} cy={cy} r={2.5} fill="var(--text-muted)" />}
                {g === "tri" && <path d={`M${cx - 5} ${cy + 6} L${cx} ${cy - 6} L${cx + 5} ${cy + 6} Z`} fill="var(--primary)" />}
              </g>
            );
          })}
          {/* curves */}
          {s.curves.map((c) => (
            <g key={c.id} onMouseEnter={() => setHover(`crv:${c.id}`)} onMouseLeave={() => setHover(null)}>
              <path d={`M${x(c.chainage) - 6} ${rows.curves + 16} Q${x(c.chainage)} ${rows.curves + 2} ${x(c.chainage) + 6} ${rows.curves + 16}`}
                    fill="none" stroke="var(--text-muted)" strokeWidth="1.5" />
            </g>
          ))}
          {/* gradient profile */}
          <line x1={x(start)} x2={x(end)} y1={rows.grades + ROW.grades / 2} y2={rows.grades + ROW.grades / 2} stroke="var(--border)" />
          {s.grades.map((g) => {
            const v = g.gradient_pct ?? 0, h = (Math.abs(v) / maxGrade) * (ROW.grades / 2 - 3);
            const mid = rows.grades + ROW.grades / 2;
            return (
              <rect key={g.id} x={x(g.from_km) + 0.5} width={Math.max(1, x(g.to_km) - x(g.from_km) - 1)}
                    y={v >= 0 ? mid - h : mid} height={Math.max(1, h)} fill="var(--text-muted)" opacity="0.55"
                    onMouseEnter={() => setHover(`grd:${g.id}`)} onMouseLeave={() => setHover(null)} />
            );
          })}
          {/* clearance stretches */}
          {s.clearances.filter((c) => c.from_km !== null).map((c) => (
            <rect key={c.id} x={x(c.from_km!)} y={rows.clearances + 4} width={Math.max(4, x(c.to_km ?? c.from_km!) - x(c.from_km!))}
                  height={ROW.clearances - 8} fill="var(--accent)" opacity="0.5"
                  onMouseEnter={() => setHover(`clr:${c.id}`)} onMouseLeave={() => setHover(null)} />
          ))}
          {/* findings */}
          {pins.map(({ p, x0, x1, lane }) => (
            <g key={p.id} role="button" tabIndex={0} aria-label={`${p.rule_id ?? "manual"} ${p.severity} at ${kmRange(p.chainage_from, p.chainage_to)}: ${p.message}`}
               className="cursor-pointer focus:outline-none" onClick={() => onOpenFinding(p.id)}
               onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onOpenFinding(p.id)}
               onMouseEnter={() => setHover(`pin:${p.id}`)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(`pin:${p.id}`)}>
              <rect x={x0 - (x1 - x0 < 9 ? 4 : 0)} y={rows.findings + 4 + lane * 9} width={Math.max(8, x1 - x0)} height={7} rx={2}
                    fill={SEV_FILL[p.severity]} opacity={p.status === "accepted" ? 1 : 0.85}
                    stroke={p.status === "accepted" ? "var(--text)" : "none"} />
            </g>
          ))}
        </svg>
      </div>
      <Legend />
    </div>
  );
}

/** Longest candidate that fits the available width (mono 10px ≈ 6.2px per char), else nothing. */
function fitLabel(width: number, candidates: string[]): string | null {
  return candidates.find((c) => c.length * 6.2 < width - 8) ?? null;
}

function describeHover(h: string, o: Overview): string | null | undefined {
  const [kind, id] = [h.slice(0, 3), h.slice(4)];
  const s = o.strip;
  if (kind === "seg") { const g = s.segments.find((x) => x.id === id); return g && `${g.id}: ${kmRange(g.from_km, g.to_km)} · ${g.terrain} · ${g.design_speed ?? "?"} km/h${g.bypass ? " · bypass" : ""}`; }
  if (kind === "str") { const t = s.structures.find((x) => x.id === id); return t && `${t.id} (${t.label ?? t.type}) at ${km(t.chainage)}${t.span ? ` · ${t.span}` : ""}${t.vertical_clearance_m ? ` · VC ${t.vertical_clearance_m} m` : ""}`; }
  if (kind === "crv") { const c = s.curves.find((x) => x.id === id); return c && `${c.id} at ${km(c.chainage)} · R ${c.radius_m ?? "?"} m · ${c.design_speed ?? "?"} km/h`; }
  if (kind === "grd") { const g = s.grades.find((x) => x.id === id); return g && `${g.id}: ${kmRange(g.from_km, g.to_km)} · ${g.gradient_pct}%`; }
  if (kind === "clr") { const c = s.clearances.find((x) => x.id === id); return c && `${c.type}: ${c.status} (${kmRange(c.from_km, c.to_km)})`; }
  if (kind === "pin") { const p: Pin | undefined = o.pins.find((x) => x.id === id); return p ? `${p.rule_id ?? "manual"} · ${p.severity} · ${kmRange(p.chainage_from, p.chainage_to)} — ${p.message}` : null; }
  return null;
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 border-t border-border px-4 py-2 text-[11px] text-muted" aria-label="Legend">
      <li className="flex items-center gap-1.5"><span className="inline-block h-2 w-4 bg-primary/20" /> plain</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-2 w-4 bg-accent/20" /> rolling</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-3 w-1.5 bg-text" /> major bridge / ROB</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-2 w-1.5 bg-muted" /> minor bridge</li>
      <li className="flex items-center gap-1.5"><span className="inline-block size-1.5 rounded-full bg-muted" /> culvert</li>
      <li className="flex items-center gap-1.5"><span className="text-primary">▲</span> underpass</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-2 w-4 bg-accent/50" /> clearance stretch</li>
      {(["critical", "major", "minor"] as Severity[]).map((s) => (
        <li key={s} className="flex items-center gap-1.5 capitalize"><span className="inline-block h-2 w-4 rounded-sm" style={{ background: SEV_FILL[s] }} /> {s}</li>
      ))}
      <li>outlined = accepted</li>
    </ul>
  );
}

// ---------------------------------------------------------------- completeness
function Completeness({ o }: { o: Overview }) {
  const groups = useMemo(() => {
    const m = new Map<string, Overview["completeness"]["items"]>();
    for (const i of o.completeness.items) m.set(i.group, [...(m.get(i.group) ?? []), i]);
    return [...m.entries()];
  }, [o.completeness.items]);
  return (
    <section aria-labelledby="comp-h" className="rounded-md border border-border bg-surface">
      <header className="border-b border-border px-4 py-2">
        <h2 id="comp-h" className="text-sm font-semibold">Completeness — DPR checklist</h2>
      </header>
      <div className="grid gap-x-8 gap-y-4 p-4 md:grid-cols-2 xl:grid-cols-4">
        {groups.map(([group, items]) => (
          <div key={group}>
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{group}</h3>
            <ul className="space-y-1 text-sm">
              {items.map((i) => (
                <li key={i.key} className="flex items-start gap-2">
                  {i.present
                    ? <CheckCircle2 aria-label="present" className="mt-0.5 size-4 shrink-0 text-accent" />
                    : <CircleSlash aria-label="missing" className="mt-0.5 size-4 shrink-0 text-sev-major" />}
                  <span>
                    {i.label}
                    {i.missing.length > 0 && <span className="block font-mono text-xs text-sev-major">missing: {i.missing.join(", ")}</span>}
                    {i.present && i.where && <span className="block text-xs text-muted">{i.where}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
