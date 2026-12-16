#!/usr/bin/env python3
"""Generate the full compatibility matrix: every deck x {builtin,marmot,mfront}.

Pure static analysis (no GEOS).  Output: ``{summary, matrix:{sample:{family:
{verdict,reason,message}}}}`` plus a per-reason count.

    python3 scripts/generate_compat.py \
        --out docs/refactor/baseline/compat_matrix.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import catalog as C, compat, loader, registries as R  # noqa: E402
from scripts.baseline_matrix import runnable_decks  # noqa: E402

FAMILIES = ("builtin", "marmot", "mfront")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "refactor" /
                                        "baseline" / "compat_matrix.json"))
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    marmot = {d.id: d for d in R.marmot_registry()}
    mfront = {}
    try:
        from panel import mfront_catalog as CAT
        mfront = {d.id: d for d in R.mfront_registry(behaviours=CAT.CATALOG)}
    except Exception:
        pass

    matrix: dict[str, dict] = {}
    verdicts = Counter()
    reasons = Counter()
    for deck in runnable_decks(inputs):
        sample = str(deck.relative_to(inputs))
        cat = C.build(loader.load(deck), sample=sample, base=deck.parent)
        row = {}
        for fam in FAMILIES:
            model = None
            if fam == "marmot":
                model = marmot.get("LinearElastic")
            elif fam == "mfront":
                model = mfront.get("IsotropicLinearElasticity")
            v = compat.evaluate(cat, fam, model)
            row[fam] = v.to_dict()
            verdicts[f"{fam}:{v.verdict}"] += 1
            if v.verdict != "compatible":
                reasons[v.reason] += 1
        matrix[sample] = row

    summary = {
        "decks": len(matrix),
        "verdicts": dict(verdicts.most_common()),
        "reasons": dict(reasons.most_common()),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "matrix": matrix}, indent=2))
    print(f"wrote {out}")
    print(json.dumps(summary["verdicts"], indent=2))
    print("top reasons:", dict(reasons.most_common(8)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
