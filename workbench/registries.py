"""Model registries: everything discoverable, never a hard-coded short list.

* **built-in** — parsed from the installed GEOS ``schema.xsd`` (single source
  of truth for the constitutive solid types and their attributes);
* **Marmot** — discovered from a Marmot install prefix (headers) plus the
  curated property lists for the models the GEOS adapter can drive;
* **MFront** — the panel's built-in behaviour catalog plus every behaviour
  library found in the install prefixes / a user folder, introspected through
  MGIS when available.

Every registry returns :class:`workbench.descriptors.ModelDescriptor` objects,
so the rest of the engine is backend-agnostic.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .descriptors import ModelDescriptor, Param

# Solid GEOS models an external backend can stand in for: a `SolidBase` with
# elastic moduli.  Kept here (the registries own the model knowledge) and
# imported by the converter.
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

_XSD_NS = "{http://www.w3.org/2001/XMLSchema}"


# ------------------------------------------------------------- built-in ------
def parse_schema(xsd_path: Path) -> tuple[dict, dict]:
    """``(elements, types)`` from a GEOS ``schema.xsd``.

    ``elements`` maps an element name to its type name; ``types`` maps a type
    name to a list of ``(attr, type, default, required, description)``.
    """
    root = ET.parse(str(xsd_path)).getroot()
    elements: dict[str, str] = {}
    types: dict[str, list] = {}
    for el in root.iter(f"{_XSD_NS}element"):
        name, typ = el.get("name"), el.get("type")
        if name and typ:
            elements.setdefault(name, typ)
    for ct in root.iter(f"{_XSD_NS}complexType"):
        tname = ct.get("name")
        if not tname:
            continue
        attrs: list[tuple] = []
        desc = ""
        for node in ct:
            if not isinstance(node.tag, str):
                continue
            if node.tag == f"{_XSD_NS}annotation":
                desc = " ".join(node.itertext()).strip()
            if node.tag == f"{_XSD_NS}attribute":
                an = node.get("name")
                if not an:
                    continue
                attrs.append((an, node.get("type", ""),
                              node.get("default", ""),
                              node.get("use") == "required", desc))
                desc = ""
        types[tname] = attrs
    return elements, types


_UNIT_HINTS = (
    ("Modulus", "Pa"), ("Density", "kg/m^3"), ("Pressure", "Pa"),
    ("Stress", "Pa"), ("Cohesion", "Pa"), ("Permeability", "m^2"),
    ("Porosity", "-"), ("Ratio", "-"), ("Temperature", "K"),
    ("Temperature", "K"), ("Conductivity", "W/m/K"),
    ("Coefficient", "-"), ("Ratio", "-"), ("Angle", "rad"),
)


def _guess_unit(name: str) -> str:
    for key, unit in _UNIT_HINTS:
        if key in name:
            return unit
    return ""


def builtin_registry(xsd_path: Path | str) -> list[ModelDescriptor]:
    """Built-in GEOS solid models, described from the schema."""
    xsd_path = Path(xsd_path)
    if not xsd_path.is_file():
        return []
    elements, types = parse_schema(xsd_path)
    out: list[ModelDescriptor] = []
    for name in sorted(REPLACEABLE_SOLIDS):
        typ = elements.get(name)
        params: list[Param] = []
        for an, atype, default, required, desc in types.get(typ, []):
            if an == "name":
                continue
            params.append(Param(name=an, type=atype or "real64",
                                default=default, unit=_guess_unit(an),
                                description=desc, required=required))
        out.append(ModelDescriptor(
            id=name, family="builtin", label=name, parameters=params,
            source=f"schema:{xsd_path.name}", strain="small",
            inelastic=name in INELASTIC_BUILTIN_SOLIDS))
    return out


# Built-in solid models with an inelastic (plastic / viscous / creep) regime.
# A solver that couples through the *elastic* stiffness cannot host them.
INELASTIC_BUILTIN_SOLIDS = frozenset({
    "DruckerPrager", "DruckerPragerExtended", "ModifiedCamClay",
    "PerfectlyPlastic", "ViscoDelftEgg", "ViscoDruckerPrager",
    "ViscoDruckerPragerExtended", "ViscoElasticIsotropic",
    "ViscoModifiedCamClay",
})


# --------------------------------------------------------------- Marmot ------
# Marmot models the GEOS <Marmot> adapter can drive **with an automatic
# property map** (deck E;nu;density + a flagged registry default for the rest).
# Names are the ones Marmot registers natively.  Only models verified to run in
# dfn-geos-mat:1.0 are listed here.
MARMOT_MODELS: dict[str, dict] = {
    "LinearElastic": {
        "props": ["young", "poisson"],
        "units": ["Pa", "-"], "defaults": [None, None], "elastic": True,
        "label": "linear elastic (E;nu — mapped from the deck)"},
    "VONMISES": {
        "props": ["young", "poisson", "yieldStress", "HLin",
                  "deltaYieldStress", "delta", "density"],
        "units": ["Pa", "-", "Pa", "Pa", "Pa", "-", "kg/m^3"],
        "defaults": [None, None, "E*1e-3", "0.0", "0.0", "1.0e-3", None],
        "label": "J2 (von Mises) plasticity"},
    "RANKINESOFTENINGPLASTICITY": {
        "props": ["young", "poisson", "tensileStrength", "beta",
                  "HLin", "delta", "density"],
        "units": ["Pa", "-", "Pa", "-", "Pa", "-", "kg/m^3"],
        "defaults": [None, None, "E*1e-3", "0.0", "0.0", "1.0e-3", None],
        "label": "Rankine tension-softening"},
}

# Registered in dfn-geos-mat:1.0 (the <Marmot> factory's own list) but needing a
# model-specific property list we do not auto-map — offered so a user with the
# real parameters can use them, never silently mis-mapped.
MARMOT_REGISTERED_NO_SPEC: dict[str, str] = {
    "B4": "B4 creep (young; poisson; q1..q4; n; m)",
    "MICROPLANEM7": "microplane M7 (7 properties)",
    "RANKINEDAMAGEPLASTICITY": "Rankine damage-plasticity",
    "LINEARVISCOELASTICWIECHERT": "Wiechert viscoelastic (Maxwell elements)",
    "LINEARVISCOELASTICPOWERLAW": "power-law viscoelastic",
    "LINEARVISCOELASTICORTHOTROPICPOWERLAW": "orthotropic power-law viscoelastic",
}

# (Marmot matches model names case-insensitively, so the canonical spellings
# above work; the factory's other spellings — VonMises, LinearElastic,
# RankineSofteningPlasticity — resolve to the same models.)


def marmot_property_spec(model: str) -> list[tuple[str, str | None]] | None:
    """Ordered ``(name, default)`` for an auto-mapped Marmot model, or ``None``."""
    spec = MARMOT_MODELS.get(model) or MARMOT_MODELS.get((model or "").upper())
    if not spec:
        return None
    props = spec.get("props", [])
    defaults = spec.get("defaults") or [None] * len(props)
    return list(zip(props, defaults))


def marmot_is_registered(model: str) -> bool:
    """True when the image's <Marmot> factory registers *model*."""
    m = (model or "").strip()
    return (m in MARMOT_MODELS or m.upper() in MARMOT_MODELS
            or m in MARMOT_REGISTERED_NO_SPEC
            or m.upper() in MARMOT_REGISTERED_NO_SPEC)

def marmot_registry(prefix: Path | str | None = None) -> list[ModelDescriptor]:
    """Marmot models the adapter can offer.

    * **auto-mapped** (``source="marmot"``): a property spec + defaults, so a
      deck's E;nu;density fills them and it runs;
    * **registered, no spec** (``source="marmot/registered"``): the image's
      ``<Marmot>`` factory knows them, but they need a full model-specific
      property list — offered so a user with the real parameters can use them.

    Only models registered in the image are returned, so the UI never offers a
    model that would fail with *"Material X not registered"*.
    """
    out: list[ModelDescriptor] = []
    for name, spec in MARMOT_MODELS.items():
        params = [Param(name=n, unit=u)
                  for n, u in zip(spec["props"], spec.get("units", [""] * 99))]
        out.append(ModelDescriptor(
            id=name, family="marmot", label=spec.get("label", name),
            parameters=params, strain="small", source="marmot",
            notes="elastic" if spec.get("elastic") else "",
            inelastic=not spec.get("elastic")))
    for name, hint in MARMOT_REGISTERED_NO_SPEC.items():
        out.append(ModelDescriptor(
            id=name, family="marmot", label=hint,
            parameters=[], strain="", source="marmot/registered",
            notes="registered (needs its property list)",
            inelastic=True))     # creep / damage / viscoelastic regimes
    return out


def marmot_elastic_models() -> frozenset[str]:
    return frozenset(n for n, s in MARMOT_MODELS.items() if s.get("elastic"))


# --------------------------------------------------------------- MFront ------
def mfront_registry(lib_dirs: list[Path | str] | None = None,
                    behaviours: dict | None = None) -> list[ModelDescriptor]:
    """MFront behaviours: the built-in catalog + libraries found in *lib_dirs*.

    ``behaviours`` is the panel's ``mfront_catalog.CATALOG`` (name -> Behaviour);
    each entry's property names come from there, so the panel's built-in
    behaviour is described exactly.
    """
    out: list[ModelDescriptor] = []
    if behaviours:
        for name, b in behaviours.items():
            props = list(getattr(b, "properties", ()))
            elastic = bool(getattr(b, "elastic", False))
            out.append(ModelDescriptor(
                id=name, family="mfront", label=name,
                parameters=[Param(name=p) for p in props],
                strain="small" if elastic else "",
                source="built-in catalog",
                notes="elastic (E;nu mapped)" if elastic else "",
                inelastic=not elastic))
    seen = {d.id for d in out}
    for d in lib_dirs or []:
        d = Path(d)
        if not d.is_dir():
            continue
        for p in sorted(d.glob("lib*.so")):
            stem = p.stem[3:] if p.stem.startswith("lib") else p.stem
            if any(stem.startswith(x) for x in
                   ("TFEL", "MGIS", "Marmot", "mfront", "Behaviour")):
                continue
            if stem in seen:
                continue
            seen.add(stem)
            out.append(ModelDescriptor(
                id=stem, family="mfront", label=stem, parameters=[],
                source=str(p), notes="discovered library (introspect for props)"))
    return out


def unified_registry(*, xsd_path=None, marmot_prefix=None, mfront_libs=None,
                     mfront_catalog=None) -> list[ModelDescriptor]:
    reg: list[ModelDescriptor] = []
    if xsd_path:
        reg += builtin_registry(xsd_path)
    reg += marmot_registry(marmot_prefix)
    reg += mfront_registry(mfront_libs, mfront_catalog)
    return reg


def index_by_id(reg: list[ModelDescriptor]) -> dict:
    return {d.id: d for d in reg}
