#!/usr/bin/env python3
"""Generate ``catalog.json`` for every GEOS sample (the single source of truth).

    python3 scripts/generate_catalogs.py --inputs ../GEOS/inputFiles \
        --out docs/refactor/baseline/catalog.json [--per-sample DIR]

The combined file is ``{summary, decks:[catalog,...]}``; ``--per-sample`` also
writes one ``<family>/<name>.json`` per deck for tooling that wants a single
record.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import catalog as C, loader  # noqa: E402
from scripts.baseline_matrix import runnable_decks  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "refactor" /
                                        "baseline" / "catalog.json"))
    ap.add_argument("--per-sample", default="", help="dir for one JSON per deck")
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    decks = runnable_decks(inputs)
    rows = []
    for deck in decks:
        loaded = loader.load(deck)
        cat = C.build(loaded, sample=str(deck.relative_to(inputs)),
                      base=deck.parent)
        d = cat.to_dict()
        d["cost"] = C.cost_estimate(cat)
        rows.append(d)

    summary = {
        "inputs": str(inputs),
        "decks": len(rows),
        "physics": {},
        "with_solid": sum(1 for r in rows if r["solid_models"]),
        "missing_data": sum(1 for r in rows if r["missing_files"]),
        "vtk_wired": sum(1 for r in rows if r["vtk_wired"]),
    }
    for r in rows:
        for p in r["physics"]:
            summary["physics"][p] = summary["physics"].get(p, 0) + 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "decks": rows}, indent=2))
    print(f"wrote {out} ({len(rows)} decks)")

    if args.per_sample:
        base = Path(args.per_sample)
        for r in rows:
            p = base / r["sample"]
            p = p.with_suffix(".json")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(r, indent=2))
        print(f"wrote per-sample catalogs under {base}")

    print(json.dumps(summary, indent=2)[:800])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
