"""Per-region constitutive models: read a deck and report what each zone uses.

A GEOS deck assigns constitutive models **per element region**: every
``CellElementRegion`` (a layer/zone of the mesh) carries a ``materialList``
naming the models it uses, and different regions may name different models —
including different *backends* (built-in GEOS, Marmot, MFront) inside one deck.

The panel's older view was one backend for the whole case.  This module is the
read side of the new one: given a deck (following its ``<Included>`` chain) it
builds a structured picture —

* the mesh cell blocks (the layers/zones as the mesh defines them),
* every ``ElementRegion`` with its cell blocks and material list,
* every ``<Constitutive>`` entry with all of its parameters,

and renders the review the user confirms before a run: *for each region, which
constitutive model is used, with which parameter values, and whether it is
ready to run.*

Nothing here rewrites anything; :mod:`panel.constitutive` owns the write side.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import render as R
from .constitutive import REPLACEABLE_SOLIDS

BUILTIN = "builtin"
MARMOT = "marmot"
MFRONT = "mfront"

# The element-region kinds a deck can define.  Only ``CellElementRegion`` maps
# onto volumetric layers/zones; the others are reported for completeness.
REGION_TAGS = ("CellElementRegion", "SurfaceElementRegion", "WellElementRegion")

# Constitutive element tags that select an external backend; everything else in
# ``<Constitutive>`` is a built-in GEOS model.
_MARMOT_TAGS = ("Marmot", "PorousMarmot")
_MFRONT_TAGS = ("MFront", "PorousMFront")

_FILE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')

# Attributes that are bookkeeping or structural references, not parameters.
_NON_PARAM_ATTRS = frozenset({
    "name", "component",
    "solidModelName", "porosityModelName", "permeabilityModelName",
    "fluidModelName", "solidInternalEnergyModelName",
    "relativePermeabilityModelName", "capillaryPressureModelName",
    "thermalConductivityModelName", "thermalExpansionModelName",
    "reactionModelName", "dispersionModelName", "diffusionModelName",
    "materialModelName", "constitutiveModelName", "contactModelName",
})


def backend_for_tag(tag: str) -> str:
    """The backend a constitutive element tag selects."""
    if tag in _MARMOT_TAGS:
        return MARMOT
    if tag in _MFRONT_TAGS:
        return MFRONT
    return BUILTIN


def _brace_list(value: str | None) -> list[str]:
    """Split a GEOS ``{ a, b }`` / ``{a,b}`` list into its items.

    Accepts a bare comma list too, so both the braced and unbraced spellings
    seen in decks are handled the same way.
    """
    if not value:
        return []
    value = value.strip()
    if value.startswith("{"):
        value = value[1:]
    if value.endswith("}"):
        value = value[:-1]
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass
class ConstitutiveEntry:
    """One ``<Constitutive>`` child: its name, tag and parameters."""

    name: str
    tag: str
    params: dict[str, str] = field(default_factory=dict)
    source: str = ""

    @property
    def backend(self) -> str:
        return backend_for_tag(self.tag)

    @property
    def model(self) -> str:
        """The concrete model/behaviour, when the entry names one.

        Marmot entries carry ``model``; MFront entries carry ``behaviour``;
        built-in entries are their own tag.
        """
        if self.backend == MARMOT:
            return self.params.get("model") or "LinearElastic"
        if self.backend == MFRONT:
            return self.params.get("behaviour") or ""
        return self.tag

    def issues(self) -> list[str]:
        """Configuration problems that would stop this entry running."""
        out: list[str] = []
        if self.backend == MFRONT:
            if not self.params.get("library"):
                out.append("MFront entry names no 'library'")
            if not self.params.get("behaviour"):
                out.append("MFront entry names no 'behaviour'")
        return out

    def param_pairs(self) -> list[tuple[str, str]]:
        """``(key, value)`` parameters, bookkeeping attributes removed."""
        return [(k, v) for k, v in self.params.items()
                if k not in _NON_PARAM_ATTRS]


@dataclass
class Region:
    """One ``ElementRegion``: a layer/zone and the models it references."""

    name: str
    kind: str
    cell_blocks: list[str] = field(default_factory=list)
    material_list: list[str] = field(default_factory=list)
    source: str = ""
    materials: list[ConstitutiveEntry] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    """Material names the region lists that no ``<Constitutive>`` entry defines."""

    def issues(self) -> list[str]:
        out = [f"unknown material '{m}' (no <Constitutive> entry)"
               for m in self.missing]
        for entry in self.materials:
            out.extend(f"{entry.name}: {issue}" for issue in entry.issues())
        return out

    def backends(self) -> list[str]:
        """The distinct backends this region's materials use, in order."""
        seen: list[str] = []
        for entry in self.materials:
            if entry.backend not in seen:
                seen.append(entry.backend)
        return seen


@dataclass
class DeckModel:
    """The whole picture: regions, constitutive entries and mesh cell blocks."""

    regions: list[Region] = field(default_factory=list)
    constitutive: dict[str, ConstitutiveEntry] = field(default_factory=dict)
    mesh_type: str = ""
    mesh_name: str = ""
    mesh_cell_blocks: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    """Non-fatal remarks gathered while walking the deck (e.g. parse errors)."""

    def ready(self) -> bool:
        """True when every region resolves to a runnable set of models."""
        return (bool(self.regions)
                and not any(r.issues() for r in self.regions)
                and not self.unassigned_cell_blocks())

    def unassigned_cell_blocks(self) -> list[str]:
        """Mesh cell blocks no region claims (would be missing a material)."""
        if any("*" in r.cell_blocks for r in self.regions):
            return []                     # a ``{ * }`` region claims every block
        claimed = {b for r in self.regions for b in r.cell_blocks}
        return [b for b in self.mesh_cell_blocks if b not in claimed]


# --------------------------------------------------------------- parsing ---
def _parse_entries(root: ET.Element, source: str) -> dict[str, ConstitutiveEntry]:
    entries: dict[str, ConstitutiveEntry] = {}
    for block in root.iter("Constitutive"):
        for child in list(block):
            if not isinstance(child.tag, str):
                continue
            name = child.get("name") or ""
            entries[name] = ConstitutiveEntry(
                name=name, tag=child.tag,
                params={k: v for k, v in child.attrib.items()},
                source=source)
    return entries


def _parse_regions(root: ET.Element, source: str) -> list[Region]:
    regions: list[Region] = []
    for tag in REGION_TAGS:
        for el in root.iter(tag):
            regions.append(Region(
                name=el.get("name") or "",
                kind=tag,
                cell_blocks=_brace_list(el.get("cellBlocks")),
                material_list=_brace_list(el.get("materialList")),
                source=source))
    return regions


def _parse_mesh(root: ET.Element) -> tuple[str, str, list[str]]:
    """``(mesh_type, mesh_name, cell_blocks)`` from the first ``<Mesh>``."""
    for mesh in root.iter("Mesh"):
        for child in list(mesh):
            if not isinstance(child.tag, str):
                continue
            blocks = _brace_list(child.get("cellBlockNames"))
            if not blocks:
                blocks = [c.get("name") or "" for c in child
                          if isinstance(c.tag, str) and c.tag == "CellBlock"]
                blocks = [b for b in blocks if b]
            return child.tag, child.get("name") or "", blocks
    return "", "", []


def analyze_text(text: str, source: str = "") -> DeckModel:
    """Build a :class:`DeckModel` from one deck's text (pure, testable)."""
    model = DeckModel()
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        model.notes.append(f"{source or 'deck'}: not valid XML ({exc})")
        return model
    model.constitutive = _parse_entries(root, source)
    model.regions = _parse_regions(root, source)
    model.mesh_type, model.mesh_name, model.mesh_cell_blocks = _parse_mesh(root)
    if source:
        model.files.append(source)
    return _resolve(model)


def _merge(model: DeckModel, part: DeckModel) -> None:
    """Fold one file's parse result into the running model."""
    model.regions.extend(part.regions)
    for name, entry in part.constitutive.items():
        model.constitutive.setdefault(name, entry)
    if not model.mesh_type and part.mesh_type:
        model.mesh_type = part.mesh_type
        model.mesh_name = part.mesh_name
        model.mesh_cell_blocks = part.mesh_cell_blocks
    model.notes.extend(part.notes)
    for f in part.files:
        if f not in model.files:
            model.files.append(f)


def _resolve(model: DeckModel) -> DeckModel:
    """Attach the resolved materials (and any missing names) to each region."""
    for region in model.regions:
        region.materials = [model.constitutive[n] for n in region.material_list
                            if n in model.constitutive]
        region.missing = [n for n in region.material_list
                          if n not in model.constitutive]
    return model


def analyze_deck(deck: Path) -> DeckModel:
    """Analyse *deck*, following its ``<Included>`` chain.

    The constitutive block and the element regions may live in different files;
    the walk visits every ``.xml`` include once and merges the results.
    """
    model = DeckModel()
    seen: set[Path] = set()

    def visit(path: Path) -> None:
        path = path.resolve()
        if path in seen or not path.is_file():
            return
        seen.add(path)
        try:
            text = path.read_text(errors="ignore")
        except OSError as exc:
            model.notes.append(f"{path.name}: unreadable ({exc})")
            return
        _merge(model, analyze_text(text, path.name))
        for ref in _FILE_RE.findall(text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                visit(path.parent / ref)

    visit(Path(deck))
    return _resolve(model)


# --------------------------------------------------------------- report ----
def region_rows(model: DeckModel) -> list[dict]:
    """One row per region: what it uses, its parameters and its verdict.

    ``materials`` is a list of ``{name, backend, tag, model, params, issues}``;
    ``issues`` on the row aggregates the region's own problems.
    """
    rows: list[dict] = []
    for region in model.regions:
        materials = [{
            "name": entry.name,
            "backend": entry.backend,
            "tag": entry.tag,
            "model": entry.model,
            "params": entry.param_pairs(),
            "issues": entry.issues(),
        } for entry in region.materials]
        rows.append({
            "region": region.name,
            "kind": region.kind,
            "cell_blocks": list(region.cell_blocks),
            "materials": materials,
            "missing": list(region.missing),
            "backends": region.backends(),
            "issues": region.issues(),
        })
    return rows


def summary(model: DeckModel) -> dict:
    """Counts and the overall verdict, for the report header."""
    rows = region_rows(model)
    return {
        "regions": len(rows),
        "cell_blocks": len(model.mesh_cell_blocks),
        "backends": sorted({b for row in rows for b in row["backends"]}),
        "issues": sum(len(row["issues"]) for row in rows)
                  + len(model.unassigned_cell_blocks()),
        "ready": model.ready(),
        "mesh_type": model.mesh_type,
        "mesh_name": model.mesh_name,
        "unassigned": model.unassigned_cell_blocks(),
    }


def review_markdown(model: DeckModel) -> str:
    """A Markdown report of every region's model and parameter values."""
    s = summary(model)
    lines = ["# Constitutive review", ""]
    mesh = s["mesh_type"] or "unknown mesh"
    if s["mesh_name"]:
        mesh += f" '{s['mesh_name']}'"
    lines.append(f"Mesh: {mesh} — {s['cell_blocks']} cell block(s), "
                 f"{s['regions']} region(s).")
    lines.append(f"Backends in use: {', '.join(s['backends']) or 'none'}.")
    lines.append(f"Ready for a GEOS run: {'yes' if s['ready'] else 'no'}.")
    lines.append("")
    for row in region_rows(model):
        blocks = ", ".join(row["cell_blocks"]) or "—"
        lines.append(f"## {row['region'] or '(unnamed)'}  ({row['kind']})")
        lines.append(f"Cell blocks: {blocks}")
        if row["missing"]:
            lines.append(f"**Unknown materials:** {', '.join(row['missing'])}")
        for mat in row["materials"]:
            params = "; ".join(f"{k}={v}" for k, v in mat["params"]) or "—"
            lines.append(f"- `{mat['name']}` — {mat['backend']} "
                         f"({mat['tag']}, model={mat['model'] or '—'})")
            lines.append(f"  - parameters: {params}")
            for issue in mat["issues"]:
                lines.append(f"  - **needs changes:** {issue}")
        if row["issues"]:
            lines.append(f"**Needs changes:** {'; '.join(row['issues'])}")
        else:
            lines.append("**OK for run.**")
        lines.append("")
    unassigned = s["unassigned"]
    if unassigned:
        lines.append(f"**Cell blocks with no region:** {', '.join(unassigned)}")
        lines.append("")
    return "\n".join(lines)


_BACKEND_BADGE = {
    BUILTIN: "badge badge-done",
    MARMOT: "badge badge-running",
    MFRONT: "badge badge-queued",
}


def solid_entries(model: DeckModel) -> list[ConstitutiveEntry]:
    """The constitutive entries a per-region assignment can act on.

    Every replaceable built-in solid and every external (Marmot/MFront) entry.
    Fluids, porosity/permeability models and porous wrappers are not assignable
    — a wrapper follows the solid it names, which *is* assignable.
    """
    out: list[ConstitutiveEntry] = []
    for entry in model.constitutive.values():
        if entry.tag in REPLACEABLE_SOLIDS or entry.backend in (MARMOT, MFRONT):
            out.append(entry)
    return out


def all_entries(model: DeckModel) -> list[ConstitutiveEntry]:
    """Every named constitutive entry (so its parameters can be edited)."""
    return [e for e in model.constitutive.values() if e.name]


def regions_using(model: DeckModel, name: str) -> list[str]:
    """Regions that reference solid *name* (directly or via a wrapper)."""
    out: list[str] = []
    for region in model.regions:
        names = set(region.material_list)
        names |= {e.params.get("solidModelName") for e in region.materials}
        if name in names:
            out.append(region.name)
    return out


def default_assignment(entry: ConstitutiveEntry) -> dict:
    """The assignment a solid starts with: keep its backend and inputs as-is."""
    spec: dict = {"backend": entry.backend}
    if entry.backend == MARMOT:
        spec["model"] = entry.params.get("model") or "LinearElastic"
        spec["properties"] = entry.params.get("materialProperties") or ""
    elif entry.backend == MFRONT:
        spec["library"] = entry.params.get("library") or ""
        spec["behaviour"] = entry.params.get("behaviour") or ""
        spec["properties"] = entry.params.get("materialProperties") or ""
    spec["params"] = dict(entry.param_pairs())
    return spec


def default_assignments(model: DeckModel) -> dict:
    """``{solid name: default_assignment}`` for every assignable solid."""
    return {entry.name: default_assignment(entry) for entry in solid_entries(model)}


def assignments_from_form(form: dict, model: DeckModel) -> dict:
    """Read a submitted ``regions`` form into an assignments map.

    Fields: ``backend__<name>`` (assignable solids) / ``model__<name>`` /
    ``properties__<name>`` / ``library__<name>`` / ``behaviour__<name>``, and
    ``bparam__<name>__<attribute>`` for editing a builtin entry's parameters.
    Only entries the deck actually defines are kept.
    """
    assignable = {e.name for e in solid_entries(model)}
    out: dict = {}
    for entry in all_entries(model):
        name = entry.name
        spec: dict = {}
        key = f"backend__{name}"
        if name in assignable and key in form:
            backend = (form.get(key) or BUILTIN).strip().lower()
            if backend not in (BUILTIN, MARMOT, MFRONT):
                backend = BUILTIN
            spec["backend"] = backend
            if backend == MARMOT:
                spec["model"] = form.get(f"model__{name}") or "LinearElastic"
                spec["properties"] = form.get(f"properties__{name}") or ""
            elif backend == MFRONT:
                spec["library"] = form.get(f"library__{name}") or ""
                spec["behaviour"] = form.get(f"behaviour__{name}") or ""
                spec["properties"] = form.get(f"properties__{name}") or ""
        params = {}
        prefix = f"bparam__{name}__"
        for k, v in form.items():
            if k.startswith(prefix) and v not in (None, ""):
                params[k[len(prefix):]] = v
        if params:
            spec["params"] = params
        if spec:
            out[name] = spec
    return out


def review_html(model: DeckModel) -> str:
    """The review card: a table of region -> model -> parameters -> verdict."""
    s = summary(model)
    if not model.regions:
        return ('<div class="card"><h3>Constitutive review</h3>'
                '<p class="muted">No <code>ElementRegion</code> found in this '
                'deck.</p></div>')
    head = ('<div class="card"><div class="card-head"><h3>Constitutive review'
            '</h3><span class="muted">'
            f'{R.esc(s["regions"])} region(s) · '
            f'{R.esc(", ".join(s["backends"]) or "none")}</span></div>')
    rows_html = []
    for row in region_rows(model):
        blocks = ", ".join(row["cell_blocks"]) or "—"
        cells = []
        for mat in row["materials"]:
            params = "; ".join(f"{k}={v}" for k, v in mat["params"]) or "—"
            badge = _BACKEND_BADGE.get(mat["backend"], "badge")
            issues = "".join(f'<div class="warn">{R.esc(i)}</div>'
                             for i in mat["issues"])
            cells.append(
                f'<div class="mat"><code>{R.esc(mat["name"])}</code> '
                f'<span class="{badge}">{R.esc(mat["backend"])}</span> '
                f'<span class="muted">{R.esc(mat["tag"])}'
                f'{" · " + R.esc(mat["model"]) if mat["model"] else ""}</span>'
                f'<div class="muted">{R.esc(params)}</div>{issues}</div>')
        if row["missing"]:
            cells.append('<div class="warn">unknown: '
                         + R.esc(", ".join(row["missing"])) + "</div>")
        verdict = ('<span class="badge badge-done">OK for run</span>'
                   if not row["issues"]
                   else '<span class="badge badge-failed">needs changes</span>')
        rows_html.append(
            f'<tr><td><b>{R.esc(row["region"] or "(unnamed)")}</b><div '
            f'class="muted">{R.esc(row["kind"])}</div></td>'
            f'<td class="muted">{R.esc(blocks)}</td>'
            f'<td>{"".join(cells) or "<span class=muted>no materials</span>"}</td>'
            f'<td>{verdict}</td></tr>')
    unassigned = s["unassigned"]
    warn = (f'<p class="warn">Cell blocks with no region: '
            f'{R.esc(", ".join(unassigned))}</p>' if unassigned else "")
    return (head + '<table class="review"><thead><tr><th>Region</th>'
            '<th>Cell blocks</th><th>Constitutive model &amp; parameters</th>'
            '<th>Verdict</th></tr></thead><tbody>'
            + "".join(rows_html) + "</tbody></table>" + warn + "</div>")
