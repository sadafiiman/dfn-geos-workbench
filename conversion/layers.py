"""Generate a layered GEOS deck: one element region per layer/zone.

The per-region constitutive feature (:mod:`panel.regions`,
:mod:`panel.constitutive`) works on any deck whose mesh defines several cell
blocks and whose ``<ElementRegions>`` group them per layer, each naming its own
material.  This module builds such a deck from a simple layer description — the
"20 m = 5 x 4 m layers" starting point — so a case can be created, each layer's
model assigned in the panel, and the deck run.

The generated deck is a solid-mechanics column: a ``SolidMechanicsLagrangianFEM``
solver over one ``CellElementRegion`` per layer, each with a plain
``ElasticIsotropic`` solid (which the per-region rewriter can stand in for with
Marmot/MFront).  Layers run from ``top`` downwards along ``-z``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Layer:
    """One layer: a name and a thickness (metres)."""

    name: str
    thickness: float


def parse_layers(spec: str) -> list[Layer]:
    """Parse ``"4,4,4,4,4"`` or ``"cap:4,mid:8,base:8"`` into layers.

    A bare number takes a default ``Layer<i>`` name; ``name:thickness`` names
    the layer.  Blank items are ignored.
    """
    spec = (spec or "").strip()
    if not spec:
        raise ValueError("no layers given")
    out: list[Layer] = []
    for i, part in enumerate(spec.split(",")):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, _, thickness = part.partition(":")
            name = name.strip() or f"Layer{i + 1}"
        else:
            name, thickness = f"Layer{i + 1}", part
        thickness = float(thickness)
        if thickness <= 0:
            raise ValueError(f"layer '{name}' has a non-positive thickness")
        out.append(Layer(name, thickness))
    if not out:
        raise ValueError("no layers given")
    return out


def _num(value: float) -> str:
    return f"{value:.12g}"


def _stress_specs(i: int, region: str, depth: float, density: float,
                  gravity: float, k0: float) -> str:
    """Initial lithostatic stress for one layer's solid (compressed = -).

    ``depth`` is the layer's mid-depth below the surface; vertical stress is
    ``rho g depth``, horizontal is ``k0`` times it.
    """
    vertical = density * abs(gravity) * depth
    horizontal = k0 * vertical
    solid = f"rock{i + 1}"
    specs = []
    for comp, value in enumerate((horizontal, horizontal, vertical)):
        specs.append(
            f'    <FieldSpecification name="initStress_{i}_{comp}"\n'
            f'      initialCondition="1" setNames="{{ all }}"\n'
            f'      objectPath="ElementRegions/{region}"\n'
            f'      fieldName="{solid}_stress" component="{comp}"\n'
            f'      scale="{_num(-value)}"/>')
    return "\n".join(specs)


def layered_deck(*, layers: list[Layer], top: float = 0.0,
                 x: tuple[float, float] = (-1.0, 1.0),
                 y: tuple[float, float] = (-1.0, 1.0),
                 title: str = "layered", density: float = 2700.0,
                 young: float = 1.0e10, poisson: float = 0.25,
                 gravity: float = -9.81, k0: float = 0.5) -> str:
    """A solid-mechanics GEOS deck with one region per layer.

    The column is 1 x 1 cells wide (layers along z); every layer gets its own
    ``CellElementRegion``, ``ElasticIsotropic`` solid and initial-stress
    specification, so the per-region rewriter can assign each layer its own
    model.
    """
    if not layers:
        raise ValueError("no layers given")

    # z coordinates from the surface downwards (depth grows along -z) ...
    zs_desc = [top]
    for layer in layers:
        zs_desc.append(zs_desc[-1] - layer.thickness)
    n = len(layers)
    x0, x1 = x
    y0, y1 = y

    # ... but GEOS wants ascending coordinates, so the mesh is written bottom-up:
    # segment 0 is the deepest layer, segment n-1 the surface layer.  Layer i
    # (top-down) keeps the block name cb<i>; its segment is n-1-i.
    z_coords = ", ".join(_num(z) for z in reversed(zs_desc))
    cb_names = ", ".join(f"cb{n - 1 - j}" for j in range(n))
    # GEOS wants one entry per grid segment: nz has one "1" per layer, matching
    # the n+1 z coordinates.
    nz = ", ".join("1" for _ in layers)
    regions = "\n".join(
        f'    <CellElementRegion name="{layer.name}" cellBlocks="{{ cb{i} }}"\n'
        f'      materialList="{{ rock{i + 1} }}"/>'
        for i, layer in enumerate(layers))
    solids = "\n".join(
        f'    <ElasticIsotropic name="rock{i + 1}"\n'
        f'      defaultDensity="{_num(density)}"\n'
        f'      defaultYoungModulus="{_num(young)}"\n'
        f'      defaultPoissonRatio="{_num(poisson)}"/>'
        for i in range(n))
    targets = ", ".join(layer.name for layer in layers)

    # initial stress per layer, from the layer's mid-depth below the surface
    depth = 0.0
    stress = []
    for i, layer in enumerate(layers):
        stress.append(_stress_specs(i, layer.name, depth + layer.thickness / 2.0,
                                    density, gravity, k0))
        depth += layer.thickness
    stress = "\n".join(stress)

    return f"""<?xml version="1.0" ?>
<Problem>
  <!-- A layered column generated by conversion/layers.py: one element region
       per layer, each with its own solid, so every layer can run a different
       constitutive model (built-in, Marmot or MFront). -->
  <Solvers gravityVector="{{ 0.0, 0.0, {_num(gravity)} }}">
    <SolidMechanicsLagrangianFEM
      name="mechanicsSolver"
      logLevel="1"
      discretization="FE1"
      targetRegions="{{ {targets} }}">
      <NonlinearSolverParameters newtonTol="1.0e-5" newtonMaxIter="15"/>
      <LinearSolverParameters directParallel="0"/>
    </SolidMechanicsLagrangianFEM>
  </Solvers>

  <Mesh>
    <InternalMesh
      name="mesh"
      elementTypes="{{ C3D8 }}"
      xCoords="{{ {_num(x0)}, {_num(x1)} }}"
      yCoords="{{ {_num(y0)}, {_num(y1)} }}"
      zCoords="{{ {z_coords} }}"
      nx="{{ 1 }}" ny="{{ 1 }}" nz="{{ {nz} }}"
      cellBlockNames="{{ {cb_names} }}"/>
  </Mesh>

  <Geometry>
    <Box name="all"
      xMin="{{ {_num(x0)}, {_num(y0)}, {_num(zs_desc[-1])} }}"
      xMax="{{ {_num(x1)}, {_num(y1)}, {_num(zs_desc[0])} }}"/>
  </Geometry>

  <Events maxTime="1.0">
    <PeriodicEvent name="solverApplications" forceDt="1.0"
      target="/Solvers/mechanicsSolver"/>
    <PeriodicEvent name="outputs" timeFrequency="1.0"
      target="/Outputs/vtkOutput"/>
  </Events>

  <NumericalMethods>
    <FiniteElements>
      <FiniteElementSpace name="FE1" order="1"/>
    </FiniteElements>
  </NumericalMethods>

  <ElementRegions>
{regions}
  </ElementRegions>

  <Constitutive>
{solids}
  </Constitutive>

  <FieldSpecifications>
{stress}

    <FieldSpecification name="zconstraint"
      objectPath="nodeManager" fieldName="totalDisplacement"
      component="2" scale="0.0" setNames="{{ zneg }}"/>

    <FieldSpecification name="xconstraint"
      objectPath="nodeManager" fieldName="totalDisplacement"
      component="0" scale="0.0" setNames="{{ xneg, xpos }}"/>

    <FieldSpecification name="yconstraint"
      objectPath="nodeManager" fieldName="totalDisplacement"
      component="1" scale="0.0" setNames="{{ yneg, ypos }}"/>
  </FieldSpecifications>

  <Outputs>
    <VTK name="vtkOutput" plotFileRoot="{title}" format="ascii"/>
  </Outputs>
</Problem>
"""
