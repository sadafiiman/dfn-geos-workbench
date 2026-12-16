#!/usr/bin/env python3
"""Build the final report from the local test matrix results.

    python3 scripts/make_report.py \
        --matrix docs/refactor/baseline/matrix.jsonl \
        --out report/REPORT

Writes ``REPORT.md``, ``REPORT.csv`` and ``REPORT.html``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import reporter  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--matrix", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "matrix.jsonl"))
    ap.add_argument("--census", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "census.json"))
    ap.add_argument("--taxonomy", default=str(ROOT / "docs" / "refactor" /
                                              "baseline" / "taxonomy.json"))
    ap.add_argument("--baseline", default="",
                    help="an earlier matrix.jsonl to compare against")
    ap.add_argument("--out", default=str(ROOT / "report" / "REPORT"))
    args = ap.parse_args()

    matrix = Path(args.matrix)
    if not matrix.is_file():
        print(f"no matrix at {matrix} — run scripts/baseline_matrix.py first")
        return 2
    runs = reporter.load_runs(matrix)
    census = reporter.load_census(Path(args.census)) \
        if Path(args.census).is_file() else {}
    taxonomy = json.loads(Path(args.taxonomy).read_text()) \
        if Path(args.taxonomy).is_file() else None

    md = reporter.render_markdown(runs, census, taxonomy)
    if args.baseline and Path(args.baseline).is_file():
        md += "\n" + reporter.compare(reporter.load_runs(Path(args.baseline)),
                                       runs)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.with_suffix(".md")).write_text(md)
    (out.with_suffix(".csv")).write_text(reporter.render_csv(runs))
    (out.with_suffix(".html")).write_text(reporter.render_html(runs, taxonomy))

    s = reporter.summarize(runs)
    defects = reporter.unmatched_non_passes(runs, taxonomy)
    print(f"wrote {out.with_suffix('.md')}, .csv, .html")
    print(f"runs={s['runs']} decks={s['decks']}")
    for fam, d in sorted(s["per_family"].items()):
        print(f"  {fam:8s} {d['pass']:4d}/{d['total']:4d} = {d['pass_rate']}%")
    print(f"unexplained non-passes (defects): {len(defects)}")
    return 1 if defects else 0


if __name__ == "__main__":
    raise SystemExit(main())
