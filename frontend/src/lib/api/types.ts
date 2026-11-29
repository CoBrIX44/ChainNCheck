import type { components } from "./schema";

type S = components["schemas"];
export type User = S["UserOut"];
export type Project = S["ProjectOut"];
export type DocumentInfo = S["DocumentOut"];
export type ProjectStatus = S["ProjectStatus"];
export type Finding = S["FindingOut"];
export type Evidence = S["EvidenceOut"];
export type FindingSummary = S["FindingSummary"];
export type Fact = S["FactOut"];
export type PageInfo = S["PageOut"];
export type Severity = Finding["severity"];
export type FindingStatus = Finding["status"];

export type SheetWindow = {
  sheet: string;
  cell: string | null;
  header: (string | number | null)[];
  rows: { row: number; cells: { ref: string; value: string | number | null }[] }[];
  sheets: string[];
};
export type Overview = S["OverviewOut"];
export type Pin = S["Pin"];
export type AskResult = S["AskOut"];
export type AskFact = S["AskFact"];
export type RuleInfo = S["RuleOut"];
export type DryRun = S["DryRunOut"];
