"""Performance benchmark (T-501 / DoD: 500 pages in < 10 min).

    cd backend
    uv run python ../eval/perf.py                 # ~540 scanned pages (worst case: every page OCR'd)
    uv run python ../eval/perf.py --digital       # ~540 digital pages
    uv run python ../eval/perf.py --workers 1     # sequential baseline

Builds the package from copies of the golden volumes (eval/golden/out/perf_*), then times
extraction + checks through core.pipeline. Exits non-zero if --max-minutes is exceeded.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "eval" / "golden" / "out"


def build_package(src: Path, copies: int, dst: Path) -> list[Path]:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    out = []
    for i in range(copies):
        for f in sorted(src.glob("*.pdf")):
            target = dst / f"{f.stem}_copy{i + 1}.pdf"
            shutil.copyfile(f, target)
            out.append(target)
    shutil.copyfile(src / "boq.xlsx", dst / "boq.xlsx")
    return out + [dst / "boq.xlsx"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--digital", action="store_true")
    ap.add_argument("--copies", type=int, default=4)
    ap.add_argument(
        "--workers",
        type=int,
        default=None,
        help="OCR worker processes (default: PARSE_WORKERS or cpu//4, 1-4)",
    )
    ap.add_argument("--max-minutes", type=float, default=10.0)
    args = ap.parse_args(argv)
    if args.workers is not None:
        os.environ["PARSE_WORKERS"] = str(args.workers)

    sys.path.insert(0, str(ROOT / "backend"))
    from core.ingest.pdf import default_workers  # type: ignore[import-not-found]
    from core.pipeline import extract_package, review  # type: ignore[import-not-found]

    variant = "defected" if args.digital else "defected_scanned"
    src = GOLDEN / variant
    if not (src / "boq.xlsx").exists():
        print(f"missing {src}; run: uv run python ../eval/golden/build.py --scanned", file=sys.stderr)
        return 2
    files = build_package(src, args.copies, GOLDEN / f"perf_{variant}")

    t0 = time.perf_counter()
    res = extract_package(files)
    t1 = time.perf_counter()
    findings = review(res)
    t2 = time.perf_counter()
    pages = sum(len(d.pages) for d in res.documents.values())
    ocr = sum(1 for d in res.documents.values() for p in d.pages if p.is_ocr)
    total_min = (t2 - t0) / 60
    print(f"package:   {variant} x{args.copies}: {pages} pages ({ocr} OCR), {len(files)} files")
    print(f"workers:   {default_workers()} (cpus {os.cpu_count()})")
    print(f"extract:   {t1 - t0:7.1f} s  ({(t1 - t0) / pages * 1000:.0f} ms/page)")
    print(f"checks:    {t2 - t1:7.1f} s  ({len(findings)} findings)")
    print(f"total:     {total_min:7.2f} min  (target < {args.max_minutes} min for 500 pages)")
    scaled = total_min * 500 / pages
    print(f"per 500 pages: {scaled:.2f} min")
    return 0 if scaled < args.max_minutes else 1


if __name__ == "__main__":
    raise SystemExit(main())
