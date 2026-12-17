"""Deck converter: replace a deck's constitutive assignment, preserving the
rest (mesh, BCs, loads, events, outputs), and repair the two things that stop
otherwise-fine sample decks from producing results.

Three concerns, composed by :func:`convert_case`:

1. **Solid replacement** — swap the solid model(s) for the chosen backend
   (``builtin`` | ``marmot`` | ``mfront``), keeping every name so solvers and
   ``ElementRegions`` keep working.  Porous wrappers follow their solid
   (``PorousElasticIsotropic`` → ``PorousMarmot``/``PorousMFront``).
2. **Output wiring** — make sure the deck actually *writes VTK that an event
   targets*, so every successful run yields ParaView output.  A deck that
   declares no ``<VTK>`` (or never targets it) gets one added, and the addition
   is recorded.
3. **Contract repair** — a ``<VTKMesh useGlobalIds="1">`` whose mesh carries no
   ``GlobalIds`` is switched to ``useGlobalIds="0"`` so GEOS builds them (the
   sample↔GEOS drift the corpus shows).

``rewrite_deck`` / ``rewrite_deck_mixed`` / ``inject_output`` /
``repair_global_ids`` are pure text-in / text-out and are the unit-tested core;
``convert_case`` walks the ``<Included>`` chain on disk.
"""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .registries import REPLACEABLE_SOLIDS

BUILTIN = "builtin"
MARMOT = "marmot"
MFRONT = "mfront"
BACKENDS = (BUILTIN, MARMOT, MFRONT)

EXTERNAL_TAG = {MARMOT: "Marmot", MFRONT: "MFront"}
EXTERNAL_TAGS = frozenset(EXTERNAL_TAG.values())
POROUS_TAG = {MARMOT: "PorousMarmot", MFRONT: "PorousMFront"}
REGIONS_SUFFIX = "regions"

SUPPORTED_WRAPPERS = frozenset(f"Porous{s}" for s in REPLACEABLE_SOLIDS)
CONVERTIBLE_WRAPPERS = SUPPORTED_WRAPPERS | frozenset(POROUS_TAG.values())

CARRIED_ATTRS = ("defaultDensity", "defaultThermalExpansionCoefficient")
MARMOT_ELASTIC_MODELS = frozenset({"LinearElastic", "LINEARELASTIC"})

_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')
_PROLOG_RE = re.compile(r"(?s)\A(.*?)(<Problem\b)")


def needs_rewrite(backend: str) -> bool:
    return (backend or "").strip().lower() in (MARMOT, MFRONT)


# ------------------------------------------------------------ param mapping --
def elastic_moduli(attrib) -> tuple[float, float] | None:
    """``(E, nu)`` from a solid element's attributes, or ``None``.

    Accepts Young+Poisson, bulk+shear (converted), or a lone shear modulus
    (``E = 2G(1+nu)`` with ``nu = 0.25``) — the last is an approximation the
    caller flags.
    """
    def number(key):
        raw = (attrib or {}).get(key)
        if raw is None or str(raw).strip() == "":
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    young, poisson = number("defaultYoungModulus"), number("defaultPoissonRatio")
    if young is not None and poisson is not None:
        return young, poisson
    bulk, shear = number("defaultBulkModulus"), number("defaultShearModulus")
    if bulk is not None and shear is not None and (3.0 * bulk + shear) != 0.0:
        return (9.0 * bulk * shear / (3.0 * bulk + shear),
                (3.0 * bulk - 2.0 * shear) / (2.0 * (3.0 * bulk + shear)))
    if shear is not None:
        return 2.0 * shear * 1.25, 0.25
    return None


def _num(value: float) -> str:
    return f"{value:.12g}"


def _prolog(text: str) -> str:
    m = _PROLOG_RE.match(text)
    return m.group(1) if m else ""


def map_properties(attrib: dict, names) -> tuple[str, list[str]]:
    """``(properties_string, unmapped)`` for an external model.

    Fills the model's property *names* from the deck's solid attributes where a
    known mapping exists (E;nu;density); the rest are reported as unmapped.
    """
    moduli = elastic_moduli(attrib)
    density = (attrib or {}).get("defaultDensity")
    mapped: list[str] = []
    unmapped: list[str] = []
    for name in names:
        low = name.lower()
        if low in ("young", "youngmodulus", "e") and moduli:
            mapped.append(f"{name}:{_num(moduli[0])}")
        elif low in ("poisson", "poissonratio", "nu") and moduli:
            mapped.append(f"{name}:{_num(moduli[1])}")
        elif low in ("density", "massdensity", "rho") and density:
            mapped.append(f"{name}:{density}")
        else:
            unmapped.append(name)
    return ";".join(mapped), unmapped


# -------------------------------------------------------------- rewriting ----
@dataclass
class RewriteResult:
    text: str
    changed: bool = False
    replaced: list[str] = field(default_factory=list)
    wrappers: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    needs_inputs: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    already: bool = False

    @property
    def note(self) -> str:
        return "; ".join(self.notes)


def _mfront_properties(given: str, attrib) -> str:
    entries: list[str] = []
    seen: set[str] = set()
    for entry in (given or "").split(";"):
        entry = entry.strip()
        if not entry:
            continue
        seen.add(entry.split(":", 1)[0].strip())
        entries.append(entry)
    moduli = elastic_moduli(attrib)
    if moduli is not None:
        if "YoungModulus" not in seen:
            entries.append(f"YoungModulus:{_num(moduli[0])}")
        if "PoissonRatio" not in seen:
            entries.append(f"PoissonRatio:{_num(moduli[1])}")
    return ";".join(entries)


def _marmot_properties(model: str, attrib) -> tuple[str | None, list[str]]:
    """``(properties, defaulted)`` for a Marmot model's flat property array.

    Fills ``young``/``poisson`` from the deck's elastic moduli and ``density``
    from the solid, then any remaining property from its registry default —
    returned in ``defaulted`` so the report flags it.  ``(None, [])`` when a
    value cannot be found.
    """
    from .registries import marmot_property_spec
    spec = marmot_property_spec(model)
    moduli = elastic_moduli(attrib)
    density = (attrib or {}).get("defaultDensity")
    if spec is None:
        if model in MARMOT_ELASTIC_MODELS and moduli:
            return f"{_num(moduli[0])};{_num(moduli[1])}", []
        return None, []
    vals: list[str] = []
    defaulted: list[str] = []
    for nm, dflt in spec:
        low = nm.lower()
        if low in ("young", "youngmodulus", "e") and moduli:
            vals.append(_num(moduli[0]))
        elif low in ("poisson", "poissonratio", "nu") and moduli:
            vals.append(_num(moduli[1]))
        elif low in ("density", "massdensity", "rho") and density:
            vals.append(str(density))
        elif dflt is not None:
            value = dflt
            if isinstance(dflt, str) and dflt.startswith("E*"):
                # a strength default scaled to the deck's stiffness
                factor = float(dflt[2:])
                value = _num(moduli[0] * factor) if moduli else "1.0e6"
            vals.append(str(value))
            defaulted.append(f"{nm}={value}")
        else:
            return None, []
    return ";".join(vals), defaulted


def _build_external(backend: str, name: str, spec: dict,
                    attrib) -> tuple[ET.Element | None, str, str, list[str]]:
    """``(element|None, reason, kind, defaulted_properties)``."""
    el = ET.Element(EXTERNAL_TAG[backend])
    if name:
        el.set("name", name)
    defaulted: list[str] = []
    if backend == MARMOT:
        model = spec.get("model") or "LinearElastic"
        props = (spec.get("properties") or "").strip()
        if not props:
            # Marmot takes a flat numeric property array in model order; fill
            # what the deck provides and fall back to registry defaults (flagged).
            props, defaulted = _marmot_properties(model, attrib)
            if props is None:
                if model in MARMOT_ELASTIC_MODELS:
                    return None, "no elastic moduli to map", "unsupported", []
                return None, (f"Marmot '{model}' needs a property the deck does "
                              "not provide (give its full property list)"), \
                    "inputs", []
        el.set("model", model)
        el.set("materialProperties", props)
    else:
        library = (spec.get("library") or "").strip()
        behaviour = (spec.get("behaviour") or "").strip()
        if not (library and behaviour):
            return None, "library/behaviour not given", "inputs", []
        props = _mfront_properties(spec.get("properties") or "", attrib)
        if not props:
            return None, "no material properties given", "inputs", []
        el.set("library", library)
        el.set("behaviour", behaviour)
        el.set("materialProperties", props)
    for attr in CARRIED_ATTRS:
        value = (attrib or {}).get(attr)
        if value is not None:
            el.set(attr, value)
    return el, "", "", defaulted


def _parse(text: str):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    return ET.fromstring(text, parser=parser)


def _apply_include_map(root: ET.Element, include_map) -> bool:
    changed = False
    if include_map:
        for included in root.iter("Included"):
            for file_el in included.findall("File"):
                name = file_el.get("name", "")
                if name in include_map:
                    file_el.set("name", include_map[name])
                    changed = True
    return changed


def _serialize(text: str, root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return _prolog(text) + ET.tostring(root, encoding="unicode")


def rewrite_deck(deck_text: str, backend: str, *,
                 marmot_model: str = "LinearElastic", marmot_properties: str = "",
                 mfront_library: str = "", mfront_behaviour: str = "",
                 mfront_properties: str = "",
                 include_map: dict | None = None) -> RewriteResult:
    """Rewrite every replaceable solid in one deck (or fragment) for *backend*."""
    if not needs_rewrite(backend):
        return RewriteResult(deck_text, notes=["built-in GEOS: runs as uploaded"])
    try:
        root = _parse(deck_text)
    except ET.ParseError as exc:
        return RewriteResult(deck_text, notes=[f"not valid XML ({exc})"])

    res = RewriteResult(deck_text)
    changed = _apply_include_map(root, include_map)

    tag = EXTERNAL_TAG[backend]
    const = root.find("Constitutive")
    if const is None:
        res.notes.append("no <Constitutive> block in this file")
    elif const.find(tag) is not None:
        res.already = True
        res.notes.append(f"already uses <{tag}>")
    else:
        wrapper_by_solid: dict = {}
        for child in list(const):
            if isinstance(child.tag, str) and child.tag.startswith("Porous"):
                ref = child.get("solidModelName")
                if ref:
                    wrapper_by_solid.setdefault(ref, []).append(child)
        skipped_msgs: list[str] = []
        for leaf in [c for c in list(const)
                     if isinstance(c.tag, str) and c.tag in REPLACEABLE_SOLIDS]:
            name = leaf.get("name") or "?"
            blockers = [w for w in wrapper_by_solid.get(name, [])
                        if w.tag not in SUPPORTED_WRAPPERS]
            if blockers:
                skipped_msgs.append(
                    f"{name} (wrapped by <{blockers[0].tag}>, which has no "
                    "external-model form)")
                res.skipped.append((name, blockers[0].tag))
                continue
            spec = ({"model": marmot_model, "properties": marmot_properties}
                    if backend == MARMOT else
                    {"library": mfront_library, "behaviour": mfront_behaviour,
                     "properties": mfront_properties})
            element, why, kind, defaulted = _build_external(backend, name, spec,
                                                            leaf.attrib)
            if defaulted:
                res.notes.append(f"{name}: Marmot defaults used ("
                                 + ", ".join(defaulted) + ")")
            if element is None:
                skipped_msgs.append(f"{name} ({why})")
                if kind == "inputs":
                    res.needs_inputs.append(f"{name} ({why})")
                else:
                    res.skipped.append((name, str(leaf.tag)))
                continue
            const[list(const).index(leaf)] = element
            res.replaced.append(name)
            changed = True
        if skipped_msgs:
            res.notes.append("skipped: " + "; ".join(skipped_msgs))
        for child in list(const):
            if (isinstance(child.tag, str) and child.tag in SUPPORTED_WRAPPERS
                    and child.get("solidModelName") in res.replaced):
                child.tag = POROUS_TAG[backend]
                res.wrappers.append(child.get("name") or "?")

    if not changed:
        if not res.notes:
            res.notes.append("nothing to rewrite")
        return res
    res.text = _serialize(deck_text, root)
    res.changed = True
    return res


def rewrite_deck_mixed(deck_text: str, assignments: dict, *,
                       include_map: dict | None = None) -> RewriteResult:
    """Rewrite one deck with a *per-solid* backend assignment.

    ``assignments`` maps a constitutive model name onto
    ``{"backend", "model"|"behaviour"|"library", "properties"}``.  A solid
    assigned ``builtin`` (or absent) is left as-is; a name no entry defines is
    added.
    """
    if not assignments:
        return RewriteResult(deck_text, notes=["no per-region assignments"])
    try:
        root = _parse(deck_text)
    except ET.ParseError as exc:
        return RewriteResult(deck_text, notes=[f"not valid XML ({exc})"])

    res = RewriteResult(deck_text)
    changed = _apply_include_map(root, include_map)
    const = root.find("Constitutive")
    if const is None:
        if changed:
            res.text = _serialize(deck_text, root)
            res.changed = True
            res.notes.append("include references updated")
        else:
            res.notes.append("no <Constitutive> block in this file")
        return res

    by_name = {c.get("name"): c for c in list(const)
               if isinstance(c.tag, str) and c.get("name")}

    # Attribute overrides for any constitutive entry (builtin parameters and a
    # builtin region's Y;nu;density, edited in the review).  Only attributes
    # the deck already declares are touched, so a typo cannot invent an
    # unknown GEOS attribute.
    for name, spec in assignments.items():
        leaf = by_name.get(name)
        params = spec.get("params") or {}
        if leaf is None or not params:
            continue
        for k, v in params.items():
            if v in (None, "") or k not in leaf.attrib:
                continue
            if leaf.get(k) != str(v):
                leaf.set(k, str(v))
                changed = True
    wrapper_by_solid: dict = {}
    for child in list(const):
        if isinstance(child.tag, str) and child.tag.startswith("Porous"):
            ref = child.get("solidModelName")
            if ref:
                wrapper_by_solid.setdefault(ref, []).append(child)

    backend_of: dict[str, str] = {}
    for name, spec in assignments.items():
        backend = (spec.get("backend") or BUILTIN).strip().lower()
        if backend == BUILTIN:
            continue
        if backend not in EXTERNAL_TAG:
            res.notes.append(f"{name}: unknown backend '{backend}'")
            continue
        leaf = by_name.get(name)
        if leaf is None:
            element, why, kind, defaulted = _build_external(backend, name, spec,
                                                            {})
            if defaulted:
                res.notes.append(f"{name}: Marmot defaults used ("
                                 + ", ".join(defaulted) + ")")
            if element is None:
                res.needs_inputs.append(f"{name} ({why})")
                continue
            const.append(element)
            res.added.append(name)
            changed = True
            continue
        if leaf.tag not in REPLACEABLE_SOLIDS and leaf.tag not in EXTERNAL_TAGS:
            res.skipped.append((name, str(leaf.tag)))
            res.notes.append(f"{name}: <{leaf.tag}> has no external-model form")
            continue
        blockers = [w for w in wrapper_by_solid.get(name, [])
                    if w.tag not in CONVERTIBLE_WRAPPERS]
        if blockers:
            res.skipped.append((name, blockers[0].tag))
            res.notes.append(f"{name}: wrapped by <{blockers[0].tag}>")
            continue
        element, why, kind, defaulted = _build_external(backend, name, spec,
                                                        leaf.attrib)
        if defaulted:
            res.notes.append(f"{name}: Marmot defaults used ("
                             + ", ".join(defaulted) + ")")
        if element is None:
            (res.needs_inputs if kind == "inputs"
             else res.skipped).append(f"{name} ({why})")
            continue
        if element.tag == leaf.tag and element.attrib == leaf.attrib:
            continue
        const[list(const).index(leaf)] = element
        res.replaced.append(name)
        backend_of[name] = backend
        changed = True

    for child in list(const):
        solid = child.get("solidModelName") if isinstance(child.tag, str) else None
        if (isinstance(child.tag, str) and child.tag in CONVERTIBLE_WRAPPERS
                and solid in backend_of):
            child.tag = POROUS_TAG[backend_of[solid]]
            res.wrappers.append(child.get("name") or "?")

    if not changed:
        if not res.notes:
            res.notes.append("nothing to rewrite")
        return res
    res.text = _serialize(deck_text, root)
    res.changed = True
    return res


# --------------------------------------------------------- output wiring -----
def _deck_max_time(root: ET.Element) -> str:
    for ev in root.iter("Events"):
        mt = ev.get("maxTime")
        if mt:
            return mt
    return ""


def inject_output(deck_text: str, name: str = "vtkOutput",
                  time_frequency: str = "") -> tuple[str, bool, str]:
    """Ensure the deck declares a ``<VTK>`` output and an event targets it.

    Returns ``(text, added, note)``.  The added event fires **once at the
    deck's ``maxTime``** (so a long simulation writes one file, not millions);
    when no ``maxTime`` is declared it falls back to *time_frequency*.  Existing
    VTK output/events are never removed or renamed.
    """
    try:
        root = _parse(deck_text)
    except ET.ParseError as exc:
        return deck_text, False, f"not valid XML ({exc})"

    added = False
    outputs = root.find("Outputs")
    vtk_el = None
    if outputs is not None:
        for child in list(outputs):
            if isinstance(child.tag, str) and child.tag == "VTK":
                vtk_el = child
                break
    vtk_name = vtk_el.get("name") if vtk_el is not None and vtk_el.get("name") \
        else name
    if vtk_el is None:
        if outputs is None:
            outputs = ET.SubElement(root, "Outputs")
        vtk_el = ET.SubElement(outputs, "VTK")
        vtk_el.set("name", vtk_name)
        added = True

    target = f"/Outputs/{vtk_name}"
    events = root.find("Events")
    wired = False
    for ev in (*root.iter("PeriodicEvent"), *root.iter("SoloEvent"),
               *root.iter("Event")):
        if target in (ev.get("target") or ""):
            wired = True
            break
    if not wired:
        if events is None:
            events = ET.SubElement(root, "Events")
            events.set("maxTime", "1.0")
        ev = ET.SubElement(events, "PeriodicEvent")
        ev.set("name", name + "Event")
        tf = _deck_max_time(root) or time_frequency or "1.0"
        ev.set("timeFrequency", tf)
        ev.set("target", target)
        added = True

    if not added:
        return deck_text, False, "VTK output already wired"
    return _serialize(deck_text, root), True, f"wired {target} @ {ev.get('timeFrequency')}"


# --------------------------------------------------------- contract repair ---
_VTKMESH_RE = re.compile(r'(<VTKMesh\b[^>]*?)\buseGlobalIds\s*=\s*"1"')
_DS_FILE_RE = re.compile(r'<DataSet\b[^>]*\bfile\s*=\s*"([^"]+)"')
_GLOBALIDS_RE = re.compile(r'Name\s*=\s*"GlobalIds"', re.I)
# a per-run suffix the converter appends to a VTK plotFileRoot, e.g.
# __marmot-LinearElastic / __marmot-VONMISES / __mfront-HoekBrownC2 /
# __regions-1a2b
_TAG_SUFFIX_RE = re.compile(r"__(?:builtin|marmot|mfront|regions)(?:-[A-Za-z0-9_.]+)?$")


def output_tag(backend: str, *, marmot_model: str = "",
               mfront_behaviour: str = "",
               assignments: dict | None = None) -> str:
    """The per-run output suffix: family + model/behaviour (+ a mix hash).

    ``marmot-LinearElastic`` · ``marmot-VONMISES`` ·
    ``mfront-HoekBrownC2`` · ``regions-1a2b`` (per-region mix) · ``""`` for a
    plain built-in run (keeps the deck's own root).
    """
    if assignments:
        blob = json.dumps(assignments, sort_keys=True, default=str)
        return f"{REGIONS_SUFFIX}-{hashlib.sha1(blob.encode()).hexdigest()[:4]}"
    if not needs_rewrite(backend):
        return ""
    if backend == MARMOT:
        name = marmot_model or "LinearElastic"
    else:
        name = mfront_behaviour or "builtin"
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", name) or "model"
    return f"{backend}-{safe}"


def relax_solver(deck_text: str, *, min_iter: int = 25,
                 min_cuts: int = 10) -> tuple[str, bool, str]:
    """Give a deck's nonlinear solver room to iterate (for external models).

    A plastic / viscoelastic model needs more than a couple of Newton
    iterations and at least one allowed time-step cut, but many sample decks
    ship ``newtonMaxIter="2" maxTimeStepCuts="1"`` and never converge.  This
    raises both to at least *min_iter* / *min_cuts* (it never lowers them).
    """
    try:
        root = _parse(deck_text)
    except ET.ParseError as exc:
        return deck_text, False, f"not valid XML ({exc})"
    changed = False
    notes: list[str] = []
    for nsp in root.iter("NonlinearSolverParameters"):
        for attr, minimum in (("newtonMaxIter", min_iter),
                              ("maxTimeStepCuts", min_cuts)):
            raw = nsp.get(attr)
            try:
                cur = int(float(raw)) if raw not in (None, "") else None
            except (TypeError, ValueError):
                cur = None
            if cur is None or cur < minimum:
                nsp.set(attr, str(minimum))
                changed = True
                notes.append(f"{attr}={minimum}")
    if not changed:
        return deck_text, False, ""
    return (_serialize(deck_text, root), True,
            "solver relaxed: " + ", ".join(notes))


def tag_output_root(deck_text: str, tag: str = "") -> tuple[str, bool, str]:
    """Set/normalize a deck's VTK output ``plotFileRoot``.

    Each run tags the root with its family (``__builtin``/``__marmot``/
    ``__mfront``/``__regions``) so runs of the same case do not overwrite each
    other.  Any *previous* family suffix is stripped first, so the tag never
    accumulates (``root__builtin__regions``).  With ``tag=""`` it only strips —
    used to keep the deck's own root for a built-in run.
    """
    try:
        root = _parse(deck_text)
    except ET.ParseError as exc:
        return deck_text, False, f"not valid XML ({exc})"
    changed = False
    names: list[str] = []
    for outs in root.iter("Outputs"):
        for child in list(outs):
            if not (isinstance(child.tag, str) and child.tag == "VTK"):
                continue
            base = child.get("plotFileRoot") or child.get("name") or "vtkOutput"
            base = _TAG_SUFFIX_RE.sub("", base)          # strip any old tag
            want = f"{base}__{tag}" if tag else base
            if child.get("plotFileRoot") != want:
                child.set("plotFileRoot", want)
                changed = True
            names.append(want)
    if not changed:
        return deck_text, False, ""
    return _serialize(deck_text, root), True, "output root -> " + ", ".join(names)


def _vtk_has_global_ids(path: Path, _seen=None) -> bool | None:
    """True/False/None (unknown) whether *path* carries ``GlobalIds`` arrays."""
    _seen = _seen or set()
    try:
        rp = path.resolve()
    except OSError:
        return None
    if rp in _seen or not path.is_file():
        return None
    _seen.add(rp)
    try:
        text = path.read_text(errors="ignore")
    except OSError:
        return None
    if _GLOBALIDS_RE.search(text):
        return True
    if path.suffix.lower() in (".vtm", ".pvd"):
        found = False
        for ref in _DS_FILE_RE.findall(text):
            sub = _vtk_has_global_ids(path.parent / ref, _seen)
            if sub:
                found = True
            elif sub is None:
                return None
        return True if found else False
    if "<VTKFile" in text:
        return False
    return None


def repair_global_ids(deck_text: str, base_dir: Path) -> tuple[str, list[str]]:
    """Flip ``<VTKMesh useGlobalIds="1">`` to ``"0"`` when the mesh has none."""
    repaired: list[str] = []

    def check(m: re.Match) -> str:
        head = m.group(0)
        file_m = re.search(r'\bfile\s*=\s*"([^"]+)"', head)
        if not file_m:
            return head
        ref = file_m.group(1)
        status = _vtk_has_global_ids(Path(base_dir) / ref)
        if status is False:
            repaired.append(ref)
            base = m.group(1)
            return base + 'useGlobalIds="0"'
        return head

    new_text = _VTKMESH_RE.sub(check, deck_text)
    return new_text, repaired


# ------------------------------------------------------------- case walk -----
@dataclass
class PrepareResult:
    deck: Path
    written: list[Path] = field(default_factory=list)
    changed: bool = False
    report: list[str] = field(default_factory=list)
    already: bool = False
    skipped: list[tuple[str, str]] = field(default_factory=list)
    needs_inputs: list[str] = field(default_factory=list)
    output_added: bool = False
    global_ids_repaired: list[str] = field(default_factory=list)

    @property
    def note(self) -> str:
        return "; ".join(self.report)


def _base_deck(deck: Path) -> Path:
    for tag in (MARMOT, MFRONT, REGIONS_SUFFIX):
        suffix = f"__{tag}"
        if deck.stem.endswith(suffix):
            original = deck.with_name(deck.stem[:-len(suffix)] + deck.suffix)
            if original.is_file():
                return original
    return deck


def _walk(case_dir: Path, deck: Path, suffix: str, rewrite) -> PrepareResult:
    case_dir = Path(case_dir)
    deck = _base_deck(Path(deck))
    written: list[Path] = []
    report: list[str] = []
    variant_of: dict[Path, Path | None] = {}
    already: list[bool] = []
    skipped: list[tuple[str, str]] = []
    needs_inputs: list[str] = []

    def visit(path: Path) -> Path | None:
        path = path.resolve()
        if path in variant_of:
            return variant_of[path]
        variant_of[path] = None
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return None
        include_map = {}
        for ref in _INCLUDE_RE.findall(text):
            ref = ref.strip()
            if not ref.lower().endswith(".xml"):
                continue
            target = path.parent / ref
            if target.is_file():
                child = visit(target)
                if child is not None:
                    include_map[ref] = child.name
        result = rewrite(text, include_map or None)
        if not result.changed:
            if result.notes:
                report.append(f"{path.name}: {'; '.join(result.notes)}")
            if result.already:
                already.append(True)
            skipped.extend(result.skipped)
            needs_inputs.extend(result.needs_inputs)
            return None
        out = path.parent / f"{path.stem}{suffix}{path.suffix}"
        out.write_text(result.text, encoding="utf-8")
        written.append(out)
        variant_of[path] = out
        detail = ("replaced " + ", ".join(result.replaced)) if result.replaced \
            else ("added " + ", ".join(result.added)) if result.added else ""
        if result.notes:
            detail = (detail + "; " if detail else "") + "; ".join(result.notes)
        report.append(f"{path.name} -> {out.name}: {detail or 'rewritten'}")
        return out

    variant = visit(deck)
    if variant is None:
        return PrepareResult(deck, report=report or ["nothing to rewrite"],
                             already=bool(already), skipped=skipped,
                             needs_inputs=needs_inputs)
    return PrepareResult(variant, written=written, changed=True, report=report)


def _chain_files(deck: Path) -> list[Path]:
    """Every ``.xml`` file reachable from *deck* via ``<Included>``."""
    seen: dict[Path, None] = {}
    order: list[Path] = []

    def visit(path: Path) -> None:
        try:
            rp = path.resolve()
        except OSError:
            return
        if rp in seen or not path.is_file():
            return
        seen[rp] = None
        order.append(rp)
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return
        for ref in _INCLUDE_RE.findall(text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                visit(path.parent / ref)

    visit(deck)
    return order


def convert_case(case_dir: Path, deck: Path, backend: str, *,
                 suffix: str = "", assignments: dict | None = None,
                 wire_output: bool = True, fix_global_ids: bool = True,
                 adapt_solver: bool = True, **opts) -> PrepareResult:
    """Rewrite *deck* (and its includes) for *backend*, then wire output/repair.

    ``assignments`` selects the per-region (mixed) rewrite; otherwise every
    replaceable solid is switched to *backend*.  ``builtin`` leaves the
    constitutive block alone but still wires output and repairs GlobalIds.
    """
    case_dir = Path(case_dir)
    deck = _base_deck(Path(deck))

    if assignments:
        suffix = suffix or f"__{REGIONS_SUFFIX}"
        res = _walk(case_dir, deck, suffix,
                    lambda text, im: rewrite_deck_mixed(text, assignments,
                                                        include_map=im))
    elif needs_rewrite(backend):
        suffix = suffix or f"__{backend}"
        res = _walk(case_dir, deck, suffix,
                    lambda text, im: rewrite_deck(text, backend, include_map=im,
                                                  **opts))
    else:
        res = PrepareResult(deck, report=["built-in GEOS: runs as uploaded"],
                            already=True)

    runnable = res.deck
    # Post-process: wire the output into the file that owns <Events> (often an
    # included *_base.xml), so the event uses the deck's real maxTime and does
    # not conflict with an existing <Events> block.  Also repair GlobalIds
    # across the whole include chain.
    chain = _chain_files(runnable) if runnable.is_file() else []
    if wire_output and runnable.is_file():
        target = runnable
        for f in chain:
            try:
                if "<Events" in f.read_text(errors="ignore"):
                    target = f
                    break
            except OSError:
                continue
        text = target.read_text(errors="ignore")
        new_text, added, note = inject_output(text)
        if added:
            target.write_text(new_text, encoding="utf-8")
            res.output_added = True
            if target not in res.written:
                res.written.append(target)
            res.report.append(f"{target.name}: {note}")
        elif note:
            res.report.append(f"{target.name}: {note}")
    if fix_global_ids and runnable.is_file():
        for f in chain:
            try:
                text = f.read_text(errors="ignore")
            except OSError:
                continue
            if "useGlobalIds" not in text:
                continue
            new_text, repaired = repair_global_ids(text, f.parent)
            if repaired:
                f.write_text(new_text, encoding="utf-8")
                res.global_ids_repaired.extend(repaired)
                res.report.append(
                    f"{f.name}: useGlobalIds=0 (mesh lacks GlobalIds: "
                    f"{', '.join(repaired)})")
    # Tag the VTK output root so each run writes its own .pvd/folder, per
    # family AND per model/behaviour (LinearElastic vs VONMISES vs …).
    tag = output_tag(backend, marmot_model=opts.get("marmot_model", ""),
                     mfront_behaviour=opts.get("mfront_behaviour", ""),
                     assignments=assignments)
    seen_files: set[Path] = set()
    for f in [runnable, *chain]:
        try:
            rp = f.resolve()
        except OSError:
            continue
        if rp in seen_files or not f.is_file():
            continue
        seen_files.add(rp)
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        if "<VTK" not in text:
            continue
        new_text, tagged, note = tag_output_root(text, tag)
        if tagged:
            f.write_text(new_text, encoding="utf-8")
            if f not in res.written:
                res.written.append(f)
            res.report.append(f"{f.name}: {note}")
    # An external (plastic/viscoelastic) model needs more Newton iterations and
    # allowed time-step cuts than many sample decks ship — give it room.
    external_run = (needs_rewrite(backend)
                    or any((s.get("backend") or "").lower() in (MARMOT, MFRONT)
                           for s in (assignments or {}).values()))
    if adapt_solver and external_run:
        seen2: set[Path] = set()
        for f in [runnable, *chain]:
            try:
                rp = f.resolve()
            except OSError:
                continue
            if rp in seen2 or not f.is_file():
                continue
            seen2.add(rp)
            try:
                text = f.read_text(errors="ignore")
            except OSError:
                continue
            if "NonlinearSolverParameters" not in text:
                continue
            new_text, relaxed, note = relax_solver(text)
            if relaxed:
                f.write_text(new_text, encoding="utf-8")
                if f not in res.written:
                    res.written.append(f)
                res.report.append(f"{f.name}: {note}")
    return res
