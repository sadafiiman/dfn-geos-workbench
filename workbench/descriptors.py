"""Unified model-descriptor schema shared by every registry.

One :class:`ModelDescriptor` describes a built-in GEOS solid, a Marmot model or
an MFront behaviour with the same shape, so the catalog, the compatibility
engine, the converter, the panel form generator and the report all work against
one contract.  :data:`DESCRIPTOR_SCHEMA` is the JSON-schema the contract tests
validate against.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


@dataclass
class Param:
    """One model parameter (a ``<Constitutive>`` XML attribute)."""

    name: str
    unit: str = ""
    default: str = ""
    min: float | None = None
    max: float | None = None
    description: str = ""
    required: bool = False
    type: str = "real64"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ModelDescriptor:
    """A constitutive model, whatever its backend."""

    id: str
    family: str                       # builtin | marmot | mfront
    label: str = ""
    parameters: list[Param] = field(default_factory=list)
    state_vars: list[str] = field(default_factory=list)
    required_physics: list[str] = field(default_factory=list)
    compatible_solvers: list[str] = field(default_factory=list)
    hypothesis: str = ""
    strain: str = ""                  # small | finite | ""
    source: str = ""                  # library path / xsd / "built-in"
    notes: str = ""
    # True when the model has an inelastic (plastic/viscous/damage) regime.  A
    # solver that couples through the *elastic* stiffness cannot host it, which
    # is a property of the model, not a special case in a rule.
    inelastic: bool = False

    def param_names(self) -> list[str]:
        return [p.name for p in self.parameters]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["parameters"] = [p.to_dict() for p in self.parameters]
        return d


# JSON schema (draft 2020-12) for a serialized ModelDescriptor.
DESCRIPTOR_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://dfn-geos-workbench/ModelDescriptor.schema.json",
    "title": "ModelDescriptor",
    "type": "object",
    "required": ["id", "family", "parameters"],
    "additionalProperties": True,
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "family": {"enum": ["builtin", "marmot", "mfront"]},
        "label": {"type": "string"},
        "state_vars": {"type": "array", "items": {"type": "string"}},
        "required_physics": {"type": "array", "items": {"type": "string"}},
        "compatible_solvers": {"type": "array", "items": {"type": "string"}},
        "hypothesis": {"type": "string"},
        "strain": {"enum": ["", "small", "finite"]},
        "source": {"type": "string"},
        "notes": {"type": "string"},
        "parameters": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {"type": "string", "minLength": 1},
                    "unit": {"type": "string"},
                    "default": {"type": ["string", "number", "null"]},
                    "min": {"type": ["number", "null"]},
                    "max": {"type": ["number", "null"]},
                    "description": {"type": "string"},
                    "required": {"type": "boolean"},
                    "type": {"type": "string"},
                },
                "additionalProperties": True,
            },
        },
    },
}


def validate_descriptor(obj: dict) -> list[str]:
    """Minimal structural validation; returns a list of problems ('' = ok)."""
    problems: list[str] = []
    if not isinstance(obj, dict):
        return ["descriptor is not an object"]
    for key in ("id", "family"):
        if not obj.get(key):
            problems.append(f"missing {key}")
    if obj.get("family") not in ("builtin", "marmot", "mfront"):
        problems.append(f"bad family: {obj.get('family')!r}")
    if not isinstance(obj.get("parameters"), list):
        problems.append("parameters is not a list")
    else:
        for i, p in enumerate(obj["parameters"]):
            if not isinstance(p, dict) or not p.get("name"):
                problems.append(f"parameter {i} has no name")
    return problems
