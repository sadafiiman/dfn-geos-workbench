# Patches to GEOS / Marmot / MFront

Per the project rules, upstream sources (`GEOS/`, `Marmot`, `MFront`) are only
touched when unavoidable, and every change is recorded here.

The `<MFront>` / `<Marmot>` external solid models are **not** upstream GEOS:
they live in this repository as `geos-extension/geos-mfront.patch` (an
`ENABLE_MFRONT`/`ENABLE_MARMOT`-gated adapter) and are compiled into the
`dfn-geos-mat` docker image. The files below therefore sit **on top of** that
extension patch.

## 001 — external-model allocation guard

**Files:** `src/coreComponents/constitutive/solid/MarmotSolidModel.cpp`,
`MFrontSolidModel.cpp`
**Symptom:** a run that substitutes the solid in a **fracture / contact /
wellbore** region segfaults during `allocateConstitutiveData`:

```
***** ExternalError  Signal encountered (no. 11): Segmentation fault
  - Frame 1: MarmotSolidModelUpdates::computePoint(...)
  - Frame 2: MarmotSolidModelUpdates::getElasticStiffness(...)
  - Frame 3: MarmotSolidModel::allocateConstitutiveData(...)
```

**Cause:** at allocation the adapter probes the elastic operator by calling
`getElasticStiffness(0, 0, …)` guarded only by `numPts > 0`. `computePoint`
then reads `m_oldStress[0][0]` and, for clones created per sub-region
(`deliverClone`), dereferences `m_material` — both of which can be absent when
the sub-region has zero quadrature points or the material has not been
initialised for the clone.

**Fix:** guard the probe on `numElem() > 0 && numQuad() > 0 && m_material`.

**Apply:**

```bash
cd GEOS
git apply ../dfn-geos-workbench/patches/001-external-model-allocate-guard.patch
# then rebuild the solver image (see docs/BUILD.md):
bash dfn-geos-workbench/docker/build_geos_mat_image.sh WITH_MARMOT=1
```

**Status:** applied to the working tree here; the `dfn-geos-mat` image must be
rebuilt for it to take effect (a GEOS rebuild under amd64 emulation is a
multi-hour job). Until then the compatibility engine reports affected
combinations as `limited.adapter-crash` so they are attempted and labelled
rather than silently failing — see `docs/refactor/01-failure-taxonomy.md`.
