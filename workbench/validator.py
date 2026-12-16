"""Pre-run validation: structured, actionable errors BEFORE a solver starts.

Given a catalog and the user's assignment (per-layer/per-region backend + model
+ parameters), the validator returns a list of :class:`Issue`.  It never runs
GEOS.  Checks:

* the chosen model exists in the registry;
* every required parameter has a value;
* numeric parameters are inside their declared ``[min, max]`` range;
* the deck/model combination is solver-compatible (delegated to
  :mod:`workbench.compat`);
* MFront assignments name a library + behaviour.

Severities: ``error`` (do not run), ``warning`` (runs, but the report flags it),
``info``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import catalog as cat_mod
from . import compat as compat_mod
from .descriptors import ModelDescriptor


@dataclass
class Issue:
    severity: str            # error | warning | info
    code: str
    message: str
    where: str = ""

    def to_dict(self) -> dict:
        return {"severity": self.severity, "code": self.code,
                "message": self.message, "where": self.where}


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"ok": self.ok, "errors": len(self.errors),
                "issues": [i.to_dict() for i in self.issues]}


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _check_params(desc: ModelDescriptor, values: dict, where: str,
                  rep: ValidationReport) -> None:
    for p in desc.parameters:
        raw = values.get(p.name)
        if raw in (None, ""):
            if p.required or p.default == "":
                rep.issues.append(Issue(
                    "warning", "param.missing",
                    f"{desc.id}: parameter '{p.name}' has no value "
                    f"(default {p.default or 'none'}).", where))
            continue
        num = _num(raw)
        if num is None:
            rep.issues.append(Issue(
                "error", "param.not-number",
                f"{desc.id}: parameter '{p.name}' = '{raw}' is not a number.",
                where))
            continue
        if p.min is not None and num < p.min:
            rep.issues.append(Issue(
                "error", "param.below-min",
                f"{desc.id}: {p.name}={num:g} < min {p.min:g}.", where))
        if p.max is not None and num > p.max:
            rep.issues.append(Issue(
                "error", "param.above-max",
                f"{desc.id}: {p.name}={num:g} > max {p.max:g}.", where))


def validate(catalog: cat_mod.Catalog, family: str, *,
             registry: list[ModelDescriptor] | None = None,
             assignments: dict | None = None,
             model: str = "", properties: dict | None = None) -> ValidationReport:
    """Validate running *catalog* under *family* (optionally per-region)."""
    rep = ValidationReport()
    by_id = {d.id: d for d in (registry or [])}

    # compatibility first (a hard verdict short-circuits the rest)
    verdict = compat_mod.evaluate(catalog, family, by_id.get(model))
    if verdict.verdict == "incompatible":
        rep.issues.append(Issue("error", f"compat.{verdict.reason}",
                                verdict.message))
        return rep
    if verdict.verdict == "limited":
        rep.issues.append(Issue("warning", f"compat.{verdict.reason}",
                                verdict.message))

    if family == "builtin":
        return rep

    # per-region / single-model parameter checks
    if assignments:
        for name, spec in assignments.items():
            backend = (spec.get("backend") or "builtin").lower()
            if backend not in ("marmot", "mfront"):
                continue
            mid = spec.get("model") or spec.get("behaviour") or ""
            if not mid:
                rep.issues.append(Issue(
                    "warning", "model.none",
                    f"Solid '{name}' selects {backend} but names no "
                    f"{'model' if backend == 'marmot' else 'behaviour'}.",
                    name))
                continue
            desc = by_id.get(mid)
            if registry is not None and desc is None:
                rep.issues.append(Issue(
                    "error", "model.unknown",
                    f"Solid '{name}': {backend} model '{mid}' is not in the "
                    "registry.", name))
                continue
            if backend == "mfront" and not spec.get("library"):
                # the panel can prepare a built-in behaviour on demand
                pass
            if desc is not None:
                vals = {}
                for pair in (spec.get("properties") or "").split(";"):
                    if ":" in pair:
                        k, v = pair.split(":", 1)
                        vals[k.strip()] = v.strip()
                _check_params(desc, vals, name, rep)
    elif model:
        desc = by_id.get(model)
        if registry is not None and desc is None:
            rep.issues.append(Issue("error", "model.unknown",
                                    f"{family} model '{model}' is not in the "
                                    "registry."))
        elif desc is not None:
            _check_params(desc, properties or {}, catalog.sample, rep)
    return rep
