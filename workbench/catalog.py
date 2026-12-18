"""Turn a loaded GEOS deck into a structured catalog record.

The catalog is the single source of truth about a sample: which solver(s) it
runs, the physics they imply, where the mesh comes from, the element regions,
the constitutive models and parameters, the outputs, and a coarse run-cost
estimate.  Compatibility (:mod:`workbench.compat`) and the converter
(:mod:`workbench.converter`) both work from this record.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

from . import loader

# ---------------------------------------------------------------- physics ----
# solver tag prefix -> coarse physics label.  First match wins.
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
    ("TriaxialDriver", "constitutive-driver"),
    ("LaplaceFEM", "simple-pde"),
    ("Multiscale", "multiscale"),
)

# Physics that involve a deforming solid (so an external solid model can apply).
SOLID_PHYSICS = frozenset({
    "solid-mechanics", "solid-mechanics-fractures", "poromechanics",
    "poromechanics-fractures", "contact", "hydraulic-fracturing",
    "phase-field", "wave",
})

_REGION_TAGS = ("CellElementRegion", "SurfaceElementRegion", "WellElementRegion")
_SOLVER_CONTAINERS = ("Solvers", "Benchmarks", "Tasks")
_FILE_ATTR_RE = re.compile(
    r"\b(file|files|tableFiles|rockTableFiles|fluidTableFiles|voxelFile|"
    r"coordinateFiles|particleFile|OBLOperatorsTableFile)\s*=\s*\"([^\"]*)\"",
    re.I)
_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')


def physics_for_solvers(tags) -> list[str]:
    out: list[str] = []
    for tag in tags:
        for prefix, phys in SOLVER_PHYSICS:
            if tag.startswith(prefix):
                if phys not in out:
                    out.append(phys)
                break
    return out


def _brace_list(value: str | None) -> list[str]:
    if not value:
        return []
    value = value.strip()
    if value.startswith("{"):
        value = value[1:]
    if value.endswith("}"):
        value = value[:-1]
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass
class Region:
    name: str
    kind: str
    cell_blocks: list[str] = field(default_factory=list)
    material_list: list[str] = field(default_factory=list)


@dataclass
class Constitutive:
    name: str
    tag: str
    params: dict = field(default_factory=dict)
    backend: str = "builtin"
    model: str = ""

    def param_pairs(self):
        return [(k, v) for k, v in self.params.items()
                if k not in ("name", "component")]


@dataclass
class Catalog:
    sample: str
    family: str
    solvers: list[str] = field(default_factory=list)
    physics: list[str] = field(default_factory=list)
    mesh: dict = field(default_factory=dict)
    regions: list[Region] = field(default_factory=list)
    constitutive: list[Constitutive] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    output_events: list[str] = field(default_factory=list)
    events: dict = field(default_factory=dict)
    missing_files: list[str] = field(default_factory=list)
    unresolved_params: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    bytes: int = 0
    # The deck discretises its cells with virtual elements (`<VirtualElement…>`
    # finite-element space).  The dfn-geos-mat build registers the external
    # solid models (Marmot/MFront) for H1 elements only, so a VEM region has no
    # kernel for them and GEOS aborts in `TypeDispatch` at the first assembly.
    virtual_elements: bool = False

    # ---- derived views -------------------------------------------------
    @property
    def solid_models(self) -> list[str]:
        from .registries import REPLACEABLE_SOLIDS
        return sorted({c.tag for c in self.constitutive
                       if c.tag in REPLACEABLE_SOLIDS})

    @property
    def external_models(self) -> list[str]:
        return sorted({c.backend for c in self.constitutive
                       if c.backend in ("marmot", "mfront")})

    @property
    def has_solid_physics(self) -> bool:
        return any(p in SOLID_PHYSICS for p in self.physics)

    @property
    def vtk_wired(self) -> bool:
        prefix = "vtk:"
        names = {o[len(prefix):] for o in self.outputs if o.startswith(prefix)}
        return bool(names & set(self.output_events))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["solid_models"] = self.solid_models
        d["external_models"] = self.external_models
        d["has_solid_physics"] = self.has_solid_physics
        d["vtk_wired"] = self.vtk_wired
        return d


def _backend_for_tag(tag: str) -> str:
    if tag in ("Marmot", "PorousMarmot"):
        return "marmot"
    if tag in ("MFront", "PorousMFront"):
        return "mfront"
    return "builtin"


def _missing_files(loaded: loader.LoadedDeck, base: Path) -> list[str]:
    missing: list[str] = []
    seen: set[Path] = set()
    for f in loaded.files:
        if f in seen:
            continue
        seen.add(f)
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        refs: list[str] = []
        for _a, value in _FILE_ATTR_RE.findall(text):
            refs.extend(x.strip().strip("'\"")
                        for x in re.split(r"[,\s]+", value.strip().strip("{}")))
        refs.extend(r.strip() for r in _INCLUDE_RE.findall(text))
        for ref in refs:
            if not ref or ref.startswith(("/", "\\")) or "://" in ref \
                    or "$" in ref:
                continue
            if (f.parent / ref).is_file() or (base / ref).is_file():
                continue
            missing.append(ref)
    return sorted(set(missing))


def build(loaded: loader.LoadedDeck, sample: str = "",
          base: Path | None = None) -> Catalog:
    """Build the :class:`Catalog` record for a loaded deck."""
    sample = sample or loaded.deck.name
    base = Path(base) if base else loaded.deck.parent
    cat = Catalog(sample=sample, family=Path(sample).parts[0]
                  if Path(sample).parts else "")
    cat.files = [f.name for f in loaded.files]
    cat.errors = list(loaded.errors)
    cat.unresolved_params = list(loaded.unresolved)
    try:
        cat.bytes = loaded.deck.stat().st_size
    except OSError:
        pass
    if loaded.tree is None:
        return cat

    root = loaded.tree
    for container in _SOLVER_CONTAINERS:
        for cont in root.iter(container):
            for child in list(cont):
                if isinstance(child.tag, str):
                    cat.solvers.append(child.tag)
                    if child.tag == "WellManager":
                        continue
    cat.solvers = sorted(set(cat.solvers))
    cat.physics = physics_for_solvers(cat.solvers)

    # mesh
    for mesh in root.iter("Mesh"):
        for child in list(mesh):
            if not isinstance(child.tag, str):
                continue
            blocks = _brace_list(child.get("cellBlockNames"))
            if not blocks:
                blocks = [b.get("name") for b in child
                          if isinstance(b.tag, str) and b.tag == "CellBlock"]
                blocks = [b for b in blocks if b]
            cat.mesh = {"type": child.tag, "name": child.get("name") or "",
                        "cell_blocks": blocks,
                        "file": child.get("file") or ""}
            break
        break

    # regions
    for tag in _REGION_TAGS:
        for el in root.iter(tag):
            cat.regions.append(Region(
                name=el.get("name") or "", kind=tag,
                cell_blocks=_brace_list(el.get("cellBlocks")),
                material_list=_brace_list(el.get("materialList"))))

    # constitutive
    for block in root.iter("Constitutive"):
        for child in list(block):
            if not isinstance(child.tag, str):
                continue
            name = child.get("name") or ""
            params = {k: v for k, v in child.attrib.items()}
            model = params.get("model") if child.tag in ("Marmot", "PorousMarmot") \
                else params.get("behaviour") if child.tag in ("MFront",
                                                              "PorousMFront") \
                else child.tag
            cat.constitutive.append(Constitutive(
                name=name, tag=child.tag, params=params,
                backend=_backend_for_tag(child.tag), model=model or ""))

    # outputs + event wiring
    vtk_names: set[str] = set()
    for outs in root.iter("Outputs"):
        for child in list(outs):
            if not isinstance(child.tag, str):
                continue
            cat.outputs.append(child.tag)
            if child.tag == "VTK" and child.get("name"):
                cat.outputs.append(f"vtk:{child.get('name')}")
                vtk_names.add(child.get("name"))
    for ev in (*root.iter("PeriodicEvent"), *root.iter("SoloEvent"),
               *root.iter("Event")):
        for tgt in re.split(r"[,\s]+", ev.get("target", "")):
            if tgt.startswith("/Outputs/"):
                cat.output_events.append(tgt[len("/Outputs/"):])
        for key in ("maxTime", "forceDt", "timeFrequency", "maxEventDt"):
            if ev.get(key) and key not in cat.events:
                cat.events[key] = ev.get(key)

    cat.missing_files = _missing_files(loaded, base)
    # Virtual-element discretisation: any `<VirtualElement…>` tag (GEOS names
    # the space `VirtualElementOrder1`, dispatched as
    # `ConformingVirtualElementOrder1<…>`).  Scanned across the merged tree so
    # an included file counts too.
    cat.virtual_elements = any(
        isinstance(n.tag, str) and "VirtualElement" in n.tag
        for n in root.iter())
    return cat


def load_catalog(deck: Path, inputs_root: Path | None = None) -> Catalog:
    """Convenience: load *deck* and build its catalog in one call."""
    loaded = loader.load(deck)
    sample = str(deck.relative_to(inputs_root)) if inputs_root else deck.name
    return build(loaded, sample=sample, base=deck.parent)


def write_catalog(catalog: Catalog, path: Path) -> None:
    Path(path).write_text(json.dumps(catalog.to_dict(), indent=2))


def cost_estimate(catalog: Catalog) -> dict:
    """A coarse run-cost proxy: cell count and time-step count.

    ``cells`` is exact for an ``InternalMesh`` (product of the coordinate
    segment counts is not, so it falls back to ``nx*ny*nz`` when uniform) and
    ``unknown`` for an external mesh; ``steps`` is ``maxTime / dt`` when both
    are known.  Used only to rank/pick smoke decks, never for correctness.
    """
    cells = 0
    nx = catalog.mesh.get("cells")
    if isinstance(nx, int):
        cells = nx
    mt = _num(catalog.events.get("maxTime"))
    dt = _num(catalog.events.get("forceDt")) or _num(
        catalog.events.get("maxEventDt"))
    steps = int(mt / dt) if mt and dt else 0
    return {"cells": cells, "steps": steps,
            "size": catalog.bytes}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0
