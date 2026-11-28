import { CircleAlert, Info, OctagonAlert, TriangleAlert } from "lucide-react";

import type { FindingStatus, Severity } from "@/lib/api/types";
import { cn } from "@/lib/format";

const SEV = {
  critical: { Icon: OctagonAlert, cls: "text-sev-critical bg-sev-critical/10", label: "Critical" },
  major: { Icon: TriangleAlert, cls: "text-sev-major bg-sev-major/10", label: "Major" },
  minor: { Icon: CircleAlert, cls: "text-sev-minor bg-sev-minor/10", label: "Minor" },
  info: { Icon: Info, cls: "text-sev-info bg-sev-info/10", label: "Info" },
} as const;

/** Severity is never colour-only: icon + label (DESIGN_SYSTEM.md). */
export function SeverityBadge({ severity, compact = false }: { severity: Severity; compact?: boolean }) {
  const { Icon, cls, label } = SEV[severity];
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", cls)}
      title={label}
    >
      <Icon aria-hidden className="size-3.5" />
      {compact ? <span className="sr-only">{label}</span> : label}
    </span>
  );
}

const STATUS: Record<FindingStatus, { cls: string; label: string }> = {
  open: { cls: "border-border text-muted", label: "Open" },
  accepted: { cls: "border-transparent bg-accent text-white", label: "Accepted" },
  rejected: { cls: "border-border text-muted line-through", label: "Rejected" },
  edited: { cls: "border-primary text-primary", label: "Edited" },
  stale: { cls: "border-dashed border-border text-muted", label: "Stale" },
};

export function StatusPill({ status }: { status: FindingStatus }) {
  const s = STATUS[status];
  return <span className={cn("rounded-full border px-2 py-0.5 text-[11px] font-medium", s.cls)}>{s.label}</span>;
}

export function SeverityIcon({ severity }: { severity: Severity }) {
  const { Icon, cls } = SEV[severity];
  return <Icon aria-label={SEV[severity].label} className={cn("size-4 shrink-0 bg-transparent", cls.split(" ")[0])} />;
}
