# Stage-3 acceptance test — Hoek–Brown in a full GEOS simulation (T3)

T3 of `docs/GEOS_MATERIAL_INTERFACE_PLAN.md`: the OpenGeoSys Hoek–Brown model
driven through the `<MFront>` adapter in a **full GEOS solid-mechanics
simulation** on the OGS-style **circular-hole** geometry — not just a material
point (that is T1/T2/T2b).

The hole is GEOS' `InternalWellbore` mesh (a quarter annulus, r = 0.1 → 5, no
external mesh file needed). A far-field in-situ stress is applied as an initial
stress and the hole is loaded by a normal traction. Everything is in **MPa**
(the OGS Hoek–Brown benchmark units; see `docs/STAGE2_VERIFICATION.md` §4.1).

| File | Role |
|---|---|
| `t3_kirsch_base.xml` / `t3_kirsch_smoke.xml` | `<MFront>` Hoek–Brown material + mesh + events |
| `t3_elastic_base.xml` / `t3_elastic_smoke.xml` | built-in `ElasticIsotropic` control (same mesh + BCs) |
| `check_t3.py` | parses the ASCII-VTK element fields and checks T3a/T3b/T3c |
| `run_t3.sh` | runs both decks and the checker |

## Run it

```bash
# inside the dfn-geos-mat:1.0 image or a local ENABLE_MFRONT build
GEOSX=/opt/geos/bin/geosx bash run_t3.sh
```

## What is checked

| Check | Meaning |
|---|---|
| **T3a** | the elastic control shows the Kirsch stress concentration at the hole (near-hole / far-field von Mises ≈ 1.9) — the mesh and BCs are right |
| **T3b** | the far field is identical in the elastic and Hoek–Brown runs — the plastic zone is **localised** |
| **T3c** | Hoek–Brown **yields at the hole**: its near-hole von Mises stress and strain are relieved relative to the elastic control, while the far field stays elastic |

Recorded result (180 elements, r = 0.11 → 5.6):

```
  PASS  T3a elastic stress concentration: vonMises 10.060 (r=0.11) vs 5.253 (r=5.64) MPa -> ratio 1.92
  PASS  T3b far field unchanged (elastic): HB 5.2534 vs elastic 5.2530 MPa
  PASS  T3c Hoek-Brown relieves the hole: vonMises 9.432 < elastic 10.060 MPa
  PASS  T3c Hoek-Brown hole strain 8.77e-04 < elastic 9.85e-04
  PASS  T3c far field stays essentially elastic (strain 5.22e-07 << hole 8.77e-04)
```

## What T3 exposed (and fixed) in the adapter

Running a *full simulation* (rather than a material point) found four real
integration gaps that the TriaxialDriver never hit — see
`docs/STAGE2_VERIFICATION.md` §4.4:

1. the solid-mechanics **kernel dispatch list** did not include the external
   models (the FEM solver rejected `<MFront>`/`<Marmot>` at runtime);
2. the FEM kernel needs `getShearModulus`/`getBulkModulus`;
3. `ConstitutiveManager` hangs a **clone** of the model per sub-region, and
   `deliverClone` copies only registered wrappers — the adapter's plain
   (behaviour / properties / state-size) members were missing on the clone;
4. the average-stress post-processing kernel needs `getElasticStrainInc`.

These are exactly the kinds of thing "external models selectable in a GEOS
*simulation*" requires.
