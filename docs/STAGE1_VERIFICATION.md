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
mfront --obuild --interface=generic HoekBrownC2.mfront     # → libHoekBrownC2.so
```

### 3.6 Verify Hoek–Brown with MTest

`materials/hoek_brown/verify_uniaxial.mtest` (the script writes it; the
panel generates the same deck):

```
@Behaviour<generic> '<abs path>/libHoekBrownC2.so' 'HoekBrownC2';
@MaterialProperty<constant> 'YoungModulus' 10000.;
   ... (OGS benchmark material set, stress in MPa) ...
@Real 'tmax' 1.;
@Real 'em' 5e-3;
@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};
@NonLinearConstraint<Stress> 'SXY'; ...
@Times{0., 'tmax' in 100};
```

```bash
mtest verify_uniaxial.mtest
```

Success criterion: the Newton integration converges at **every** one of the
100 time steps and MTest exits with status 0.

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
| 7 | Hoek–Brown verifies | `mtest verify_uniaxial.mtest` | exit 0, 100 converged steps |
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

<!-- RESULTS:BEGIN -->
_(filled in below from `external/STAGE1_REPORT.txt` and the acceptance test)_
<!-- RESULTS:END -->

## 8. What Stage 1 does *not* include

Loading the behaviours **inside GEOS** (Stages 2–3: GEOS–MGIS and
GEOS–Marmot solid models) is C++ work in the GEOS source tree — scoped,
estimated and staged in `report/constitutive_libraries_report.md` §4/§7.
The panel's `<MFront>` deck snippet is the data contract those stages
implement.
