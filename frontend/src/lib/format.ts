/** 12.5 -> "km 12+500" */
export function km(x: number | null | undefined): string {
  if (x === null || x === undefined) return "";
  const m = Math.round(x * 1000);
  return `km ${Math.floor(m / 1000)}+${String(m % 1000).padStart(3, "0")}`;
}

export function kmRange(a: number | null | undefined, b: number | null | undefined): string {
  if (a === null || a === undefined) return "";
  if (b === null || b === undefined || b === a) return km(a);
  return `${km(a)} – ${km(b)}`;
}

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

export const SEVERITY_ORDER = ["critical", "major", "minor", "info"] as const;

export function where(e: { filename: string | null; page_no: number | null; sheet: string | null; cell: string | null }) {
  if (e.sheet) return `${e.filename} · ${e.sheet}!${e.cell ?? ""}`;
  if (e.page_no) return `${e.filename} · p.${e.page_no}`;
  return e.filename ?? "document";
}

export function isTyping(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false;
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);
}
