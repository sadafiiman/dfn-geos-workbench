"""Pipeline: wire the engine layers for one run.

``prepare`` is the whole up-front chain — catalog → compatibility → validation →
conversion — with no side effects on the original deck.  ``QuickProcess`` is
just this with a default assignment, so the one-click flow and the manual flow
can never diverge.

The solver execution itself is delegated to a caller-provided ``runner`` (the
panel's ``JobRunner``, or the test harness), so this module stays free of docker
/ panel specifics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import catalog as cat_mod
from . import compat as compat_mod
from . import converter
from . import loader
from . import postprocess
from . import validator
from .descriptors import ModelDescriptor


@dataclass
class Preparation:
    catalog: cat_mod.Catalog
    verdict: compat_mod.CompatResult
    validation: validator.ValidationReport
    run_deck: Path | None = None
    conversion: converter.PrepareResult | None = None

    @property
    def runnable(self) -> bool:
        return (self.verdict.verdict != "incompatible"
                and self.validation.ok and self.run_deck is not None)

    def to_dict(self) -> dict:
        return {"verdict": self.verdict.to_dict(),
                "validation": self.validation.to_dict(),
                "run_deck": str(self.run_deck) if self.run_deck else "",
                "conversion": (self.conversion.report
                               if self.conversion else [])}


def prepare(case_dir: Path, deck: Path, family: str = "builtin", *,
            model: str = "", properties: str = "", assignments: dict | None = None,
            registry: list[ModelDescriptor] | None = None,
            wire_output: bool = True, fix_global_ids: bool = True) -> Preparation:
    """Run the whole pre-flight chain for *deck* under *family*."""
    case_dir = Path(case_dir)
    deck = Path(deck)
    catalog = cat_mod.load_catalog(deck)

    desc = None
    if registry and model:
        desc = next((d for d in registry if d.id == model), None)
    verdict = compat_mod.evaluate(catalog, family, desc)
    validation = validator.validate(catalog, family, registry=registry,
                                    assignments=assignments, model=model,
                                    properties=_props_dict(properties))

    prep = Preparation(catalog=catalog, verdict=verdict, validation=validation)
    if verdict.verdict == "incompatible" or not validation.ok:
        return prep

    opts = {}
    if family == "marmot":
        opts = {"marmot_model": model or "LinearElastic",
                "marmot_properties": properties}
    elif family == "mfront":
        opts = {"mfront_properties": properties}
    conv = converter.convert_case(case_dir, deck, family, assignments=assignments,
                                  wire_output=wire_output,
                                  fix_global_ids=fix_global_ids, **opts)
    prep.conversion = conv
    prep.run_deck = conv.deck
    return prep


def assess(case_dir: Path, required: list[str] | None = None) -> dict:
    """Post-run validation of a case directory (VTK fields, NaN/Inf)."""
    return postprocess.validate(case_dir, required=required)


def resolve_deck(case_dir: Path, *, prefer: str = "") -> Path | None:
    """Pick the deck to run: an explicit *prefer*, else the shallowest runnable."""
    case_dir = Path(case_dir)
    if prefer:
        p = case_dir / prefer
        if p.is_file():
            return p
    cands = []
    for p in sorted(case_dir.rglob("*.xml")):
        try:
            head = p.read_text(errors="ignore")[:4000]
        except OSError:
            continue
        if "<Problem" in head:
            cands.append(p)
    if not cands:
        return None
    cands.sort(key=lambda p: (len(p.relative_to(case_dir).parts), str(p)))
    return cands[0]


def _props_dict(properties: str) -> dict:
    out: dict = {}
    for pair in (properties or "").split(";"):
        if ":" in pair:
            k, v = pair.split(":", 1)
            out[k.strip()] = v.strip()
    return out
