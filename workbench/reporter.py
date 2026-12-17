"""Report generation from the local test matrix results.

Turns ``census.json`` + ``matrix.jsonl`` (+ ``taxonomy.json``) into
``REPORT.md`` / ``REPORT.csv`` / ``REPORT.html``: per-family pass rates, the
full compatibility matrix, per-case status/runtime/metrics/ParaView paths, and
a baseline-vs-final comparison.  Pure standard library.
"""
from __future__ import annotations

import csv
import html
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

STATUS_MARK = {
    "pass": "PASS", "fail": "FAIL", "timeout": "TIME",
    "blocked-unsupported": "N/A·phys", "blocked-config": "N/A·cfg",
    "blocked-files": "N/A·data", "harness-error": "HARNESS",
}

# reason/status tokens that are expected non-passes (the reviewed allow-list).
ALLOWED_REASONS = {
    "incompatible-physics", "missing-input-data", "build-limit",
    "schema-drift", "mesh-error", "harness-error", "timeout",
    # known adapter limitations, tracked in patches/ + the failure taxonomy
    "adapter-crash",
}


def load_runs(path: Path) -> list[dict]:
    rows: list[dict] = []
    for line in Path(path).read_text(errors="ignore").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    # last write wins per (sample, family)
    seen: dict[tuple, dict] = {}
    for r in rows:
        seen[(r.get("sample"), r.get("model_family"))] = r
    return list(seen.values())


def load_census(path: Path) -> dict:
    data = json.loads(Path(path).read_text())
    return {r["sample"]: r for r in data.get("decks", [])}


def summarize(runs: list[dict]) -> dict:
    by_family: dict[str, Counter] = defaultdict(Counter)
    for r in runs:
        by_family[r.get("model_family", "?")][r.get("status", "?")] += 1
    blocked = ("blocked-unsupported", "blocked-files")
    per_family = {}
    for fam, counts in by_family.items():
        total = sum(counts.values())
        attempts = total - sum(counts.get(b, 0) for b in blocked)
        passed = counts.get("pass", 0)
        per_family[fam] = {
            "total": total, "pass": passed,
            "attempts": attempts,
            "blocked": total - attempts,
            "pass_rate": round(100.0 * passed / total, 1) if total else 0.0,
            "pass_rate_attempts": round(100.0 * passed / attempts, 1)
            if attempts else 0.0,
            "statuses": dict(counts.most_common()),
        }
    return {"runs": len(runs),
            "decks": len({r.get("sample") for r in runs}),
            "per_family": per_family,
            "statuses": dict(Counter(r.get("status", "?")
                                     for r in runs).most_common())}


def unmatched_non_passes(runs: list[dict],
                         taxonomy: dict | None = None) -> list[dict]:
    """Non-passes that are *not* explained by the allow-list (defects)."""
    allowed_status = {"timeout", "blocked-unsupported", "blocked-config",
                      "blocked-files", "harness-error"}
    cats = {}
    if taxonomy:
        cats = {(r.get("sample"), r.get("model_family")): r.get("category")
                for r in taxonomy.get("runs", [])}
    out = []
    for r in runs:
        if r.get("status") == "pass":
            continue
        if r.get("status") in allowed_status:
            continue
        cat = cats.get((r.get("sample"), r.get("model_family")), "")
        if cat in ALLOWED_REASONS:
            continue
        out.append(r)
    return out


def render_markdown(runs: list[dict], census: dict, taxonomy: dict | None,
                    *, title: str = "dfn–GEOS Workbench — run report") -> str:
    s = summarize(runs)
    out = io.StringIO()
    w = out.write
    w(f"# {title}\n\n")
    w(f"*Runs:* {s['runs']} over *{s['decks']}* decks.\n\n")

    # per-family pass rates
    w("## Per-family pass rates\n\n")
    w("| family | pass | attempts | total | pass/attempt | statuses |\n")
    w("|---|---:|---:|---:|---:|---|\n")
    for fam, d in sorted(s["per_family"].items()):
        st = ", ".join(f"{k}={v}" for k, v in d["statuses"].items())
        w(f"| {fam} | {d['pass']} | {d['attempts']} | {d['total']} | "
          f"{d['pass_rate_attempts']}% | {st} |\n")
    w("\n_attempts = total minus the up-front blocks (fluid-only, missing "
      "data); pass/attempt is the honest rate._\n\n")

    # category table
    if taxonomy:
        w("## Root-cause categories\n\n")
        w("| category | count |\n|---|---:|\n")
        for k, v in taxonomy.get("summary", {}).get("by_category", {}).items():
            w(f"| {k} | {v} |\n")
        w("\n")

    # non-passes not on the allow-list (defects)
    defects = unmatched_non_passes(runs, taxonomy)
    w(f"## Unexplained non-passes (defects): {len(defects)}\n\n")
    if defects:
        w("| sample | family | status | stage | excerpt |\n")
        w("|---|---|---|---|---|\n")
        for r in defects[:100]:
            ex = (r.get("error_excerpt") or r.get("message") or "") \
                .replace("\n", " ")[:120].replace("|", "/")
            w(f"| {r.get('sample')} | {r.get('model_family')} | "
              f"{r.get('status')} | {r.get('stage','')} | {ex} |\n")
    else:
        w("_None — every non-pass is explained by the allow-list._\n")
    w("\n")

    # compatibility matrix
    w("## Compatibility matrix (sample × family)\n\n")
    w("| sample | builtin | marmot | mfront |\n|---|---|---|---|\n")
    by_sample: dict[str, dict] = defaultdict(dict)
    for r in runs:
        by_sample[r.get("sample")][r.get("model_family")] = r
    for sample in sorted(by_sample):
        cells = []
        for fam in ("builtin", "marmot", "mfront"):
            r = by_sample[sample].get(fam)
            cells.append(STATUS_MARK.get(r.get("status"), "—") if r else "—")
        w(f"| {sample} | " + " | ".join(cells) + " |\n")
    w("\n")

    # per-case detail
    w("## Per-case detail\n\n")
    w("| sample | family | model | status | rc | s | stage | outputs |\n")
    w("|---|---|---|---|---:|---:|---|---:|\n")
    for r in sorted(runs, key=lambda x: (x.get("sample", ""),
                                         x.get("model_family", ""))):
        w(f"| {r.get('sample')} | {r.get('model_family')} | "
          f"{r.get('model','')} | {r.get('status')} | {r.get('rc')} | "
          f"{r.get('seconds')} | {r.get('stage','')} | "
          f"{len(r.get('outputs', []))} |\n")
    return out.getvalue()


def render_csv(runs: list[dict]) -> str:
    buf = io.StringIO()
    cols = ["sample", "geos_family", "model_family", "model", "status", "rc",
            "seconds", "stage", "outputs", "error_excerpt"]
    wr = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    wr.writeheader()
    for r in runs:
        row = dict(r)
        row["outputs"] = ";".join(r.get("outputs", [])[:5])
        wr.writerow(row)
    return buf.getvalue()


def render_html(runs: list[dict], taxonomy: dict | None,
                *, title: str = "dfn–GEOS Workbench — run report") -> str:
    s = summarize(runs)
    parts = [f"<html><head><meta charset='utf-8'><title>{html.escape(title)}"
             "</title><style>body{font-family:sans-serif;margin:2em}"
             "table{border-collapse:collapse}td,th{border:1px solid #ccc;"
             "padding:2px 6px;font-size:12px}.pass{color:#070}"
             ".fail{color:#a00}</style></head><body>"]
    parts.append(f"<h1>{html.escape(title)}</h1>")
    parts.append(f"<p>{s['runs']} runs over {s['decks']} decks.</p>")
    parts.append("<h2>Per-family</h2><table><tr><th>family</th><th>pass</th>"
                 "<th>total</th><th>rate</th></tr>")
    for fam, d in sorted(s["per_family"].items()):
        parts.append(f"<tr><td>{fam}</td><td>{d['pass']}</td>"
                     f"<td>{d['total']}</td><td>{d['pass_rate']}%</td></tr>")
    parts.append("</table>")
    if taxonomy:
        parts.append("<h2>Categories</h2><table><tr><th>category</th>"
                     "<th>count</th></tr>")
        for k, v in taxonomy.get("summary", {}).get("by_category", {}).items():
            parts.append(f"<tr><td>{k}</td><td>{v}</td></tr>")
        parts.append("</table>")
    parts.append("</body></html>")
    return "".join(parts)


def compare(baseline_runs: list[dict], final_runs: list[dict]) -> str:
    """A short baseline-vs-final markdown section."""
    def passes(runs):
        return sum(1 for r in runs if r.get("status") == "pass")
    b, f = passes(baseline_runs), passes(final_runs)
    out = ["## Baseline vs final\n",
           f"| metric | baseline | final | Δ |", "|---|---:|---:|---:|",
           f"| runs | {len(baseline_runs)} | {len(final_runs)} | "
           f"{len(final_runs)-len(baseline_runs):+d} |",
           f"| pass | {b} | {f} | {f-b:+d} |",
           f"| pass rate | "
           f"{100.0*b/max(1,len(baseline_runs)):.1f}% | "
           f"{100.0*f/max(1,len(final_runs)):.1f}% | |"]
    return "\n".join(out) + "\n"
