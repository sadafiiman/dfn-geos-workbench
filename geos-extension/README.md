# GEOS extension — MFront/MGIS + Marmot external constitutive models

Stage 2/3 of Task 2: a **generic external-material interface inside GEOS**. A
GEOS build with this patch can load any constitutive behaviour compiled for the
MFront *generic* interface (MFrontGallery, the OpenGeoSys Hoek–Brown model,
user models) at runtime — no GEOS rebuild per model — and can drive the
small-strain **Marmot** C++ material library.  Both are usable as plain solids
(`<MFront>` / `<Marmot>`) and as poromechanics solids (`PorousMFront` /
`PorousMarmot`, Stage 3).

Base commit: **`2a2ebd174efc1048f5617b5087a5ad008dfce719`** (GEOS `develop`,
2026-11-25).  The patch is additive and option-gated: with `ENABLE_MFRONT=OFF`
and `ENABLE_MARMOT=OFF` (the defaults) the build is untouched.

## Contents

| File | Change |
|---|---|
| `src/coreComponents/constitutive/solid/MFrontSolidModel.{hpp,cpp}` | new — MFront/MGIS adapter (kernel wrapper + host model) |
| `src/coreComponents/constitutive/solid/MarmotSolidModel.{hpp,cpp}` | new — Marmot adapter (small-strain family) |
| `src/coreComponents/constitutive/solid/PorousSolid.cpp` | registers `PorousMFront` / `PorousMarmot` (`PorousSolid<MODEL, ConstantPermeability>`) |
| `src/cmake/GeosOptions.cmake` | `ENABLE_MFRONT`/`MFRONT_PREFIX`, `ENABLE_MARMOT`/`MARMOT_PREFIX` |
| `src/coreComponents/constitutive/CMakeLists.txt` | registers the files; `ENABLE_MFRONT`/`ENABLE_MARMOT` blocks (C++20 for the adapters, links MGIS/TFEL/Marmot) |
| `src/coreComponents/constitutive/ConstitutivePassThru.hpp` | adds both models to the `SolidBase` and `TriaxialDriver` dispatch lists |
| `src/coreComponents/constitutiveDrivers/CMakeLists.txt` | `TriaxialDriver.cpp` compiled as C++20 with the macros |
| `src/coreComponents/physicsSolvers/solidMechanics/CMakeLists.txt` | injects the models into the solid-mechanics kernel dispatch list |
| `src/coreComponents/physicsSolvers/KernelDispatchTypeList.hpp.template` | includes the adapters so the generated list can name them |
| `src/coreComponents/physicsSolvers/multiphysics/CMakeLists.txt` | injects `PorousSolid<MODEL, ConstantPermeability>` into the poromechanics kernel lists (with configure-time anchors + validation) |
| `src/coreComponents/physicsSolvers/multiphysics/poromechanicsKernels/PoromechanicsKernels.cpp.template` | compiles the external models' poromechanics kernels |
| `src/coreComponents/physicsSolvers/multiphysics/poromechanicsKernels/PoromechanicsEFEMKernels.cpp.template` | same for the embedded-fracture (EFEM) kernels |

Only the translation units that need them are built as C++20 (the MGIS headers
require it); everything else keeps GEOS' default standard, so the incremental
build is a handful of files plus a relink.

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
    -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot \
    -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
    -DDISABLE_UNIT_TESTS=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre
cmake --build ../geos-build --target geosx --parallel 4
```

`docker/build_geos_mat_image.sh` does exactly this and produces
**`dfn-geos-mat:1.0`** (GEOS + TFEL/MFront + MGIS; `WITH_MARMOT=1` also builds
Marmot into `/opt/marmot` and adds `ENABLE_MARMOT`).  The image ships the
*toolchain*, not the compiled behaviours: a deck that names a library
(`library="…/libHoekBrownC2.so"`) must carry that `.so` with it or mount it —
the panel copies it into the case directory.

## Deck contract

```xml
<Constitutive>
  <MFront name="rock"
          library="./libHoekBrownC2.so"        <!-- dlopen() path -->
          behaviour="HoekBrownC2"
          materialProperties="YoungModulus:1.0e4;PoissonRatio:0.2;..."  <!-- Name:value;... -->
          temperature="293.15"                 <!-- optional external state variable -->
          maxSubSteps="8" />                   <!-- optional sub-stepping limit -->
</Constitutive>
```

A Marmot material (small-strain family) uses the same idea; `materialProperties`
is a flat numeric array in the material's order:

```xml
<Constitutive>
  <Marmot name="rock"
          model="LinearElastic"                <!-- Marmot registry name -->
          materialProperties="1.0e10;0.2" />   <!-- ';'-separated (see below) -->
</Constitutive>
```

Both forms use `;` as the separator because GEOS' XML input-string validator
rejects `,`, `{` and `}` inside an attribute.

**Poromechanics decks** (a solid wrapped by a porosity/permeability model) need
the *porous* wrapper, exactly as `<ElasticIsotropic>` is wrapped by
`<PorousElasticIsotropic>`.  Replace both elements and keep the names:

```xml
<Constitutive>
  <PorousMarmot name="porousRock" solidModelName="rock"
                porosityModelName="rockPorosity"
                permeabilityModelName="rockPerm"/>   <!-- was PorousElasticIsotropic -->
  <Marmot name="rock" model="LinearElastic"
          defaultDensity="2700" materialProperties="14.95e9;0.15"/>  <!-- was ElasticIsotropic -->
</Constitutive>
```

(`PorousMFront` for MFront; the same `solidModelName` linkage as the built-in
porous solids.)

* `library` is passed to MGIS as-is: an absolute path, a path relative to the
  working directory, or a bare name found on `LD_LIBRARY_PATH`.
* `materialProperties` lists exactly the properties the behaviour declares
  (`mgis::behaviour` metadata); the panel's *Materials* page generates this
  string from the introspection table.
* **Units are the behaviour's own.** Several MFront behaviours (including the
  OGS Hoek–Brown model) carry *absolute* tolerances that are not scale
  invariant; give the properties in the units the behaviour was written for.
  For the OGS Hoek–Brown benchmark that is **MPa**, exactly as in
  `materials/hoek_brown/verify_hydrostatic.mtest` (`YoungModulus:1.0e4;…;
  UniaxialCompressiveStrengthF:30.0`). Running it in Pa makes the return
  mapping fail to converge.
* The adapter reports the strain increment to MGIS as
  `s1.gradients - s0.gradients` (a zero strain at the start of the sub-step and
  the increment at its end); the behaviour's internal state carries the history.
* `TriaxialDriver` (GEOS 1.1.0) writes its table through the `output` attribute
  (not `outputFile`) and prints `precision` significant digits (default 4);
  raise `precision` for numeric comparisons.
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
* **Elastic strain for the average-strain output.**  GEOS asks every solid
  model for its elastic strain at the end of each implicit step
  (`SolidMechanicsLagrangianFEM::implicitStepComplete`).  When the behaviour
  declares an `ElasticStrain` internal state variable (the OGS Hoek–Brown model
  does) it is read from the state; otherwise (several MFrontGallery behaviours,
  and Marmot's `LinearElastic`, declare none) it is reconstructed from the
  stress through the isotropic elastic moduli,
  `eps = dev(sigma)/(2G) + tr(sigma)/(9K) * I` — exact for linear elasticity.
  Before this, a model without that variable aborted the run with *“Unknown
  state variable: ElasticStrain”*.
* Voigt conventions: GEOS and MFront both store symmetric tensors as
  `{xx, yy, zz, xy, yz, xz}` with tensorial shear; the adapter has one explicit
  mapping function, verified by test **T1** (`geos-tests/stage2`).

## Verification

`geos-tests/stage2/` contains T1 (adapter vs built-in `ElasticIsotropic`,
machine precision), T2 (Hoek–Brown hydrostatic vs its MTest result), T2b
(Hoek–Brown on three confined paths, MTest run side by side) and T6 (Marmot
`LinearElastic` vs the built-in model).  All pass;
`docs/STAGE2_VERIFICATION.md` §4 records the results and the bugs found while
commissioning the adapters.  CI builds the image and runs
them (`.github/workflows/geos-mfront.yml`).

**In a full simulation** (`geos-tests/stage3/`, T3): the models are also
dispatchable by `SolidMechanicsLagrangianFEM` on a real mesh.  This required
(i) adding them to the solver's *generated* kernel dispatch list
(`kernelSpecs.json`), (ii) `getShearModulus`/`getBulkModulus`/
`getElasticStrainInc`, and (iii) initialising the model *clone* that
`ConstitutiveManager::hangConstitutiveRelation` creates per sub-region
(`deliverClone` copies only registered wrappers).  See
`docs/STAGE2_VERIFICATION.md` §4.4.

**Poromechanics** (Stage 3): `PorousMarmot`/`PorousMFront` are registered from
`PorousSolid.cpp` and the poromechanics kernel lists get the matching
`PorousSolid<MODEL, ConstantPermeability>` types injected at configure time
(`multiphysics/CMakeLists.txt`).  A poromechanics deck is run by replacing the
porous wrapper *and* the leaf solid (see *Deck contract* above); the two
end-to-end checks are `samples/external-models/kirsch/` (solid) and a
`poromechanicsFractures` deck (fracture flow).  Note the **image must be rebuilt
from this patch** — the earlier `dfn-geos-mat:1.0` predates the poromechanics
support and rejects `PorousMarmot` at input validation.

**Full-FEM regression (this patch).**  Before the `ElasticStrain` fallback,
every full-FEM run with a model that declares no `ElasticStrain` state variable
(Marmot `LinearElastic`, and MFront behaviours without it) aborted in
`implicitStepComplete` with *“Unknown state variable: ElasticStrain”*.  The
acceptance check is `samples/external-models/kirsch/marmot/` running to
`Converged` and reproducing the built-in `kirsch/builtin/` stress range.

## Upstream

The change is deliberately additive: a new model file, an option, and the
catalog dispatch entries.  The natural upstreaming path is a GEOS discussion
issue → pull request with this patch + the T1/T2 tests as evidence.  A runtime
plugin (`dlopen` + registry) would avoid the fork entirely, but needs a new
extension point in GEOS core and is not part of this patch.