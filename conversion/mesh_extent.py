"""The bounding box of a mesh file — the extent a case needs for route B.

A case that runs GEOS on an uploaded mesh must say where that mesh lives in
space (see ``docs/INPUT_MESH.md``): stage 1 generates the fracture network
inside that extent and stage 2 translates it into the mesh.

VTK's *appended + base64 + zlib* layout cannot be decoded by a
standard-library parser, so this module covers the files it can read directly
(ASCII/binary VTK XML, legacy VTK) and the panel falls back to letting GEOS
read the mesh and write an **ASCII** copy, which is parsed here.

    python3 conversion/mesh_extent.py --mesh model.vtu          # print 6 bounds
    python3 conversion/mesh_extent.py --mesh out.vtu --json
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

# VTK XML types we can decode (the appended/base64+zlib case is *not* here on
# purpose: only VTK/ParaView/GEOS can read those, hence the GEOS fallback)
_XML_DTYPES = {"Float32": "f4", "Float64": "f8"}

# AVS/UCD cells that make up a volumetric matrix; surface cells (tri/quad) are
# not a matrix and are left out of the converted mesh.
_UCD_3D_VTK_TYPES = {10, 12, 13, 14}          # tet, hex, wedge, pyramid


def _read_avs_ucd_module():
    """Import the sibling AVS/UCD reader in package and script mode."""
    try:
        from . import avs_ucd                              # noqa: PLC0415
    except ImportError:                                    # pragma: no cover
        import avs_ucd                                     # noqa: PLC0415
    return avs_ucd


def _points_from_xml(text: str) -> np.ndarray | None:
    """``<Points><DataArray>`` of a VTK XML file, or None if not readable."""
    head = re.sub(r"<AppendedData\b[^>]*>.*?</AppendedData>", "<AppendedData/>",
                  text, flags=re.S)
    try:
        root = ET.fromstring(head)
    except ET.ParseError:
        return None
    points = root.find(".//Points/DataArray")
    if points is None or points.get("Name") != "Points":
        return None
    fmt = (points.get("format") or "ascii").lower()
    dt = _XML_DTYPES.get(points.get("type") or "Float64")
    if dt is None:
        return None
    if fmt == "ascii":
        body = (points.text or "").strip()
        if not body:
            return None
        return np.array(body.split(), dtype=np.float64).reshape(-1, 3)
    if fmt == "binary":
        raw = base64.b64decode("".join((points.text or "").split()))
        word = 4 if (points.get("header_type") or "UInt32") == "UInt32" else 8
        n = int.from_bytes(raw[:word], "little")
        return np.frombuffer(raw[word:word + n],
                             dtype=(">" if root.get("byte_order", "").startswith("Big")
                                    else "<") + dt).reshape(-1, 3)
    return None                       # appended (VTK's own compressed layout)


def _points_from_legacy_vtk(text: str) -> np.ndarray | None:
    """``POINTS n <type>`` block of a legacy ASCII ``.vtk`` file."""
    m = re.search(r"^POINTS\s+(\d+)\s+\w+\s*$", text, re.M)
    if not m:
        return None
    count = int(m.group(1))
    values: list[float] = []
    for token in text[m.end():].split():
        try:
            values.append(float(token))
        except ValueError:
            break                      # CELLS / POINT_DATA / ...
        if len(values) == 3 * count:
            break
    if len(values) < 3:
        return None
    return np.array(values, dtype=np.float64).reshape(-1, 3)


def _points_from_ucd(path: Path) -> np.ndarray | None:
    """Points of an AVS/UCD ``.inp`` mesh written by LaGriT."""
    try:
        mesh = _read_avs_ucd_module().read_avs_ucd(str(path))
    except (OSError, ValueError):
        return None
    pts = mesh.points
    return pts if pts is not None and len(pts) else None


def bounds_of_mesh(path: str | Path) -> dict | None:
    """Per-axis ``(min, max)`` of a mesh, or None when it is not readable here."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".inp":
        pts = _points_from_ucd(path)
    else:
        try:
            text = path.read_bytes().decode("utf-8", "replace")
        except OSError:
            return None
        pts = (_points_from_legacy_vtk(text) if suffix == ".vtk"
               else _points_from_xml(text))
    if pts is None or not len(pts):
        return None
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    if not np.isfinite(lo).all() or not np.isfinite(hi).all() or (lo == hi).any():
        return None
    return {a: (float(lo[i]), float(hi[i])) for i, a in enumerate("xyz")}


def box_of_mesh(path: str | Path) -> list[float] | None:
    """The extent as ``[xmin, xmax, ymin, ymax, zmin, zmax]`` or None."""
    b = bounds_of_mesh(path)
    if not b:
        return None
    return [b["x"][0], b["x"][1], b["y"][0], b["y"][1], b["z"][0], b["z"][1]]


def ucd_to_vtu(src: str | Path, dst: str | Path) -> Path:
    """Convert a volumetric AVS/UCD ``.inp`` mesh to a GEOS-readable ``.vtu``.

    GEOS' ``VTKMesh`` generator reads VTK formats only — an uploaded ``.inp``
    cannot be used as the matrix directly.  The LaGriT/AVS logger is already
    understood here, so the panel translates it instead of silently falling
    back to its generated box.  Only 3-D cells (tet/hex/wedge/pyramid) are
    written: a surface ``.inp`` (e.g. ``full_mesh.inp``, triangles only) is not
    a volumetric matrix and is rejected with a clear error.
    """
    src, dst = Path(src), Path(dst)
    avs = _read_avs_ucd_module()
    try:
        mesh = avs.read_avs_ucd(str(src))
    except OSError as exc:
        raise ValueError(f"cannot read the INP mesh {src.name}: {exc}") from exc
    blocks: dict[int, list[int]] = {}
    ncells = 0
    for ctype, nodes in zip(mesh.cell_types, mesh.cell_nodes):
        spec = avs.CELL_TOKENS.get(ctype)
        if spec is None:
            continue
        nnodes, vtk_type = spec
        if vtk_type not in _UCD_3D_VTK_TYPES or len(nodes) < nnodes:
            continue
        blocks.setdefault(vtk_type, []).extend(int(n) for n in nodes[:nnodes])
        ncells += 1
    if not blocks:
        kinds = ", ".join(sorted(set(mesh.cell_types))) or "no cells"
        raise ValueError(
            f"{src.name} has no volumetric cells ({kinds}): a matrix mesh must "
            "contain tetrahedra, hexahedra, wedges or pyramids — a surface "
            "mesh cannot be the rock matrix.")
    try:
        from .vtk_xml import write_vtu                          # noqa: PLC0415
    except ImportError:                                        # pragma: no cover
        from vtk_xml import write_vtu                          # noqa: PLC0415
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_vtu(dst, mesh.points,
              [(vtk_type, nodes) for vtk_type, nodes in blocks.items()],
              point_data={"GlobalIds": np.arange(len(mesh.points),
                                                dtype=np.int64)},
              cell_data={"GlobalIds": np.arange(ncells, dtype=np.int64)})
    return dst


# ------------------------------------------------------------------ probe ---
PROBE_DECK = """<?xml version="1.0" ?>
<Problem>
  <!-- written by the panel: one step, no physics, only to let GEOS read a mesh
       it can read and write an ASCII copy the panel can measure -->
  <Solvers>
    <SinglePhaseFVM name="SinglePhaseFlow" discretization="singlePhaseTPFA"
                    targetRegions="{{ RockMatrix }}">
      <LinearSolverParameters solverType="cg" preconditionerType="amg"
                               krylovTol="1.0e-8"/>
    </SinglePhaseFVM>
  </Solvers>
  <Mesh>
    <VTKMesh name="matrix" file="{mesh_name}" useGlobalIds="0"/>
  </Mesh>
  <Geometry/>
  <Events maxTime="1">
    <PeriodicEvent name="solver" forceDt="1" target="/Solvers/SinglePhaseFlow"/>
    <PeriodicEvent name="outputs" timeFrequency="1"
                   target="/Outputs/vtkOutput"/>
  </Events>
  <NumericalMethods>
    <FiniteVolume>
      <TwoPointFluxApproximation name="singlePhaseTPFA"/>
    </FiniteVolume>
  </NumericalMethods>
  <ElementRegions>
    <CellElementRegion name="RockMatrix" cellBlocks="{{ * }}"
                       materialList="{{ water, rock }}"/>
  </ElementRegions>
  <Constitutive>
    <CompressibleSinglePhaseFluid name="water" defaultDensity="1000"
      defaultViscosity="0.001" referencePressure="0.0"
      compressibility="5e-10" viscosibility="0.0"/>
    <CompressibleSolidConstantPermeability name="rock"
      solidModelName="nullSolid" porosityModelName="rockPorosity"
      permeabilityModelName="rockPerm"/>
    <NullModel name="nullSolid"/>
    <PressurePorosity name="rockPorosity" defaultReferencePorosity="0.01"
      referencePressure="0.0" compressibility="1.0e-9"/>
    <ConstantPermeability name="rockPerm"
      permeabilityComponents="{{ 5.0e-19, 5.0e-19, 5.0e-19 }}"/>
  </Constitutive>
  <FieldSpecifications>
    <FieldSpecification name="initialPressure" initialCondition="1"
      setNames="{{ all }}" objectPath="ElementRegions/RockMatrix"
      fieldName="pressure" scale="0.0"/>
  </FieldSpecifications>
  <Outputs>
    <VTK name="vtkOutput" format="ascii" plotFileRoot="mesh_probe"/>
  </Outputs>
</Problem>
"""


def write_probe_deck(probe_dir: str | Path, mesh_name: str) -> Path:
    """Write the minimal deck that makes GEOS read *mesh_name*."""
    probe_dir = Path(probe_dir)
    probe_dir.mkdir(parents=True, exist_ok=True)
    deck = probe_dir / "mesh_probe.xml"
    deck.write_text(PROBE_DECK.format(mesh_name=mesh_name), encoding="utf-8")
    return deck


def bounds_from_probe_output(probe_dir: str | Path) -> dict | None:
    """Bounds from the ASCII output the probe run wrote (newest .vtu)."""
    probe_dir = Path(probe_dir)
    vtus = sorted((p for p in probe_dir.rglob("*.vtu")), key=lambda p: p.stat().st_mtime,
                  reverse=True)
    for p in vtus:
        b = bounds_of_mesh(p)
        if b:
            return b
    return None


# ------------------------------------------------------------- failures ---
_CAUSE_PATTERNS = (
    (re.compile(r"Classified mesh:\s*0 3D cells,\s*(\d+) 2D cells"),
     lambda m: ("GEOS finds no volumetric cells in this mesh (0 3D cells, "
                f"{m.group(1)} 2D): a matrix must be a 3D mesh (tetrahedra or "
                "hexahedra) - a surface/face mesh cannot be one.")),
    (re.compile(r"unused attribute '([^']+)'"),
     lambda m: (f"this GEOS build does not accept the attribute "
                f"'{m.group(1)}' - a deck/GEOS version mismatch.")),
    (re.compile(r"file '([^']+)' not found|No such file or directory: '([^']+)'"),
     lambda m: ("the mesh file is not where the deck expects it "
                f"({m.group(1) or m.group(2)}).")),
    (re.compile(r"Error cause: (.+)"),
     lambda m: f"GEOS reported: {m.group(1).strip()}"),
    (re.compile(r"Message from ([^\n]+)"),
     lambda m: f"GEOS reported: {m.group(1).strip()}"),
    (re.compile(r"Error while (reading|processing) ([^\n]+)"),
     lambda m: f"GEOS failed while {m.group(1)} {m.group(2).strip()}"),
)


def probe_failure(text: str) -> str:
    """A one-sentence reason for a failed probe, read from GEOS's own output.

    The point is to be actionable: a mesh that is not volumetric, a file that
    moved, an attribute this build rejects - each has a different fix.
    """
    for pattern, message in _CAUSE_PATTERNS:
        hit = pattern.search(text or "")
        if hit:
            return message(hit)
    return ("GEOS did not get far enough to say why - the whole output is in "
            "the log next to the case.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mesh", required=True, help="mesh file to measure")
    ap.add_argument("--json", action="store_true", help="print as JSON")
    args = ap.parse_args(argv)
    box = box_of_mesh(args.mesh)
    if box is None:
        print(f"not readable here (VTK's appended/base64 layout): {args.mesh}")
        return 2
    if args.json:
        print(json.dumps({"box": box, "bounds": bounds_of_mesh(args.mesh)}))
    else:
        print(" ".join(repr(v) for v in box))
    return 0


if __name__ == "__main__":
    sys.exit(main())
