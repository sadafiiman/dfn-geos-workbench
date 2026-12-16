"""Constitutive rewrite — thin compatibility layer over :mod:`workbench.converter`.

The engine moved to :mod:`workbench.converter` (single source of truth).  This
module keeps the panel's historical names working: :func:`prepare_case` and
:func:`prepare_case_mixed` rewrite the ``<Included>`` chain with **no** output
wiring or contract repair (the exact behaviour the panel's unit tests pin).  The
run stage calls :func:`workbench.converter.convert_case` directly so the
output-wiring and ``useGlobalIds`` repair fixes apply to real runs.
"""
from __future__ import annotations

import re
from pathlib import Path

from workbench.converter import (  # noqa: F401  (re-exported API)
    BUILTIN, MARMOT, MFRONT, BACKENDS, EXTERNAL_TAG, EXTERNAL_TAGS, POROUS_TAG,
    REGIONS_SUFFIX, REPLACEABLE_SOLIDS, MARMOT_ELASTIC_MODELS, CARRIED_ATTRS,
    SUPPORTED_WRAPPERS, CONVERTIBLE_WRAPPERS, RewriteResult, PrepareResult,
    needs_rewrite, elastic_moduli, rewrite_deck, rewrite_deck_mixed,
    map_properties, inject_output, repair_global_ids, convert_case,
)

_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')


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
        try:
            path = path.resolve()
        except OSError:
            return False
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


def prepare_case(case_dir: Path, deck: Path, backend: str, *,
                 suffix: str = "", **opts) -> PrepareResult:
    """Rewrite *deck* (and its includes) for *backend* (no output wiring)."""
    return convert_case(case_dir, deck, backend, suffix=suffix,
                        wire_output=False, fix_global_ids=False, **opts)


def prepare_case_mixed(case_dir: Path, deck: Path, assignments: dict, *,
                       suffix: str = "") -> PrepareResult:
    """Rewrite *deck* with a per-region *assignments* map (no output wiring)."""
    return convert_case(case_dir, deck, BUILTIN, assignments=assignments,
                        suffix=suffix, wire_output=False, fix_global_ids=False)
