"""Seeded-defect evaluation runner.

    cd backend
    uv run python ../eval/golden/build.py                     # once: generate golden DPRs
    uv run python ../eval/run.py                              # run pipeline on clean + defected
    uv run python ../eval/run.py --findings-dir some/dir      # score saved findings instead
    uv run python ../eval/run.py --min-recall 0.85 --min-precision 0.8 --max-false-alarms 3

Findings for a variant come from, in order: `<findings-dir>/<variant>.json` if given, else the
review pipeline (`core.pipeline.review_package(path) -> list[dict]`) once it exists. Until then the
pipeline is reported as not implemented and scores are 0 % (expected at Phase 0).

Writes a Markdown report to eval/reports/<label>.md.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.score import Score, score

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "eval" / "golden" / "out"
REPORTS = ROOT / "eval" / "reports"


def pipeline_findings(package: Path) -> tuple[list[dict], str]:
    sys.path.insert(0, str(ROOT / "backend"))
    try:
        from core.pipeline import review_package  # type: ignore[import-not-found]
    except ImportError:
        return [], "pipeline not implemented yet (core.pipeline.review_package missing)"
    return list(review_package(package)), "pipeline"


def load_findings(variant: str, findings_dir: Path | None) -> tuple[list[dict], str]:
    if findings_dir:
        path = findings_dir / f"{variant}.json"
        return json.loads(path.read_text(encoding="utf-8")), str(path)
    return pipeline_findings(GOLDEN / variant)


def _git_sha() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "nogit"


def report_md(label: str, source: str, defected: Score, expected: list[dict], clean: Score | None) -> str:
    lines = [
        f"# Eval report - {label}",
        "",
        f"- Generated: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Findings source: {source}",
        "",
        "| Metric | Value | Target |",
        "|---|---|---|",
        f"| Recall (defected) | {defected.recall:.0%} ({len(defected.detected)}/{defected.planted}) | >= 85% |",
        f"| Precision (defected) | {defected.precision:.0%} (TP {len(defected.tp)}, FP {len(defected.fp)}) | >= 80% |",
    ]
    if clean is not None:
        lines.append(f"| False alarms (clean, major/critical) | {clean.false_alarms} | <= 3 |")
    lines += [
        "",
        "## Per defect",
        "",
        "| Defect | Expected rules | Detected by | Description |",
        "|---|---|---|---|",
    ]
    for d in expected:
        f = defected.detected.get(d["id"])
        lines.append(
            f"| {d['id']} | {', '.join(d['expect'])} | {f['rule_id'] if f else '**missed**'} | {d['desc']} |"
        )
    if defected.fp:
        lines += ["", "## False positives (defected)", ""]
        lines += [f"- {f.get('rule_id')} {f.get('severity')} {f.get('evidence')}" for f in defected.fp]
    if clean is not None and clean.fp:
        lines += ["", "## False alarms (clean)", ""]
        lines += [f"- {f.get('rule_id')} {f.get('severity')} {f.get('evidence')}" for f in clean.fp]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--findings-dir", type=Path)
    ap.add_argument("--variant", default="defected", help="defected variant to score (e.g. defected_scanned)")
    ap.add_argument(
        "--clean-variant",
        default=None,
        help="clean variant for false alarms (default: 'clean', or 'clean_scanned' for *_scanned)",
    )
    ap.add_argument("--label", default=None)
    ap.add_argument("--min-recall", type=float)
    ap.add_argument("--min-precision", type=float)
    ap.add_argument("--max-false-alarms", type=int)
    args = ap.parse_args(argv)

    exp_path = GOLDEN / args.variant / "expected.json"
    if not exp_path.exists():
        print(f"missing {exp_path} - run: uv run python ../eval/golden/build.py", file=sys.stderr)
        return 2
    expected = json.loads(exp_path.read_text(encoding="utf-8"))

    findings, source = load_findings(args.variant, args.findings_dir)
    defected = score(findings, expected)
    clean_variant = args.clean_variant or ("clean_scanned" if args.variant.endswith("_scanned") else "clean")
    clean = None
    if (GOLDEN / clean_variant).exists() and (
        not args.findings_dir or (args.findings_dir / f"{clean_variant}.json").exists()
    ):
        clean = score(load_findings(clean_variant, args.findings_dir)[0], [])

    label = args.label or f"{_git_sha()}-{args.variant}"
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{label}.md"
    out.write_text(report_md(label, source, defected, expected, clean), encoding="utf-8")

    print(f"source:    {source}")
    print(f"recall:    {defected.recall:.0%}  ({len(defected.detected)}/{defected.planted} defects)")
    print(f"precision: {defected.precision:.0%}  (TP {len(defected.tp)}, FP {len(defected.fp)})")
    if clean is not None:
        print(f"clean false alarms ({clean_variant}): {clean.false_alarms}")
    print(f"report:    {out}")

    failed = []
    if args.min_recall is not None and defected.recall < args.min_recall:
        failed.append("recall")
    if args.min_precision is not None and defected.precision < args.min_precision:
        failed.append("precision")
    if args.max_false_alarms is not None and clean is not None and clean.false_alarms > args.max_false_alarms:
        failed.append("false alarms")
    if failed:
        print(f"FAILED thresholds: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
