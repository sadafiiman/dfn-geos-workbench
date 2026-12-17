#!/usr/bin/env python3
"""Cluster the Phase-0 baseline results into a root-cause taxonomy.

Reads ``docs/refactor/baseline/census.json`` and ``matrix.jsonl`` (and, when
present, the per-run logs under ``docs/refactor/baseline/work/cases/*`` to
recover the GEOS error text), assigns each run a root-cause category, and writes
``taxonomy.json`` plus a Markdown summary.  This is the evidence behind
``docs/refactor/01-failure-taxonomy.md``.

Usage
-----
    python3 scripts/baseline_taxonomy.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Root causes, most specific first.  Each entry is (name, description).
CATEGORIES = [
    ("pass", "Ran to completion (rc=0) and wrote VTK output."),
    ("incompatible-physics",
     "Marmot/MFront selected but the deck has no solid the backend can stand "
     "in for (fluid-only, unsupported wrapper). Expected: the app must report "
     "this up front instead of failing."),
    ("missing-input-data",
     "The deck references mesh/table data the GEOS repository does not ship "
     "(GEOSDATA/, GEOSXDATA/, MULTIPHASE_TABLES/, $table_root$). Corpus gap."),
    ("build-limit",
     "The deck needs a capability this GEOS build was not compiled with "
     "(e.g. > 5 fluid components: GEOS_MAX_FLUID_COMPONENTS). Environment, "
     "not a physics mismatch."),
    ("model-load",
     "The external constitutive model could not be prepared or loaded "
     "(missing library/behaviour, compilation failure, unknown state variable, "
     "unregistered model)."),
    ("mesh-error",
     "Mesh construction or partitioning failed inside GEOS "
     "(e.g. redistributed3D->GetNumberOfCells() == 0)."),
    ("adapter-crash",
     "The external-model adapter (<Marmot>/<MFront>) crashed the solver "
     "(segmentation fault / signal 11 inside MarmotSolidModel / "
     "MFrontSolidModel, usually in a poroelastic or fractured region). "
     "Engine defect."),
    ("schema-drift",
     "The sample XML does not match this GEOS version's schema (unknown / "
     "invalid element, deprecated attribute, bad field/set target)."),
    ("solver-failure",
     "GEOS started but the nonlinear/linear solve did not converge, or the run "
     "exceeded its time budget."),
    ("output-not-written",
     "GEOS returned rc=0 but wrote no VTK/PVD — its <Events> do not target a "
     "VTK output, so nothing reaches ParaView. Violates the 'every run yields "
     "ParaView output' goal."),
    ("harness-error", "The baseline harness itself failed (a defect)."),
    ("geos-crash",
     "GEOS itself crashed (signal / segmentation fault) outside an external "
     "model adapter."),
    ("unknown", "Unclassified — needs manual triage."),
]

_ERROR_NEEDLES = ("***** error", "***** exception", "error:", "runtimeerror",
                  "exception", "abort", "not converge", "nonconverged",
                  "segmentation fault", "invalid", "could not open",
                  "cannot open", "not found", "unrecognized", "failed")


def _case_log(sample: str, family: str, work: Path) -> str:
    name = "base_" + hashlib.md5(f"{sample}::{family}".encode()).hexdigest()[:10]
    log = work / "cases" / name / "logs" / "run_geos.log"
    try:
        return log.read_text(errors="replace")
    except OSError:
        return ""


def _excerpt(text: str, n: int = 15) -> str:
    lines = text.splitlines()
    strong = [i for i, l in enumerate(lines)
              if l.strip().startswith("*****") and
              ("rror" in l or "xception" in l)]
    if strong:
        i = strong[0]
    else:
        hits = [i for i, l in enumerate(lines)
                if any(nd in l.lower() for nd in _ERROR_NEEDLES)]
        i = hits[0] if hits else max(0, len(lines) - n)
    return "\n".join(lines[max(0, i - 1):i + n])


def categorize(row: dict, logtext: str) -> str:
    status = row.get("status", "")
    low = logtext.lower()
    msg = (row.get("message") or "").lower()

    if status == "pass":
        return "pass"
    if status == "harness-error":
        return "harness-error"
    if status == "blocked-unsupported":
        return "incompatible-physics"
    if status == "blocked-files":
        return "missing-input-data"
    if status == "blocked-config":
        return "model-load"
    if status == "timeout":
        return "solver-failure"
    if status == "fail" and row.get("stage") == "output":
        return "output-not-written"

    blob = low + " " + msg
    if any(n in blob for n in ("m_numcomponents", "max_fluid_components",
                               "supports at most", "rebuild with",
                               "was not compiled with")):
        return "build-limit"
    if "redistributed3d" in blob:
        return "mesh-error"
    if any(n in blob for n in ("segmentation fault", "signal encountered",
                               "signal handler", "signal error",
                               "externaterror", "externallerror",
                               "externalerror")):
        if "marmot" in blob or "mfront" in blob:
            return "adapter-crash"
        return "geos-crash"
    for needle in ("could not open", "not a recognized extension",
                   "geosdata", "geosxdata", "multiphase_tables", "table_root",
                   "cannot open file", "no such file or directory"):
        if needle in blob:
            return "missing-input-data"
    for needle in ("nonconverged solutions not allowed", "nonconverged",
                   "not converge", "did not converge", "failed to converge",
                   "convergence not achieved"):
        if needle in blob:
            return "solver-failure"
    for needle in ("cannot load behaviour", "cannot open shared object",
                   "unknown state variable", "constitutive model was not "
                   "dispatched", "undefined symbol", "not registered",
                   "failed to load", "no library", "materialproperties",
                   "unknown behaviour", "cannot load"):
        if needle in blob:
            return "model-load"
    for needle in ("not a valid", "unexpected element", "parse error",
                   "schema", "unrecognized", "no such attribute",
                   "error parsing", "invalid attribute", "attribute is not",
                   "error validating", "unknown element",
                   "global ids strictly required", "useglobalid"):
        if needle in blob:
            return "schema-drift"
    for needle in ("linear solver", "residual", "diverged", "solver"):
        if needle in blob:
            return "solver-failure"
    return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--census", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "census.json"))
    ap.add_argument("--matrix", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "matrix.jsonl"))
    ap.add_argument("--work", default=str(ROOT / "docs" / "refactor" /
                                          "baseline" / "work"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "refactor" /
                                         "baseline" / "taxonomy.json"))
    args = ap.parse_args()

    census_data = json.load(open(args.census))
    census = {r["sample"]: r for r in census_data["decks"]}
    work = Path(args.work)

    rows: list[dict] = []
    for line in Path(args.matrix).read_text(errors="ignore").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    seen: dict[tuple, dict] = {}
    for r in rows:
        seen[(r.get("sample"), r.get("model_family"))] = r
    rows = list(seen.values())

    for r in rows:
        logtext = r.get("error_excerpt") or ""
        if not logtext:
            logtext = _case_log(r.get("sample", ""), r.get("model_family", ""),
                                work)
        r["category"] = categorize(r, logtext)
        r["error_excerpt"] = _excerpt(logtext) if logtext else ""
        # carry the raw log tail too, so the report has evidence
        if not r.get("log_tail") and logtext:
            r["log_tail"] = logtext

    by_cat = Counter(r["category"] for r in rows)
    by_family: dict[str, Counter] = defaultdict(Counter)
    by_geos: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        by_family[r.get("model_family", "?")][r["category"]] += 1
        by_geos[r.get("geos_family", "?")][r["category"]] += 1

    summary = {
        "runs": len(rows),
        "decks": len({r.get("sample") for r in rows}),
        "by_category": dict(by_cat.most_common()),
        "by_model_family": {k: dict(v.most_common())
                            for k, v in sorted(by_family.items())},
        "by_geos_family": {k: dict(v.most_common())
                           for k, v in sorted(by_geos.items())},
        "category_notes": {name: desc for name, desc in CATEGORIES},
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"summary": summary, "runs": rows},
                                         indent=2))

    print(json.dumps(summary["by_category"], indent=2))
    print()
    for fam, counts in summary["by_model_family"].items():
        total = sum(counts.values())
        ok = counts.get("pass", 0)
        other = ", ".join(f"{k}={v}" for k, v in counts.items() if k != "pass")
        print(f"  {fam:8s} {ok:4d}/{total:4d} pass   {other}")
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
