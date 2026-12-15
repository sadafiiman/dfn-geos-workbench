# Poromechanics demo — the smallest deck that runs `PorousMarmot`

A copy of GEOS' **`poromechanics/PoroElasticWellbore_smoke.xml`** (LGPL-2.1,
`GEOS-DEV/GEOS`, the same `inputFiles` tree the panel's solver image is built
from): single-phase poromechanics on an `InternalWellbore` mesh — **16 cells,
8 short steps, no external files**. It is the smallest deck in GEOS that goes
through a *porous* solid, which is exactly what the Marmot/MFront extension has
to wrap (`PorousMarmot` = `PorousSolid<MarmotSolidModel, ConstantPermeability>`).

Use it as the "does the feature work at all?" demo — it finishes in seconds and
uses a few tens of MB, unlike the `poromechanicsFractures` decks (17 980 cells,
contact solver, ~2.5 GB).

| File | Role |
|---|---|
| `PoroElasticWellbore_smoke.xml` | the runnable deck (mesh + events), `<Included>`s the base |
| `PoroElasticWellbore_base.xml` | `<Constitutive>` (porousRock/rock/water/…), solvers, BCs, outputs |

## Files it replaces in the deck

```xml
<!-- built-in -->                          <!-- after "Constitutive model: Marmot" -->
<PorousElasticIsotropic name="porousRock"  <PorousMarmot name="porousRock"
  solidModelName="rock" .../>                solidModelName="rock" .../>
<ElasticIsotropic name="rock"              <Marmot name="rock" model="LinearElastic"
  defaultYoungModulus="1.0e10"               materialProperties="1e10;0.2"
  defaultPoissonRatio="0.2"/>                defaultDensity="…"/>
```

The panel rewrites those two elements — writing
`PoroElasticWellbore_base__marmot.xml` (the solid replaced) and
`PoroElasticWellbore_smoke__marmot.xml` (the `<Included>` repointed) — and runs
the latter in `dfn-geos-mat:1.0`. The uploaded files are never modified.

## Run the demo (panel)

1. **Quick process** → upload **both** XML files
   (`PoroElasticWellbore_smoke.xml` **and** `PoroElasticWellbore_base.xml` —
   the deck `<Included>`s the base, so both are required).
2. *What to do*: **Run GEOS only**.
3. *Constitutive model*: **Marmot** → **Process**.
4. On the case page, watch the `run_geos` job, then open its **log**.

### Control run

Repeat with *Constitutive model*: **Built-in GEOS** — same deck, no rewrite.

## What the log must show

```
Constitutive: adding PorousMarmot porousRock          <- Marmot run
Constitutive: adding Marmot rock
Marmot material 'LinearElastic': no 'ElasticStrain' state variable; the elastic
  strain is reconstructed from the stress for the average-strain output.
...
Finished at ...
```

with the job **done** and return code **0**. The two `Marmot …` lines are
informational, not errors: `LinearElastic` has no internal state variables, so
the adapter reconstructs the elastic strain for the average-strain output
instead of aborting (`Unknown state variable: ElasticStrain` on an older image).

The case page also shows the **Constitutive model** card and, under *Files*, the
two rewritten variants plus `logs/constitutive.log` — the rewrite report.

## Verified result

Run through the panel on `dfn-geos-mat:1.0` (2026-12-15):

| Case | Result |
|---|---|
| *Built-in GEOS* | done, rc=0 — `Constitutive: adding PorousElasticIsotropic porousRock`, 8 time steps, no variant written |
| *Marmot* | done, rc=0 — `Constitutive: adding PorousMarmot porousRock` + `Marmot rock`, 8 time steps, two `__marmot.xml` variants |

Both write `plot.pvd` + `plot/000000…/rank_0.vtu` (3 artifacts, registered on the
case page).

## How to see the output

The deck writes **VTK** (the one change from the GEOS original — it ships a
SILO output, which the panel does not register and ParaView cannot open without
a plugin).

1. **Case page → *Artifacts*** — the run registers `plot.pvd` and the `.vtu`
   files. Click one to download it.
2. **Case page → *Jobs* → the `run_geos` job → log** — the full solver output
   (the convergence tables, the `Constitutive: adding …` lines, timing).
3. **Case page → ⬇ Results (.zip)** — the whole case in one file.
4. **ParaView** — open the downloaded `plot.pvd`. It is a time series over the
   8 steps; colour by `pressure`, `totalDisplacement`, `rock_stress`,
   `rockPorosity_porosity`, … (the `InnerWellbore` mesh makes the cylindrical
   hole obvious).

`logs/constitutive.log` on the case page holds the rewrite report (which file
was rewritten, which solid was replaced, the wrapper retagged).

## Attribution

Both files are copies of GEOS' `inputFiles/poromechanics/` decks (GEOS is
LGPL-2.1; see the repository's `LICENSE`/`COPYRIGHT`). Keeping them close to the
original means the numbers here and in `docs/STAGE2_VERIFICATION.md` refer to the
same deck GEOS ships.

**One deliberate change:** the `<Silo>` output became `<VTK>` (and the
`outputs` event was repointed), so the result opens directly in ParaView and the
panel registers it as an artifact. Nothing else was touched — the mesh, the
constitutive models, the solvers, the boundary conditions and the time stepping
are GEOS' own.
