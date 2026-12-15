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
| `src/coreComponents/constitutive/CMakeLists.txt` | registers the files; `ENABLE_MFRONT`/`ENABLE_MARMOT` blocks (links MGIS/TFEL/Marmot) and the `GEOS_ENABLE_*` macro + include paths as **PUBLIC** on the `constitutive` target |
| `src/coreComponents/constitutive/ConstitutivePassThru.hpp` | adds both models to the `SolidBase`, `TriaxialDriver`, `PorousSolidBase` and `CoupledSolidBase` dispatch lists |
| `src/coreComponents/constitutiveDrivers/CMakeLists.txt` | `TriaxialDriver.cpp` compiled as C++20 with the macros |
| `src/coreComponents/physicsSolvers/solidMechanics/CMakeLists.txt` | injects the models into the solid-mechanics kernel dispatch list **and** the porous external types into the three porous lists (fixed-stress thermo-poromechanics, thermo-poroelastic, ALM contact) |
| `src/coreComponents/physicsSolvers/solidMechanics/contact/*.cpp` | the contact solvers read `bulkModulus`/`shearModulus` through a generic `SolidBase` material view instead of a hard-coded `ElasticIsotropic` one |
| `src/coreComponents/physicsSolvers/KernelDispatchTypeList.hpp.template` | includes the adapters so the generated list can name them |
| `src/coreComponents/physicsSolvers/multiphysics/CMakeLists.txt` | injects `PorousSolid<MODEL, ConstantPermeability>` into the poromechanics kernel lists (isothermal + thermal, with configure-time anchors + validation) |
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

### Marmot materials the adapter registers

`MarmotSolidModel.cpp:ensureMarmotMaterialsRegistered` is the list a deck can
ask for with `model="..."`, and the flat property array each one expects (all
`;`-separated, in the material's own order):

| `model` | properties, in order |
|---|---|
| `LinearElastic` | `E;nu` — what a deck's elastic moduli map onto |
| `VonMises` | `E;nu;yieldStress;HLin;deltaYieldStress;delta;density` (J2 plasticity, linear hardening) |
| `RankineSofteningPlasticity` | 7 values, `E;nu;…;density` — see `RankineSoftening.h` (tension softening) |
| `LinearViscoElasticWiechert` | 8+ values, `E;nu;…;density` — viscoelastic, rate dependent |

Only `LinearElastic` has a deck-independent mapping, which is why the panel maps
a deck's moduli for it and asks for the array for the others.  The
automatic-differentiation family (`ADLinearElastic`, `ADVonMises`) is
deliberately **not** registered — it needs a different Eigen
(`docs/STAGE1_VERIFICATION.md` §7.6).  An image built from an older patch knows
only `LinearElastic`, and the adapter says so explicitly when a deck asks for
another model.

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

Three lists need the types, not two: `PoromechanicsKernels` and
`PoromechanicsEFEMKernels` (isothermal) **and** `ThermoPoromechanicsKernels` —
`SinglePhasePoromechanicsEmbeddedFractures::assemblyLaunch` dispatches the
*thermal* kernel factories over the isothermal EFEM type list, so a missing
thermal entry is an `undefined reference to ThermalSinglePhasePoromechanics<
…, PorousSolid<MarmotSolidModel, …>>` at link time (found by building the patch
on aarch64; see the commit "instantiate the thermal poromechanics kernels").

The dynamic-dispatch lists are a second trap: a poromechanics deck reaches the
flow solver, which dispatches the *porous* model through
`ConstitutivePassThru< CoupledSolidBase >` — a hand-written list separate from
`ConstitutivePassThru< PorousSolidBase >`.  Both (and every `execute` overload
of the former) must name the external porous types, or the run dies at
initialisation with *"The constitutive model was not dispatched"*.

A third trap, and the one that is easy to miss: those lists are **header-based**,
so `GEOS_ENABLE_MFRONT`/`GEOS_ENABLE_MARMOT` must be defined for *every*
translation unit that includes `ConstitutivePassThru.hpp` — not just the adapter
files.  With the macro defined per source file only, `FlowSolverBase.cpp` (and
every other solver TU) compiled a *shorter* list, so a `PorousMarmot` model
still failed to dispatch at runtime even though the header named it.  The macro
and the third-party include paths are therefore `PUBLIC` on the `constitutive`
target; the includes are `SYSTEM`, so `-Werror` stays quiet.  (Cost: a full
rebuild when either option is enabled — that is the price of a consistent
dispatch list.)

A fourth: the **solid-mechanics** `kernelSpecs.json` has its own porous lists —
`SolidMechanicsALMContactPorousKernels` (the fracture-contact solver),
`SolidMechanicsFixedStressThermoPoromechanicsKernels` and
`SolidMechanicsFixedStressThermoPoroElasticKernels`.  `SinglePhasePoromechanics`
with conforming fractures dispatches the porous solid through the ALM list, so
without those entries `SolidMechanicsAugmentedLagrangianContact` dereferences a
null kernel wrapper and the run **segfaults** (no error message) instead of
failing cleanly.  All three get the porous external types now.

A fifth, and the one that produced a bare **segfault** with no message at all
(the hardest to diagnose): the fracture-contact solvers assume the elastic
moduli live on an `ElasticIsotropic` model.
`SolidMechanicsAugmentedLagrangianContact::computeTolerances` (and
`SolidMechanicsLagrangeContact`) build a material view accessor
`< ElasticIsotropic, … >( "bulkModulus" )`, which is **empty** for a deck whose
solid is a `Marmot`/`MFront` model — and `SolidMechanicsAugmentedLagrangianContact::computeTolerances`
then dereferences the null view.  Two changes fix it: the adapters now register
`bulkModulus`/`shearModulus` per element under the same field names as
`ElasticIsotropic`, and the six accessors ask for `SolidBase` (any solid model
that publishes the fields) instead of `ElasticIsotropic`.  Diagnosed with
`OMP_NUM_THREADS=1` (which prints a symbolised stack trace) plus an `LD_PRELOAD`
crash shim.

A sixth, one step further along the same run: with the moduli fixed, the
fracture-contact solver reached `assembleContact` and failed there with a
*clean* dispatch error.  Its bubble-element loop hard-codes
`regionBasedKernelApplication< …, ElasticIsotropic, CellElementSubRegion >`,
which dispatches through `ConstitutivePassThru< ElasticIsotropic >` — a list
containing only `ElasticIsotropic`.  Widening it to `SolidBase` is the fix,
but it exposes a second requirement: that overload iterates
`BASE_FE_TYPES` at compile time and instantiates the kernel **and its
base-class constructor** for every (model × element) pair, so the external
models must be instantiated for every element type the solver dispatches over
— not just the hexahedron (which is what the "explicit combinations" entries
did, and why the link failed with `undefined reference to
ImplicitSmallStrainQuasiStatic< …, MarmotSolidModel, H1_Wedge… >`).  The models
are therefore injected into `SolidMechanicsKernels.combinations` now.

Note for anyone tempted by the type-list overload instead: it uses
`types::dispatch` with **no filtering**, so a list that names VEM element types
fails to compile because the bubble kernel has no `calcGradFaceBubbleN` there.
The single-type overload iterates `BASE_FE_TYPES`, which excludes VEM unless
`GEOS_DISPATCH_VEM` is defined.  That is why the original `ElasticIsotropic`
version built and why the list variant did not.

**Full-FEM regression (this patch).**  Before the `ElasticStrain` fallback,
every full-FEM run with a model that declares no `ElasticStrain` state variable
(Marmot `LinearElastic`, and MFront behaviours without it) aborted in
`implicitStepComplete` with *“Unknown state variable: ElasticStrain”*.  The
acceptance check is `samples/external-models/kirsch/marmot/` running to
`Converged` and reproducing the built-in `kirsch/builtin/` stress range.

## Known limitations

* **Material-point (MPM) solver**: `SolidMechanicsMPM.cpp` reads its solid
  through `getConstitutiveModel< ElasticIsotropic >`, so it does not accept an
  external model.  Off the FEM/poromechanics path this patch targets.
* **Marmot materials**: only the small-strain hypoelastic family is wired into
  the adapter, and only `LinearElastic` is registered in the Marmot factory
  (`ensureMarmotMaterialsRegistered`); other Marmot materials need a one-line
  registration each, and the AD family is excluded (Eigen constraint).
* **Device execution**: both adapters are host code (MGIS/Marmot), so they run
  in CPU and hybrid simulations, not in device kernels.

## Upstream

The change is deliberately additive: a new model file, an option, and the
catalog dispatch entries.  The natural upstreaming path is a GEOS discussion
issue → pull request with this patch + the T1/T2 tests as evidence.  A runtime
plugin (`dlopen` + registry) would avoid the fork entirely, but needs a new
extension point in GEOS core and is not part of this patch.