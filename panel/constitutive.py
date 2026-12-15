"""Run a GEOS deck with an external constitutive model (Marmot / MFront).

The constitutive model is chosen *inside* the deck (a ``<Constitutive>``
block), not on the command line, so a case that selects the Marmot or MFront
backend cannot just be handed a different executable: the deck must be
rewritten first.  This module does that rewrite.

The rule is "replace the solid model the deck already uses, keep its name":
every solver and ``ElementRegions`` reference keeps working, and poromechanics
decks get their porous wrapper replaced too
(``PorousElasticIsotropic`` -> ``PorousMarmot`` / ``PorousMFront``).

Two levels:

* :func:`rewrite_deck` — pure, one file's text in and out.  This is the part
  worth unit-testing.
* :func:`prepare_case` — walks the deck's ``<Included>`` chain, rewrites the
  file that holds ``<Constitutive>`` (often a ``*_base.xml`` fragment) and
  repoints the include in the files above it, so the *runnable* deck always
  leads to the rewritten model.  Originals are never modified: the variants
  are written next to them as ``<stem>__<backend>.xml``.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

# Constitutive backends the panel offers.
BUILTIN = "builtin"
MARMOT = "marmot"
MFRONT = "mfront"
BACKENDS = (BUILTIN, MARMOT, MFRONT)

# The deck element an external backend maps onto.
EXTERNAL_TAG = {MARMOT: "Marmot", MFRONT: "MFront"}
# ... and its poromechanics wrapper (`PorousSolid<MODEL, ConstantPermeability>`,
# registered by PorousSolid.cpp in the geos-extension patch).
POROUS_TAG = {MARMOT: "PorousMarmot", MFRONT: "PorousMFront"}

# Solid GEOS constitutive models the rewriter is willing to stand in for.
# Each is a `SolidBase` with elastic moduli, so an external model can take its
# place; anything else in <Constitutive> (fluids, porosity, permeability,
# contact, NullModel, ...) is left untouched.
REPLACEABLE_SOLIDS = frozenset({
    "ElasticIsotropic",
    "ElasticIsotropicPressureDependent",
    "ElasticOrthotropic",
    "ElasticTransverseIsotropic",
    "DruckerPrager",
    "DruckerPragerExtended",
    "ModifiedCamClay",
    "PerfectlyPlastic",
    "DelftEgg",
    "ViscoElasticIsotropic",
    "ViscoDruckerPrager",
    "ViscoDruckerPragerExtended",
    "ViscoModifiedCamClay",
    "ViscoDelftEgg",
})

# `SolidBase` attributes carried over to the replacement element.  Density in
# particular matters for anything gravity-driven (poromechanics).
CARRIED_ATTRS = ("defaultDensity", "defaultThermalExpansionCoefficient")

# The porous wrappers that have an external-model counterpart.  The registered
# type is `PorousSolid<MODEL, ConstantPermeability>`, i.e. exactly the plain
# `Porous<Solid>` form — a `Porous<Solid>CarmanKozenyPermeability` wrapper has
# no equivalent and its solid must be left alone.
SUPPORTED_WRAPPERS = frozenset(f"Porous{solid}" for solid in REPLACEABLE_SOLIDS)

_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')
_PROLOG_RE = re.compile(r"(?s)\A(.*?)(<Problem\b)")


def needs_rewrite(backend: str) -> bool:
    """True when *backend* requires the deck to be rewritten before running."""
    return (backend or "").strip().lower() in (MARMOT, MFRONT)


def elastic_moduli(attrib) -> tuple[float, float] | None:
    """``(E, nu)`` from a solid element's attributes, or ``None``.

    Accepts the two ways GEOS writes isotropic elasticity: Young's modulus +
    Poisson's ratio, or bulk + shear modulus (converted here).
    """
    def number(key: str) -> float | None:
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
    if bulk is None or shear is None or (3.0 * bulk + shear) == 0.0:
        return None
    young = 9.0 * bulk * shear / (3.0 * bulk + shear)
    poisson = (3.0 * bulk - 2.0 * shear) / (2.0 * (3.0 * bulk + shear))
    return young, poisson


def _num(value: float) -> str:
    """A compact, lossless-enough literal for an XML attribute."""
    return f"{value:.12g}"


def _prolog(text: str) -> str:
    """Everything before ``<Problem>`` (XML declaration, ``<?xml-model?>``).

    ``ElementTree`` drops processing instructions on the floor, so the
    rewritten file keeps the original header verbatim.
    """
    m = _PROLOG_RE.match(text)
    return m.group(1) if m else ""


@dataclass
class RewriteResult:
    """Outcome of rewriting one file."""

    text: str
    changed: bool = False
    replaced: list[str] = field(default_factory=list)
    wrappers: list[str] = field(default_factory=list)
    """Solids left alone as ``(material_name, model_tag)`` — models the target
    backend cannot stand in for, so a caller can say exactly why."""
    skipped: list[tuple[str, str]] = field(default_factory=list)
    """Solids skipped because a caller input (the MFront library/behaviour) was
    missing — a configuration gap rather than an unsupported model."""
    needs_inputs: list[str] = field(default_factory=list)
    note: str = ""
    """True when the deck already declares the target model (nothing to do)."""
    already: bool = False


def _mfront_properties(given: str, attrib) -> str:
    """``Name:value;...`` for the MFront element.

    The adapter matches properties **by name** (order-independent) and requires
    every property the behaviour declares, so the deck's elastic moduli are
    merged in only for the names the caller did not supply.
    """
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


def _external_element(leaf: ET.Element, backend: str, *,
                      marmot_model: str, marmot_properties: str,
                      mfront_library: str, mfront_behaviour: str,
                      mfront_properties: str) -> tuple[ET.Element | None, str, str]:
    """The replacement element for *leaf*: ``(element | None, reason, kind)``.

    ``kind`` says who can fix it: ``"unsupported"`` when this backend simply
    cannot stand in for the model, ``"inputs"`` when a caller-supplied input
    (the MFront library/behaviour) is missing, ``""`` on success.
    """
    name = leaf.get("name") or ""
    el = ET.Element(EXTERNAL_TAG[backend])
    if name:
        el.set("name", name)
    if backend == MARMOT:
        props = (marmot_properties or "").strip()
        if not props:
            moduli = elastic_moduli(leaf.attrib)
            if moduli is None:
                return None, "no elastic moduli to map", "unsupported"
            props = f"{_num(moduli[0])};{_num(moduli[1])}"
        el.set("model", marmot_model or "LinearElastic")
        el.set("materialProperties", props)
    else:
        if not (mfront_library and mfront_behaviour):
            return None, "library/behaviour not given", "inputs"
        props = _mfront_properties(mfront_properties, leaf.attrib)
        if not props:
            return None, "no material properties given", "inputs"
        el.set("library", mfront_library)
        el.set("behaviour", mfront_behaviour)
        el.set("materialProperties", props)
    for attr in CARRIED_ATTRS:
        value = leaf.get(attr)
        if value is not None:
            el.set(attr, value)
    return el, "", ""


def rewrite_deck(deck_text: str, backend: str, *,
                 marmot_model: str = "LinearElastic",
                 marmot_properties: str = "",
                 mfront_library: str = "",
                 mfront_behaviour: str = "",
                 mfront_properties: str = "",
                 include_map: dict[str, str] | None = None) -> RewriteResult:
    """Rewrite one deck (or fragment) for *backend*.

    ``include_map`` maps an ``<Included><File name="...">`` reference onto the
    rewritten variant of that file; entries are applied before serialising.
    Returns the input text unchanged (``changed=False``) whenever there is
    nothing to do, with the reason in ``note``.
    """
    if not needs_rewrite(backend):
        return RewriteResult(deck_text, note="built-in GEOS: the deck runs as uploaded")

    try:
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        root = ET.fromstring(deck_text, parser=parser)
    except ET.ParseError as exc:
        return RewriteResult(deck_text, note=f"not valid XML ({exc})")

    changed = False
    replaced: list[str] = []
    wrappers: list[str] = []
    skipped_solids: list[tuple[str, str]] = []
    needs_inputs: list[str] = []
    notes: list[str] = []

    # 1. point the includes at their rewritten variants.
    if include_map:
        for included in root.iter("Included"):
            for file_el in included.findall("File"):
                name = file_el.get("name", "")
                if name in include_map:
                    file_el.set("name", include_map[name])
                    changed = True

    # 2. replace the solid models, keeping every name.
    tag = EXTERNAL_TAG[backend]
    const = root.find("Constitutive")
    if const is None:
        if not changed:
            return RewriteResult(deck_text, note="no <Constitutive> block in this file")
        notes.append("include references updated")
    elif const.find(tag) is not None:
        if not changed:
            return RewriteResult(deck_text, note=f"already uses <{tag}>",
                                 already=True)
        notes.append(f"already uses <{tag}>; include references updated")
    else:
        leaves = [child for child in list(const)
                  if isinstance(child.tag, str) and child.tag in REPLACEABLE_SOLIDS]
        if not leaves:
            if not changed:
                return RewriteResult(
                    deck_text,
                    note="no replaceable solid model in <Constitutive>")
            notes.append("no replaceable solid model")
        else:
            # A solid can be wrapped by a porosity/permeability model; the
            # wrapper has to be replaced in step with it (its template type
            # holds the solid), and only the plain `Porous<Solid>` form has an
            # external-model counterpart.
            wrapper_by_solid: dict[str, list[ET.Element]] = {}
            for child in list(const):
                if isinstance(child.tag, str) and child.tag.startswith("Porous"):
                    ref = child.get("solidModelName")
                    if ref:
                        wrapper_by_solid.setdefault(ref, []).append(child)
            skipped: list[str] = []
            for leaf in leaves:
                name = leaf.get("name") or "?"
                blockers = [w for w in wrapper_by_solid.get(name, [])
                            if w.tag not in SUPPORTED_WRAPPERS]
                if blockers:
                    skipped.append(
                        f"{name} (wrapped by <{blockers[0].tag}>, which has no "
                        "external-model form)")
                    skipped_solids.append((name, blockers[0].tag))
                    continue
                element, why, kind = _external_element(
                    leaf, backend, marmot_model=marmot_model,
                    marmot_properties=marmot_properties,
                    mfront_library=mfront_library,
                    mfront_behaviour=mfront_behaviour,
                    mfront_properties=mfront_properties)
                if element is None:
                    skipped.append(f"{name} ({why})")
                    if kind == "inputs":
                        needs_inputs.append(f"{name} ({why})")
                    else:
                        skipped_solids.append((name, str(leaf.tag)))
                    continue
                const[list(const).index(leaf)] = element
                replaced.append(name)
                changed = True
            if skipped:
                notes.append("skipped: " + "; ".join(skipped))
            for child in list(const):
                if (isinstance(child.tag, str)
                        and child.tag in SUPPORTED_WRAPPERS
                        and child.get("solidModelName") in replaced):
                    child.tag = POROUS_TAG[backend]
                    wrappers.append(child.get("name") or "?")

    if not changed:
        return RewriteResult(deck_text, note="; ".join(notes) or "nothing to rewrite",
                             skipped=skipped_solids, needs_inputs=needs_inputs)

    ET.indent(root, space="  ")
    return RewriteResult(_prolog(deck_text) + ET.tostring(root, encoding="unicode"),
                         changed=True, replaced=replaced, wrappers=wrappers,
                         skipped=skipped_solids, needs_inputs=needs_inputs,
                         note="; ".join(notes))


@dataclass
class PrepareResult:
    """Outcome of preparing a whole case (deck + its includes)."""

    deck: Path
    written: list[Path] = field(default_factory=list)
    changed: bool = False
    report: list[str] = field(default_factory=list)
    """True when the deck (or one of its includes) already declares the model."""
    already: bool = False
    """Solids the backend cannot stand in for, aggregated over the chain."""
    skipped: list[tuple[str, str]] = field(default_factory=list)
    """Solids skipped because an input (MFront library/behaviour) was missing."""
    needs_inputs: list[str] = field(default_factory=list)


def declares_model(case_dir: Path, deck: Path, backend: str) -> bool:
    """True when *deck* (or something it ``<Included>``s) declares the model.

    A cheap check that rewrites nothing: the run stage uses it to avoid
    preparing (compiling) a behaviour the deck already names.
    """
    if not needs_rewrite(backend):
        return False
    tag = EXTERNAL_TAG[backend]
    pattern = re.compile(rf"<{tag}\b")
    seen: set[Path] = set()

    def visit(path: Path) -> bool:
        path = path.resolve()
        if path in seen or not path.is_file():
            return False
        seen.add(path)
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return False
        if pattern.search(text):
            return True
        for ref in _INCLUDE_RE.findall(text):
            ref = ref.strip()
            if ref.lower().endswith(".xml") and visit(path.parent / ref):
                return True
        return False

    return visit(Path(deck))


def _base_deck(deck: Path) -> Path:
    """Strip a ``__<backend>`` variant suffix, when the original still exists."""
    for backend in (MARMOT, MFRONT):
        suffix = f"__{backend}"
        if deck.stem.endswith(suffix):
            original = deck.with_name(deck.stem[:-len(suffix)] + deck.suffix)
            if original.is_file():
                return original
    return deck


def prepare_case(case_dir: Path, deck: Path, backend: str, *,
                 suffix: str = "", **opts) -> PrepareResult:
    """Rewrite *deck* (and whatever it includes) for *backend*.

    Returns the deck to run: a ``<stem>__<backend>.xml`` variant when anything
    changed, otherwise the original *deck* untouched.  A previous variant is
    always re-derived from the original file, so switching backend (or fixing
    the properties) never compounds.
    """
    case_dir = Path(case_dir)
    deck = _base_deck(Path(deck))
    if not needs_rewrite(backend):
        return PrepareResult(deck, report=["built-in GEOS: the deck runs as uploaded"])

    suffix = suffix or f"__{backend}"
    written: list[Path] = []
    report: list[str] = []
    variant_of: dict[Path, Path | None] = {}
    already: list[bool] = []
    skipped_solids: list[tuple[str, str]] = []
    needs_inputs: list[str] = []

    def visit(path: Path) -> Path | None:
        path = path.resolve()
        if path in variant_of:
            return variant_of[path]
        variant_of[path] = None                      # guards include cycles
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return None
        include_map: dict[str, str] = {}
        for ref in _INCLUDE_RE.findall(text):
            ref = ref.strip()
            if not ref.lower().endswith(".xml"):
                continue
            target = path.parent / ref
            if not target.is_file():
                continue
            child = visit(target)
            if child is not None:
                include_map[ref] = child.name
        result = rewrite_deck(text, backend, include_map=include_map or None,
                              **opts)
        if not result.changed:
            if result.note:
                report.append(f"{path.name}: {result.note}")
            if result.already:
                already.append(True)
            skipped_solids.extend(result.skipped)
            needs_inputs.extend(result.needs_inputs)
            return None
        out = path.parent / f"{path.stem}{suffix}{path.suffix}"
        out.write_text(result.text, encoding="utf-8")
        written.append(out)
        variant_of[path] = out
        detail = ""
        if result.replaced:
            detail = "replaced " + ", ".join(result.replaced)
            if result.wrappers:
                detail += " (wrappers: " + ", ".join(result.wrappers) + ")"
        elif result.note:
            detail = result.note
        report.append(f"{path.name} -> {out.name}" + (f": {detail}" if detail else ""))
        return out

    variant = visit(deck)
    if variant is None:
        return PrepareResult(deck, report=report or ["nothing to rewrite"],
                             already=bool(already), skipped=skipped_solids,
                             needs_inputs=needs_inputs)
    return PrepareResult(variant, written=written, changed=True, report=report)
