"""workbench — the dfn–GEOS Workbench engine core.

A clean, dependency-free (standard-library only) package that the panel, the
CLI tools and the test suite share.  Layers, bottom-up:

    loader   → resolve <Included> / <Parameters> and parse a GEOS deck
    catalog  → turn a loaded deck into a structured catalog record
    descriptors / registries → describe the available models (built-in, Marmot, MFront)
    compat   → decide (sample × family × model) verdict + reason, up front
    converter→ rewrite a deck's constitutive assignment (built-in/Marmot/MFront)
    validator→ structured, actionable errors before a run
    runner   → deterministic work dirs, timeouts, structured logs
    postprocess → validate VTK/PVD output, extract metrics
    reporter → build the run report (md/html/csv)
    pipeline → wire the layers together (QuickProcess is the defaults of this)
"""

from __future__ import annotations

__all__ = [
    "loader", "catalog", "descriptors", "registries", "compat",
    "converter", "validator", "runner", "postprocess", "reporter", "pipeline",
]
