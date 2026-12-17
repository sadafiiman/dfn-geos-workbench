#!/usr/bin/env python3
"""Learn compatibility rules from the observed runtime matrix.

The readiness report folds observed failures into its verdicts, but the
compatibility *engine* only knew the hand-written static rules — so a deck the
matrix already showed failing was still offered and run again.  This closes the
loop: it re-derives, from ``matrix.jsonl``, a **signature** for every
``(family, primary solver, physics)`` combination that was actually run, and
writes the ones that carry a clear message into ``workbench/compat_observed.json``
for :func:`workbench.compat.evaluate` to consult.

Signature design (deliberately coarse, deliberately safe):

* a signature is refused (``incompatible.runtime.<stage>``) only when **every**
  observed run of it failed and there are at least ``--min-clean`` runs;
* a signature with *some* passes but real failures becomes ``limited`` — the
  panel keeps offering it, but says up front that it only sometimes works;
* ``builtin`` is excluded: it is the reference implementation, its failures are
  sample defects the taxonomy already covers.

Because the rule keys on the solver and the physics — not on a deck path — it
applies to any deck the panel sees, uploaded or from the corpus.

    python3 scripts/learn_compat.py
    make learn
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import catalog as C, compat, loader  # noqa: E402
from scripts.baseline_matrix import runnable_decks  # noqa: E402

LEARNED_FAMILIES = ("marmot", "mfront")
_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--matrix", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "matrix.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "workbench" /
                                         "compat_observed.json"))
    ap.add_argument("--min-clean", type=int, default=3,
                    help="runs needed before a no-pass signature is refused")
    ap.add_argument("--min-mixed", type=int, default=3,
                    help="failures needed before a partially-passing signature "
                         "is downgraded to limited")
    ap.add_argument("--examples", type=int, default=8,
                    help="sample paths kept per signature as provenance")
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    matrix = Path(args.matrix)
    if not matrix.is_file():
        print(f"no matrix at {matrix} — run scripts/baseline_matrix.py first")
        return 2

    rows = [json.loads(l) for l in matrix.read_text(errors="ignore").splitlines()
            if l.strip()]
    print(f"matrix rows: {len(rows)}", flush=True)

    # one catalog per deck; the signature needs the solver + physics only
    per_deck: dict[str, tuple[str, list[str]]] = {}
    for deck in runnable_decks(inputs):
        sample = str(deck.relative_to(inputs))
        try:
            cat = C.build(loader.load(deck), sample=sample, base=deck.parent)
            per_deck[sample] = (compat.primary_solver(cat),
                                sorted(cat.physics))
        except Exception:  # noqa: BLE001 - a broken deck is not a signature
            continue
    print(f"catalogued decks: {len(per_deck)}", flush=True)

    # aggregate the observed outcome per signature
    stats: dict[tuple, Counter] = defaultdict(Counter)
    samples: dict[tuple, list[str]] = defaultdict(list)
    stages: dict[tuple, Counter] = defaultdict(Counter)
    for row in rows:
        fam = row.get("model_family")
        if fam not in LEARNED_FAMILIES:
            continue
        sig = per_deck.get(row["sample"])
        if sig is None:
            continue
        key = (fam, sig[0], tuple(sig[1]))
        stats[key][row.get("status", "?")] += 1
        if row.get("status") not in ("pass",):
            stages[key][row.get("stage") or "solver"] += 1
            if len(samples[key]) < args.examples:
                samples[key].append(row["sample"])

    out = []
    for (fam, solver, physics), counts in sorted(stats.items()):
        ran = counts.get("pass", 0) + counts.get("fail", 0) + \
            counts.get("timeout", 0)
        if ran < max(args.min_clean, args.min_mixed):
            continue                     # not enough evidence to say anything
        blocked = sum(v for k, v in counts.items() if k.startswith("blocked"))
        bad = counts.get("fail", 0) + counts.get("timeout", 0)
        passes = counts.get("pass", 0)
        stage, _n = (stages[(fam, solver, physics)].most_common(1) or
                     [("solver", 0)])[0]
        entry = {
            "family": fam, "solver": solver, "physics": physics,
            "runs": ran, "pass": passes, "fail": counts.get("fail", 0),
            "timeout": counts.get("timeout", 0), "blocked": blocked,
            "stage": stage,
            "samples": samples[(fam, solver, physics)],
        }
        if passes == 0 and bad >= args.min_clean:
            entry.update({
                "verdict": "incompatible",
                "reason": f"incompatible.runtime.{stage}",
                "message": (
                    f"{fam} has failed on every observed deck with the solver "
                    f"'{solver}' and physics ({', '.join(physics)}): "
                    f"{bad} of {ran} runs did not converge or aborted, none "
                    "passed. The run stage refuses it up front -- use built-in "
                    "GEOS, or pick a different model for this deck."),
            })
        elif passes and bad >= args.min_mixed:
            entry.update({
                "verdict": "limited",
                "reason": f"limited.runtime.{stage}",
                "message": (
                    f"{fam} on the solver '{solver}' with physics "
                    f"({', '.join(physics)}) is unreliable: {bad} of {ran} "
                    f"observed runs failed, {passes} passed. The panel still "
                    "offers it, labelled -- expect a non-convergence."),
            })
        else:
            continue
        out.append(entry)

    payload = {"version": _VERSION, "signatures": out}
    path = Path(args.out)
    path.write_text(json.dumps(payload, indent=2) + "\n")
    refused = [e for e in out if e["verdict"] == "incompatible"]
    limited = [e for e in out if e["verdict"] == "limited"]
    print(f"wrote {path}: {len(out)} signatures "
          f"({len(refused)} refused, {len(limited)} limited)", flush=True)
    for e in refused:
        print(f"  REFUSE {e['family']:7s} {e['solver'][:40]:40s} "
              f"{e['fail'] + e['timeout']:3d}/{e['runs']:3d} "
              f"{e['reason']}")
    for e in limited:
        print(f"  LIMIT  {e['family']:7s} {e['solver'][:40]:40s} "
              f"{e['pass']}/{e['runs']} pass, {e['fail'] + e['timeout']} bad")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
