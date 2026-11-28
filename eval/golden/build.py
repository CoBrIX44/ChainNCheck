"""Build the golden DPR variants.

    cd backend
    uv run python ../eval/golden/build.py            # clean + defected
    uv run python ../eval/golden/build.py --scanned  # also image-only (OCR) copy of defected

Output: eval/golden/out/<variant>/{vol1_main_report.pdf, vol2_annexures.pdf, vol3_drawings.pdf,
boq.xlsx, truth.json, manifest.json, expected.json}
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import yaml

from eval.golden.render import rasterize, render_all
from eval.golden.truth import build_truth

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"


def load_defects() -> list[dict]:
    return yaml.safe_load((HERE / "defects.yaml").read_text(encoding="utf-8"))["defects"]


def expected_from(defects: list[dict], locations: dict[str, list[dict]]) -> list[dict]:
    out = []
    for d in defects:
        locs = locations.get(d.get("locate", d["slot"]), [])
        ch = [(r_["chainage_from"], r_["chainage_to"]) for r_ in locs if "chainage_from" in r_]
        out.append(
            {
                "id": d["id"],
                "desc": d["desc"],
                "expect": d["expect"],
                "tolerated": d.get("tolerated", []),
                "severity": d["severity"],
                "locations": [{k: r_.get(k) for k in ("doc", "page", "cell")} for r_ in locs],
                "chainage_from": ch[0][0] if ch else None,
                "chainage_to": ch[0][1] if ch else None,
            }
        )
    return out


def build_variant(name: str, truth: dict, defects: list[dict]) -> dict:
    out_dir = OUT / name
    if out_dir.exists():
        shutil.rmtree(out_dir)
    overrides = {d["slot"]: d["override"] for d in defects}
    ctx, pages = render_all(truth, overrides, out_dir)
    missing = ctx.unused_overrides()
    if missing:
        raise SystemExit(f"defects reference slots the renderer never visited: {missing}")
    (out_dir / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    (out_dir / "manifest.json").write_text(
        json.dumps({"variant": name, "pages": pages, "slots": ctx.locations}, indent=2), encoding="utf-8"
    )
    expected = expected_from(defects, ctx.locations)
    (out_dir / "expected.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
    return {"variant": name, "pages": pages, "total_pages": sum(pages.values()), "defects": len(expected)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scanned", action="store_true", help="also build an image-only copy of 'defected'")
    args = ap.parse_args(argv)

    truth, defects = build_truth(), load_defects()
    summaries = [build_variant("clean", truth, []), build_variant("defected", truth, defects)]
    if args.scanned:
        src, dst = OUT / "defected", OUT / "defected_scanned"
        shutil.copytree(src, dst, dirs_exist_ok=True)
        for pdf in dst.glob("*.pdf"):
            rasterize(src / pdf.name, pdf)
        summaries.append(
            {
                "variant": "defected_scanned",
                "pages": summaries[1]["pages"],
                "total_pages": summaries[1]["total_pages"],
                "defects": len(defects),
            }
        )
    for s in summaries:
        print(
            f"{s['variant']:<18} {s['total_pages']:>4} pages  {s['defects']:>2} planted defects  {s['pages']}"
        )
    print(f"output: {OUT}")


if __name__ == "__main__":
    main()
