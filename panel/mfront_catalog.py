"""Built-in MFront behaviours: the panel compiles them so the user need not.

The Quick-process flow is "upload a deck, pick the constitutive backend,
Process".  Marmot needs nothing extra — its library is inside the solver image
— but an MFront deck also needs a *behaviour library*, which until now had to be
compiled by hand on the Materials page.

This module ships a small catalog of behaviours (source + property names + the
mapping from a deck's elastic moduli) and compiles one on demand, once, through
the materials backend.  The result is cached under
``materials/compiled/<Behaviour>/`` and reused by every later run.

Only behaviours that genuinely "just work" belong here: a source that compiles
with TFEL's generic interface and (when ``elastic`` is set) takes exactly
``YoungModulus``/``PoissonRatio``, so any deck with an elastic solid can be
mapped onto it.

Note: the compiled library has to match the platform the solver runs on.
Both routes are consistent in the normal setups — docker materials + docker
solver (Windows, and this project's default), or native + native on Linux.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import materials as MAT


@dataclass(frozen=True)
class Behaviour:
    """One built-in behaviour: what to compile and what to put in the deck."""

    name: str                    # MFront behaviour name (goes in the deck)
    source: str                  # the .mfront text, compiled on demand
    properties: tuple[str, ...]  # property names, in the behaviour's order
    elastic: bool = False        # properties are exactly (E, nu), deck-mappable


LINEAR_ELASTIC = Behaviour(
    name="IsotropicLinearElasticity",
    properties=("YoungModulus", "PoissonRatio"),
    elastic=True,
    source="""@DSL Implicit;
@Behaviour IsotropicLinearElasticity;
@Author dfn-geos-workbench built-in catalog;
@Date 2026-12-15;

@MaterialProperty stress young;
young.setGlossaryName("YoungModulus");
@MaterialProperty real nu;
nu.setGlossaryName("PoissonRatio");

@Brick StandardElasticity;
""",
)

CATALOG: dict[str, Behaviour] = {LINEAR_ELASTIC.name: LINEAR_ELASTIC}
DEFAULT = LINEAR_ELASTIC.name        # what MFront falls back to


def get(name: str = "") -> Behaviour | None:
    """The catalog entry for *name*, or the default one for an empty name."""
    return CATALOG.get(name or DEFAULT)


def _num(value: float) -> str:
    return f"{value:.12g}"


def properties_string(entry: Behaviour, moduli=None) -> str:
    """``Name:value;...`` for the deck's ``materialProperties`` attribute.

    ``moduli`` is the deck's ``(E, nu)``; for an elastic entry it fills every
    property.  An empty string means "nothing to map automatically" — the
    caller decides what to do about it.
    """
    if entry.elastic and moduli is not None:
        return ";".join(f"{name}:{_num(value)}"
                        for name, value in zip(entry.properties, moduli))
    return ""


def ensure_compiled(config, name: str = "") -> dict:
    """Compile a catalog behaviour once; return ``{ok, library, ...}``.

    Idempotent: an existing library under ``materials/compiled/<Behaviour>/``
    is reused, so the cost is paid only on the first MFront run.  ``library``
    is a host path — the run stage copies it next to the deck.
    """
    entry = get(name)
    if entry is None:
        return {"ok": False, "library": "", "behaviour": name, "cached": False,
                "log": f"unknown built-in behaviour '{name}'"}

    root = MAT.materials_root(Path(config.home))
    out_dir = root / "compiled" / entry.name
    existing = MAT.find_behaviour_library([out_dir], entry.name)
    if existing:
        return {"ok": True, "library": existing, "behaviour": entry.name,
                "cached": True, "log": "already compiled", "backend": ""}

    sources = root / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    source = sources / f"{entry.name}.mfront"
    source.write_text(entry.source, encoding="utf-8")

    backend = MAT.resolve_backend(config["materials_backend"],
                                  config["materials_docker_image"],
                                  config["mfront_exe"],
                                  config["mgis_python"])
    result = MAT.compile_behaviour_in(backend, source, out_dir, root)
    libraries = result.get("libraries") or []
    library = libraries[0] if (result.get("ok") and libraries) else ""
    log = result.get("log", "")
    if not library and not log:
        log = (f"could not compile '{entry.name}' with the "
               f"{backend.describe()} toolchain")
    return {"ok": bool(library), "library": library, "behaviour": entry.name,
            "cached": False, "log": log, "backend": backend.describe()}
