#!/usr/bin/env python3
"""Phase-0 static census of every GEOS sample deck under ``GEOS/inputFiles``.

Runs the *current* panel XML loader (:mod:`panel.regions`) and the app's own
missing-file check (:func:`panel.jobs._missing_input_files`) over every runnable
deck and records, per deck:

* family (top-level directory under ``inputFiles``),
* solver tags and a derived physics category,
* mesh source (internal vs external, and the files it points at),
* element regions, their cell blocks and material lists,
* ``<Constitutive>`` entries (name, tag, backend, model, parameters),
* whether the deck is self-contained or needs data the repository does not ship.

The output is JSON and is the input to the failure taxonomy
(``docs/refactor/01-failure-taxonomy.md``).  It never runs GEOS — see
``scripts/baseline_matrix.py`` for the runtime half.

Usage
-----
    python3 scripts/baseline_census.py --inputs ../GEOS/inputFiles \
        --out docs/refactor/baseline/census.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from panel import regions as RG            # noqa: E402
from panel.jobs import _missing_input_files  # noqa: E402

# Solver tag -> coarse physics family.  Ordered: the first matching prefix wins,
# so more specific names must come before their generic prefix.
SOLVER_PHYSICS = (
    ("Hydrofracture", "hydraulic-fracturing"),
    ("ProppantTransport", "proppant"),
    ("FlowProppantTransport", "proppant"),
    ("SinglePhaseProppant", "proppant"),
    ("MultiphasePoromechanics", "poromechanics"),
    ("SinglePhasePoromechanics", "poromechanics"),
    ("PhaseFieldPoromechanics", "phase-field"),
    ("CompositionalMultiphaseReservoirPoromechanics", "poromechanics"),
    ("SinglePhaseReservoirPoromechanics", "poromechanics"),
    ("SinglePhasePoromechanicsConformingFractures", "poromechanics-fractures"),
    ("SinglePhasePoromechanicsEmbeddedFractures", "poromechanics-fractures"),
    ("MultiphasePoromechanicsConformingFractures", "poromechanics-fractures"),
    ("CompositionalMultiphaseReservoirPoromechanicsConformingFractures",
     "poromechanics-fractures"),
    ("OneWayCoupledFractureFlowContactMechanics", "contact"),
    ("SolidMechanicsLagrangeContact", "contact"),
    ("SolidMechanicsAugmentedLagrangianContact", "contact"),
    ("SolidMechanicsEmbeddedFractures", "solid-mechanics-fractures"),
    ("SolidMechanicsLagrangianFEM", "solid-mechanics"),
    ("SolidMechanics_MPM", "solid-mechanics"),
    ("ElasticSEM", "wave"),
    ("AcousticSEM", "wave"),
    ("AcousticElasticSEM", "wave"),
    ("AcousticFirstOrderSEM", "wave"),
    ("ElasticFirstOrderSEM", "wave"),
    ("AcousticVTISEM", "wave"),
    ("PhaseFieldDamageFEM", "phase-field"),
    ("PhaseFieldFracture", "phase-field"),
    ("SeismicityRate", "induced-seismicity"),
    ("SpringSlider", "induced-seismicity"),
    ("QuasiDynamicEQ", "induced-seismicity"),
    ("SurfaceGenerator", "fracture-generation"),
    ("EmbeddedSurfaceGenerator", "fracture-generation"),
    ("SinglePhaseReactiveTransport", "reactive-transport"),
    ("ReactiveCompositionalMultiphaseOBL", "reactive-transport"),
    ("CompositionalMultiphase", "compositional-multiphase"),
    ("ImmiscibleMultiphase", "immiscible-multiphase"),
    ("ThermalMultiphase", "thermal-multiphase"),
    ("SinglePhaseHybridFVM", "single-phase-flow"),
    ("SinglePhaseMixedMFD", "single-phase-flow"),
    ("SinglePhaseFVM", "single-phase-flow"),
    ("SinglePhaseReservoir", "single-phase-flow"),
    ("SinglePhaseWell", "well"),
    ("WellManager", "well"),
    ("LaplaceFEM", "simple-pde"),
    ("Multiscale", "multiscale"),
)

_SOLVER_CONTAINER = {"Solvers", "Benchmarks", "Tasks"}


def _physics_for_solvers(tags: list[str]) -> list[str]:
    out: list[str] = []
    for tag in tags:
        for prefix, phys in SOLVER_PHYSICS:
            if tag.startswith(prefix):
                if phys not in out:
                    out.append(phys)
                break
    return out


def _parse_error(text: str) -> str:
    try:
        ET.fromstring(text)
        return ""
    except ET.ParseError as exc:
        return str(exc)


def _deck_files(p: Path) -> list[str]:
    """Files a deck points at, resolved, for the self-contained check."""
    try:
        text = p.read_text(errors="ignore")
    except OSError:
        return []
    refs = re.findall(
        r'\b(?:file|files|tableFiles|rockTableFiles|fluidTableFiles|'
        r'voxelFile|coordinateFiles|particleFile|OBLOperatorsTableFile)'
        r'\s*=\s*"([^"]*)"', text, re.I)
    out: list[str] = []
    for value in refs:
        for name in re.split(r"[,\s]+", value.strip().strip("{}'\" ")):
            name = name.strip()
            if not name or name.startswith(("/", "\\")) or "://" in name:
                continue
            out.append(name)
    return out


def census_deck(inputs: Path, p: Path) -> dict:
    rel = p.relative_to(inputs)
    family = rel.parts[0]
    try:
        text = p.read_text(errors="ignore")
    except OSError as exc:
        return {"sample": str(rel), "family": family, "readable": False,
                "note": str(exc)}

    model = RG.analyze_deck(p)
    solvers: list[str] = []
    for fname in model.files:
        try:
            ftext = (p.parent / fname).read_text(errors="ignore")
        except OSError:
            continue
        try:
            froot = ET.fromstring(ftext)
        except ET.ParseError:
            continue
        for container in _SOLVER_CONTAINER:
            for cont in froot.iter(container):
                for child in list(cont):
                    if isinstance(child.tag, str):
                        solvers.append(child.tag)

    regions = [{
        "name": r.name, "kind": r.kind,
        "cell_blocks": list(r.cell_blocks),
        "materials": list(r.material_list),
        "missing": list(r.missing),
    } for r in model.regions]

    constitutive = [{
        "name": e.name, "tag": e.tag, "backend": e.backend, "model": e.model,
        "params": {k: v for k, v in e.params.items()},
    } for e in model.constitutive.values()]

    missing = _missing_input_files(p, p.parent)

    # Output wiring: a VTK output only reaches ParaView when an event targets
    # it.  Record both so the taxonomy can predict "runs but writes nothing".
    outputs: list[str] = []
    vtk_names: set[str] = set()
    wired: set[str] = set()
    for fname in model.files:
        try:
            ftext = (p.parent / fname).read_text(errors="ignore")
        except OSError:
            continue
        try:
            froot = ET.fromstring(ftext)
        except ET.ParseError:
            continue
        for outs in froot.iter("Outputs"):
            for child in list(outs):
                if isinstance(child.tag, str):
                    outputs.append(child.tag)
                    if child.tag == "VTK" and child.get("name"):
                        vtk_names.add(child.get("name"))
        for ev in list(froot.iter("PeriodicEvent")) + \
                list(froot.iter("SoloEvent")) + list(froot.iter("Event")):
            for tgt in re.split(r"[,\s]+", ev.get("target", "")):
                if tgt.startswith("/Outputs/"):
                    wired.add(tgt[len("/Outputs/"):])
    vtk_wired = bool(vtk_names & wired)

    solid_tags = sorted({e["tag"] for e in constitutive
                         if e["tag"] in RG.REPLACEABLE_SOLIDS})
    external_env = sorted({e["backend"] for e in constitutive
                           if e["backend"] in (RG.MARMOT, RG.MFRONT)})

    return {
        "sample": str(rel),
        "family": family,
        "readable": True,
        "bytes": p.stat().st_size,
        "parse_error": _parse_error(text),
        "solvers": sorted(set(solvers)),
        "physics": _physics_for_solvers(solvers),
        "mesh": {
            "type": model.mesh_type,
            "name": model.mesh_name,
            "cell_blocks": model.mesh_cell_blocks,
            "external": model.mesh_type != "InternalMesh" and bool(model.mesh_type),
        },
        "regions": regions,
        "constitutive": constitutive,
        "solid_models": solid_tags,
        "existing_external": external_env,
        "outputs": sorted(set(outputs)),
        "output_event_wired": vtk_wired,
        "missing_files": missing,
        "self_contained": not missing,
        "notes": model.notes,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "refactor" /
                                        "baseline" / "census.json"))
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    if not inputs.is_dir():
        print(f"ERROR: inputs not found: {inputs}", file=sys.stderr)
        return 2

    # A deck is runnable when it has <Problem> and is not <Included> by another.
    all_xml = sorted(inputs.rglob("*.xml"))
    fragments: set[Path] = set()
    deck_text: dict[Path, str] = {}
    for p in all_xml:
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        deck_text[p] = text
        for ref in re.findall(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"', text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                fragments.add((p.parent / ref).resolve())

    runnable = [p for p in all_xml
                if re.search(r"<Problem[\s>]", deck_text.get(p, "")[:8000])
                and p.resolve() not in fragments
                and not p.stem.lower().endswith("_base")]
    if args.limit:
        runnable = runnable[:args.limit]

    rows = [census_deck(inputs, p) for p in runnable]

    fam = Counter(r["family"] for r in rows)
    phys = Counter(p for r in rows for p in r.get("physics", []))
    with_solid = sum(1 for r in rows if r.get("solid_models"))
    self_contained = sum(1 for r in rows if r.get("self_contained"))
    parse_err = sum(1 for r in rows if r.get("parse_error"))
    vtk_wired = sum(1 for r in rows if r.get("output_event_wired"))
    has_vtk = sum(1 for r in rows if "VTK" in r.get("outputs", []))
    summary = {
        "inputs": str(inputs),
        "xml_files": len(all_xml),
        "runnable_decks": len(rows),
        "fragments": len(fragments),
        "parse_errors": parse_err,
        "with_replaceable_solid": with_solid,
        "self_contained": self_contained,
        "needs_external_data": len(rows) - self_contained,
        "declares_vtk_output": has_vtk,
        "vtk_output_event_wired": vtk_wired,
        "vtk_declared_but_not_wired": has_vtk - vtk_wired,
        "families": dict(fam.most_common()),
        "physics": dict(phys.most_common()),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "decks": rows}, indent=2))
    print(json.dumps(summary, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
