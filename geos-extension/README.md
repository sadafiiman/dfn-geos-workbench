# GEOS extension — MFront/MGIS external constitutive model

Stage 2 of Task 2: a **generic external-material interface inside GEOS**. A GEOS
build with this patch can load any constitutive behaviour compiled for the
MFront *generic* interface (MFrontGallery, the OpenGeoSys Hoek–Brown model,
user models) at runtime — no GEOS rebuild per model.

Base commit: **`2a2ebd174efc1048f5617b5087a5ad008dfce719`** (GEOS `develop`,
2026-11-25).  The patch is additive and option-gated: with `ENABLE_MFRONT=OFF`
(the default) the build is untouched.

## Contents

| File | Change |
|---|---|
| `src/coreComponents/constitutive/solid/MFrontSolidModel.hpp` | new — kernel wrapper + host model |
| `src/coreComponents/constitutive/solid/MFrontSolidModel.cpp` | new — behaviour loading, XML contract, state, sub-stepping |
| `src/coreComponents/constitutive/CMakeLists.txt` | registers the files; `ENABLE_MFRONT` block (C++20 for the adapter, links MGIS/TFEL) |
| `src/cmake/GeosOptions.cmake` | `ENABLE_MFRONT` + `MFRONT_PREFIX` |
| `src/coreComponents/constitutive/ConstitutivePassThru.hpp` | adds the model to the `SolidBase` and `TriaxialDriver` dispatch lists |
| `src/coreComponents/constitutiveDrivers/CMakeLists.txt` | `TriaxialDriver.cpp` compiled as C++20 with `GEOS_ENABLE_MFRONT` |
| `src/coreComponents/physicsSolvers/solidMechanics/CMakeLists.txt` | same for `SolidMechanicsLagrangianFEM.cpp` |

Only three translation units need C++20 (the MGIS headers): the adapter itself
and the two files that downcast to it.  Everything else keeps GEOS' default
standard, so the incremental build is a handful of files plus a relink.

## Apply and build

```bash
git clone https://github.com/GEOS-DEV/GEOS.git
cd GEOS && git checkout 2a2ebd174efc1048f5617b5087a5ad008dfce719
git submodule update --init --recursive
git apply /path/to/geos-extension/geos-mfront.patch

# TFEL/MGIS prefix (see docs/MATERIAL_LIBRARIES.md / the dfn-materials image)
python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release \
    -bp ../geos-build -ip ../geos-install \
    -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials \
    -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
    -DDISABLE_UNIT_TESTS=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre
cmake --build ../geos-build --target geosx --parallel 4
```

`docker/build_geos_mat_image.sh` does exactly this and produces
**`dfn-geos-mat:1.0`** (GEOS + TFEL/MFront + MGIS + the Hoek–Brown behaviour).

## Deck contract

```xml
<Constitutive>
  <MFront name="rock"
          library="./libHoekBrownC2.so"        <!-- dlopen() path -->
          behaviour="HoekBrownC2"
          materialProperties="YoungModulus:1.0e10;PoissonRatio:0.2;..."  <!-- Name:value;... -->
          temperature="293.15"                 <!-- optional external state variable -->
          maxSubSteps="8" />                   <!-- optional sub-stepping limit -->
</Constitutive>
```

* `library` is passed to MGIS as-is: an absolute path, a path relative to the
  working directory, or a bare name found on `LD_LIBRARY_PATH`.
* `materialProperties` lists exactly the properties the behaviour declares
  (`mgis::behaviour` metadata); the panel's *Materials* page generates this
  string from the introspection table.
* Only **small-strain, mechanical** behaviours are supported: gradients =
  `Strain` (6 components), thermodynamic forces = `Stress` (6).  The 3D
  hypothesis is used.
* Each internal state variable is stored in one GEOS field,
  `mfrontInternalState` (plus the converged twin), in MGIS order.
* On integration failure the adapter bisects the increment up to
  `maxSubSteps` times (needed by Hoek–Brown on some stress paths).  A final
  failure raises a GEOS error with the MGIS message and `(element, quadrature)`.
* The model is **host-only** (MGIS/MFront are host code): it runs in CPU
  simulations and in hybrid runs where constitutive updates stay on the host.
  It is not compiled for device execution.
* Voigt conventions: GEOS and MFront both store symmetric tensors as
  `{xx, yy, zz, xy, yz, xz}` with tensorial shear; the adapter has one explicit
  mapping function, verified by test **T1** (`geos-tests/stage2`).

## Verification

`geos-tests/stage2/` contains T1 (adapter vs built-in `ElasticIsotropic`,
machine precision) and T2 (Hoek–Brown hydrostatic vs its MTest result).  CI
builds the image and runs both (`.github/workflows/geos-mfront.yml`).

## Upstream

The change is deliberately additive: a new model file, an option, and the
catalog dispatch entries.  The natural upstreaming path is a GEOS discussion
issue → pull request with this patch + the T1/T2 tests as evidence.  A runtime
plugin (`dlopen` + registry) would avoid the fork entirely, but needs a new
extension point in GEOS core and is not part of this patch.