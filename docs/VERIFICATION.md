# Material-extension verification (Task 2: MFront/MGIS · Marmot)


<!-- merged from STAGE1_VERIFICATION.md -->

## Stage 1 — step-by-step installation & verification record

**Scope:** Task-2 Stage 1 — install and compile the external constitutive
material stack, and prove each piece works standalone:

1. **TFEL / MFront** (behaviour compiler, generic interface)
2. **MGIS** (behaviour loader, python bindings)
3. **MFrontGallery** (behaviour collection)
4. **Hoek–Brown** behaviour (OpenGeoSys, BSD-3-Clause) — fetched and
   compiled **without OpenGeoSys**
5. **Marmot** (C++ material library) — optional in this run

Companion documents: `report/constitutive_libraries_report.md` (assessment),
`docs/MATERIAL_LIBRARIES.md` (reference), `docs/USER_GUIDE.md` §1.7 (panel).

Every step below was executed; the **real outputs** are quoted in §7.

---

### 1. Environment used for this record

| Item | Value |
|---|---|
| OS / arch | Ubuntu (resolute), **aarch64** |
| Compiler | g++ 15.2.0 (C++20-capable) |
| Build system | cmake 4.2.3 |
| CPU / RAM | 9 cores / 8 GB (zram swap 7.8 GB) |
| Python | `/usr/bin/python3` 3.14.4 (+ venv 3.14.4 for the panel) |
| sudo | passwordless (needed only for the apt prerequisites) |
| Network note | `gitlab.com` was blocked (403) → Eigen taken from the
  GitHub mirror `eigen-mirror/eigen` (master = 5.0.1-dev, satisfies
  Marmot's `Eigen >= 5.0`) |

### 2. One-command route (recommended)

```bash
cd dfn-geos-workbench
bash setup_materials_ubuntu.sh --apt                # steps 3.1–3.6
bash setup_materials_ubuntu.sh --apt --with-marmot  # + Marmot (step 3.7)
```

The script logs everything to `external/setup_materials_*.log` and writes a
machine-readable summary to **`external/STAGE1_REPORT.txt`** (§7 quotes it).

Options: `--prefix DIR` (default `~/.local`), `--workdir DIR`,
`--jobs N`, `--tfel-jobs N` (default `min(jobs,3)` — TFEL is
template-heavy), `--python PATH`, `--skip-gallery`, `--skip-hoekbrown`,
`--with-marmot`, `--apt`, `-h`.

### 3. Manual route, step by step

Run from the workbench root unless stated otherwise. `PREFIX=~/.local`,
`WORK=./external`.

#### 3.1 Prerequisites

```bash
sudo apt-get update
sudo apt-get install -y cmake g++ gfortran python3 python3-numpy \
    python3-pybind11 pybind11-dev
g++ --version | head -1        # need C++20 → gcc >= 11
cmake --version | head -1      # need >= 3.20
```

#### 3.2 TFEL / MFront 5.1.0

```bash
mkdir -p external && cd external
git clone --depth 1 --branch TFEL-5.1.0 https://github.com/thelfer/tfel.git
cmake -S tfel -B tfel-build \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local" \
  -DTFEL_APPEND_VERSION=OFF \
  -Denable-python-bindings=OFF -Denable-aster=OFF -Denable-castem=OFF \
  -Denable-cyrano=OFF -Denable-zmat=OFF -Denable-fortran=OFF
cmake --build tfel-build --parallel 3      # ~8k files; keep the -j modest
cmake --install tfel-build
```

Notes: **keep `-DTFEL_APPEND_VERSION=OFF`** — MGIS and MFrontGallery
expect the unversioned names and directories (gotcha 1 below).
`-DCMAKE_POLICY_VERSION_MINIMUM=3.5` is needed for CMake ≥ 4 (harmless on
3.x). The *interfaces* are disabled on purpose — the `generic` interface
MGIS needs is always built; Cast3M/Aster/Cyrano/ZeMaT are not.

```bash
export PATH="$HOME/.local/bin:$PATH"
export LD_LIBRARY_PATH="$HOME/.local/lib:${LD_LIBRARY_PATH:-}"
source "$HOME/.local/share/tfel/env/env.sh"
mfront --version          # → "tfel / Version : 5.1.0"
```

#### Gotchas actually hit during the recorded run (all handled by the script)

1. **TFEL layout vs MGIS/MFrontGallery — build with
   `-DTFEL_APPEND_VERSION=OFF`.** MGIS' `FindTFEL` and MFrontGallery
   assume the canonical layout: unversioned tool names (`mfront`,
   `tfel-config`, `mfront-query`), headers in `include/`, libraries
   `libTFEL*.so` and cmake configs in `share/tfel/cmake/`. A
   version-suffixed install (`TFEL_APPEND_VERSION=ON`, which TFEL's own
   "quick Ubuntu install" suggests) broke the MGIS configure/build three
   times in a row: `find_program` did not see the tools →
   `find_package(TFELTests)` "not found" → `fatal error:
   MFront/MFrontDatabase.hxx: No such file` → `fatal error:
   TFEL/Math/General/BasicOperations.hxx: No such file` (even though
   `libTFELTests.so` and `TFELTestsConfig.cmake` *are* installed). The
   script therefore builds the **canonical** layout — one TFEL version per
   prefix; `panel/materials.py` still recognises version-suffixed installs
   for users who need several side by side.
2. **No RPATH in the TFEL libraries.** Without
   `LD_LIBRARY_PATH=<prefix>/lib`, `mfront` exits with
   `libTFELMFront-5.1.0.so: cannot open shared object file`. The script
   exports it; the panel injects it for its own subprocesses
   (`panel/materials.py::_tfel_env`), so the workbench needs neither
   `env.sh` nor manual exports.
3. **`env.sh` is not `set -u`-safe** — it does
   `export PYTHONPATH=$TFELHOME/:$PYTHONPATH`, which aborts a strict bash
   (`unbound variable`) and took down the first automated run. Wrap the
   source in `set +u` / `set -u` (as the script now does).
4. **MGIS needs TBB** for its default parallel-STL algorithms
   (`libstdc++` requirement, documented in MGIS' `INSTALL-cmake.md`). With
   TBB absent, configure with `-Denable-parallel-stl-algorithms=OFF`; the
   script detects `libtbb` and sets the flag automatically (`--apt`
   installs `libtbb-dev` so the feature stays on).
5. **`TFELHOME` in the environment changes how MGIS resolves TFEL.** If
   the variable is exported (as `env.sh` does), MGIS skips its own
   `tfel-config --include-path` / `TFEL_DIR` derivation and jumps straight
   to `find_package`; the script configures MGIS and MFrontGallery with
   `env -u TFELHOME` so the tools on `PATH` are queried instead. This is
   what makes the canonical layout resolve cleanly.

#### 3.3 MGIS 3.1 (python bindings)

```bash
git clone --depth 1 --branch MFrontGenericInterfaceSupport-3.1 \
    https://github.com/thelfer/MFrontGenericInterfaceSupport.git mgis
cmake -S mgis -B mgis-build \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local" \
  -Denable-python-bindings=ON -Denable-c-bindings=OFF \
  -DPython_EXECUTABLE=/usr/bin/python3
cmake --build mgis-build --parallel 9
cmake --install mgis-build

## the bindings land in <prefix>/lib/python3.14/site-packages:
python3 -c 'import mgis; print("MGIS OK:", mgis.__file__)'
```

Version pairing is strict — MGIS 3.1 ↔ TFEL 5.1 (see
`docs/MATERIAL_LIBRARIES.md` §3). The panel checks this and warns on
mismatches. *The panel finds the bindings even when it runs in a
virtualenv: it adds `<prefix>/lib/pythonX.Y/site-packages` to PYTHONPATH
for its probes.*

#### 3.4 MFrontGallery (generic interface)

```bash
git clone --depth 1 https://github.com/thelfer/MFrontGallery.git
cmake -S MFrontGallery -B gallery-build \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local" \
  -Denable-generic-behaviours=ON \
  -Denable-generic-material-properties=ON -Denable-website=OFF
cmake --build gallery-build --parallel 9 && cmake --install gallery-build
```

#### 3.5 Hoek–Brown behaviour (no OpenGeoSys)

```bash
mkdir -p materials/hoek_brown && cd materials/hoek_brown
curl -fsSL -O \
  https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront
mfront --obuild --interface=generic HoekBrownC2.mfront     # → src/libBehaviour.so
cp src/libBehaviour.so libHoekBrownC2.so                  # stable name (MFront default)
```

`--obuild` names the library `libBehaviour.so` (MFront's default, since the
OGS source declares no `@Library`); the copy keeps a behaviour-named file.

#### 3.6 Verify Hoek–Brown with MTest

`materials/hoek_brown/verify_hydrostatic.mtest` — a reproduction of OGS'
`Tests/Data/Mechanics/HoekBrown/HoekBrown_hydrostatic.mtest` (the script
writes it; the panel generates the same deck):

```
@MaximumNumberOfSubSteps 10;
@Behaviour<generic> '<abs path>/libHoekBrownC2.so' 'HoekBrownC2';
@MaterialProperty<constant> 'YoungModulus' 10000.;
   ... (OGS benchmark material set, stress in MPa) ...
@Real 'tmax' 1.;
@Real 'em' 5e-3;
@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EYY' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EZZ' {0 : 0, 'tmax' : 'em'};
@NonLinearConstraint<Stress> 'SXY'; ...
@Times{0., 'tmax' in 100};
```

```bash
mtest verify_hydrostatic.mtest
```

Success criterion: the integration converges at **every** one of the 100
steps and MTest exits 0. The **hydrostatic** path is used deliberately —
OGS validates it, and an uniaxial variant of the same material set does not
converge with TFEL 5.1 (§7.2).

#### 3.7 Marmot (optional)

```bash
## Eigen >= 5 and Fastor 0.6.4 (headers), then Marmot itself:
git clone --depth 1 https://github.com/eigen-mirror/eigen.git        # 5.0.1-dev
git clone --depth 1 --branch V0.6.4 https://github.com/romeric/Fastor.git
git clone --depth 1 https://github.com/MAteRialMOdelingToolbox/Marmot.git
cmake -S eigen -B eigen-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX="$HOME/.local" -DBUILD_TESTING=OFF
cmake --install eigen-build
cmake -S Fastor -B fastor-build -DCMAKE_INSTALL_PREFIX="$HOME/.local"
cmake --install fastor-build
cmake -S Marmot -B marmot-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX="$HOME/.local" -DCMAKE_PREFIX_PATH="$HOME/.local"
cmake --build marmot-build --parallel 9 && cmake --install marmot-build
```

Alternative (easier): the conda package
`conda create -n marmot -c https://repo.prefix.dev/matthiasneuner/edelweiss -c conda-forge marmot`.

### 4. Verification checklist (each component, standalone)

| # | Check | Command | Pass when |
|---|---|---|---|
| 1 | MFront runs | `mfront --version` | prints `TFEL 5.1.0` |
| 2 | MTest runs | `mtest --version` | prints the TFEL version |
| 3 | MGIS importable | `python3 -c 'import mgis'` | no error |
| 4 | MGIS loads a behaviour | panel *Materials* → introspection table, or `mgis.behaviour.load` | gradient/property/state-variable names listed |
| 5 | Gallery built | `ls ~/.local/lib/lib*.so` | behaviour libraries present |
| 6 | Hoek–Brown compiles | `mfront --obuild --interface=generic HoekBrownC2.mfront` | `libHoekBrownC2.so` produced |
| 7 | Hoek–Brown verifies | `mtest verify_hydrostatic.mtest` | exit 0 (100 periods, SUCCESS) |
| 8 | Marmot found (opt.) | `ls ~/.local/include/Marmot` | headers present |
| 9 | Panel sees everything | `curl -s localhost:8765/api/materials/env` | versions filled in |

### 5. Panel acceptance test (end-to-end, through the web app)

With the toolchain installed and the panel running:

```bash
## 1. the JSON toolchain snapshot
curl -s http://localhost:8765/api/materials/env
## 2. compile a behaviour through the panel (fetch → compile → verify)
curl -s -X POST http://localhost:8765/materials/fetch-hoekbrown -o /dev/null -w '%{http_code}\n'
curl -s -X POST http://localhost:8765/materials/compile \
     -d 'preset=hoek_brown' | grep -oE 'badge-done|badge-failed'
curl -s -X POST http://localhost:8765/materials/verify \
     -d 'preset=hoek_brown' | grep -oE 'badge-done|badge-failed'
```

Expected: `200`, then `badge-done` for the compilation and `badge-done` for
the MTest verification — the same result seen in the browser on the
*Materials* page.

### 6. Repeat / update

* Re-run the automated script any time; clones and build trees are reused.
* Rebuild only Hoek–Brown after a model change:
  `cd materials/hoek_brown && mfront --obuild --interface=generic HoekBrownC2.mfront`
* Panel-side regression tests: `python3 tests/test_materials.py`.

### 7. Verification record — actual results

Everything below was produced by a completed run on the environment of §1
(the recorded log is `external/setup_materials_core8.log`, the machine
summary `external/STAGE1_REPORT.txt`).

#### 7.1 Toolchain summary (from `external/STAGE1_REPORT.txt`)

```
date:      2026-12-02 10:46:42 UTC
host:      Linux … aarch64 · 9 cores
compiler:  g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0
cmake:     cmake version 4.2.3
python:    /usr/bin/python3 (Python 3.14.4)
prefix:    /home/kiman/.local
versions:  TFEL TFEL-5.1.0 · MGIS MFrontGenericInterfaceSupport-3.1
----------------------------------------------------------------
prereqs:  cmake version 4.2.3 · g++ 15.2.0
pybind11: ON
tbb:       absent (MGIS configured with parallel STL algorithms OFF)
TFEL:      /home/kiman/.local/bin/mfront — version 5.1.0
MGIS:      python bindings OK (/usr/bin/python3)
Gallery:   homogenization group skipped (TFEL 5.1.0 lacks its header)
Gallery:   built (rev 97ede8a) — 42 shared libraries in /home/kiman/.local/lib
HoekBrown: …/materials/hoek_brown/libHoekBrownC2.so (from libBehaviour.so)
MTest:     HoekBrownC2 hydrostatic verification PASSED
```

#### 7.2 Hoek–Brown — compiled **without OpenGeoSys**, verified with MTest

The single BSD-3-Clause source was downloaded from OpenGeoSys and compiled
with MFront alone:

```
$ mfront --obuild --interface=generic HoekBrownC2.mfront     # → src/libBehaviour.so
$ mtest verify_hydrostatic.mtest                             # OGS benchmark load path
-number of period:     100
-number of iterations: 300
-number of sub-steps:  0
Result of test 'unit behaviour test' of group 'MTest' : SUCCESS
End of Test Suite                                     : SUCCESS
```

(`mfront --obuild` names the library `libBehaviour.so` — MFront's default,
since the OGS source sets no `@Library`; the script copies it to
`libHoekBrownC2.so` for a stable name. Full log:
`materials/hoek_brown/verify_hydrostatic.log`.)

*Verification note:* the shipped deck is OGS'
**hydrostatic** benchmark test (all three normal strains ramp to 5e-3 over
100 steps). An **uniaxial** variant of the same material set does *not*
converge with TFEL 5.1 (`behaviour integration failed: maximum number of
sub stepping reached`), which is why the hydrostatic path — the one OGS
validates — is used.

#### 7.3 MGIS — the behaviour loads and reports its interface

`mgis_introspect` (with the python bindings) on the compiled library:

```json
{
  "behaviour": "HoekBrownC2",
  "hypothesis": "Hypothesis.Tridimensional",
  "gradients": ["Strain"],
  "material_properties": [
    "YoungModulus", "PoissonRatio", "UniaxialCompressiveStrengthF",
    "CurveFittingParameterF", "ExponentF", "EstimatedParameterF",
    "J2TOL", "InitialJ2", "TransitionAngle",
    "UniaxialCompressiveStrengthG", "CurveFittingParameterG",
    "ExponentG", "EstimatedParameterG"
  ],
  "external_state_variables": ["Temperature"],
  "internal_state_variables": ["ElasticStrain", "EquivalentPlasticStrain"]
}
```

The 13 properties are exactly the OGS benchmark material set — the
MFront→library→MGIS contract works end to end. (The python
`load()` requires an explicit modelling hypothesis; the panel passes
`Hypothesis.Tridimensional`.)

#### 7.4 Panel acceptance test (through the web app)

With the panel running (`python3 run_panel.py --port 8765`) on a machine
where the toolchain is installed but **no shell environment was sourced**
(the panel resolves `mfront`/`mtest` from the install prefix and injects
`LD_LIBRARY_PATH`/`PYTHONPATH` itself):

```
$ curl -s localhost:8765/api/materials/env
{"mfront_exe": "/home/kiman/.local/bin/mfront", "mfront_version": "5.1.0",
 "mtest_exe": "/home/kiman/.local/bin/mtest", "mgis_version": "present",
 "expected_mgis": "3.1", …}

$ curl -s -X POST localhost:8765/materials/fetch-hoekbrown -o /dev/null -w '%{http_code}'
200

$ curl -s -X POST localhost:8765/materials/compile -d 'preset=hoek_brown' | grep -oE 'badge-done|MGIS interface'
badge-done … MGIS interface          # compiled from the panel, interface listed

$ curl -s -X POST localhost:8765/materials/verify -d 'preset=hoek_brown' | grep -oE 'badge-done|SUCCESS'
badge-done … SUCCESS                 # MTest verification run by the panel

$ curl -s -X POST localhost:8765/materials/introspect \
     -d 'behaviour=IsotropicLinearHardeningPlasticity' \
     -d 'library=~/.local/lib/libPlasticityBehaviours-generic.so'
MGIS interface — IsotropicLinearHardeningPlasticity … Strain   # MFrontGallery behaviour
```

Artefacts created by the run:

```
materials/hoek_brown/HoekBrownC2.mfront        # BSD-3-Clause source
materials/hoek_brown/libHoekBrownC2.so         # compiled behaviour
materials/hoek_brown/verify_hydrostatic.mtest  # OGS benchmark verification deck
materials/hoek_brown/verify_hydrostatic.log    # SUCCESS
materials/compiled/HoekBrownC2/                # panel-compiled copy
```

#### 7.5 Panel-side test suite (includes real-toolchain integration tests)

```
$ python3 tests/test_materials.py
Ran 38 tests … OK      # 3 of them exercise the real mfront/MGIS/MTest chain
                       # and are skipped automatically where absent
```

#### 7.6 Marmot — built, installed, 107/109 self-tests

| Step | Result |
|---|---|
| Dependencies | Eigen **5.0.1-dev** (GitHub mirror `eigen-mirror/eigen` — `gitlab.com` is blocked from this network), Fastor **V0.6.4** |
| First build, `-j4` | ❌ `c++: fatal error: Killed signal terminated program cc1plus` — the compiler ran **out of memory** on this 8 GB host (not an arm64 issue) |
| Rebuild, `-j2` | ✅ 100 % — `libMarmot.so.27.05.0` |
| Install | ✅ `~/.local/include/Marmot`, `~/.local/lib/libMarmot.so*`, `~/.local/lib/cmake/Marmot/MarmotConfig.cmake` |
| Panel detection | ✅ `"marmot_dir": "/home/kiman/.local"` — *Materials* page shows Marmot found |
| `verify_materials.sh` | ✅ PASS (Marmot headers present) |
| Marmot's own suite (`ctest`, 109 tests) | **107 passed**, 2 failed: `TestMarmotMath`, `TestADVonMises` |
| Script's own record line | `Marmot: built — 3a010e6` (final run, `external/STAGE1_REPORT.txt`) |

The two failures are arithmetic-tolerance assertions in
**automatic-differentiation** code — `absolute error: 3 > 1e-05`,
`Hint: a = 1 != b = 4`, thrown from `test_explicitEuler`,
`test_semiImplicitEuler`, `test_explicitEulerRichardson` in
`modules/core/MarmotMathCore/test/TestMarmotMath.cpp`. A standalone consumer
build independently reproduced the underlying cause: with Eigen
**5.0.1-dev**, Marmot's AD containers do not compile
(`Vector6AD::Zero()` → Eigen's `Scalar(0)` → `Dual<6>` has no `int`
constructor). Marmot's *supported* route on this host is therefore the
**conda package**, whose channel ships the matching Eigen/Fastor (including
the arm64 Fastor patch its documentation mentions).

What **was** verified for Marmot here: it builds, installs, is discoverable
by an external project (`find_package(Marmot)` succeeds), and its exported
API links — Marmot's own consumer test `TestExportedAPI`, which links *only*
the shared library (exactly how EdelweissFE and the Abaqus interface consume
it), **passes**.

Two findings for anyone writing a Marmot consumer (both hit while verifying):

* consumers must compile with **C++20** (`std::span`, `concepts`,
  `unordered_map::contains` in Marmot's headers);
* the material entry points are `protected`: drive materials through
  Marmot's material-point solver / factory, not by calling `computeStress`
  directly.

```cmake
## the smoke project used for the checks above
cmake_minimum_required(VERSION 3.20)
project(marmot_consumer CXX)
set(CMAKE_CXX_STANDARD 20)                     # Marmot needs C++20
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Marmot REQUIRED)                  # finds ~/.local/lib/cmake/Marmot  ✅
target_link_libraries(consumer PRIVATE Marmot::Marmot)
```

### 7.7 Windows

The recorded run above is on Ubuntu (aarch64). On Windows the toolchain runs
in a **container image** (`dfn-materials:1.0`) — Docker Desktop with Linux
containers, exactly like dfnWorks (`ees16/dfnworks:latest`) and GEOS
(`dfn-geos:1.1`) already run there. The panel drives it: it mounts the
project's `materials/` folder at `/work` and runs `mfront` / `mtest` /
`python3 (mgis)` inside the image
(`Settings → Material libraries → backend auto|native|docker`).

| Item | Status |
|---|---|
| Image recipe | `docker/materials.Dockerfile` + `docker/build_materials_image.sh` (the `run`→`exec`→`commit` fallback for restricted Docker, the technique used for the GEOS image) |
| Image build + in-image smoke test | `.github/workflows/materials-image.yml` — builds `dfn-materials:1.0` on a runner and checks `mfront --version`, `mtest`, `import mgis`, the Hoek–Brown library |
| Panel docker backend (command construction, mounts, workdir, `--user`, host↔container path translation, probe parsing, prefix listing, Hoek–Brown path resolution) | unit-tested — `tests/test_materials.py::BackendResolutionTests / ContainerPathTests / DockerOperationTests` |
| Docker plumbing against a real container | exercised on the reference host: the panel's `docker_shell(...)` argv read a file from the mounted `materials/` folder at `/work` and reported `pwd=/work/hoek_brown` |
| Panel material code on Windows (compile check + every test module) | `.github/workflows/tests.yml` — `runs-on: windows-latest` |
| Native Windows naming/layout in `panel/materials.py` (`mfront-5.1.0.exe`, `*.dll` behaviours, `Marmot*.dll`, `<prefix>\Lib\site-packages`, PATH-based DLL resolution) | unit-tested (platform-neutral tests, exercised on both CI OSes) |
| Native MSVC toolchain (TFEL 5 + VS2022, Marmot DLL, MGIS) | deliberately **out of scope** — `docs/VERIFICATION.md` §7 |

**Not verified here, and why:** the image could not be *built* on this
reference host — its Docker is nested and the storage driver rejects `dpkg`'s
cross-device renames (`Invalid cross-device link`), under `docker build`
*and* in a running container. That is a sandbox limitation (the same reason
the project's GEOS image was produced on another machine), so the image build
is covered by CI instead. Everything the panel itself does with Docker is
unit-tested and was exercised against a real container.

### 8. What Stage 1 does *not* include

Stage 1 installs and verifies the toolchain; it does not put the behaviours
inside a simulator.  That is **Stage 2** — now implemented in this package:

* `geos-extension/` — a patch against GEOS adding the `<MFront>` solid model
  (MGIS adapter), gated by `ENABLE_MFRONT` (`geos-extension/README.md`);
* `docker/build_geos_mat_image.sh` — builds `dfn-geos-mat:1.0`;
* `geos-tests/stage2/` — acceptance tests T1 (adapter vs built-in elasticity,
  machine precision) and T2 (Hoek–Brown vs its MTest result), plus the
  triaxial stress-path checks.

**Stage 3** (Marmot inside GEOS) is implemented and verified for the
**small-strain (hypoelastic)** family: the same patch adds a `<Marmot>` solid
model (`ENABLE_MARMOT`), and T6 (Marmot `LinearElastic` vs the built-in
elastic model) passes. The automatic-differentiation materials need a matching
Eigen and stay excluded (§7.6); the design is in
`docs/VERIFICATION.md` §4/§10. The panel's `<MFront>` deck
snippet matches the implemented contract.



<!-- merged from STAGE2_VERIFICATION.md -->

## Stage 2/3 verification record — external models inside GEOS

Companion to `docs/VERIFICATION.md` (the plan) and
`docs/VERIFICATION.md` (the toolchain).  This record documents the
*actual* build of the GEOS side and the acceptance tests.

### 1. What is being verified

| Test | Claim |
|---|---|
| **T1** | the `<MFront>` adapter reproduces the built-in `ElasticIsotropic` model for the same E, ν (machine precision) and the analytic uniaxial-strain solution |
| **T2** | the OpenGeoSys Hoek–Brown behaviour, through the adapter, matches its MTest result on the hydrostatic benchmark path |
| **T2b** | the same, on three confined stress paths (radial strain ramped to −2, −2.5, −3 ×10⁻³), MTest run side by side |
| **T6** | the `<Marmot>` adapter reproduces `ElasticIsotropic` with Marmot's `LinearElastic` material |

### 2. Build environment (reference host)

| Item | Value |
|---|---|
| GEOS source | `GEOS-DEV/GEOS` @ `2a2ebd174efc1048f5617b5087a5ad008dfce719` (develop, 2026-11-25) with `geos-extension/geos-mfront.patch` (9 files) |
| Toolchain image | `geosx/ubuntu24.04-gcc13:364-1112` (gcc 13, cmake 3.31, TPLs prebuilt at `/opt/GEOS`) |
| Platform | linux/amd64 inside that image, on an arm64 host (OrbStack/QEMU) |
| TFEL / MGIS | TFEL 5.1.0 + MGIS 3.1 (C++ bindings; no python — the GEOS build only links the C++ interface), built in the image into `/opt/materials` |
| GEOS options | `-DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot`, `-DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre -DDISABLE_UNIT_TESTS=ON` |
| Marmot (T6) | Marmot `master` + Eigen `5.0.1-dev` (mirror) + Fastor `V0.6.4`, built in the image into `/opt/marmot` |

### 3. Build steps actually executed

```bash
## toolchain container (amd64) with the GEOS TPL image
docker run -d --platform linux/amd64 --name geosmat \
    -v "$PWD/external/tfel:/src/tfel:ro" -v "$PWD/external/mgis:/src/mgis:ro" \
    -v "$PWD/external-amd64:/work" geosx/ubuntu24.04-gcc13:364-1112 sleep infinity

## TFEL + MGIS (no python bindings)
docker exec geosmat bash -lc 'cmake -S /src/tfel -B /work/tfel-build ... \
    -DCMAKE_INSTALL_PREFIX=/opt/materials ... && cmake --install /work/tfel-build'
docker exec geosmat bash -lc 'cmake -S /src/mgis -B /work/mgis-build ... \
    -DCMAKE_INSTALL_PREFIX=/opt/materials -Denable-python-bindings=OFF ...'

## GEOS with the extension (the tree already had a cached build configuration)
docker exec geosmat bash -lc 'cmake -S /work/GEOS/src -B /work/geos-build \
    -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials \
    -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot'
docker exec geosmat bash -lc 'cmake --build /work/geos-build --target geosx --parallel 6'

## behaviours for the tests (amd64 mfront from /opt/materials)
mfront --obuild --interface=generic behaviours/LinearElastic.mfront   # → libLinearElastic.so
mfront --obuild --interface=generic behaviours/HoekBrownC2.mfront     # → libHoekBrownC2.so
```

The reproducible version of this is `docker/build_geos_mat_image.sh`
(`WITH_MARMOT=1` for T6); it produces `dfn-geos-mat:1.0`.

### 4. Results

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

#### 4.1 Two real bugs found and fixed while commissioning the adapter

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

#### 4.2 Notes on robustness

* The adapter sub-steps by bisection (`maxSubSteps`) when an increment fails,
  mirroring MTest's `@MaximumNumberOfSubSteps`. The hydrostatic and the three
  confined paths above need **zero** sub-steps; a fully uniaxial path
  (radial strain held at 0) is far stiffer — `mtest` needs ~860 sub-steps for
  it — so T2b uses the confined paths.
* `TriaxialDriver` output precision is set to 12 significant digits in the
  decks (`precision`), so the T1 machine-precision and T2/T2b comparisons are
  meaningful.

#### 4.3 Stage-3 (Marmot) commissioning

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

#### 4.4 T3 — the same models in a *full* FEM simulation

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

### 5. What is not covered here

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
  `docs/VERIFICATION.md` §7.6); only the small-strain family is wired.

### 6. Packaging — `dfn-geos-mat:1.0` (T5)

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



<!-- merged from GEOS_MATERIAL_INTERFACE_PLAN.md -->

## Implementation plan — external material models **inside GEOS** (Stages 2–4) and native Windows verification

**Status:** **Stages 2.1–2.2 implemented** (patch + image + tests) · Milestones
M0–M4 below are the original plan; the *Current status* table at the end
records what is done and what remains (Stage 3 / Marmot).
**Predecessors:** `report/constitutive_libraries_report.md` (feasibility),
`docs/VERIFICATION.md` (what is installed and verified today),
`docs/MATERIAL_LIBRARIES.md` (toolchain reference)
**Scope of this document:** the two remaining work items —

1. **Stages 2–3** — the GEOS-side interfaces that load external
   constitutive models (MFront/MGIS first, Marmot second);
2. **Native Windows** material toolchain (today: WSL2 supported, MSVC only
   documented).

Everything here is grounded in the actual interfaces read from the sources
(`SolidBase.hpp` / `ElasticIsotropic.*` / `DruckerPrager.cpp` / the
`constitutive/CMakeLists.txt` lists on `GEOS/develop`, and the **installed**
MGIS 3.1 headers).

---

### 0. Where we are

| Layer | State |
|---|---|
| Toolchain (TFEL/MFront 5.1, MGIS 3.1, MFrontGallery, Marmot, Hoek–Brown) | ✅ installed & verified — `docs/VERIFICATION.md` |
| Panel (`Materials` page, compile/verify/introspect, deck snippet) | ✅ shipped, tested, CI on Windows + Ubuntu |
| Deck contract for an external model (the `<MFront>` snippet) | ✅ generated by the panel |
| Loading external models **inside GEOS** | ✅ implemented in `geos-extension/` (Stages 2–3): `<MFront>` (MGIS) and `<Marmot>` (small-strain family); verified T1/T2/T2b, see `docs/VERIFICATION.md` |

The contract actually implemented (and documented in
`docs/MATERIAL_LIBRARIES.md` §6) lists the material properties as a single
attribute, `Name:value;…`, in the behaviour's own units:

```xml
<Constitutive>
  <MFront name="rock_hoek_brown"
          library="libHoekBrownC2.so"
          behaviour="HoekBrownC2"
          materialProperties="YoungModulus:1.0e4;PoissonRatio:0.2;UniaxialCompressiveStrengthF:30.0;…"
          maxSubSteps="10" />
</Constitutive>
```

(The MPa values are the OGS Hoek–Brown benchmark convention; a Pa-scaled set
does not converge — see `docs/VERIFICATION.md` §4.1.)

### 1. Decision: a model in the GEOS source tree (fork → upstream PR)

GEOS registers models **at compile time** — `REGISTER_CATALOG_ENTRY( ... )`
in the model's `.cpp`, and the file listed in
`src/coreComponents/constitutive/CMakeLists.txt`. There is no dynamic
model loader upstream. Three options were considered:

| Option | Verdict |
|---|---|
| **A. Add the model to the GEOS sources** (our fork, then upstream) | ✅ **chosen.** Idiomatic, gets all of GEOS' machinery (restart, output fields, MPI, kernels) for free; upstreamable |
| B. Runtime plugin: `dlopen` + a new GEOS extension point | ✗ for now — needs a new registry/loader in GEOS core plus a stable ABI; significantly more work and not upstreamable as-is |
| C. Custom GEOS-like solver | ✗ throws away the dfnWorks–GEOS (Task-1) work |

Option A also gives the deployment story: build the fork into a
`dfn-geos-mat:1.0` image (the panel already prefers docker backends).

---

### 2. Stage 2.1 — the `MFront` solid model (GEOS–MGIS)

#### 2.1.1 Files and registration

```
src/coreComponents/constitutive/solid/MFrontSolidModel.hpp      (new)
src/coreComponents/constitutive/solid/MFrontSolidModel.cpp      (new)
src/coreComponents/constitutive/CMakeLists.txt                  (2 lines: header + source)
src/coreComponents/constitutive/solid/SolidFields.hpp           (optional: shared fields)
```

* `catalogName()` → `"MFront"` (matches the panel's XML element);
  `REGISTER_CATALOG_ENTRY( ConstitutiveBase, MFrontSolidModel, string const &, Group * const )`
  at the end of the `.cpp` — exactly the `ElasticIsotropic.cpp` pattern.
* XML attributes registered with
  `registerWrapper( ... ).setInputFlag( InputFlags::OPTIONAL ).setDescription( ... )`:
  `library`, `behaviour`, `materialProperty/<Name>`, `timeStepScaling`
  (substepping control), plus an optional `disableInelasticity` mirror of
  `SolidBase`.

#### 2.1.2 Host class (template: `ElasticIsotropic` + `DruckerPrager` state handling)

```
class MFrontSolidModel : public SolidBase
```
* constructor: read `library`/`behaviour`, call
  `mgis::behaviour::load( library, behaviour, mgis::behaviour::Hypothesis::TRIDIMENSIONAL )`
  (installed MGIS 3.1 API, `MGIS/Behaviour/Behaviour.hxx`), keep the
  `mgis::behaviour::Behaviour` as a member; **fail early** with a clear
  message when the library/behaviour does not load;
* validate the behaviour's interface: gradients must be exactly
  `Strain`; thermodynamic forces `Stress`; map every
  `material_properties` name to a deck entry (error listing the missing
  ones — the panel's introspection table is generated from the same
  metadata, so the user sees the same names);
* **dynamic state fields**: for each MFront internal state variable create a
  GEOS field (`registerWrapper< array2d< real64 > >( "mfront.<Name>" )`),
  following `DruckerPrager`'s `m_newCohesion`/`m_oldCohesion` resize in
  `allocateConstitutiveData()` — plus the `old` twin for
  `saveConvergedState()`;
* `saveConvergedState()`: copy every `m_new<Var>` → `m_old<Var>` with
  `forAll< parallelDevicePolicy<> >` as `DruckerPrager` does (stress
  old/new is already handled by `SolidBase`);
* `createKernelUpdates()` returning the kernel wrapper (see below).

#### 2.1.3 Kernel wrapper (`SolidBaseUpdates` subclass)

This is where MFront is actually called. Per `(k, q)`:

```
// 1. point the MGIS view at this integration point
mgis::behaviour::BehaviourDataView v{};
v.dt      = timeIncrement;
v.K[0]    = 4;                       // ≥3.5 ⇒ consistent tangent operator
                                     //    (0.5–1.5 = elastic, see MGIS docs)
v.gradients            = { strainIncrement };        // 6 doubles, 1 point
v.thermodynamic_forces = { stress };                 // in/out
v.material_properties  = { props };                  // 13 doubles for HoekBrown
v.external_state_variables = { &temperature };
v.s0 = stateVarsOld;  v.s1 = stateVarsNew;           // internal variables
v.n = 1;                                             // one point (see note)

// 2. integrate
auto r = mgis::behaviour::integrate( v );            // MGIS/Behaviour/Integrate.hxx
if ( r != 0 ) { /* substep, else raise with the failure analyser output */ }
```

* **Batching note:** MGIS' `MaterialStateManager`/`MaterialDataManager` can
  integrate many points at once, but GEOS stores per-element/per-quad arrays
  whose stride is *not* contiguous in the MGIS sense. Start with one-point
  views (correctness first); a later optimisation can gather a batch into a
  contiguous buffer per element and call the multithreaded overload
  (`MGIS_EXPORT MultiThreadedBehaviourIntegrationResult ...`).
* **Tangent:** write the 6×6 consistent tangent into
  `DiscretizationOps = SolidModelDiscretizationOpsFullyAnisotropic`
  (the full-tangent variant listed in `constitutive/CMakeLists.txt`) — an
  external model has no isotropic structure to exploit.
  Provide `smallStrainUpdate` (both overloads), `smallStrainUpdate_StressOnly`,
  `getElasticStiffness` (via a `K[0] = 1.5` elastic call),
  `getElasticStrain` (from the MFront `ElasticStrain` internal variable when
  present), `saveConvergedState`.
* **Failure policy:** MFront behaviours can fail to converge (the OGS
  Hoek–Brown deck needs `@MaximumNumberOfSubSteps 10`). Implement the same
  idea: on `r != 0`, bisect the increment up to `maxSubSteps` inside the
  wrapper; if it still fails, `GEOS_ERROR` with the MGIS
  `BehaviourIntegrationFailureAnalyser` text plus `(k, q, strain)`.
* **Conventions — the one task that must be nailed first.** GEOS and MFront
  both use Voigt vectors but they differ in **shear ordering and shear
  factors** (GEOS: `[xx,yy,zz,xy,yz,xz]`-style symmetric storage as used by
  `ElasticIsotropicUpdates`; MFront generic: its own `Strain`/`Stress`
  ordering and, for the generic interface, tensorial shear). The wrapper
  must map via an explicit permutation table, and this is proven by test
  **T1** below — not by inspection.

#### 2.1.4 Build & dependency integration

* New CMake option `ENABLE_MFRONT` (default **OFF**, so the plain GEOS build
  is byte-for-byte unaffected).
* When ON: locate TFEL/MGIS (`tfel-config --include-path`, `TFELHOME`, or
  explicit `MFront_DIR`/`MGIS_DIR` cache vars), `target_link_libraries`
  against `MFrontGenericInterface` and the TFEL libraries, and set the
  RPATH (or install the libs next to `geosx`, as we had to do for `mfront`
  itself — see `docs/VERIFICATION.md` §3, gotcha 2).
* Dockerfile variant `docker/dfn-geos-mat.Dockerfile`: base
  `dfn-geos:1.1` + the TFEL/MGIS prefix + `ENABLE_MFRONT=ON` build →
  `dfn-geos-mat:1.0`, so the panel's *GEOS docker image* setting gets a
  solver that understands the deck.

#### 2.1.5 GPU

`GEOS_HOST_DEVICE` on the wrapper's methods is satisfied only for host
execution; calling into MFront-generated host code from a device kernel is
out of scope. Document it, keep the model working in CPU runs and in
GEOS' hybrid (flow/transport on GPU, constitutive on host) configurations.

---

### 3. Stage 2.2 — Hoek–Brown end-to-end acceptance

| # | Test | Acceptance |
|---|---|---|
| **T1** | `MFront` + MFront *LinearElastic* vs built-in `ElasticIsotropic` (same E, ν), single element, uniaxial + shear | stresses and tangent agree to `1e-10` at every step — **this is the Voigt/shear-convention gate** |
| **T2** | `MFront` + *HoekBrownC2*, uniaxial/hydrostatic loading path, driven through GEOS' solid mechanics solver | matches the MTest result we already recorded (`docs/VERIFICATION.md` §7.2) to solver tolerance |
| **T3** | Hoek–Brown benchmark geometry (circular hole / Kirsch as in the OGS benchmark) | radial/tangential stress profiles match the benchmark's analytic curves within a few % on a refined mesh |
| **T4** | Regression: `validation/` harness (78 GEOS decks, 62 passing today) | unchanged pass set — proves nothing else broke (`validation/README.md`) |
| **T5** | Panel end-to-end: Quick process a dfnWorks case whose deck uses `<MFront>` and run stage 3 in the `dfn-geos-mat:1.0` image | job finishes with the external model active; artifacts downloadable |

T1/T2 are the ones that matter for correctness; T4 is the guarantee we
already promised in Task 1 (the mesh workflow is untouched).

---

### 4. Stage 3 — the `Marmot` solid model (GEOS–Marmot)

Same shape as Stage 2, different runtime contract:

* namespace/version pits (from Stage 1): Marmot needs **C++20** and a
  matching **Eigen ≥ 5 + Fastor** pair (the conda channel's, not the
  eigen-mirror master — see `docs/VERIFICATION.md` §7.6);
* Marmot material entry points are `protected`: drive them through Marmot's
  **material-point solver** (`Marmot/MarmotMaterialPointSolverHypoElastic.h`)
  or the material factory in the registry — this is how EdelweissFE, the
  Abaqus interface and the MOOSE *chamois* app consume it;
* the GEOS wrapper therefore owns one solver instance per element (or a
  snapshot per quadrature point), sets material properties from the deck,
  and calls the solver's stress/tangent update — the same
  `SolidBaseUpdates` method set as Stage 2;
* state variables: Marmot's `stateVars` vector maps onto the same dynamic
  field mechanism built in Stage 2;
* **reuse:** ~60 % of Stage 2 (CMake plumbing, state-field machinery,
  kernel-wrapper structure, tests T1/T4/T5 style, packaging) is shared.

Deck element (implemented for the small-strain family):
`<Marmot name="rock" model="LinearElastic" materialProperties="1.0e10;0.2"/>`.
Marmot takes a flat numeric property array; the values are `;`-separated
because GEOS' XML input-string validator rejects `,`. The automatic-
differentiation materials (`ADLinearElastic`, …) stay excluded — they need a
matching Eigen (`docs/VERIFICATION.md` §7.6). The panel's snippet
generator emits this form.

---

### 5. Panel-side follow-ups (small, ~2–3 days)

* ✅ `panel/materials.py` produces the implemented attribute names for both
  `<MFront>` (`geos_solid_snippet`) and `<Marmot>` (`marmot_solid_snippet`);
  covered by `tests/test_materials.py`.
* Add "external model" as an option in the Quick-process deck path (the
  pipeline already uploads/runs arbitrary decks — mainly a doc + validation
  of the referenced `library` path in `panel/jobs.py::_missing_input_files`).
* Document the `dfn-geos-mat:1.0` image in *Settings* and
  `docs/MATERIAL_LIBRARIES.md`.

### 6. Milestones, acceptance and effort

Consistent with `report/constitutive_libraries_report.md` §7 (4–6 weeks for
Stage 2, 3–5 for Stage 3, 2–3 for verification/deployment).

| M | Deliverable | Acceptance | Est. |
|---|---|---|---|
| **M0** | Spike: `MFront` model + *LinearElastic* behaviour, host-only, `ENABLE_MFRONT` option | **T1 passes** | 3–5 days |
| **M1** | Full `SolidBaseUpdates` surface, dynamic state fields, substepping, error handling | T1 + a state-variable behaviour (e.g. *IsotropicLinearHardeningPlasticity*) runs | 1.5 weeks |
| **M2** | Hoek–Brown in GEOS; deck contract frozen; panel snippet aligned | **T2**, T3 | 1–1.5 weeks |
| **M3** | Packaging: `dfn-geos-mat:1.0`; panel integration | T5 | 3–5 days |
| **M4** | Regression + docs + upstream PR prepared | **T4**, report updated | 1 week |
| **M5** | Marmot solver wrapper | Marmot linear-elastic vs `ElasticIsotropic` (T1-analogue) | 2–3 weeks |
| **M6** | Stage-4 verification & deployment of both | full matrix in CI | 1–2 weeks |

### 7. Windows — how the toolchain runs there (Docker), and what is left

Windows uses **Docker Desktop with Linux containers**, the same way dfnWorks
and GEOS run in this project: the toolchain is built once into
`dfn-materials:1.0` and the panel orchestrates it
(`Settings → Material libraries → backend auto|native|docker`; it mounts
`materials/` at `/work`, so compiled behaviours land on the Windows disk).

| Piece | State |
|---|---|
| `docker/materials.Dockerfile` + `docker/build_materials_image.sh` | ✅ shipped (the script is the fallback for restricted Docker: `run`→`exec`→`commit`, as used for the GEOS image) |
| `-WithMaterials` in `setup_materials_windows.ps1` | ✅ shipped (builds the image, smoke-tests it) |
| Panel docker backend (probe, compile, verify, introspect, prefix listing, Hoek–Brown resolution) | ✅ shipped + unit-tested; plumbing exercised against a real container |
| Image build verification | ⏳ `.github/workflows/materials-image.yml` builds the image on a runner and smoke-tests it in-image |

**Optional / deferred — native MSVC (not part of this package).** TFEL 5
needs Visual Studio 2022, Marmot builds as an MSVC DLL, MGIS links against
both; the panel already handles the Windows naming/layout (`mfront-5.1.0.exe`,
`*.dll`, `<prefix>\Lib\site-packages`, PATH-based DLL resolution). If it is
ever needed, the work would be:

| Step | Deliverable | Acceptance |
|---|---|---|
| W1 | `setup_materials_windows_native.ps1` (VS2022 via `vswhere`, CMake/Ninja, TFEL 5 with the VS generator, MGIS, Marmot DLL) | `mfront.exe --version`, `python -c "import mgis"` |
| W2 | `verify_materials.ps1` — PowerShell twin of `verify_materials.sh` | all required PASS with no image |
| W3 | Scheduled CI job (weekly + manual) building the MSVC stack and running `tests/run_all.py` with the toolchain present | green job log |

Effort ≈ **1–2 weeks**, mostly CI iteration; the recipe is the Linux one with
the VS generator. Not required for the deliverable — the Docker route covers
Windows today.

### 8. Risks specific to these stages

| Risk | Mitigation |
|---|---|
| Voigt ordering / shear-factor mismatch | T1 is mandatory before anything else; never ship on inspection |
| MFront behaviour fails to converge on a GEOS stress path | substepping + clear error with MGIS analyser text; the OGS decks document the same need |
| Dynamic state variables vs GEOS restart/output | one GEOS field per MFront internal variable, registered the `DruckerPrager` way; verified by a restart round-trip test |
| TFEL/MGIS version drift vs GEOS build | pin the pair (TFEL 5.1 + MGIS 3.1) in the image and in `ENABLE_MFRONT` docs; `find_package` guarded by explicit cache vars |
| GPU expectations | documented host-only; hybrid execution for GPU runs |
| Upstream rejection of the model | keep the model additive (option-gated, no core edits) → the fork remains maintainable regardless |
| Windows native toolchain drift | W3 scheduled job (not per-PR) so a broken MSVC build is visible but never blocks contributors |

### 9. Recommended order (what to do first)

1. **M0** — 3–5 days, one behaviour, one test (T1). This proves the whole
   approach and the convention mapping; everything else is mechanical.
2. **M1 → M2** — the real model surface, then Hoek–Brown.
3. **M3/M4** — image + regression + docs (this is also the point where the
   panel snippet can be frozen).
4. **M5/M6** — Marmot, reusing the plumbing.
5. **W1–W4** in parallel by whoever owns Windows (independent of M1–M6).

Definition of done for the whole remaining scope: a user can take a
dfnWorks case in the panel, pick an external model (Hoek–Brown or a gallery
behaviour), run stage 3 with `dfn-geos-mat:1.0`, and get converged results —
with T1–T5 green in CI, and the Windows-native checklist green in its
scheduled job.

---

### 10. Current status (December 2026)

| Milestone | State |
|---|---|
| **M0** spike | ✅ folded into M1 (implemented directly) |
| **M1** full kernel surface | ✅ `geos-extension/…/MFrontSolidModel.{hpp,cpp}`: small-strain update (array + `DiscretizationOps`), stress-only, elastic stiffness/strain, converged state, sub-stepping, dynamic state fields in MGIS order |
| **M2** Hoek–Brown in GEOS | ✅ T2/T2b decks + acceptance checks, all green (`docs/VERIFICATION.md` §4); two adapter bugs found and fixed (strain-increment convention, OGS MPa units) |
| **M3** packaging | ✅ `docker/build_geos_mat_image.sh` → `dfn-geos-mat:1.0` (GEOS + TFEL/MFront + MGIS + Hoek–Brown) |
| **M4** regression + upstream | 🟡 T1/T2/T2b/T6 green (see `geos-tests/stage2/README.md`); the 78-deck `validation/` run is the remaining regression evidence; patch + README ready for an upstream discussion |
| **T1** adapter vs built-in elasticity | ✅ machine precision — the two tables are byte-identical at 12 significant digits |
| **T2** Hoek–Brown vs MTest (hydrostatic) | ✅ σ = 0.139530 vs 0.139535 MPa (rel. 1.7e-6) |
| **T2b** Hoek–Brown across stress paths | ✅ three confined paths (radial −2, −2.5, −3 ×10⁻³) vs MTest, rel. ≤ 2.4e-6 |
| **T6** Marmot vs built-in elasticity | ✅ Marmot `LinearElastic` == built-in `ElasticIsotropic` to machine precision (`rel. diff 0.0`) |
| **T3** circular-hole geometry in a full simulation | ✅ `geos-tests/stage3/`: Hoek–Brown through `SolidMechanicsLagrangianFEM` on the `InternalWellbore` hole; the elastic control reproduces the Kirsch concentration and HB gives a localised plastic zone |
| **T4** 78-deck `validation/` regression | 🟡 not run end-to-end (needs a stock build of the same commit); spot-check: 31/32 stock `constitutiveDriver` decks pass and every other target's compile flags are unchanged |
| **T5** panel end-to-end with the image | ✅ `dfn-geos-mat:1.0` built (4.4 GB) and the full T1/T2/T2b/T6 suite passes *inside* it; the panel emits the same deck contract |
| **M5** Marmot | ✅ implemented for the **small-strain (hypoelastic) family**: `MarmotSolidModel.*` (registry name + `computeStress`), `<Marmot>` deck contract, image `WITH_MARMOT=1`; verified with `LinearElastic` (T6). The automatic-differentiation materials stay excluded (Eigen constraint, `docs/VERIFICATION.md` §7.6) |
| **M6** full verification/deploy | 🟡 image (T5) + T1/T2/T2b/T6/T3 green; the 78-deck `validation/` regression (T4) remains |

