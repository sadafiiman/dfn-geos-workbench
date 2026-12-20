"""Reconstruct a dfnWorks fracture network as GEOS EDFM geometry (Option C).

Reads the stochastic/user fracture definitions that dfnWorks exports
(``polys/poly_<i>.inp`` outline polygons + ``params.txt``) and generates a
GEOS input deck in which

  * the rock matrix is an ``InternalMesh`` hexahedral grid of the same domain;
  * every dfnWorks fracture becomes an oriented ``Rectangle`` planar geometric
    object;
  * an ``EmbeddedSurfaceGenerator`` discretises those planes into embedded
    surface elements inside the matrix cells (EDFM);
  * flow runs with ``SinglePhaseFVM`` (TPFA) on ``{ RockMatrix, Fracture }``.

This path works with any dfnWorks run (no matrix mesh needed) and preserves
the fracture geometry, orientation, and connectivity *as geometric objects*;
the numerical fracture-matrix coupling is then computed by GEOS itself.

``--matrix-mesh`` (with ``--matrix-bounds``) runs the same network on an
*existing* VTK mesh — the user's own model — instead of the generated box: the
deck's ``<Mesh>`` becomes a ``<VTKMesh>``, the matrix region takes every cell
block, the source/sink slabs sit at the ends of the given box, and the fracture
rectangles are translated into it (the DFN itself is still generated at the
origin by stage 1).
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from avs_ucd import read_avs_ucd


def read_domain(params_path: Path) -> tuple[list[float], float, int]:
    """Parse dfnWorks params.txt (positional format).

    Line 1: number of fractures, line 2: mesh resolution h, line 3: visual
    mode, line 4: expected dudded points, lines 5-7: domain size x y z.
    """
    lines = [ln.strip() for ln in params_path.read_text().splitlines()
             if ln.strip()]
    num_frac = int(float(lines[0]))
    h = float(lines[1])
    size = [float(lines[4]), float(lines[5]), float(lines[6])]
    return size, h, num_frac


def fracture_rectangles(job_dir: Path) -> list[dict]:
    """Extract an oriented bounding rectangle for every fracture polygon."""
    polys = sorted((job_dir / "polys").glob("poly_*.inp"),
                   key=lambda p: int(p.stem.split("_")[1]))
    out = []
    for path in polys:
        fid = int(path.stem.split("_")[1])
        mesh = read_avs_ucd(str(path))
        pts = mesh.points
        c = pts.mean(axis=0)
        # plane fit: smallest singular vector of the covariance matrix
        cov = np.cov((pts - c).T)
        _, eigv = np.linalg.eigh(cov)
        n = eigv[:, 0]
        u = eigv[:, 2]
        v = np.cross(n, u)
        u /= np.linalg.norm(u)
        v /= np.linalg.norm(v)
        local = np.column_stack([(pts - c) @ u, (pts - c) @ v])
        length = float(local[:, 0].max() - local[:, 0].min())
        width = float(local[:, 1].max() - local[:, 1].min())
        # centre of the bounding rectangle inside the plane
        ctr = c + u * (local[:, 0].max() + local[:, 0].min()) / 2 \
                + v * (local[:, 1].max() + local[:, 1].min()) / 2
        out.append({"id": fid, "origin": ctr, "normal": n, "u": u, "v": v,
                    "dimensions": [length, width]})
    return out


def fmt_vec3(a) -> str:
    return "{ " + ", ".join(f"{x:.8g}" for x in a) + " }"


def build_edfm_deck(job_dir: Path, out_dir: Path, aperture: float = 1.0e-4,
                    matrix_cells_per_side: int = 20,
                    matrix_mesh: Path | str | None = None,
                    matrix_bounds: list[float] | tuple[float, ...] | None = None
                    ) -> dict:
    """Build the EDFM deck; optionally on the *user's* mesh instead of a box.

    ``matrix_mesh`` names a VTK mesh to use as the rock matrix (route B: run on
    the uploaded model) and ``matrix_bounds`` is its bounding box as
    ``[xmin, xmax, ymin, ymax, zmin, zmax]`` — the DFN itself is still generated
    at the origin by stage 1, so the fracture rectangles are translated into the
    mesh's box and the source/sink slabs are placed at its ends.  Without
    ``matrix_mesh`` the deck is unchanged (a ``nx³`` InternalMesh box).
    """
    params_path = job_dir / "params.txt"
    dom, h, num_frac = read_domain(params_path)
    fracs = fracture_rectangles(job_dir)
    if not fracs:
        raise RuntimeError("no polys/poly_*.inp outlines found in " + str(job_dir))

    out_dir.mkdir(parents=True, exist_ok=True)
    n = matrix_cells_per_side
    cx = dom[0] / n  # thickness of one source/sink layer in the box case

    bounds = None
    if matrix_bounds is not None:
        bounds = [float(v) for v in matrix_bounds]
        if len(bounds) != 6 or any(bounds[i] >= bounds[i + 1]
                                   for i in (0, 2, 4)):
            raise ValueError("matrix_bounds must be "
                             "[xmin, xmax, ymin, ymax, zmin, zmax]")
    lo = [bounds[0], bounds[2], bounds[4]] if bounds else [-d / 2 for d in dom]
    hi = [bounds[1], bounds[3], bounds[5]] if bounds else [d / 2 for d in dom]
    span = [hi[i] - lo[i] for i in range(3)]
    # the DFN is generated centred on the origin: move it into the mesh's box
    shift = [(lo[i] + hi[i]) / 2 for i in range(3)] if matrix_mesh else [0.0] * 3
    pad = [0.01] * 3 if not matrix_mesh else [max(s * 1e-4, 1e-9) for s in span]

    if matrix_mesh:
        mesh_xml = (f'    <VTKMesh\n      name="matrix"\n'
                    f'      file="{Path(matrix_mesh).name}"\n'
                    f'      useGlobalIds="0"/>')
        cell_block = "*"
        source_note = (f"\n       Matrix: {Path(matrix_mesh).name} - the "
                       f"uploaded mesh, with {len(fracs)} fractures embedded "
                       f"in it.")
    else:
        mesh_xml = (f'    <InternalMesh\n      name="matrix"\n'
                    f'      elementTypes="{{ C3D8 }}"\n'
                    f'      xCoords="{{ {-dom[0] / 2}, {dom[0] / 2} }}"\n'
                    f'      yCoords="{{ {-dom[1] / 2}, {dom[1] / 2} }}"\n'
                    f'      zCoords="{{ {-dom[2] / 2}, {dom[2] / 2} }}"\n'
                    f'      nx="{{ {n} }}"\n      ny="{{ {n} }}"\n'
                    f'      nz="{{ {n} }}"\n'
                    f'      cellBlockNames="{{ cb1 }}"/>')
        cell_block = "cb1"
        source_note = ""

    rect_xml = []
    for f in fracs:
        origin = [f["origin"][i] + shift[i] for i in range(3)]
        rect_xml.append(f"""    <Rectangle
      name="Fracture{f['id']}"
      origin="{fmt_vec3(origin)}"
      normal="{fmt_vec3(f['normal'])}"
      lengthVector="{fmt_vec3(f['u'])}"
      widthVector="{fmt_vec3(f['v'])}"
      dimensions="{{ {f['dimensions'][0]:.6f}, {f['dimensions'][1]:.6f} }}"/>""")
    target_objects = ", ".join(f"Fracture{f['id']}" for f in fracs)
    if matrix_mesh:
        # a model-scale mesh (hundreds of metres, 10^5 cells) cannot use the
        # toy-box numerics: a direct solve on 677k cells aborts, and slabs 5%
        # of the span thick are 50 m of over-pressurised rock.  Iterate (CG+AMG),
        # inset thin slabs, and take a few steps.
        solver_params = (
            '      <NonlinearSolverParameters\n'
            '        newtonTol="1.0e-4"\n'
            '        newtonMaxIter="20"\n'
            '        lineSearchAction="Attempt"/>\n'
            '      <LinearSolverParameters\n'
            '        solverType="cg"\n'
            '        preconditionerType="amg"\n'
            '        krylovTol="1.0e-10"\n'
            '        krylovMaxIter="300"/>\n')
        slab_lo = lo[0] + 0.10 * span[0]
        slab_hi = lo[0] + 0.15 * span[0]
        sink_lo = hi[0] - 0.15 * span[0]
        sink_hi = hi[0] - 0.10 * span[0]
        boxes_xml = (
            f'    <Box name="source" xMin="{{ {slab_lo:.6g}, '
            f'{lo[1] - pad[1]:.6g}, {lo[2] - pad[2]:.6g} }}"\n'
            f'                        xMax="{{ {slab_hi:.6g}, '
            f'{hi[1] + pad[1]:.6g}, {hi[2] + pad[2]:.6g} }}"/>\n'
            f'    <Box name="sink"   xMin="{{ {sink_lo:.6g}, '
            f'{lo[1] - pad[1]:.6g}, {lo[2] - pad[2]:.6g} }}"\n'
            f'                       xMax="{{ {sink_hi:.6g}, '
            f'{hi[1] + pad[1]:.6g}, {hi[2] + pad[2]:.6g} }}"/>')
        # 5 % of the span thick and inset: a slab thinner than a matrix cell
        # captures no element at all ("targets an empty set") - GEOS only takes
        # elements wholly inside the box.  Short steps keep the compressible
        # single-phase solve from undershooting into negative pressure.
        max_time, force_dt, output_every = "1000", "100", "500"
        # a model mesh is 10^5 cells: ASCII output was 234 MB per step
        vtk_format = "binary"
    else:
        solver_params = (
            '      <NonlinearSolverParameters\n'
            '        newtonTol="1.0e-4"\n'
            '        newtonMaxIter="10"/>\n'
            '      <LinearSolverParameters\n'
            '        directParallel="0"/>\n')
        boxes_xml = (
            f'    <Box name="source" xMin="{{ {-dom[0] / 2 - 0.01:.6g}, '
            f'{-dom[1] / 2 - 0.01:.6g}, {-dom[2] / 2 - 0.01:.6g} }}"\n'
            f'                        xMax="{{ {-dom[0] / 2 + cx:.6g}, '
            f'{dom[1] / 2 + 0.01:.6g}, {dom[2] / 2 + 0.01:.6g} }}"/>\n'
            f'    <Box name="sink"   xMin="{{ {dom[0] / 2 - cx - 0.01:.6g}, '
            f'{-dom[1] / 2 - 0.01:.6g}, {-dom[2] / 2 - 0.01:.6g} }}"\n'
            f'                       xMax="{{ {dom[0] / 2 + 0.01:.6g}, '
            f'{dom[1] / 2 + 0.01:.6g}, {dom[2] / 2 + 0.01:.6g} }}"/>')
        max_time, force_dt, output_every = "50000", "1e3", "1e4"
        vtk_format = "ascii"

    xml = f"""<?xml version="1.0" ?>
<Problem>
  <!-- Proof of concept (Option C): dfnWorks fracture network rebuilt as
       GEOS embedded discrete fractures (EDFM).
       Source: dfnWorks run in {job_dir.name} ({len(fracs)} fractures,
       domain {dom[0]}x{dom[1]}x{dom[2]} m, h = {h} m).{source_note} -->
  <Solvers
      gravityVector="{{ 0.0, 0.0, -9.81 }}">
    <SinglePhaseFVM
      name="SinglePhaseFlow"
      logLevel="1"
      discretization="singlePhaseTPFA"
      targetRegions="{{ RockMatrix, Fracture }}">
{solver_params}    </SinglePhaseFVM>

    <EmbeddedSurfaceGenerator
      name="SurfaceGenerator"
      logLevel="1"
      discretization="FE1"
      targetRegions="{{ RockMatrix, Fracture }}"
      targetObjects="{{ {target_objects} }}"
      fractureRegion="Fracture"
      mpiCommOrder="1"/>
  </Solvers>

  <Mesh>
{mesh_xml}
  </Mesh>

  <Geometry>
{chr(10).join(rect_xml)}

{boxes_xml}
  </Geometry>

  <Events maxTime="{max_time}">
    <SoloEvent
      name="preFracture"
      target="/Solvers/SurfaceGenerator"/>
    <PeriodicEvent name="solverApplications"
                   forceDt="{force_dt}"
                   target="/Solvers/SinglePhaseFlow"/>
    <PeriodicEvent name="outputs"
                   timeFrequency="{output_every}"
                   target="/Outputs/vtkOutput"/>
  </Events>

  <NumericalMethods>
    <FiniteVolume>
      <TwoPointFluxApproximation name="singlePhaseTPFA"/>
    </FiniteVolume>
    <FiniteElements>
      <FiniteElementSpace name="FE1" order="1"/>
    </FiniteElements>
  </NumericalMethods>

  <ElementRegions>
    <CellElementRegion
      name="RockMatrix"
      cellBlocks="{{ {cell_block} }}"
      materialList="{{ water, rock }}"/>
    <SurfaceElementRegion
      name="Fracture"
      defaultAperture="{aperture:.6e}"
      materialList="{{ water, fractureFilling }}"
      subRegionType="embeddedElement"/>
  </ElementRegions>

  <Constitutive>
    <CompressibleSinglePhaseFluid
      name="water"
      defaultDensity="1000"
      defaultViscosity="0.001"
      referencePressure="0.0"
      compressibility="5e-10"
      viscosibility="0.0"/>

    <CompressibleSolidConstantPermeability
      name="rock"
      solidModelName="nullSolid"
      porosityModelName="rockPorosity"
      permeabilityModelName="rockPerm"/>

    <CompressibleSolidParallelPlatesPermeability
      name="fractureFilling"
      solidModelName="nullSolid"
      porosityModelName="fracturePorosity"
      permeabilityModelName="fracturePerm"/>

    <NullModel name="nullSolid"/>

    <PressurePorosity
      name="rockPorosity"
      defaultReferencePorosity="0.01"
      referencePressure="0.0"
      compressibility="1.0e-9"/>

    <ConstantPermeability
      name="rockPerm"
      permeabilityComponents="{{ 5.0e-19, 5.0e-19, 5.0e-19 }}"/>

    <PressurePorosity
      name="fracturePorosity"
      defaultReferencePorosity="1.00"
      referencePressure="0.0"
      compressibility="0.0"/>

    <ParallelPlatesPermeability name="fracturePerm"/>
  </Constitutive>

  <FieldSpecifications>
    <FieldSpecification
      name="initialPressure"
      initialCondition="1"
      setNames="{{ all }}"
      objectPath="ElementRegions/RockMatrix"
      fieldName="pressure"
      scale="0.0"/>
    <FieldSpecification
      name="source"
      objectPath="ElementRegions/RockMatrix"
      fieldName="pressure"
      scale="2.0e6"
      setNames="{{ source }}"/>
    <FieldSpecification
      name="sink"
      objectPath="ElementRegions/RockMatrix"
      fieldName="pressure"
      scale="1.0e6"
      setNames="{{ sink }}"/>
  </FieldSpecifications>

  <Outputs>
    <VTK name="vtkOutput" format="{vtk_format}" plotFileRoot="dfn_edfm"/>
  </Outputs>
</Problem>
"""
    xml_path = out_dir / "geos_dfn_edfm.xml"
    xml_path.write_text(xml)
    return {
        "fractures": len(fracs),
        "num_frac_expected": num_frac,
        "domain": dom,
        "h": h,
        "xml": str(xml_path),
        "matrix_mesh": str(matrix_mesh or ""),
        "matrix_bounds": bounds or "",
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job-dir", required=True,
                    help="dfnWorks output directory (params.txt + polys/)")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--aperture", type=float, default=1.0e-4)
    ap.add_argument("--cells-per-side", type=int, default=20,
                    help="matrix cells per side of a generated box (default 20)")
    ap.add_argument("--matrix-mesh",
                    help="use this VTK mesh as the rock matrix (route B: run "
                         "on the user's own mesh instead of a generated box)")
    ap.add_argument("--matrix-bounds", type=float, nargs=6,
                    metavar=("XMIN", "XMAX", "YMIN", "YMAX", "ZMIN", "ZMAX"),
                    help="bounding box of --matrix-mesh: the source/sink slabs "
                         "are placed at its ends and the fracture rectangles are "
                         "translated into it")
    args = ap.parse_args()
    summary = build_edfm_deck(Path(args.job_dir), Path(args.out),
                              aperture=args.aperture,
                              matrix_cells_per_side=args.cells_per_side,
                              matrix_mesh=args.matrix_mesh,
                              matrix_bounds=args.matrix_bounds)
    for k, v in summary.items():
        print(f"{k:>12}: {v}")


if __name__ == "__main__":
    main()
