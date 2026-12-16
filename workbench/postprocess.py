"""Post-process: validate VTK/PVD output and extract run metrics.

Goal: every *successful* run must produce ParaView-readable output with the
fields the physics implies (stress, strain, displacement, plastic strain, state
variables) and no NaN/Inf.  This module reads the produced ``.pvd``/``.vtu``
files with the standard library only (no VTK dependency), which is enough to
answer "does it open, does it have the fields, are the numbers finite".
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

_APPENDED_RE = re.compile(r"(<AppendedData\b[^>]*>).*?(</AppendedData>)",
                          re.S)
_NAN_RE = re.compile(r"(?<![\w.])(nan|inf|-inf)(?![\w.])", re.I)

# field-name substrings that satisfy each physical quantity
FIELD_MATCHERS = {
    "stress": ("stress",),
    "strain": ("strain",),
    "displacement": ("displacement",),
    "plastic_strain": ("plasticstrain", "plastic_strain", "equivalentplastic"),
    "state_vars": ("statevar", "state_var", "internalvar", "damage", "porosity"),
}


def _read_vtk_xml(path: Path) -> ET.Element | None:
    """Parse a VTK XML file, dropping any raw ``<AppendedData>`` blob."""
    try:
        text = path.read_text(errors="ignore")
    except OSError:
        return None
    text = _APPENDED_RE.sub(r"\1\2", text)
    try:
        return ET.fromstring(text)
    except ET.ParseError:
        return None


@dataclass
class OutputInfo:
    files: list[str] = field(default_factory=list)
    pvd: list[str] = field(default_factory=list)
    timesteps: int = 0
    cells: int = 0
    points: int = 0
    fields: list[str] = field(default_factory=list)
    ascii_checked: bool = False
    nan_or_inf: bool = False
    errors: list[str] = field(default_factory=list)

    def has(self, kind: str) -> bool:
        needles = FIELD_MATCHERS.get(kind, (kind,))
        low = [f.lower() for f in self.fields]
        return any(any(n in f for n in needles) for f in low)

    def to_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items()}
        d["present"] = {k: self.has(k) for k in FIELD_MATCHERS}
        return d


def _scan_vtu(path: Path, info: OutputInfo) -> None:
    root = _read_vtk_xml(path)
    if root is None:
        info.errors.append(f"{path.name}: not parseable VTK XML")
        return
    for piece in root.iter("Piece"):
        try:
            info.points = max(info.points, int(piece.get("NumberOfPoints", 0)))
            info.cells = max(info.cells, int(piece.get("NumberOfCells", 0)))
        except (TypeError, ValueError):
            pass
    for da in root.iter("DataArray"):
        name = da.get("Name")
        if name and name not in info.fields:
            info.fields.append(name)
        if da.get("format", "ascii") == "ascii" and da.text:
            info.ascii_checked = True
            if _NAN_RE.search(da.text):
                info.nan_or_inf = True


def _scan_pvd(path: Path, info: OutputInfo) -> None:
    root = _read_vtk_xml(path)
    if root is None:
        info.errors.append(f"{path.name}: not parseable XML")
        return
    info.timesteps = max(info.timesteps,
                         sum(1 for _ in root.iter("DataSet")))


def inspect(case_dir: Path, max_files: int = 200) -> OutputInfo:
    """Inspect every VTK file under *case_dir* (bounded for large runs)."""
    case_dir = Path(case_dir)
    info = OutputInfo()
    files = sorted(
        [p for pattern in ("*.pvd", "*.vtu", "*.vtp", "*.pvtu")
         for p in case_dir.rglob(pattern)])
    for p in files[:max_files]:
        info.files.append(str(p.relative_to(case_dir)))
    for p in files:
        if p.suffix == ".pvd":
            info.pvd.append(str(p.relative_to(case_dir)))
            _scan_pvd(p, info)
    # scan one representative .vtu per time step (bounded)
    vtus = [p for p in files if p.suffix in (".vtu", ".pvtu")]
    for p in vtus[:20]:
        _scan_vtu(p, info)
        if info.fields and info.nan_or_inf:
            break
    return info


def validate(case_dir: Path, required: list[str] | None = None) -> dict:
    """Validate a run's output; returns ``{ok, info, reasons}``.

    ``required`` is a list of :data:`FIELD_MATCHERS` keys that must be present
    (default: displacement + stress + strain when the mesh is a solid mesh).
    """
    info = inspect(case_dir)
    reasons: list[str] = []
    if not info.files:
        reasons.append("no VTK/PVD output written")
    if info.files and not info.pvd:
        reasons.append("no time-series (.pvd) file")
    if info.timesteps == 0 and info.pvd:
        reasons.append(".pvd declares no data sets")
    if info.nan_or_inf:
        reasons.append("output contains NaN/Inf")
    for key in (required or []):
        if not info.has(key):
            reasons.append(f"missing field: {key}")
    return {"ok": not reasons, "reasons": reasons, "info": info.to_dict()}
