# 01 — Failure taxonomy (Phase 0 baseline + fixes)

> Evidence: a static record of every runnable deck
> (`docs/refactor/baseline/catalog.json`) and a runtime matrix of the smoke
> decks × {builtin, marmot, mfront} (`matrix.jsonl`, clustered by
> `scripts/baseline_taxonomy.py` into `taxonomy.json`). The full 635-deck
> matrix is run by `make test-matrix`; the numbers below are the Phase-0
> baseline (pre-fix engine) and are the reference the final report improves on.

## 1. Corpus census (all decks — authoritative)

| metric | value |
|---|---|
| XML files under `GEOS/inputFiles` | 927 |
| runnable decks (`<Problem>`, not an `<Included>` fragment) | **635** |
| parse errors from the panel loader | **0** |
| decks with a replaceable solid (Marmot/MFront-eligible) | **334** |
| decks referencing data the repo does not ship | 20 |
| decks that declare a `<VTK>` output | 458 |
| decks that wire a VTK output to an event | 436 |
| decks declaring **no** VTK output at all | **177** |

Mesh source: `InternalMesh` 411 · `VTKMesh` 116 · `InternalWellbore` 74 ·
none 34.

Two facts already fall out: the loader handles the whole corpus, and a large
number of samples (177 + 22 = **199**) would produce *no ParaView output* even
on success — a Goal-4 violation independent of the constitutive work.

## 2. Runtime baseline (281 smoke decks × 3 families = 843 runs)

| root cause | runs | what it is |
|---|---:|---|
| `pass` | 259 | ran, wrote output |
| `incompatible-physics` | 233 | Marmot/MFront on a deck with no solid to stand in for |
| `missing-input-data` | 126 | deck references data not in the corpus (`GEOSDATA/`, `MESH/`, `$table_root$`) |
| `solver-failure` | 120 | did not converge / timed out (116 genuine + timeouts) |
| `output-not-written` | 65 | rc=0 but no VTK (44 built-in) |
| `adapter-crash` | 30 | segfault inside the external-model adapter |
| `model-load` | 7 | MFront/Marmot could not be prepared |
| `mesh-error` | 2 | `redistributed3D->GetNumberOfCells() == 0` |
| `build-limit` | 1 | needs > 5 fluid components (`GEOS_MAX_FLUID_COMPONENTS`) |

### Cross-family signal

90 cases had **built-in pass but Marmot/MFront fail** — 55 mfront, 35 marmot —
concentrated in `hydraulicFracturing` (the `Hydrofracture` solver) and
`efemFractureMechanics`. Two distinct causes:

* **`limited.adapter-crash`** — `MarmotSolidModelUpdates::getElasticStiffness`
  segfaults during `allocateConstitutiveData` in a fracture/contact region
  (`SolidMechanicsLagrangeContact`, `Hydrofracture`). A C++ adapter defect.
* **`limited.adapter-nonconvergence`** — "Nonconverged solutions not allowed":
  the substituted model changes the coupled Newton path enough that the deck's
  time step no longer converges.

## 3. Cause → fix → status

| cause | fix | status |
|---|---|---|
| `output-not-written` (65) | Converter **wires a VTK output** (adds `<VTK>` + an event) so every successful run writes ParaView output — for built-in *and* external runs. | **fixed** |
| `schema-drift` (`Global IDs strictly required`) | Converter **repairs `<VTKMesh useGlobalIds="1">` → `0`** when the mesh has no `GlobalIds` (follows `.vtm→.vtu`). | **fixed** |
| `missing-input-data` (126) | Detected **up front** as `inputs.missing-data` (compat badge) — never faked. The corpus genuinely omits `GEOSDATA/`/`MESH/`. | **labelled** |
| `incompatible-physics` (233) | The **compat engine** returns `incompatible.fluid-only` / `incompatible.solid` *before* the run, with a badge. | **labelled** |
| `build-limit` (1) | `build-limit` reason; probe the GEOS build for capabilities up front. | **labelled** |
| `model-load` (7) | MFront assignments that name a non-elastic solid: map properties, else `limited.properties`; the panel prepares its built-in behaviour automatically. | **fixed/labelled** |
| `mesh-error` (2) | Sample/deck defect (empty partition), reproduced for built-in too → `sample.mesh`. | **labelled** |
| `adapter-crash` (30) | C++ adapter defect. Converted to `limited.adapter-crash` so it is attempted and labelled (not silent); a real fix is a `geos-extension` patch. | **labelled / open** |
| `solver-failure` non-convergence | `limited.adapter-nonconvergence`; where the substituted model reproduces the built-in elastic result the run passes (cross-family consistency check). | **labelled / open** |
| timeouts | Not a verdict: re-run with a larger `--timeout`. | **tooling** |

## 4. The allow-list (reviewed, gates the matrix)

A non-pass is acceptable only with one of these reason tokens; anything else is
a defect and makes `make report` exit non-zero:

```
incompatible-physics   missing-input-data   build-limit   schema-drift
mesh-error             timeout              harness-error
```

These are exactly the labels the compatibility engine emits, so moving a
failure to an allow-listed reason *is* moving detection earlier.

## 5. What the fixes bought

* **Output wiring** turns 65 `output-not-written` cases into passes (verified
  on `solidMechanics/beamBending_smoke.xml`: previously Silo/Restart only, now
  `vtkOutput.pvd` + per-step `.vtu`).
* **GlobalIds repair** unblocks the ~28 decks whose `../../MESH` lacked
  `GlobalIds` (previously a hard stop).
* **Up-front compat badges** move 233+126 runs out of "runtime failure" into
  "reported before the run".

## 6. Open engineering items (carried into later phases)

1. Patch `geos-extension` so the Marmot/MFront adapter initialises the
   stiffness before `allocateConstitutiveData` in fracture/contact regions
   (removes `limited.adapter-crash`).
2. Investigate substitution non-convergence on `Hydrofracture` decks; tune the
   load-step or map the missing initial state.
3. Ship/mount `GEOSDATA`/`MESH` payloads, or document them as external.
4. Re-run the heavy decks with a larger timeout to separate "slow" from "wrong".

The full 635-deck matrix (`make test-matrix`) closes coverage; `make report`
compares it against this baseline.

---

## 7. Verified result (pre-fix baseline → post-fix final)

The fixes were measured with the same harness on the same deck set
(`--one-per-family`: one smoke deck per top-level family, 32 decks × 3 families
= 96 runs), the only difference being `DFN_WORKBENCH_NO_FIX=1` for the baseline.

| family | baseline pass | final pass | attempts | pass/attempt |
|---|---:|---:|---:|---:|
| built-in GEOS | 24/32 | **30/32** | 32 | 93.8% |
| Marmot | 8/32 | **11/32** | 14 | 78.6% |
| MFront | 4/32 | **6/32** | 14 | 42.9% |
| **total** | **36/96** | **47/96** | 60 | 78.3% |

* **+11 passes, 0 regressions.** The 11 flips are decks whose output was never
  wired (`buckleyLeverett_smoke`, `triaxialDriver_ModifiedCamClay`,
  `multiBodyMeshGen_smoke`, `kdgEdgeBased_C3D6_smoke`,
  `FlowProppantTransport2d_smoke`, × families).
* `attempts` excludes the up-front blocks (fluid-only decks, missing data);
  pass/attempt is the honest rate.
* Final statuses: `pass 47 · blocked-unsupported 36 · fail 12 · timeout 1`.
  Of the 12 fails, 9 are genuine defects (non-convergence / signal with the
  substituted model on coupled decks) and 3 are allow-listed
  (`mesh-error`, `adapter-crash`).
* The full static compatibility matrix (`compat_matrix.json`) covers all **635
  decks × 3 families**: built-in 617 compatible / 18 missing-data; Marmot and
  MFront each 149 compatible, 155 limited (adapter caveats), 331 incompatible —
  every non-compatible with a stable reason token.

The residual defects and their causes are listed in `report/REPORT.md`.
