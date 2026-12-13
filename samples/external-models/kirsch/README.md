# The GEOS Kirsch benchmark, with the external material models

A real GEOS input file — `inputFiles/solidMechanics/KirschProblem_benchmark.xml`
from the GEOS source tree (the classical circular-hole stress-concentration
problem on GEOS' `InternalWellbore` mesh) — in three versions that differ **only
in the `<Constitutive>` model**:

| Folder | `<Constitutive>` | Units |
|---|---|---|
| `builtin/` | `<ElasticIsotropic>` K = 5e8 Pa, G = 3e8 Pa (E = 750 MPa, ν = 0.25) | Pa |
| `marmot/` | `<Marmot model="LinearElastic" materialProperties="7.5e8;0.25"/>` | Pa |
| `mfront/` | `<MFront behaviour="HoekBrownC2" library="/opt/materials/hoek_brown/libHoekBrownC2.so" …>` — the OGS Hoek–Brown set (E = 1e4 MPa, σ_ci = 30 MPa) | **MPa** |

Each folder holds the runnable deck `kirsch.xml` plus the `base.xml` it
`<Included>`s — upload **both**, the panel refuses a deck with missing includes.

The MFront version keeps every stress-like value in MPa (in-situ stress, hole
traction, Young's modulus) because the OGS Hoek–Brown tolerances are absolute:
the same numbers in Pa do not converge. That is the same unit system as
`geos-tests/stage3/t3_kirsch_*.xml`, which is the verified deck.

## Run it from the panel

For each folder: **Quick process** → choose the two files of that folder
(`kirsch.xml` + `base.xml`) → *What to do*: **Run GEOS only** → **Process**.

The panel runs the deck in `dfn-geos-mat:1.0` (`/opt/geos/bin/geosx`, case
mounted at `/app`). The MFront folder additionally needs the Hoek–Brown library
in the image:

```powershell
docker run --rm dfn-geos-mat:1.0 ls -l /opt/materials/hoek_brown/libHoekBrownC2.so
```

## What the log must show

```
Constitutive: adding ElasticIsotropic rock   ← builtin/
Constitutive: adding Marmot rock             ← marmot/
Constitutive: adding MFront rock             ← mfront/
```

then `Converged` and a `plot.pvd` artifact (`plot/000001/…/rank_0.vtu` for
ParaView).

## Measured in `dfn-geos-mat:1.0`

| Deck | Result | von Mises (MPa) | max \|u\| |
|---|---|---|---|
| `builtin/` | rc=0, 2.6 s | 5.00 – 16.77 | 1.72 mm |
| `mfront/` | rc=0, 2.9 s | 4.85 – 15.97 | 0.096 mm |
| `marmot/` | **not verified here** — see below | — | — |

Read the numbers with the material set in mind: the MFront run uses the OGS
benchmark stiffness (E = 1e4 MPa, i.e. 13× stiffer than the GEOS example's
750 MPa), so its displacement is not comparable; the **stress pattern** is (the
in-situ stress and the hole traction are what drive it), and its peak is 4 %
lower because Hoek–Brown yields at the hole. Both facts are what the verified
acceptance deck asserts numerically (`PASS T3a/T3b/T3c`).

## Marmot in a FEM deck: check your image

`marmot/` swaps one element and nothing else, so it must reproduce the builtin
numbers exactly (that is T6, at material-point level).

On the image used to write this file (built 2026-12-04 00:48, *before* commit
`55109e5` "stage3: run the external models in a full FEM simulation") it aborts
silently right after the first converged Newton step:

```
  Attempt:  0, ConfigurationIter:  0, NewtonIter:  1
        ( Rsolid ) = ( 6.65e-15 )
  Aborted (core dumped)        ← no error message
```

That commit fixes exactly that class of crash — the model clone GEOS creates per
sub-region had `stateSize = 0` (null internal state variables). An image built
from the current `docker/build_geos_mat_image.ps1` includes the fix; if you see
the abort above, the image is stale and needs a rebuild. `t6_marmot_elastic.xml`
(material point, no mesh) works on both.
