# Stage 1 — step-by-step installation & verification record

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

## 1. Environment used for this record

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

## 2. One-command route (recommended)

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

## 3. Manual route, step by step

Run from the workbench root unless stated otherwise. `PREFIX=~/.local`,
`WORK=./external`.

### 3.1 Prerequisites

```bash
sudo apt-get update
sudo apt-get install -y cmake g++ gfortran python3 python3-numpy \
    python3-pybind11 pybind11-dev
g++ --version | head -1        # need C++20 → gcc >= 11
cmake --version | head -1      # need >= 3.20
```

### 3.2 TFEL / MFront 5.1.0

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

### Gotchas actually hit during the recorded run (all handled by the script)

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

### 3.3 MGIS 3.1 (python bindings)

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

# the bindings land in <prefix>/lib/python3.14/site-packages:
python3 -c 'import mgis; print("MGIS OK:", mgis.__file__)'
```

Version pairing is strict — MGIS 3.1 ↔ TFEL 5.1 (see
`docs/MATERIAL_LIBRARIES.md` §3). The panel checks this and warns on
mismatches. *The panel finds the bindings even when it runs in a
virtualenv: it adds `<prefix>/lib/pythonX.Y/site-packages` to PYTHONPATH
for its probes.*

### 3.4 MFrontGallery (generic interface)

```bash
git clone --depth 1 https://github.com/thelfer/MFrontGallery.git
cmake -S MFrontGallery -B gallery-build \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$HOME/.local" \
  -Denable-generic-behaviours=ON \
  -Denable-generic-material-properties=ON -Denable-website=OFF
cmake --build gallery-build --parallel 9 && cmake --install gallery-build
```

### 3.5 Hoek–Brown behaviour (no OpenGeoSys)

```bash
mkdir -p materials/hoek_brown && cd materials/hoek_brown
curl -fsSL -O \
  https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront
mfront --obuild --interface=generic HoekBrownC2.mfront     # → src/libBehaviour.so
cp src/libBehaviour.so libHoekBrownC2.so                  # stable name (MFront default)
```

`--obuild` names the library `libBehaviour.so` (MFront's default, since the
OGS source declares no `@Library`); the copy keeps a behaviour-named file.

### 3.6 Verify Hoek–Brown with MTest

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

### 3.7 Marmot (optional)

```bash
# Eigen >= 5 and Fastor 0.6.4 (headers), then Marmot itself:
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

## 4. Verification checklist (each component, standalone)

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

## 5. Panel acceptance test (end-to-end, through the web app)

With the toolchain installed and the panel running:

```bash
# 1. the JSON toolchain snapshot
curl -s http://localhost:8765/api/materials/env
# 2. compile a behaviour through the panel (fetch → compile → verify)
curl -s -X POST http://localhost:8765/materials/fetch-hoekbrown -o /dev/null -w '%{http_code}\n'
curl -s -X POST http://localhost:8765/materials/compile \
     -d 'preset=hoek_brown' | grep -oE 'badge-done|badge-failed'
curl -s -X POST http://localhost:8765/materials/verify \
     -d 'preset=hoek_brown' | grep -oE 'badge-done|badge-failed'
```

Expected: `200`, then `badge-done` for the compilation and `badge-done` for
the MTest verification — the same result seen in the browser on the
*Materials* page.

## 6. Repeat / update

* Re-run the automated script any time; clones and build trees are reused.
* Rebuild only Hoek–Brown after a model change:
  `cd materials/hoek_brown && mfront --obuild --interface=generic HoekBrownC2.mfront`
* Panel-side regression tests: `python3 tests/test_materials.py`.

## 7. Verification record — actual results

Everything below was produced by a completed run on the environment of §1
(the recorded log is `external/setup_materials_core8.log`, the machine
summary `external/STAGE1_REPORT.txt`).

### 7.1 Toolchain summary (from `external/STAGE1_REPORT.txt`)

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

### 7.2 Hoek–Brown — compiled **without OpenGeoSys**, verified with MTest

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

### 7.3 MGIS — the behaviour loads and reports its interface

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

### 7.4 Panel acceptance test (through the web app)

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

### 7.5 Panel-side test suite (includes real-toolchain integration tests)

```
$ python3 tests/test_materials.py
Ran 38 tests … OK      # 3 of them exercise the real mfront/MGIS/MTest chain
                       # and are skipped automatically where absent
```

### 7.6 Marmot — built, installed, 107/109 self-tests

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
# the smoke project used for the checks above
cmake_minimum_required(VERSION 3.20)
project(marmot_consumer CXX)
set(CMAKE_CXX_STANDARD 20)                     # Marmot needs C++20
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Marmot REQUIRED)                  # finds ~/.local/lib/cmake/Marmot  ✅
target_link_libraries(consumer PRIVATE Marmot::Marmot)
```

## 7.7 Windows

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
| Native MSVC toolchain (TFEL 5 + VS2022, Marmot DLL, MGIS) | deliberately **out of scope** — `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §7 |

**Not verified here, and why:** the image could not be *built* on this
reference host — its Docker is nested and the storage driver rejects `dpkg`'s
cross-device renames (`Invalid cross-device link`), under `docker build`
*and* in a running container. That is a sandbox limitation (the same reason
the project's GEOS image was produced on another machine), so the image build
is covered by CI instead. Everything the panel itself does with Docker is
unit-tested and was exercised against a real container.

## 8. What Stage 1 does *not* include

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
`docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §4/§10. The panel's `<MFront>` deck
snippet matches the implemented contract.
