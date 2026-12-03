# Stage-2 acceptance tests — MFront/MGIS adapter inside GEOS

Tests **T1**, **T2** and **T2b** of `docs/GEOS_MATERIAL_INTERFACE_PLAN.md`.
They are run with GEOS' constitutive driver (`TriaxialDriver`): a
material-point test with no mesh, driven from XML, writing a table of
strain/stress per step.

| Test | What it proves | Pass criterion |
|---|---|---|
| **T1** | the MFront/MGIS adapter reproduces the built-in `ElasticIsotropic` model (and the analytic uniaxial-strain solution) for the same E, ν | stress agreement **1e-9** relative (machine precision) |
| **T2** | the OpenGeoSys **Hoek–Brown** behaviour, driven through the adapter, matches its MTest result on the same hydrostatic path | stress within **1e-4** relative of the MTest reference `0.139535 MPa` |
| **T2b** | the same, on three confined stress paths (radial strain ramped to −2, −2.5, −3 ×10⁻³), with MTest run side by side on the identical loading | final stresses within **1e-4** relative |

All three pass (`docs/STAGE2_VERIFICATION.md` §4 has the recorded output).

Files:

* `decks/t1_elastic_iso.xml` — built-in elasticity, uniaxial strain to 1e-3.
* `decks/t1_elastic_mfront.xml` — the same loading through `<MFront>` +
  the 12-line `behaviours/LinearElastic.mfront`.
* `decks/t2_hoekbrown.xml` — `<MFront>` + HoekBrownC2, hydrostatic strain to
  5e-3 over 100 steps, OGS benchmark material set (**MPa**), `maxSubSteps="10"`.
* `decks/t6_marmot_elastic.xml` — `<Marmot>` + Marmot `LinearElastic` (needs a
  build with `ENABLE_MARMOT`; the harness skips it cleanly otherwise).
* `t2b_paths.py` — generates an MTest deck and a GEOS deck per confined path,
  runs both and compares the final stresses.
* `run_stage2.sh` — compiles both behaviours with `mfront`, runs the decks,
  calls `compare_results.py` and `t2b_paths.py`.
* `compare_results.py` — stdlib-only checker for T1/T2/T6 (exit 0 = all pass).

## Units (important)

The OGS Hoek–Brown behaviour carries an **absolute** solver tolerance
(`@Epsilon 1e-14`) and an absolute J2 regularisation (`InitialJ2`/`J2TOL`);
neither is scale invariant. It converges while the stresses are O(1) — the OGS
benchmark convention is **MPa** — and the return mapping *fails* when the same
material set is supplied in Pa (`σ_ci = 30e6`). The T2/T2b decks therefore use
the MPa benchmark set, exactly as `materials/hoek_brown/verify_hydrostatic.mtest`.
See `docs/STAGE2_VERIFICATION.md` §4.1.

## Run it

In the `dfn-geos-mat:1.0` image (has `geosx`, `mfront`, the Hoek–Brown source
at `/opt/materials/hoek_brown`):

```bash
docker run --rm -v "$PWD/geos-tests/stage2:/tests" dfn-geos-mat:1.0 \
    bash /tests/run_stage2.sh
```

On a machine with an `ENABLE_MFRONT` GEOS build (put the build's `bin` on the
`PATH` so `t2b_paths.py` finds `geosx`):

```bash
PATH=/path/to/geos-build/bin:$PATH \
GEOSX=/path/to/geos-build/bin/geosx \
MFRONT=/path/to/mfront \
HB_SOURCE=/path/to/HoekBrownC2.mfront \
    bash geos-tests/stage2/run_stage2.sh
```

The work directory keeps the driver tables (`t1_iso.txt`, `t1_mfront.txt`,
`t2_hoekbrown.txt`, `t2b_*.txt`), the MTest results, the GEOS/mfront logs and
`compare.log`.

## Limits of these tests (stated, not hidden)

* `TriaxialDriver` only controls the **normal** strain/stress components, so
  T1/T2/T2b exercise the normal Voigt block, internal state, sub-stepping and
  the tangent used by the driver — not the shear ordering.  The adapter's shear
  mapping is the identity between two conventions that agree on paper; a
  sheared solid-mechanics deck (single element, simple shear) is the
  follow-up check if a shear-sensitive workflow is added.
* T2/T2b's reference is the same constitutive engine through MTest, so they
  validate the *adapter* (data mapping, state, driver integration), not the
  physics of the model — that is the Hoek–Brown benchmark's job
  (`docs/STAGE1_VERIFICATION.md` §7.2).
* A fully uniaxial path (radial strain held at 0) is far stiffer for this
  behaviour — `mtest` needs ~860 sub-steps for it — so T2b uses confined paths.
