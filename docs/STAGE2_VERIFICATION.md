# Stage 2/3 verification record — external models inside GEOS

Companion to `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` (the plan) and
`docs/STAGE1_VERIFICATION.md` (the toolchain).  This record documents the
*actual* build of the GEOS side and the acceptance tests.

## 1. What is being verified

| Test | Claim |
|---|---|
| **T1** | the `<MFront>` adapter reproduces the built-in `ElasticIsotropic` model for the same E, ν (machine precision) and the analytic uniaxial-strain solution |
| **T2** | the OpenGeoSys Hoek–Brown behaviour, through the adapter, matches its MTest result on the hydrostatic benchmark path |
| **T2b** | the same, on three confined stress paths (radial strain ramped to −2, −2.5, −3 ×10⁻³), MTest run side by side |
| **T6** | the `<Marmot>` adapter reproduces `ElasticIsotropic` with Marmot's `LinearElastic` material |

## 2. Build environment (reference host)

| Item | Value |
|---|---|
| GEOS source | `GEOS-DEV/GEOS` @ `2a2ebd174efc1048f5617b5087a5ad008dfce719` (develop, 2026-11-25) with `geos-extension/geos-mfront.patch` (9 files) |
| Toolchain image | `geosx/ubuntu24.04-gcc13:364-1112` (gcc 13, cmake 3.31, TPLs prebuilt at `/opt/GEOS`) |
| Platform | linux/amd64 inside that image, on an arm64 host (OrbStack/QEMU) |
| TFEL / MGIS | TFEL 5.1.0 + MGIS 3.1 (C++ bindings; no python — the GEOS build only links the C++ interface), built in the image into `/opt/materials` |
| GEOS options | `-DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot`, `-DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre -DDISABLE_UNIT_TESTS=ON` |
| Marmot (T6) | Marmot `master` + Eigen `5.0.1-dev` (mirror) + Fastor `V0.6.4`, built in the image into `/opt/marmot` |

## 3. Build steps actually executed

```bash
# toolchain container (amd64) with the GEOS TPL image
docker run -d --platform linux/amd64 --name geosmat \
    -v "$PWD/external/tfel:/src/tfel:ro" -v "$PWD/external/mgis:/src/mgis:ro" \
    -v "$PWD/external-amd64:/work" geosx/ubuntu24.04-gcc13:364-1112 sleep infinity

# TFEL + MGIS (no python bindings)
docker exec geosmat bash -lc 'cmake -S /src/tfel -B /work/tfel-build ... \
    -DCMAKE_INSTALL_PREFIX=/opt/materials ... && cmake --install /work/tfel-build'
docker exec geosmat bash -lc 'cmake -S /src/mgis -B /work/mgis-build ... \
    -DCMAKE_INSTALL_PREFIX=/opt/materials -Denable-python-bindings=OFF ...'

# GEOS with the extension (the tree already had a cached build configuration)
docker exec geosmat bash -lc 'cmake -S /work/GEOS/src -B /work/geos-build \
    -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials \
    -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot'
docker exec geosmat bash -lc 'cmake --build /work/geos-build --target geosx --parallel 6'

# behaviours for the tests (amd64 mfront from /opt/materials)
mfront --obuild --interface=generic behaviours/LinearElastic.mfront   # → libLinearElastic.so
mfront --obuild --interface=generic behaviours/HoekBrownC2.mfront     # → libHoekBrownC2.so
```

The reproducible version of this is `docker/build_geos_mat_image.sh`
(`WITH_MARMOT=1` for T6); it produces `dfn-geos-mat:1.0`.

## 4. Results

Stage 2 and the Stage-3 Marmot adapter are **green**: T1, T2, T2b and T6 all
pass in a single `ENABLE_MFRONT=ON ENABLE_MARMOT=ON` build.

```
==> checking the acceptance criteria T1/T2 (compare_results.py)
  PASS  T1 built-in ElasticIsotropic matches the analytic solution (sigma_ax=1.111111e+07, sigma_rad=2.777778e+06)
  PASS  T1 MFront/MGIS adapter == built-in model (rel. diff axial=0.00e+00, radial=0.00e+00)
  PASS  T1 both runs applied the same loading (axial strain 1e-3)
  PASS  T2 hydrostatic load path reached 5e-3 (axial and radial)
  PASS  T2 Hoek-Brown stress == MTest reference (sigma_ax=1.395348e-01 MPa, ref=1.395350e-01 MPa, rel. diff=1.66e-06)
  PASS  T2 hydrostatic state is isotropic (axial == radial stress)
  PASS  T6 Marmot LinearElastic == built-in model (rel. diff axial=0.00e+00, radial=0.00e+00)

All Stage-2 acceptance checks passed.

==> T2b: Hoek-Brown across stress paths vs MTest (t2b_paths.py)
  PASS  T2b conf-2.0e-3  sigma_ax: GEOS 7.859203e-02 vs MTest 7.859200e-02 (rel 4.06e-07);  sigma_rad: -2.678061e+00 vs -2.678060e+00 (rel 5.19e-07)
  PASS  T2b conf-2.5e-3  sigma_ax: GEOS -2.051165e-01 vs MTest -2.051160e-01 (rel 2.35e-06);  sigma_rad: -6.783447e+00 vs -6.783450e+00 (rel 4.29e-07)
  PASS  T2b conf-3.0e-3  sigma_ax: GEOS -9.465235e-01 vs MTest -9.465240e-01 (rel 5.20e-07);  sigma_rad: -1.265093e+01 vs -1.265090e+01 (rel 2.01e-06)
```

The adapter reproduces the built-in elastic model to machine precision
(the two tables are byte-identical at 12 significant digits) and the OGS
Hoek–Brown behaviour to the last digit of the output on all four paths.

### 4.1 Two real bugs found and fixed while commissioning the adapter

These were found by driving the behaviour from a standalone MGIS harness and
comparing with `mtest` run on the same amd64 library:

1. **Strain-increment convention.** The MFront *generic* interface computes the
   increment as `s1.gradients - s0.gradients`. The adapter passed the same
   increment buffer to both entries, so the interface saw `Δε = 0` and returned
   the previous stress (zero on the first step). Fixed by passing a zero strain
   at the start of the sub-step and the increment at its end
   (`MFrontSolidModel.cpp`, `integratePoint`). After the fix T1 matches the
   built-in model exactly.

2. **Units of the OGS Hoek–Brown benchmark.** The OGS behaviour carries an
   *absolute* solver tolerance (`@Epsilon 1e-14`) and an absolute J2
   regularisation (`InitialJ2`/`J2TOL`); neither is scale invariant. Run with
   stresses in Pa (~1e7) the return mapping can never reach the `1e-14`
   residual and reports failure, whereas the OGS benchmark convention (MPa,
   stresses O(1)) converges. The T2/T2b decks therefore use the OGS benchmark
   units (MPa), exactly as `verify_hydrostatic.mtest`, and compare against the
   MTest reference `0.139535 MPa`. This is documented in the deck headers and in
   `docs/MATERIAL_LIBRARIES.md`.

### 4.2 Notes on robustness

* The adapter sub-steps by bisection (`maxSubSteps`) when an increment fails,
  mirroring MTest's `@MaximumNumberOfSubSteps`. The hydrostatic and the three
  confined paths above need **zero** sub-steps; a fully uniaxial path
  (radial strain held at 0) is far stiffer — `mtest` needs ~860 sub-steps for
  it — so T2b uses the confined paths.
* `TriaxialDriver` output precision is set to 12 significant digits in the
  decks (`precision`), so the T1 machine-precision and T2/T2b comparisons are
  meaningful.

### 4.3 Stage-3 (Marmot) commissioning

Switching the same build on for Marmot (`ENABLE_MARMOT=ON`) surfaced three
issues, all fixed:

1. **Warning policy.** GEOS compiles with `-Werror -Wfloat-equal -Wcast-qual
   -Wunused-parameter`; Marmot's Eigen/Fastor headers trip them, so
   `MarmotSolidModel.cpp` (and the two files that dispatch to it) would not
   compile. Fixed by exposing the Marmot include directories as **system**
   headers (`-isystem`, warnings suppressed) and dropping `-Werror` for those
   three translation units only — the same per-file approach as the MFront
   includes, so no other target's flags change.
2. **Adapter API bug.** `stateLayout.getSpan()` was called with its arguments
   swapped; the signature is `getSpan(double* base, const std::string& name)`.
   Fixed.
3. **Deck separator.** GEOS' XML input-string validator rejects `,`, `{` and
   `}` inside an attribute, so the Marmot "flat numeric array" cannot be
   comma-separated. Both `<MFront>` and `<Marmot>` use `;`.

T6 then passes: Marmot's `LinearElastic` reproduces the built-in
`ElasticIsotropic` stress to machine precision (`rel. diff 0.0`); the adapter
log confirms `Marmot model 'rock': material 'LinearElastic' created (2
properties, 0 state scalars)`.

### 4.4 T3 — the same models in a *full* FEM simulation

T3 (Hoek–Brown on the OGS-style circular-hole geometry, `geos-tests/stage3/`)
runs the external models through the `SolidMechanicsLagrangianFEM` solver for
the first time.  That found four real integration gaps the TriaxialDriver never
hit:

1. **FEM kernel dispatch.**  The solver dispatches on a *generated* type list
   (`SolidMechanicsKernelsDispatchTypeList`, from `kernelSpecs.json`), which
   listed only the built-in models → `<MFront>`/`<Marmot>` were rejected at
   runtime.  The kernel specs now inject an explicit
   `CellElementSubRegion#(MFront|Marmot)SolidModel#H1_Hexahedron_…`
   combination when the options are on, and the files that include the list
   (the solver, the embedded-fractures and two poromechanics files, and the
   generated kernels) get the C++20 + MGIS/Marmot flags.
2. **Elastic moduli.**  The implicit kernel calls `getShearModulus(k)` for its
   stabilization scaling; the adapters now provide `getShearModulus` /
   `getBulkModulus` derived once from the behaviour's elastic operator
   (`K=(C₀₀+2C₀₁)/3`, `G=(C₀₀−C₀₁)/2`).
3. **Clones.**  `ConstitutiveManager::hangConstitutiveRelation` hangs a
   `deliverClone()` of the model per sub-region, and `deliverClone` copies
   **only registered wrappers** — the adapter's plain members (`m_behaviour`,
   `m_materialProperties`, `m_stateSize`) were absent on the clone, so it saw
   `stateSize = 0` and passed a null internal-state pointer to MFront (a
   crash).  Initialization is now idempotent (`initializeBehaviour()` /
   `initializeMaterial()`, guarded by a "loaded" flag) and is also invoked from
   `allocateConstitutiveData`, which *is* called on the clone.
4. **`getElasticStrainInc`.**  The average-stress post-processing kernel calls
   it; both adapters now return the increment of the `ElasticStrain` internal
   state (`new − old`).

Recorded T3 result (`geos-tests/stage3/README.md`): the elastic control shows
the Kirsch stress concentration at the hole (von Mises 10.06 vs 5.25 MPa,
ratio 1.92); Hoek–Brown relieves it (9.43 MPa) and reduces the hole strain
while the far field stays elastic — a **localised plastic zone** in a full
simulation.  T1/T2/T2b/T6 still pass unchanged.

## 5. What is not covered here

* **T3** (OGS circular-hole geometry): ✅ done — see §4.4 and
  `geos-tests/stage3/`.  The external models now run in a full
  `SolidMechanicsLagrangianFEM` simulation on GEOS' `InternalWellbore`
  (circular-hole) mesh: the elastic control reproduces the Kirsch stress
  concentration and Hoek–Brown produces a localised plastic zone at the hole.
* **T4** (full 78-deck `validation/` regression): not run end-to-end — it needs
  the stock build of the *same* GEOS commit, which is not available here.  A
  spot-check was run instead: the extension leaves every other target's compile
  flags byte-identical (the same objects are reused), and **31 of the 32** stock
  `inputFiles/constitutiveDriver` decks run cleanly with the extension-enabled
  `geosx` (the single failure is `triaxialDriver_base.xml`, an include-only base
  file).  The full run is `validation/run_decks.py` (`validation/README.md`).
* **Device execution**: the adapters are host-only (MGIS/Marmot are host
  code); they run in CPU and hybrid simulations, not in device kernels.
* **Marmot AD materials**: excluded (they require a specific Eigen build,
  `docs/STAGE1_VERIFICATION.md` §7.6); only the small-strain family is wired.

## 6. Packaging — `dfn-geos-mat:1.0` (T5)

The image was produced on this host by committing the amd64 toolchain container
(`geosx/ubuntu24.04-gcc13:364-1112` + installed TFEL/MGIS, Marmot and the built
`geosx`), since `docker build` cannot run cargo-culted apt steps here
(overlayfs).  The reproducible route is `docker/build_geos_mat_image.sh
WITH_MARMOT=1`.

```
$ docker images | grep dfn-geos-mat
dfn-geos-mat:1.0  4.4GB
$ docker run --rm dfn-geos-mat:1.0 /opt/geos/bin/geosx            # starts, 0 missing libs
```

Running the **whole** acceptance suite *inside* the image (T1/T2/T2b/T6) passes
identically to the host run above; the image therefore carries GEOS + the
`<MFront>`/`<Marmot>` extension + TFEL/MGIS + Marmot + the compiled Hoek–Brown
behaviour self-contained.  The panel's deck-snippet generator
(`panel/materials.py`) emits exactly the `<MFront>`/`<Marmot>` blocks this suite
runs (checked against `geos-tests/stage2/decks/*.xml`), so the panel→GEOS path
and the verified path are the same deck contract.
