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

## Attribution

Both files are unmodified copies of GEOS' `inputFiles/poromechanics/` decks
(GEOS is LGPL-2.1; see the repository's `LICENSE`/`COPYRIGHT`). Keeping them
verbatim means the numbers here and in `docs/STAGE2_VERIFICATION.md` refer to
the same deck GEOS ships.
