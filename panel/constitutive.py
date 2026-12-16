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
EXTERNAL_TAGS = frozenset(EXTERNAL_TAG.values())
# ... and its poromechanics wrapper (`PorousSolid<MODEL, ConstantPermeability>`,
# registered by PorousSolid.cpp in the geos-extension patch).
POROUS_TAG = {MARMOT: "PorousMarmot", MFRONT: "PorousMFront"}

# The ``__<suffix>`` variant written for a per-region (mixed) rewrite.
REGIONS_SUFFIX = "regions"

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

# Marmot models whose properties a deck's elastic moduli can fill in (exactly
# E;nu).  Every other Marmot model needs its own, explicit property list, so the
# rewrite must not silently map two values onto a model that needs seven.
MARMOT_ELASTIC_MODELS = frozenset({"LinearElastic", "LINEARELASTIC"})

# The porous wrappers that have an external-model counterpart.  The registered
# type is `PorousSolid<MODEL, ConstantPermeability>`, i.e. exactly the plain
# `Porous<Solid>` form — a `Porous<Solid>CarmanKozenyPermeability` wrapper has
# no equivalent and its solid must be left alone.
SUPPORTED_WRAPPERS = frozenset(f"Porous{solid}" for solid in REPLACEABLE_SOLIDS)

# Wrappers the *mixed* rewrite can retag in step with their solid: the plain
# `Porous<Solid>` forms, built-in or external (`PorousMarmot` -> `PorousMFront`
# when a solid changes backend).  A `Porous<Solid>CarmanKozeny...` wrapper has no
# external counterpart and blocks the rewrite, as in the single-backend path.
CONVERTIBLE_WRAPPERS = SUPPORTED_WRAPPERS | frozenset(POROUS_TAG.values())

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
    """Names of constitutive entries the rewrite *added* because a region named
    a model the deck never defined (per-region rewrite only)."""
    added: list[str] = field(default_factory=list)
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


def _build_external(backend: str, name: str, spec: dict,
                    attrib) -> tuple[ET.Element | None, str, str]:
    """The external element for *name* from a normalized *spec*.

    ``spec`` keys: ``model``/``properties`` for Marmot, ``library`` /
    ``behaviour`` / ``properties`` for MFront.  ``attrib`` is the attributes of
    the solid being replaced (its elastic moduli fill in missing properties).
    Returns ``(element | None, reason, kind)``; ``kind`` is ``"unsupported"``,
    ``"inputs"`` or ``""`` (see :func:`_external_element`).
    """
    el = ET.Element(EXTERNAL_TAG[backend])
    if name:
        el.set("name", name)
    if backend == MARMOT:
        model = spec.get("model") or "LinearElastic"
        props = (spec.get("properties") or "").strip()
        if not props:
            if model not in MARMOT_ELASTIC_MODELS:
                return None, (f"Marmot '{model}' needs its full property list "
                              "(it is not a 2-value elastic model)"), "inputs"
            moduli = elastic_moduli(attrib)
            if moduli is None:
                return None, "no elastic moduli to map", "unsupported"
            props = f"{_num(moduli[0])};{_num(moduli[1])}"
        el.set("model", model)
        el.set("materialProperties", props)
    else:
        library = (spec.get("library") or "").strip()
        behaviour = (spec.get("behaviour") or "").strip()
        if not (library and behaviour):
            return None, "library/behaviour not given", "inputs"
        props = _mfront_properties(spec.get("properties") or "", attrib)
        if not props:
            return None, "no material properties given", "inputs"
        el.set("library", library)
        el.set("behaviour", behaviour)
        el.set("materialProperties", props)
    for attr in CARRIED_ATTRS:
        value = (attrib or {}).get(attr)
        if value is not None:
            el.set(attr, value)
    return el, "", ""


def _external_element(leaf: ET.Element, backend: str, *,
                      marmot_model: str, marmot_properties: str,
                      mfront_library: str, mfront_behaviour: str,
                      mfront_properties: str) -> tuple[ET.Element | None, str, str]:
    """The replacement element for *leaf*: ``(element | None, reason, kind)``.

    ``kind`` says who can fix it: ``"unsupported"`` when this backend simply
    cannot stand in for the model, ``"inputs"`` when a caller-supplied input
    (the MFront library/behaviour) is missing, ``""`` on success.
    """
    if backend == MARMOT:
        spec = {"model": marmot_model, "properties": marmot_properties}
    else:
        spec = {"library": mfront_library, "behaviour": mfront_behaviour,
                "properties": mfront_properties}
    return _build_external(backend, leaf.get("name") or "", spec, leaf.attrib)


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


def rewrite_deck_mixed(deck_text: str, assignments: dict, *,
                       include_map: dict[str, str] | None = None) -> RewriteResult:
    """Rewrite one deck with a *per-solid* backend assignment.

    ``assignments`` maps a constitutive model name onto a spec::

        {"rock1": {"backend": "mfront", "library": "libIso.so",
                   "behaviour": "IsotropicLinearElasticity",
                   "properties": "YoungModulus:5.0e9;PoissonRatio:0.25"},
         "rock2": {"backend": "builtin"},                  # left untouched
         "rock3": {"backend": "marmot", "model": "LinearElastic",
                   "properties": "8.0e9;0.3"}}

    Unlike :func:`rewrite_deck`, which swaps *every* solid to one backend, this
    rewrites each solid to its own backend, so one deck can mix built-in GEOS,
    Marmot and MFront models.  A solid assigned ``builtin`` — or absent from
    ``assignments`` — is left as it is.  A name no ``<Constitutive>`` entry
    defines yet is *added*: that is how a region whose ``materialList`` points
    at a model the deck never defined gets its entry.
    """
    if not assignments:
        return RewriteResult(deck_text, note="no per-region assignments")

    try:
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        root = ET.fromstring(deck_text, parser=parser)
    except ET.ParseError as exc:
        return RewriteResult(deck_text, note=f"not valid XML ({exc})")

    changed = False
    if include_map:
        for included in root.iter("Included"):
            for file_el in included.findall("File"):
                name = file_el.get("name", "")
                if name in include_map:
                    file_el.set("name", include_map[name])
                    changed = True

    const = root.find("Constitutive")
    if const is None:
        if changed:
            ET.indent(root, space="  ")
            return RewriteResult(
                _prolog(deck_text) + ET.tostring(root, encoding="unicode"),
                changed=True, note="include references updated")
        return RewriteResult(deck_text, note="no <Constitutive> block in this file")

    replaced: list[str] = []
    added: list[str] = []
    wrappers: list[str] = []
    skipped_solids: list[tuple[str, str]] = []
    needs_inputs: list[str] = []
    notes: list[str] = []

    by_name = {child.get("name"): child for child in list(const)
               if isinstance(child.tag, str) and child.get("name")}

    # A solid can be wrapped by a porosity/permeability model; only the plain
    # `Porous<Solid>` form has an external-model counterpart (see rewrite_deck).
    wrapper_by_solid: dict[str, list[ET.Element]] = {}
    for child in list(const):
        if isinstance(child.tag, str) and child.tag.startswith("Porous"):
            ref = child.get("solidModelName")
            if ref:
                wrapper_by_solid.setdefault(ref, []).append(child)

    backend_of_replaced: dict[str, str] = {}
    for name, spec in assignments.items():
        backend = (spec.get("backend") or BUILTIN).strip().lower()
        if backend == BUILTIN:
            continue                       # keep the built-in model as it is
        if backend not in EXTERNAL_TAG:
            notes.append(f"{name}: unknown backend '{backend}'")
            continue
        leaf = by_name.get(name)
        if leaf is None:
            element, why, kind = _build_external(backend, name, spec, {})
            if element is None:
                # an *added* entry has no source model to blame: the caller
                # must supply the inputs (properties / library / behaviour)
                needs_inputs.append(f"{name} ({why})")
                continue
            const.append(element)
            added.append(name)
            changed = True
            continue
        if leaf.tag not in REPLACEABLE_SOLIDS and leaf.tag not in EXTERNAL_TAGS:
            skipped_solids.append((name, str(leaf.tag)))
            notes.append(f"{name}: <{leaf.tag}> has no external-model form")
            continue
        blockers = [w for w in wrapper_by_solid.get(name, [])
                    if w.tag not in CONVERTIBLE_WRAPPERS]
        if blockers:
            skipped_solids.append((name, blockers[0].tag))
            notes.append(f"{name} (wrapped by <{blockers[0].tag}>, which has no "
                         "external-model form)")
            continue
        element, why, kind = _build_external(backend, name, spec, leaf.attrib)
        if element is None:
            (needs_inputs if kind == "inputs" else skipped_solids).append(
                f"{name} ({why})")
            continue
        if element.tag == leaf.tag and element.attrib == leaf.attrib:
            continue                       # already exactly this: nothing to do
        const[list(const).index(leaf)] = element
        replaced.append(name)
        backend_of_replaced[name] = backend
        changed = True

    # wrappers follow their solid, in step with the backend it was given
    for child in list(const):
        solid = child.get("solidModelName") if isinstance(child.tag, str) else None
        if (isinstance(child.tag, str) and child.tag in CONVERTIBLE_WRAPPERS
                and solid in backend_of_replaced):
            child.tag = POROUS_TAG[backend_of_replaced[solid]]
            wrappers.append(child.get("name") or "?")

    if not changed:
        return RewriteResult(deck_text,
                             note="; ".join(notes) or "nothing to rewrite",
                             skipped=skipped_solids, needs_inputs=needs_inputs)

    ET.indent(root, space="  ")
    return RewriteResult(_prolog(deck_text) + ET.tostring(root, encoding="unicode"),
                         changed=True, replaced=replaced, added=added,
                         wrappers=wrappers, skipped=skipped_solids,
                         needs_inputs=needs_inputs, note="; ".join(notes))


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
    """Strip a ``__<backend>`` / ``__regions`` variant suffix, when the
    original still exists."""
    for tag in (MARMOT, MFRONT, REGIONS_SUFFIX):
        suffix = f"__{tag}"
        if deck.stem.endswith(suffix):
            original = deck.with_name(deck.stem[:-len(suffix)] + deck.suffix)
            if original.is_file():
                return original
    return deck


def _walk(case_dir: Path, deck: Path, suffix: str, rewrite) -> PrepareResult:
    """Walk *deck* and its ``<Included>`` chain, applying *rewrite* to each file.

    ``rewrite(text, include_map)`` returns a :class:`RewriteResult`; a file that
    changes is written as ``<stem><suffix>.xml`` and the includes above it are
    repointed.  Shared by the single-backend and per-region preparations.
    """
    case_dir = Path(case_dir)
    deck = _base_deck(Path(deck))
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
        result = rewrite(text, include_map or None)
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
        elif result.added:
            detail = "added " + ", ".join(result.added)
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
    return _walk(case_dir, deck, suffix,
                 lambda text, im: rewrite_deck(text, backend, include_map=im,
                                               **opts))


def prepare_case_mixed(case_dir: Path, deck: Path, assignments: dict, *,
                       suffix: str = "") -> PrepareResult:
    """Rewrite *deck* (and its includes) with a per-region *assignments* map.

    The per-region counterpart of :func:`prepare_case`: each solid is rewritten
    to the backend its assignment names, so one deck can mix backends.  The
    variant is written as ``<stem>__regions.xml``; the originals are untouched.
    """
    case_dir = Path(case_dir)
    deck = _base_deck(Path(deck))
    suffix = suffix or f"__{REGIONS_SUFFIX}"
    return _walk(case_dir, deck, suffix,
                 lambda text, im: rewrite_deck_mixed(text, assignments,
                                                     include_map=im))
