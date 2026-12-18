"""Compatibility engine: ``(sample × family × model) → verdict + reason``.

The verdict is decided from the catalog (physics, solid models, wrappers,
missing data) and the model descriptor (required physics, strain hypothesis) —
never from a scatter of ``if`` statements in the UI.  Rules live in
:data:`RULES`, each a small predicate; the first hit wins, so ordering encodes
precedence.

Verdicts
--------
``compatible``   the pair runs as-is (or with a value-preserving mapping).
``limited``      the pair runs with a *labelled* approximation (e.g. an elastic
                 stand-in for a plastic model; only ``E;nu`` mapped).
``incompatible`` the pair cannot run; ``reason`` says why.

Every non-``compatible`` verdict carries a machine-stable ``reason`` token
(``incompatible.fluid-only`` …) and a human ``message``.  The tokens are the
allow-list the test matrix gates on.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import catalog as cat_mod
from .descriptors import ModelDescriptor

FAMILIES = ("builtin", "marmot", "mfront")

# Solvers whose external-model adapter is known to crash or mis-handle the
# region (a defect to fix, surfaced rather than hidden).  Keyed by solver tag
# prefix; value is the reason token.
ADAPTER_UNSAFE_SOLVERS = {
    "SolidMechanicsLagrangeContact": "limited.adapter-crash",
    "SolidMechanicsAugmentedLagrangianContact": "limited.adapter-crash",
    "OneWayCoupledFractureFlowContactMechanics": "limited.adapter-crash",
    "Hydrofracture": "limited.adapter-nonconvergence",
}

# Solvers whose constitutive pass-through does not accept an external solid
# model at all (they look up a concrete built-in type): attempting them is a
# guaranteed runtime failure, so they are incompatible up front.
UNSUPPORTED_SOLVERS = {
    "SolidMechanics_MPM": "incompatible.solver",
    "SeismicityRate": "incompatible.solver",
    "PhaseFieldDamageFEM": "incompatible.solver",
    "PhaseFieldFracture": "incompatible.solver",
    "PhaseFieldPoromechanics": "incompatible.solver",
    "TriaxialDriver": "incompatible.solver",
}

# Solvers whose constitutive pass-through cannot host an MFront behaviour: the
# generic MFront interface does not supply the coupling/tangent the
# embedded-fracture solver needs, so the coupled solid residual stalls just
# above tolerance and GEOS aborts with "Nonconverged solutions not allowed".
# Not a general "external model" limit -- built-in GEOS *and* Marmot converge on
# the very same deck (verified on efemFractureMechanics benchmarks), so the
# block is MFront-specific.  Keyed by solver-tag prefix; value is the reason.
MFRONT_INCOMPATIBLE_SOLVERS = {
    "SolidMechanicsEmbeddedFractures": "incompatible.mfront-embedded-fracture",
}

# Solvers that build their fracture/matrix coupling from the constitutive
# model's *elastic* stiffness.  A model that leaves the elastic regime
# (plasticity) then produces an inconsistent system and the coupled residual
# stalls -- verified on efemFractureMechanics/Sneddon_embeddedFrac_benchmark:
# Marmot VONMISES converges (4.6e5 -> 2.6e-11) when its yield stress is set
# high enough never to yield, and stalls at ~1 once it yields.  A stateless
# elastic model is fine; anything with an inelastic regime is not.
ELASTIC_COUPLING_SOLVERS = frozenset({
    "SolidMechanicsEmbeddedFractures",
})

# Reasons the run stage refuses up front (the rewrite step cannot detect them).
GUARDED_REASONS = frozenset({
    "incompatible.solver",
    "incompatible.marmot-params",
    "incompatible.mfront-embedded-fracture",
    "incompatible.marmot-embedded-fracture",
    "incompatible.marmot-vem",
    "incompatible.mfront-vem",
})

# Wrappers with an external-model counterpart (plain `Porous<Solid>`).
POROUS_WRAPPER_PREFIX = "Porous"


@dataclass
class CompatResult:
    verdict: str
    reason: str = ""
    message: str = ""
    details: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.verdict == "compatible"

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "reason": self.reason,
                "message": self.message, "details": self.details}


# ---------------------------------------------------------------- helpers ----
def _porous_wrappers(catalog: cat_mod.Catalog) -> dict[str, str]:
    """``solid_name -> wrapper_tag`` for every porous wrapper in the deck."""
    out: dict[str, str] = {}
    for c in catalog.constitutive:
        if c.tag.startswith(POROUS_WRAPPER_PREFIX):
            solid = c.params.get("solidModelName")
            if solid:
                out[solid] = c.tag
    return out


def _solver_unsafe(catalog: cat_mod.Catalog) -> str:
    for tag in catalog.solvers:
        for prefix, reason in ADAPTER_UNSAFE_SOLVERS.items():
            if tag.startswith(prefix):
                return reason
    return ""


def _solver_unsupported(catalog: cat_mod.Catalog) -> str:
    for tag in catalog.solvers:
        for prefix, reason in UNSUPPORTED_SOLVERS.items():
            if tag.startswith(prefix):
                return reason
    return ""


def _solver_mfront_incompatible(catalog: cat_mod.Catalog) -> str:
    for tag in catalog.solvers:
        for prefix, reason in MFRONT_INCOMPATIBLE_SOLVERS.items():
            if tag.startswith(prefix):
                return reason
    return ""


def solver_requires_elastic(catalog: cat_mod.Catalog) -> bool:
    """True when the deck's solver couples through the *elastic* stiffness."""
    return any(any(tag.startswith(p) for p in ELASTIC_COUPLING_SOLVERS)
               for tag in catalog.solvers)


# Solver tags that never host a constitutive model; a signature must not key on
# them or it would group unrelated physics together.
_HOUSEKEEPING_SOLVERS = frozenset({
    "PackCollection", "SurfaceGenerator", "EmbeddedSurfaceGenerator",
    "CellToCellDataCollection", "Events",
})


def primary_solver(catalog: cat_mod.Catalog) -> str:
    """The solver tag a compatibility signature keys on.

    Housekeeping solvers are skipped so, say, a poromechanics deck and a pure
    flow deck that both also collect a field are not merged into one signature.
    """
    tags = [t for t in catalog.solvers if t not in _HOUSEKEEPING_SOLVERS]
    if tags:
        return tags[0]
    return catalog.solvers[0] if catalog.solvers else "?"


def signature(catalog: cat_mod.Catalog) -> tuple[str, str, str]:
    """``(family-independent key)``: ``primary_solver | physics`` joined."""
    return (primary_solver(catalog), ",".join(sorted(catalog.physics)))


# ---------------------------------------------------- runtime-derived rules --
# Learned by scripts/learn_compat.py from the local runtime matrix: a signature
# every observed run of which failed is refused, one that only sometimes works
# is downgraded to limited.  Keyed by solver + physics, so it applies to any
# deck, not just the one it was measured on.
_OBSERVED_FILE = Path(__file__).with_name("compat_observed.json")
_observed_cache: dict[int, dict] = {}


def observed_rules() -> dict:
    """The learned signature rules, or ``{}`` when none have been learned."""
    try:
        stamp = _OBSERVED_FILE.stat().st_mtime_ns
    except OSError:
        _observed_cache.clear()
        return {}
    if stamp not in _observed_cache:
        try:
            _observed_cache[stamp] = json.loads(
                _OBSERVED_FILE.read_text(errors="ignore"))
        except Exception:  # noqa: BLE001 - a bad file must not break the engine
            _observed_cache[stamp] = {}
    for stale in [k for k in _observed_cache if k != stamp]:
        _observed_cache.pop(stale)
    return _observed_cache[stamp]


def observed_verdict(catalog: cat_mod.Catalog,
                     family: str) -> CompatResult | None:
    """The runtime-derived verdict for this deck's signature, or ``None``."""
    if family not in ("marmot", "mfront"):
        return None
    rules = observed_rules()
    solver, physics = signature(catalog)
    for entry in rules.get("signatures") or ():
        if entry.get("family") != family:
            continue
        if entry.get("solver") != solver:
            continue
        if tuple(entry.get("physics") or ()) != tuple(physics.split(",")):
            continue
        return CompatResult(entry["verdict"], entry["reason"],
                            entry["message"], list(entry.get("samples") or []))
    return None


# ------------------------------------------------------------------ rules ----
def _builtin(catalog, model, ctx) -> CompatResult | None:
    if catalog.missing_files:
        return CompatResult(
            "incompatible", "inputs.missing-data",
            "The deck references files the corpus does not ship: "
            + ", ".join(catalog.missing_files[:4])
            + ("…" if len(catalog.missing_files) > 4 else ""),
            [f"missing: {m}" for m in catalog.missing_files])
    if catalog.errors:
        return CompatResult("incompatible", "parse.error",
                            "The deck is not valid XML: " + "; ".join(catalog.errors),
                            list(catalog.errors))
    return CompatResult("compatible", "ok",
                        "Built-in GEOS: the deck runs as uploaded.")


def _external(catalog, model, ctx) -> CompatResult | None:
    family = ctx["family"]
    if catalog.missing_files:
        return CompatResult(
            "incompatible", "inputs.missing-data",
            "Missing input data: " + ", ".join(catalog.missing_files[:4]), [])
    if catalog.errors:
        return CompatResult("incompatible", "parse.error",
                            "; ".join(catalog.errors), list(catalog.errors))
    # Virtual-element decks: the dfn-geos-mat build registers the external solid
    # models for H1 elements (hex/wedge/tet/pyramid) only.  A rewritten VEM
    # region has no kernel for them, so GEOS dies in `TypeDispatch` at the first
    # assembly -- deterministic, not a convergence accident.  Checked before the
    # observed matrix, whose solver/physics signature dilutes these failures
    # into a generic "limited" verdict.
    if catalog.virtual_elements:
        return CompatResult(
            "incompatible", f"incompatible.{family}-vem",
            f"This deck uses virtual elements, and the solver image registers "
            f"the {family} solid models for the H1 elements only (hex, wedge, "
            "tet, pyramid). GEOS aborts in the kernel dispatch as soon as it "
            "assembles the first step. Run it with built-in GEOS, or use a "
            "finite-element deck for an external model.", [])
    # Checked before the "already declares an external solid" pass-through, so a
    # deck prepared for MFront on an embedded-fracture solver is still refused.
    if family == "mfront":
        mf = _solver_mfront_incompatible(catalog)
        if mf:
            return CompatResult(
                "incompatible", mf,
                "The MFront generic interface is not supported by the deck's "
                f"solver ({', '.join(catalog.solvers)}): the coupled "
                "solid/fracture residual stalls just above tolerance and GEOS "
                "aborts with 'Nonconverged solutions not allowed'. Built-in GEOS "
                "and Marmot run this deck -- choose one of those.", [])
    if family == "marmot" and model is not None \
            and bool(getattr(model, "inelastic", False)) \
            and solver_requires_elastic(catalog):
        # The solver couples through the elastic stiffness; a plastic model is
        # only wrong once it yields, so the run may pass on an easy load and
        # stall on a hard one -- never offer it as a sure thing.
        return CompatResult(
            "incompatible", "incompatible.marmot-embedded-fracture",
            f"Marmot {model.id} has an inelastic regime, but the deck's solver "
            f"({', '.join(catalog.solvers)}) couples through the *elastic* "
            "stiffness: once the material yields the system becomes "
            "inconsistent and the run stalls. Use a linear-elastic Marmot model "
            "or built-in GEOS for this deck.", [])
    # Runtime evidence (scripts/learn_compat.py): a solver/physics combination
    # the local matrix has already measured.  Refused when it never worked,
    # downgraded to limited when it only sometimes does.
    observed = observed_verdict(catalog, family)
    if observed is not None:
        return observed
    if family in catalog.external_models:
        return CompatResult(
            "compatible", "ok",
            f"The deck already declares a <{family}> solid; it runs as-is.")
    unsupported = _solver_unsupported(catalog)
    if unsupported:
        return CompatResult(
            "incompatible", unsupported,
            f"The deck's solver ({', '.join(catalog.solvers)}) does not accept "
            f"an external solid model; use built-in GEOS.", [])
    if catalog.physics and not catalog.has_solid_physics:
        return CompatResult(
            "incompatible", "incompatible.fluid-only",
            f"The deck is {', '.join(catalog.physics)}: there is no solid for "
            f"{family} to stand in for. Choose built-in GEOS.")
    if not catalog.solid_models:
        tags = sorted({c.tag for c in catalog.constitutive})
        return CompatResult(
            "incompatible", "incompatible.solid",
            f"No replaceable solid model; the deck's solids are "
            f"{', '.join(tags) or 'none'}.",
            [f"<{t}>" for t in tags])
    # a porous wrapper with no external counterpart (e.g. Carman-Kozeny)
    wrappers = _porous_wrappers(catalog)
    bad = [f"{s} (<{w}>)" for s, w in wrappers.items()
           if w != f"Porous{s}" and "CarmanKozeny" in w]
    if bad:
        return CompatResult(
            "limited", "limited.wrapper",
            "Porous wrapper has no external form; that solid is left built-in: "
            + ", ".join(bad), bad)
    if not catalog.physics:
        # an unknown/driver solver with a replaceable solid: attempt it, but
        # flag it as experimental rather than claim it works.
        unsafe = _solver_unsafe(catalog) or "limited.unknown-solver"
        return CompatResult(
            "limited", unsafe,
            f"The solver ({', '.join(catalog.solvers) or 'unknown'}) is not a "
            f"known solid solver; {family} is attempted and labelled.",
            [unsafe])
    unsafe = _solver_unsafe(catalog)
    if unsafe:
        return CompatResult(
            "limited", unsafe,
            f"The {family} adapter is not yet reliable for this solver "
            f"({', '.join(catalog.solvers)}); the run may crash or fail to "
            "converge. Treat as experimental.", [unsafe])
    # model-specific
    if model is not None:
        if family == "marmot" and (model.source or "") == "marmot/registered":
            return CompatResult(
                "incompatible", "incompatible.marmot-params",
                f"Marmot {model.id} is registered in the solver but needs its "
                "own full, calibrated property list, which the panel does not "
                "package; supply it explicitly.", [])
        if model.required_physics and catalog.physics and \
                not (set(model.required_physics) & set(catalog.physics)):
            return CompatResult(
                "limited", "limited.physics",
                f"{model.id} is for {', '.join(model.required_physics)} but the "
                f"deck is {', '.join(catalog.physics)}.", [])
        if family == "marmot" and "elastic" not in (model.notes or "") \
                and not ctx.get("has_properties"):
            return CompatResult(
                "limited", "limited.properties",
                f"Marmot {model.id} needs its full property list; only a "
                "linear-elastic model can be mapped from the deck's E;nu "
                "automatically.", [])
    return CompatResult("compatible", "ok",
                        f"{family}: the deck's solid is replaced and it runs.")


RULES = (_builtin, _external)


def evaluate(catalog: cat_mod.Catalog, family: str,
             model: ModelDescriptor | None = None, **options) -> CompatResult:
    """Decide the verdict for *catalog* under *family* with optional *model*."""
    family = (family or "builtin").lower()
    if family not in FAMILIES:
        return CompatResult("incompatible", "incompatible.family",
                            f"Unknown family '{family}'.")
    ctx = {"family": family, **options}
    if family == "builtin":
        return _builtin(catalog, model, ctx) or CompatResult("compatible", "ok")
    return _external(catalog, model, ctx) or CompatResult("compatible", "ok")


def is_allowed_reason(reason: str, allowlist: set[str]) -> bool:
    """True when a non-pass ``reason`` is on the reviewed allow-list."""
    return reason in allowlist


def is_guarded(reason: str) -> bool:
    """True when the run stage must refuse this reason up front.

    Covers the hand-written blocks and every runtime-derived
    ``incompatible.runtime.*`` learned from the local matrix.
    """
    return reason in GUARDED_REASONS or reason.startswith("incompatible.runtime.")
