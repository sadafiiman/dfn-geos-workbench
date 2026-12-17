#!/usr/bin/env python3
"""Per-model compatibility documents from ``GEOS/inputFiles``.

The readiness report is *per deck*; this is its inverse — *per model*.  For
every constitutive model the panel can offer (built-in GEOS solids, Marmot
models, MFront behaviours) it writes one document listing:

* the model's identity and **configuration** (property names, units, defaults,
  strain, how the panel applies it);
* the corpus decks it is **compatible** / **limited** with, with each deck's
  GEOS solver, physics, quick-process dependencies and the concrete property
  mapping the panel would write;
* the decks it is **incompatible** with, grouped by reason.

Observed runtime results from the local matrix are folded in where present.

    python3 scripts/model_report.py \
        --inputs ../GEOS/inputFiles \
        --out docs/models

Writes ``docs/models/README.md`` (index) plus one ``<Family>__<Model>.md`` per
model.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench import (catalog as C, compat, converter as CV, loader,  # noqa: E402
                       registries as R)
from panel.constitutive import REPLACEABLE_SOLIDS  # noqa: E402
from scripts.baseline_matrix import runnable_decks  # noqa: E402
from scripts.sample_report import dependencies, readiness  # noqa: E402

FAMILY_LABEL = {"builtin": "Built-in GEOS", "marmot": "Marmot",
                "mfront": "MFront"}
_RUN_EMOJI = {"pass": "✅", "fail": "❌", "timeout": "⏱", "harness-error": "⚠"}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "model"


def _schema_path() -> Path | None:
    from panel.webapp import _schema_path as sp
    return sp()


def model_descriptors() -> list:
    """Every model the panel can offer, deduped, in family order."""
    from panel import mfront_catalog as CAT
    from panel import materials as MAT
    out = []
    xsd = _schema_path()
    if xsd:
        builtin = [d for d in R.builtin_registry(xsd)
                   if d.id in REPLACEABLE_SOLIDS]
        out.extend(sorted(builtin, key=lambda d: d.id))
    out.extend(R.marmot_registry())
    try:
        out.extend(R.mfront_registry(behaviours=CAT.CATALOG))
    except Exception:  # noqa: BLE001
        pass
    # the OGS Hoek–Brown behaviour ships in the solver image (not the catalog)
    hb = getattr(MAT, "HOEK_BROWN", None)
    if isinstance(hb, dict) and hb.get("behaviour"):
        out.append(R.ModelDescriptor(
            id=hb["behaviour"], family="mfront",
            label="Hoek–Brown C2 (in the solver image)",
            parameters=[], strain="", source="mfront/image",
            notes="ships in dfn-geos-mat", inelastic=True))
    return out


def _prop_rows(desc) -> list[str]:
    rows = []
    for i, p in enumerate(desc.parameters or []):
        rng = ""
        if p.min is not None or p.max is not None:
            rng = f"{'' if p.min is None else p.min} … " \
                  f"{'' if p.max is None else p.max}"
        rows.append(f"| {i} | `{p.name}` | {p.unit or '—'} | "
                    f"{p.default or '—'} | {rng or '—'} | "
                    f"{'yes' if p.required else ''} |")
    return rows


def _deck_config(desc, cat) -> str:
    """The concrete property mapping the panel would write for this deck."""
    solids = [c for c in cat.constitutive if c.tag in REPLACEABLE_SOLIDS]
    if not solids:
        return "—"
    attrib = solids[0].params
    if desc.family == "marmot":
        props, defaulted = CV._marmot_properties(desc.id, attrib)
        if props is None:
            props = "(needs its full property list)"
        if defaulted:
            props += "  _(defaults: " + ", ".join(defaulted) + ")_"
        return props
    if desc.family == "mfront":
        props = CV._mfront_properties("", attrib)
        return props or "(no E;nu in the deck)"
    # built-in: the deck's own parameters of this model
    entry = next((c for c in cat.constitutive if c.tag == desc.id), None)
    if entry is None:
        return "—"
    skip = {"name"}
    return ";".join(f"{k}={v}" for k, v in entry.params.items() if k not in skip)


def _run_of(observed, sample, family, model_id="") -> str:
    """Observed status for this (deck, family, *model*) — not just the family.

    The matrix stores the concrete model; a run of Marmot LinearElastic must not
    be shown as evidence for Marmot VONMISES.
    """
    st = observed.get((sample, family, model_id)) \
        or observed.get((sample, family, ""))
    if not st:
        return "·"
    if st.startswith("blocked"):
        return "🚫"
    return _RUN_EMOJI.get(st, st)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--matrix", default=str(ROOT / "docs" / "refactor" /
                                            "baseline" / "matrix.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "models"))
    ap.add_argument("--limit", type=int, default=0,
                    help="max compatible decks listed per model (0 = all)")
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    observed: dict[tuple, str] = {}
    if Path(args.matrix).is_file():
        from panel import mfront_catalog as _CAT
        for line in Path(args.matrix).read_text(errors="ignore").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            fam = r.get("model_family")
            if not fam:
                continue
            # the matrix's "model" is the concrete name; the MFront default
            # behaviour has none, so normalize it to the catalog default.
            model = r.get("model") or ""
            if fam == "mfront" and (not model or model == "mfront"):
                model = _CAT.DEFAULT
            observed[(r["sample"], fam, model)] = r["status"]

    descriptors = model_descriptors()
    print(f"{len(descriptors)} models; scanning {args.inputs} ...", flush=True)

    # one pass over the corpus: catalog + deps per deck
    decks = runnable_decks(inputs)
    corpus = []
    for deck in decks:
        sample = str(deck.relative_to(inputs))
        cat = C.build(loader.load(deck), sample=sample, base=deck.parent)
        corpus.append({
            "sample": sample, "cat": cat,
            "deps": dependencies(deck, inputs),
            "declared": {c.tag for c in cat.constitutive},
        })

    index = []
    for desc in descriptors:
        fam = desc.family
        compat_decks, limited_decks = [], []
        reasons = Counter()
        examples: dict[str, list[str]] = defaultdict(list)
        for row in corpus:
            sample, cat = row["sample"], row["cat"]
            if fam == "builtin":
                if desc.id not in row["declared"]:
                    continue
                v = compat.evaluate(cat, "builtin")
            else:
                v = compat.evaluate(cat, fam, desc)
            if v.verdict == "incompatible":
                reasons[v.reason] += 1
                if len(examples[v.reason]) < 4:
                    examples[v.reason].append(sample)
                continue
            entry = {
                "sample": sample, "cat": cat, "deps": row["deps"],
                "reason": v.reason, "message": v.message,
                "run": _run_of(observed, sample, fam, desc.id),
            }
            (limited_decks if v.verdict == "limited"
             else compat_decks).append(entry)

        doc = _render_model(desc, compat_decks, limited_decks, reasons,
                            examples, args.limit)
        name = f"{_slug(FAMILY_LABEL.get(fam, fam))}__{_slug(desc.id)}.md"
        (out / name).write_text(doc)
        index.append((desc, name, len(compat_decks), len(limited_decks),
                      sum(reasons.values())))
        print(f"  {fam:8s} {desc.id:34s} compatible={len(compat_decks):3d} "
              f"limited={len(limited_decks):3d} "
              f"incompatible={sum(reasons.values()):3d}")

    (out / "README.md").write_text(
        _render_index(index, len(corpus), args.inputs))
    print(f"wrote {out}/README.md and {len(index)} model documents")
    return 0


def _render_index(index, total_decks, inputs) -> str:
    lines = [
        "# Constitutive models × GEOS `inputFiles`", "",
        f"Per-model compatibility for the **{len(index)}** models the panel can "
        f"offer, derived from the **{total_decks}** runnable decks under "
        f"`{Path(inputs).name}`.", "",
        "**How to read a model document**", "",
        "- **Configuration** — the model's property list (names, units, "
        "defaults) and how the panel applies it to a deck.",
        "- **Compatible / limited** — the corpus decks the model can run, with "
        "each deck's GEOS solver, physics, quick-process dependencies and the "
        "concrete property mapping the panel would write.",
        "- **run** — the observed status from the last local matrix: "
        "✅ pass · ❌ fail · ⏱ timeout · 🚫 blocked · `·` not run.",
        "- **Incompatible** — grouped by reason, with example decks.", "",
        "| model | family | 🟢 compatible | 🟡 limited | 🔴 incompatible | "
        "document |", "|---|---|---:|---:|---:|---|",
    ]
    for desc, name, n_ok, n_lim, n_bad in index:
        lines.append(
            f"| `{desc.id}` | {FAMILY_LABEL.get(desc.family, desc.family)} | "
            f"{n_ok} | {n_lim} | {n_bad} | [{name}]({name}) |")
    lines.append("")
    lines += [
        "Generated by `scripts/model_report.py`.", ""]
    return "\n".join(lines)


def _model_table(entries, limit, show_config=True) -> list[str]:
    rows = ["| deck | solver | physics | quick process | configuration | run |",
            "|---|---|---|---|---|---|"]
    shown = entries if not limit else entries[:limit]
    for e in shown:
        cat = e["cat"]
        deps = e["deps"]
        solvers = ", ".join(cat.solvers) or "—"
        physics = ", ".join(cat.physics) or "—"
        quick = readiness(deps)
        rows.append(f"| `{e['sample']}` | {solvers} | {physics} | {quick} | "
                    f"{e.get('config', '—')} | {e['run']} |")
    if limit and len(entries) > limit:
        rows.append(f"| _… {len(entries) - limit} more_ | | | | | |")
    return rows


def _render_model(desc, compat_decks, limited_decks, reasons, examples,
                  limit) -> str:
    out = []
    fam = FAMILY_LABEL.get(desc.family, desc.family)
    out.append(f"# {fam} · `{desc.id}`")
    out.append("")
    if desc.label and desc.label != desc.id:
        out.append(f"_{desc.label}_")
        out.append("")
    out.append("## Configuration")
    out.append("")
    out.append(f"- **family**: `{desc.family}`")
    out.append(f"- **strain**: {desc.strain or '—'}")
    if desc.notes:
        out.append(f"- **notes**: {desc.notes}")
    if desc.family == "builtin":
        out.append("- **applied by**: the deck declares it — the panel edits "
                   "its parameters in place (no rewrite of the model type).")
    elif desc.family == "marmot":
        out.append("- **applied by**: replacing the deck's `<ElasticIsotropic>` "
                   "(name kept) with `<Marmot model=\"%s\">`." % desc.id)
    else:
        out.append("- **applied by**: replacing the deck's solid with "
                   "`<MFront>` and a compiled behaviour library.")
    if desc.parameters:
        out.append("")
        out.append("| # | property | unit | default | range | required |")
        out.append("|---:|---|---|---|---|---|")
        out.extend(_prop_rows(desc))
    else:
        out.append("- **properties**: none auto-mapped (needs its own list).")
    out.append("")

    def block(title, entries, note=""):
        out.append(f"## {title} ({len(entries)})")
        out.append("")
        if note:
            out.append(note)
            out.append("")
        if not entries:
            out.append("_None._")
            out.append("")
            return
        # fill the configuration column lazily (needs the catalog)
        for e in entries:
            e["config"] = _config_for(desc, e["cat"])
        out.extend(_model_table(entries, limit))
        out.append("")

    block("Compatible decks", compat_decks)
    block("Limited decks", limited_decks,
          "_Runs with a labelled approximation._")

    out.append(f"## Incompatible decks ({sum(reasons.values())})")
    out.append("")
    if reasons:
        out.append("| reason | decks | examples |")
        out.append("|---|---:|---|")
        for reason, count in reasons.most_common():
            ex = ", ".join(f"`{s}`" for s in examples[reason])
            out.append(f"| `{reason}` | {count} | {ex} |")
    else:
        out.append("_None._")
    out.append("")
    out.append("Generated by `scripts/model_report.py`.")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- config ---
_CONFIG_CACHE: dict = {}


def _config_for(desc, cat) -> str:
    key = (desc.id, desc.family, id(cat))
    if key in _CONFIG_CACHE:
        return _CONFIG_CACHE[key]
    cfg = _deck_config(desc, cat)
    _CONFIG_CACHE[key] = cfg
    return cfg


if __name__ == "__main__":
    raise SystemExit(main())
