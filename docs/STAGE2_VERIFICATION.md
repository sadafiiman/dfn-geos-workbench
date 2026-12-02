# Stage 2/3 verification record — external models inside GEOS

Companion to `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` (the plan) and
`docs/STAGE1_VERIFICATION.md` (the toolchain).  This record documents the
*actual* build of the GEOS side and the acceptance tests.

## 1. What is being verified

| Test | Claim |
|---|---|
| **T1** | the `<MFront>` adapter reproduces the built-in `ElasticIsotropic` model for the same E, ν (machine precision) and the analytic uniaxial-strain solution |
| **T2** | the OpenGeoSys Hoek–Brown behaviour, through the adapter, matches its MTest result on the hydrostatic benchmark path |
| **T2b** | the same, on three different stress paths (uniaxial + two confinements), MTest run side by side |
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

<!-- RESULTS -->

## 5. What is not covered here

* **T3** (OGS circular-hole geometry): the constitutive acceptance is covered
  by T2/T2b; the benchmark *geometry* needs a GEOS deck + mesh and is not
  built here.
* **T4** (78-deck `validation/` regression): the binary is a different build
  of the same GEOS commit; a subset comparison against the pre-extension
  binary is described in `validation/README.md` and can be run with
  `validation/run_decks.py`.
* **Device execution**: the adapters are host-only (MGIS/Marmot are host
  code); they run in CPU and hybrid simulations, not in device kernels.
* **Marmot AD materials**: excluded (they require a specific Eigen build,
  `docs/STAGE1_VERIFICATION.md` §7.6); only the small-strain family is wired.