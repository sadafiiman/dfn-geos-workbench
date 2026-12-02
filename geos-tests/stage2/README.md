# Stage-2 acceptance tests — MFront/MGIS adapter inside GEOS

Tests **T1** and **T2** of `docs/GEOS_MATERIAL_INTERFACE_PLAN.md`.  They are
run with GEOS' constitutive driver (`TriaxialDriver`): a material-point test
with no mesh, driven from XML, writing a table of strain/stress per step.

| Test | What it proves | Pass criterion |
|---|---|---|
| **T1** | the MFront/MGIS adapter reproduces the built-in `ElasticIsotropic` model (and the analytic uniaxial-strain solution) for the same E, ν | stress agreement **1e-9** relative (machine precision) |
| **T2** | the OpenGeoSys **Hoek–Brown** behaviour, driven through the adapter, matches its MTest result on the same hydrostatic path | stress within **1e-4** relative of 139 535 Pa (MTest: 0.139535 MPa) |

Files:

* `decks/t1_elastic_iso.xml` — built-in elasticity, uniaxial strain to 1e-3.
* `decks/t1_elastic_mfront.xml` — the same loading through `<MFront>` +
  the 12-line `behaviours/LinearElastic.mfront`.
* `decks/t2_hoekbrown.xml` — `<MFront>` + HoekBrownC2, hydrostatic strain to
  5e-3 over 100 steps, OGS benchmark material set (Pa), `maxSubSteps="10"`.
* `run_stage2.sh` — compiles both behaviours with `mfront`, runs the decks,
  calls `compare_results.py`.
* `compare_results.py` — stdlib-only checker (exit 0 = all pass).

## Run it

In the `dfn-geos-mat:1.0` image (has `geosx`, `mfront`, the Hoek–Brown source
at `/opt/materials/hoek_brown`):

```bash
docker run --rm -v "$PWD/geos-tests/stage2:/tests" dfn-geos-mat:1.0 \
    bash /tests/run_stage2.sh
```

On a machine with an `ENABLE_MFRONT` GEOS build:

```bash
GEOSX=/path/to/geos-build/bin/geosx \
MFRONT=/path/to/mfront \
HB_SOURCE=/path/to/HoekBrownC2.mfront \
    bash geos-tests/stage2/run_stage2.sh
```

The work directory keeps the two driver tables (`t1_iso.txt`,
`t1_mfront.txt`, `t2_hoekbrown.txt`), the GEOS logs, the mfront logs and
`compare.log`.

## Limits of these tests (stated, not hidden)

* `TriaxialDriver` only controls the **normal** strain/stress components, so
  T1/T2 exercise the normal Voigt block, internal state, sub-stepping and the
  tangent used by the driver — not the shear ordering.  The adapter's shear
  mapping is the identity between two conventions that agree on paper; a
  sheared solid-mechanics deck (single element, simple shear) is the
  follow-up check if a shear-sensitive workflow is added.
* T2's reference is the same constitutive engine through MTest, so it
  validates the *adapter* (data mapping, state, driver integration), not the
  physics of the model — that is the Hoek–Brown benchmark's job
  (`docs/STAGE1_VERIFICATION.md` §7.2).