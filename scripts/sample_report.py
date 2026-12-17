#!/usr/bin/env python3
"""Per-sample readiness report from ``GEOS/inputFiles``.

For every runnable deck it answers three questions:

1. **What does it depend on?** — the ``<Included>`` XML fragments and the
   external mesh/table files it points at (present or missing).
2. **Can the panel's Quick process start it?** — yes as a single XML, yes if
   the listed files are uploaded together, or no (data the repo does not ship).
3. **What can each constitutive family do?** — per (builtin / marmot / mfront)
   the compatibility verdict + reason, and the observed runtime result when a
   matrix has been run.

Writes ``docs/SAMPLE_READINESS.md`` (+ ``.csv`` and ``.json``).

    python3 scripts/sample_report.py
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import catalog as C, compat, loader, registries as R  # noqa: E402
from scripts.baseline_matrix import runnable_decks  # noqa: E402

FAMILIES = ("builtin", "marmot", "mfront")
_FILE_RE = re.compile(
    r'\b(file|files|tableFiles|rockTableFiles|fluidTableFiles|voxelFile|'
    r'coordinateFiles|particleFile|OBLOperatorsTableFile)\s*=\s*"([^"]*)"', re.I)
_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')

_BADGE = {"compatible": "pass", "limited": "limited", "incompatible": "no"}
# Colored status for the Markdown report (GitHub strips inline CSS, so circles).
_EMOJI = {"compatible": "🟢", "limited": "🟡", "incompatible": "🔴"}
_RUN_EMOJI = {"pass": "✅", "fail": "❌", "timeout": "⏱", "harness-error": "⚠"}

# Observed runtime statuses that override a static "compatible"/"limited".
_RUNTIME_STAGE = {"fail": "solver", "timeout": "timeout",
                  "harness-error": "harness"}


def reconcile(verdict: str, reason: str, run: str,
              stage: str = "") -> tuple[str, str]:
    """Fold an observed run into the static verdict.

    The engine predicts; the local matrix observes.  A family the engine calls
    ``compatible``/``limited`` but that actually failed (or was refused) at
    runtime is reported as ``incompatible`` with a ``incompatible.runtime.*``
    reason — the readiness report must not claim "compatible" for a deck that
    does not run.  A ``pass`` (or no run yet) keeps the engine's verdict.
    """
    if verdict == "incompatible" or run in ("", "pass"):
        return verdict, reason
    if run.startswith("blocked"):
        return "incompatible", "incompatible.runtime.blocked"
    return "incompatible", f"incompatible.runtime.{stage or _RUNTIME_STAGE.get(run, 'solver')}"


def _badge(verdict: str) -> str:
    return f"{_EMOJI.get(verdict, '⚪')} {verdict}"


def _run_cell(r: dict) -> str:
    cells = []
    for fam in FAMILIES:
        st = r.get(f"{fam}_run") or ""
        if not st:
            cells.append("·")
        elif st.startswith("blocked"):
            cells.append("🚫")
        else:
            cells.append(_RUN_EMOJI.get(st, st[:1]))
    return " ".join(cells)


def _split_refs(value: str) -> list[str]:
    return [x.strip().strip("'\"")
            for x in re.split(r"[,\s]+", (value or "").strip().strip("{}"))
            if x.strip()]


def dependencies(deck: Path, inputs: Path) -> dict:
    ld = loader.load(deck)
    base = deck.parent
    includes = sorted({f.name for f in ld.files
                       if f.resolve() != deck.resolve()})
    refs: list[str] = []
    for f in ld.files:
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for _a, value in _FILE_RE.findall(text):
            refs.extend(_split_refs(value))
    needed, missing = [], []
    seen: set[str] = set()
    for ref in refs:
        if not ref or ref in seen or ref.startswith(("/", "\\")) or "://" in ref:
            continue
        if ref.lower().endswith(".xml"):
            continue                 # an include, listed separately
        seen.add(ref)
        if "$" in ref:
            missing.append(ref)
        elif (base / ref).is_file() or (inputs / ref).is_file():
            needed.append(ref)
        else:
            missing.append(ref)
    return {"includes": includes, "data": sorted(needed),
            "missing": sorted(missing),
            "unresolved_params": ld.unresolved}


def readiness(deps: dict) -> str:
    if deps["missing"]:
        return f"no — missing data: {', '.join(deps['missing'][:3])}"
    extra = len(deps["includes"]) + len(deps["data"])
    if extra == 0:
        return "yes — single XML"
    return f"yes — upload the XML + {extra} file(s)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--matrix", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "matrix.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "SAMPLE_READINESS.md"))
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    marmot = {d.id: d for d in R.marmot_registry()}
    mfront = {}
    try:
        from panel import mfront_catalog as CAT
        mfront = {d.id: d for d in R.mfront_registry(behaviours=CAT.CATALOG)}
    except Exception:  # noqa: BLE001
        pass

    # observed runtime results, when a matrix exists
    observed: dict[tuple, dict] = {}
    if Path(args.matrix).is_file():
        for line in Path(args.matrix).read_text(errors="ignore").splitlines():
            try:
                r = json.loads(line)
                observed[(r["sample"], r["model_family"])] = r
            except (ValueError, KeyError):
                pass

    rows = []
    for deck in runnable_decks(inputs):
        sample = str(deck.relative_to(inputs))
        deps = dependencies(deck, inputs)
        cat = C.build(loader.load(deck), sample=sample, base=deck.parent)
        row = {"sample": sample, "family": sample.split("/")[0],
               "physics": ",".join(cat.physics),
               "solid": ",".join(cat.solid_models) or "none",
               "deps_xml": len(deps["includes"]),
               "deps_data": len(deps["data"]),
               "upload": deps["includes"] + deps["data"],
               "missing": deps["missing"],
               "quick_process": readiness(deps),
               }
        for fam in FAMILIES:
            model = marmot.get("LinearElastic") if fam == "marmot" else (
                mfront.get("IsotropicLinearElasticity") if fam == "mfront"
                else None)
            v = compat.evaluate(cat, fam, model)
            obs = observed.get((sample, fam))
            run = obs["status"] if obs else ""
            verdict, reason = reconcile(v.verdict, v.reason, run,
                                        (obs or {}).get("stage", ""))
            row[f"{fam}_predicted"] = v.verdict
            row[f"{fam}_verdict"] = verdict
            row[f"{fam}_reason"] = reason
            row[f"{fam}_run"] = run
        rows.append(row)

    # ---- markdown ------------------------------------------------------
    quickable = sum(1 for r in rows if r["quick_process"].startswith("yes"))
    single = sum(1 for r in rows if r["quick_process"] == "yes — single XML")
    blocked = len(rows) - quickable
    by_family = defaultdict(Counter)
    for r in rows:
        for fam in FAMILIES:
            by_family[fam][r[f"{fam}_verdict"]] += 1

    def last_run(r: dict) -> str:
        return _run_cell(r)

    out = io.StringIO()
    w = out.write
    w("# GEOS `inputFiles` — sample readiness report\n\n")
    w(f"Every runnable deck under `GEOS/inputFiles` ({len(rows)}), with its "
      "dependencies, whether the panel's **Quick process** can start it, and "
      "what **built-in GEOS / Marmot / MFront** can do.\n\n")
    w("**How to read it**\n\n")
    w("- **Quick process** — `yes — single XML` (drop just the deck), "
      "`yes — upload the XML + N file(s)` (upload the listed files with it), or "
      "`no — missing data` (the corpus omits a mesh/table).\n")
    w("- **Verdict** — 🟢 `compatible` runs as-is; 🟡 `limited` runs with a "
      "labelled approximation; 🔴 `incompatible` cannot run for that family "
      "(the reason is shown).\n")
    w("- **run (b/m/f)** — the observed runtime status from the last local "
      "matrix: ✅ pass · ❌ fail · ⏱ timeout · 🚫 blocked · `·` not run yet.\n")
    w("- Where a local run exists, the verdict reflects the **observation**, not "
      "just the engine's prediction: a family the engine calls compatible but "
      "that actually failed is 🔴 `incompatible` with a `runtime.*` reason. "
      "Columns without a run are the engine's **prediction** and may still be "
      "optimistic.\n")
    w("- A colored **HTML** version (real green/red) is written alongside this "
      "file: `SAMPLE_READINESS.html`.\n\n")

    w("## Summary\n\n")
    w(f"* decks: **{len(rows)}**  ·  quick-process-able: **{quickable}** "
      f"(**{single}** as a single XML)  ·  blocked (missing data): "
      f"**{blocked}**\n\n")
    w("| family | 🟢 compatible | 🟡 limited | 🔴 incompatible |\n"
      "|---|---:|---:|---:|\n")
    for fam in FAMILIES:
        c = by_family[fam]
        w(f"| {fam} | {c.get('compatible', 0)} | {c.get('limited', 0)} | "
          f"{c.get('incompatible', 0)} |\n")

    # observed runtime, when a matrix exists — the evidence behind the verdicts
    obs_counts = defaultdict(Counter)
    haveRun = any(r[f"{fam}_run"] for r in rows for fam in FAMILIES)
    if haveRun:
        for r in rows:
            for fam in FAMILIES:
                if r[f"{fam}_run"]:
                    obs_counts[fam][r[f"{fam}_run"]] += 1
        w("\n*Observed in the last local matrix* — where a run exists, the "
          "verdict above already reflects it.\n\n")
        w("| family | ✅ pass | ❌ fail | ⏱ timeout | 🚫 blocked |\n"
          "|---|---:|---:|---:|---:|\n")
        for fam in FAMILIES:
            c = obs_counts[fam]
            blk = sum(v for k, v in c.items() if k.startswith("blocked"))
            w(f"| {fam} | {c.get('pass', 0)} | {c.get('fail', 0)} | "
              f"{c.get('timeout', 0)} | {blk} |\n")
    w("\n## Per-deck detail\n\n")
    w("| deck | deps | quick process | built-in | marmot | mfront | "
      "run (b/m/f) | marmot/mfront reason |\n|---|---:|---|---|---|---|---|---|\n")
    for r in sorted(rows, key=lambda x: x["sample"]):
        deps = f"{r['deps_xml']} xml, {r['deps_data']} data"
        if r["missing"]:
            deps += f", **{len(r['missing'])} missing**"
        reason = (r["marmot_reason"] if r["marmot_verdict"] != "compatible"
                  else r["mfront_reason"])
        w(f"| `{r['sample']}` | {deps} | {r['quick_process']} | "
          f"{_badge(r['builtin_verdict'])} | {_badge(r['marmot_verdict'])} | "
          f"{_badge(r['mfront_verdict'])} | {last_run(r)} | {reason} |\n")

    Path(args.out).write_text(out.getvalue())
    print(f"wrote {args.out}")

    # ---- colored HTML (real green/red) --------------------------------
    def esc(s):
        return (str(s).replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;"))

    h = io.StringIO()
    h.write("<!doctype html><html><head><meta charset='utf-8'>"
            "<title>GEOS inputFiles — sample readiness</title><style>"
            "body{font-family:system-ui,sans-serif;margin:1.5em;color:#222}"
            "table{border-collapse:collapse;font-size:12px}"
            "th,td{border:1px solid #d0d7de;padding:3px 6px}"
            "th{background:#f6f8fa;position:sticky;top:0}"
            ".compat{color:#0a7d28;font-weight:600}"
            ".limited{color:#b8860b;font-weight:600}"
            ".no{color:#b00020;font-weight:600}"
            "td.mono,th.mono{font-family:ui-monospace,monospace}"
            "tr.no td{background:#fff5f5}</style></head><body>")
    h.write("<h1>GEOS <code>inputFiles</code> — sample readiness</h1>")
    h.write(f"<p>{len(rows)} decks · quick-process-able <b>{quickable}</b> "
            f"(<b>{single}</b> single XML) · blocked <b>{blocked}</b></p>")
    h.write("<p><span class='compat'>compatible</span> runs · "
            "<span class='limited'>limited</span> labelled approximation · "
            "<span class='no'>incompatible</span> cannot run<br>"
            "Verdicts reflect the last local run where one exists "
            "(<code>runtime.*</code>); otherwise they are the engine's "
            "prediction.</p>")
    h.write("<table><thead><tr><th>deck</th><th>deps</th>"
            "<th>quick process</th><th>built-in</th><th>marmot</th>"
            "<th>mfront</th><th>run (b/m/f)</th><th>reason</th></tr></thead>"
            "<tbody>")
    cls = {"compatible": "compat", "limited": "limited", "incompatible": "no"}
    for r in sorted(rows, key=lambda x: x["sample"]):
        deps = f"{r['deps_xml']} xml, {r['deps_data']} data"
        if r["missing"]:
            deps += f", {len(r['missing'])} missing"
        reason = (r["marmot_reason"] if r["marmot_verdict"] != "compatible"
                  else r["mfront_reason"])
        h.write("<tr>")
        h.write(f"<td class='mono'>{esc(r['sample'])}</td><td>{esc(deps)}</td>"
                f"<td>{esc(r['quick_process'])}</td>")
        for fam in FAMILIES:
            v = r[f"{fam}_verdict"]
            h.write(f"<td class='{cls.get(v,'')}'>{esc(v)}</td>")
        h.write(f"<td>{_run_cell(r)}</td><td>{esc(reason)}</td></tr>")
    h.write("</tbody></table></body></html>")
    html_path = Path(args.out).with_suffix(".html")
    html_path.write_text(h.getvalue())
    print(f"wrote {html_path}")

    csv_path = Path(args.out).with_suffix(".csv")
    cols = ["sample", "family", "physics", "solid", "quick_process",
            "builtin_verdict", "builtin_predicted", "marmot_verdict",
            "marmot_predicted", "marmot_reason", "mfront_verdict",
            "mfront_predicted", "mfront_reason", "builtin_run", "marmot_run",
            "mfront_run", "upload", "missing"]
    with csv_path.open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        for r in rows:
            rr = dict(r)
            rr["upload"] = ";".join(r["upload"])
            rr["missing"] = ";".join(r["missing"])
            wr.writerow(rr)
    print(f"wrote {csv_path}")

    json_path = Path(args.out).with_suffix(".json")
    json_path.write_text(json.dumps(
        {"summary": {"decks": len(rows), "quick_process_able": quickable,
                     "single_xml": single, "blocked": blocked,
                     "verdicts": {f: dict(by_family[f]) for f in FAMILIES}},
         "decks": rows}, indent=2))
    print(f"wrote {json_path}")
    print(f"decks={len(rows)}  quick-process-able={quickable}  "
          f"blocked={blocked}")
    for fam in FAMILIES:
        c = by_family[fam]
        print(f"  {fam:8s} compatible={c.get('compatible',0)} "
              f"limited={c.get('limited',0)} incompatible={c.get('incompatible',0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
