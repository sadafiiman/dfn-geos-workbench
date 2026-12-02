# External constitutive material libraries — MFront/MGIS · Marmot

Task-2 extension of the dfn–GEOS Workbench: connect **external constitutive
material libraries** to the existing dfnWorks→GEOS workflow, starting with
**MFront/TFEL** (through **MGIS**) and **Marmot**, and independently
compiling the **Hoek–Brown** model developed for OpenGeoSys.

* **New here? Start with the beginner tutorial:**
  `docs/TUTORIAL_MATERIALS.md` (copy-paste install, click-by-click panel
  walkthrough, a 12-line model to write yourself).
* Feasibility study (dependencies, licensing, effort): 
  `report/constitutive_libraries_report.md`
* One-command install: `bash setup_materials_ubuntu.sh` (Ubuntu / WSL2)
* **Step-by-step install & verification record** (every command, with the
  real outputs of a completed Stage-1 run): `docs/STAGE1_VERIFICATION.md`
* Panel support: the **Materials** page of the web panel

---

## 1. What ships in this version (Stage 1)

| Capability | Status |
|---|---|
| Detect the toolchain (mfront, mtest, MGIS python bindings, Marmot) | ✅ panel *Materials* page + `panel/materials.py` |
| Install TFEL/MFront + MGIS + MFrontGallery from source (version-pinned pair) | ✅ `setup_materials_ubuntu.sh` (Windows: `setup_materials_windows.ps1` via WSL2) |
| Compile any `.mfront` behaviour into a shared library (generic interface) | ✅ panel *Materials → Compile* |
| Fetch + compile the OpenGeoSys **Hoek–Brown** model standalone (no OGS install) | ✅ panel *Materials → Hoek–Brown* |
| Verify a behaviour with **MTest** (OGS hydrostatic benchmark load) | ✅ panel *Materials → Verify* |
| Introspect a compiled library through MGIS (gradients, properties, state variables) | ✅ when MGIS python bindings are installed |
| Generate the GEOS `<Constitutive>` section binding a behaviour | ✅ snippet generator (see §6 caveat) |
| **GEOS itself loading MFront/Marmot models** | ⏳ Stage 2/3 — planned in `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` (files, MGIS mapping, deck contract, milestones, acceptance tests) |

The existing dfnWorks→GEOS pipeline is **unchanged**; the material stack is
additive and every piece is optional.

## 2. The packages

| Package | What it provides | License | Source |
|---|---|---|---|
| TFEL / MFront | The MFront code generator (behaviour DSL → C++ shared library) | GPL-2.0+ (tool); TFEL libraries GPL with linking exception / CeCILL-A | github.com/thelfer/tfel |
| MGIS | The interface solvers use to *load and integrate* MFront behaviours (`mgis::behaviour::load/integrate`, C/C++/Python/Fortran bindings) | LGPL-3.0 or CeCILL-C | github.com/thelfer/MFrontGenericInterfaceSupport |
| MFrontGallery | A collection of ready-made MFront behaviours | per package | github.com/thelfer/MFrontGallery |
| Marmot | Independent C++ material library (plasticity, damage, micropolar, …) with generic material-point interface | LGPL-2.1-or-later | github.com/MAteRialMOdelingToolbox/Marmot |
| GEOS | The simulator being extended | LGPL-2.1 | github.com/GEOS-DEV/GEOS |

Licence conclusion (details in the report §4): LGPL (MGIS, Marmot, GEOS) and
the GPL-with-linking-exception TFEL libraries are compatible with dynamic
linking; the behaviour libraries themselves are licensed by their author
(the OGS Hoek–Brown source is BSD-3-Clause). **No licence blocks the
integration.**

## 3. Version compatibility (install only matched pairs!)

MGIS and TFEL releases are strictly paired (MGIS README):

| TFEL | MGIS |
|---|---|
| 5.2 | 3.2 |
| **5.1** | **3.1** ← what the setup script installs (`TFEL-5.1.0` + `MGIS-3.1`) |
| 5.0 | 3.0 |
| 4.2 | 2.2 |
| 4.1 | 2.1 |

The panel shows the expected MGIS version next to the detected one and warns
on mismatches.

## 4. Installation — Ubuntu (or WSL2)

```bash
cd dfn-geos-workbench
bash setup_materials_ubuntu.sh                 # TFEL + MGIS + Hoek-Brown
bash setup_materials_ubuntu.sh --with-marmot   # + Marmot (source build)
bash setup_materials_ubuntu.sh --help          # prefix/workdir/jobs options
```

What the script does:

1. checks `cmake ≥ 3.20`, `g++` (C++20 — TFEL 5.x needs gcc ≥ 11), `git`,
   `python3`, and (with `--apt`) installs `python3-numpy python3-pybind11
   pybind11-dev` via sudo;
2. clones and builds **TFEL-5.1.0** → install prefix with the **canonical
   (unversioned) layout** (`mfront`, `include/`, `share/tfel/cmake`) —
   deliberately *without* `TFEL_APPEND_VERSION`, because MGIS and
   MFrontGallery locate TFEL through those unversioned names/directories
   (see `docs/STAGE1_VERIFICATION.md` §3, gotcha 1);
3. clones and builds **MGIS 3.1** with python bindings (pybind11 + numpy);
4. clones and builds **MFrontGallery** for the *generic* interface
   (`-Denable-generic-behaviours=ON`) — the ready-made behaviour
   collection; skip with `--skip-gallery`;
5. downloads `HoekBrownC2.mfront` from the OpenGeoSys repository
   (BSD-3-Clause), compiles it with
   `mfront --obuild --interface=generic`, and verifies it with **MTest**
   using the OGS benchmark material set;
6. (optional, `--with-marmot`) builds Marmot (Eigen ≥ 5 + Fastor); the
   script caps it at `--marmot-jobs 2` because its templates OOM-kill the
   compiler on 8 GB machines. **Verified outcome:** it builds, installs and
   passes **107 of its 109** self-tests with Eigen 5.0.1-dev + Fastor 0.6.4;
   the two AD-tolerance tests want the conda channel's Eigen/Fastor pair.
   Details: `docs/STAGE1_VERIFICATION.md` §7.6. The
   conda route is usually easier:
   ```
   conda create -n marmot -c https://repo.prefix.dev/matthiasneuner/edelweiss -c conda-forge marmot
   ```

Manual equivalent (the same steps by hand):

```bash
sudo apt install cmake g++ gfortran python3 python3-numpy pybind11-dev
git clone --depth 1 --branch TFEL-5.1.0  https://github.com/thelfer/tfel.git
cmake -S tfel -B tfel-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=~/.local -DTFEL_APPEND_VERSION=OFF
cmake --build tfel-build -j$(nproc) && cmake --install tfel-build
. ~/.local/share/tfel/env/env.sh          # PATH/LD_LIBRARY_PATH/PYTHONPATH
# TFEL libraries have no RPATH, so LD_LIBRARY_PATH must contain the prefix:
export LD_LIBRARY_PATH=~/.local/lib:$LD_LIBRARY_PATH

git clone --depth 1 --branch MFrontGenericInterfaceSupport-3.1 \
      https://github.com/thelfer/MFrontGenericInterfaceSupport.git mgis
cmake -S mgis -B mgis-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=~/.local -Denable-python-bindings=ON
cmake --build mgis-build -j$(nproc) && cmake --install mgis-build

python3 -c 'import mgis; print("MGIS OK")'

# MFrontGallery (generic behaviours)
git clone --depth 1 https://github.com/thelfer/MFrontGallery.git
cmake -S MFrontGallery -B gallery-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=~/.local \
      -Denable-generic-behaviours=ON -Denable-website=OFF
cmake --build gallery-build -j$(nproc) && cmake --install gallery-build
```

On CMake 4 add `-DCMAKE_POLICY_VERSION_MINIMUM=3.5` to every configure
step (harmless on CMake 3). The automated script always sets it.

Afterwards open the panel → **Materials**: the toolchain table shows MFront
with its version and the MGIS bindings.

## 5. Installation — Windows

**Recommended — WSL2** (same route as GEOS in `docs/INSTALL_windows.md`):

```powershell
wsl --install -d Ubuntu        # once, if WSL2 is not installed yet
powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1
```

The wrapper translates the repo path with `wslpath` and runs
`setup_materials_ubuntu.sh` inside the distro. Run the panel inside the same
distro so the freshly built `mfront`/`mtest` are on the panel's PATH:

```powershell
wsl -d Ubuntu -- bash -lc 'cd <repo> && python3 run_panel.py --port 8765'
```

**Native MSVC** is possible and documented upstream — TFEL 5 requires
**Visual Studio 2022** (C++20), Marmot builds as an MSVC DLL, MGIS builds
against them:

1. TFEL/MFront with the VS generator:
   <https://thelfer.github.io/tfel/web/install-windows-VisualStudio.html>
2. Marmot on Windows: <https://materialmodelingtoolbox.github.io/Marmot/>
   (installation page, "Building on Windows")
3. MGIS: same CMake options as Ubuntu, MSVC generator, then point the panel
   Settings (*MFront executable*) at the built `mfront.exe`.

Keep the panel's *GEOS* configuration as documented in
`docs/INSTALL_windows.md` — the material stack does not change it.

**What is verified where** (so you know what to expect):

| Piece | Windows status |
|---|---|
| The panel's material code (detection, compilation, MGIS introspection, deck/MTest generation) | **CI-tested on `windows-latest`** — `.github/workflows/tests.yml` runs `tests/run_all.py` on Windows *and* Ubuntu |
| Windows naming/layout handling in `panel/materials.py` | unit-tested: `mfront-5.1.0.exe`, `*.dll` behaviour libraries, `Marmot*.dll`, `<prefix>\Lib\site-packages`, PATH-based DLL resolution |
| Installing TFEL/MGIS/Gallery/Marmot + compiling behaviours | **WSL2 route** (`setup_materials_windows.ps1`) — same Linux commands as Ubuntu, run inside the distro |
| Native MSVC TFEL/MGIS/Marmot builds | documented, not automated: TFEL's VS2022 guide, Marmot's MSVC DLL build, then point *Settings → MFront executable* at `mfront.exe`. Completion plan (script + `verify_materials.ps1` + a scheduled CI job): `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §7 |
| MTest / mfront execution | works wherever the tools are installed — on Windows they come from the WSL or native install and the panel resolves DLLs through `PATH` |

The panel itself runs natively on Windows too; only the *toolchain* is
recommended inside WSL2 (as with GEOS).

## 6. Using the panel — the *Materials* page

![nav] Open **Materials** in the top navigation.

1. **Toolchain** — one row per component (TFEL/MFront, MTest, MGIS python
   bindings, Marmot) with versions and install hints. Paths can be pinned in
   *Settings* (`mfront_exe`, `mgis_python`, `marmot_dir`); blank = autodetect.
2. **Hoek–Brown** — *⬇ Fetch* downloads `HoekBrownC2.mfront`
   (BSD-3-Clause, OpenGeoSys) into `materials/hoek_brown/`; *⚙ Compile*
   builds `libHoekBrownC2.so`; *▶ Verify with MTest* runs a uniaxial-load
   deck with the OGS benchmark material set — the same test OGS runs in
   their benchmark notebook, executed without installing OpenGeoSys.
3. **Compile your own behaviour** — upload or paste any `.mfront` source;
   the panel validates it, compiles through the **generic** interface and
   shows the produced library, the compiler log, and (with MGIS installed)
   the behaviour's interface: gradients, material properties, external and
   internal state variables.
4. **Behaviours in the install prefix** — lists every behaviour library
   built into the TFEL/MGIS prefix (that is where the **MFrontGallery**
   collection lands). *inspect* on a row loads it through MGIS and shows
   its interface (gradients, material properties, state variables) — the
   quickest way to check what a gallery behaviour expects.
5. **GEOS deck section** — generates the `<Constitutive>` entry binding a
   compiled behaviour into a GEOS deck:

   ```xml
   <MFront name="rock_hoek_brown"
     library="materials/compiled/HoekBrownC2/libHoekBrownC2.so"
     behaviour="HoekBrownC2">
     <MaterialProperties> ... </MaterialProperties>
   </MFront>
   ```

   > **Caveat (honest scope):** this section is for a GEOS build that
   > provides the external-material solid model — the Stage-2 GEOS–MGIS
   > interface (report §5). A stock GEOS build rejects the `<MFront>` block.
   > Until then, use the generated **MTest deck** to verify behaviours, and
   > the snippet as the reference contract for the Stage-2 implementation.

Everything the page produces lives under the panel home:

```
materials/
├── hoek_brown/                # source (BSD-3-Clause) + lib + verify deck
│   ├── HoekBrownC2.mfront
│   ├── libHoekBrownC2.so
│   └── verify_hydrostatic.mtest    # OGS benchmark verification deck (+ .log)
├── compiled/<Behaviour>/      # one directory per compiled behaviour
└── sources/                   # uploaded/pasted .mfront sources
```

## 7. The Hoek–Brown model in detail

Implementation of the 2002-generalised Hoek–Brown criterion with a C²
continuous smoothing of the apex/corner singularities and a non-associated
flow rule — developed with MFront for OpenGeoSys (Ghasabeh, Naumov, Nagel;
benchmark: *Implementation of Hoek-Brown Failure Criterion in MFront*).

| Property (deck name) | Meaning | Benchmark value (MPa units) |
|---|---|---|
| `YoungModulus` / `PoissonRatio` | elasticity | 10000 / 0.2 |
| `UniaxialCompressiveStrengthF` | σ_ci (failure) | 30 |
| `CurveFittingParameterF` | m_b | 4.3 |
| `ExponentF` | a | 0.502 |
| `EstimatedParameterF` | s | 0.02 |
| `TransitionAngle` | Lode-angle smoothing threshold | 28 |
| `InitialJ2` / `J2TOL` | apex regularisation | 1e-8 / 1e-6 |
| `…G` variants | plastic potential (dilation) | 30 / 0.05 / 0.5 / 1.0 |

The GSI relations (m_b, s, a from GSI/D) are documented in the OGS benchmark
page; the panel stores the benchmark's parameter set as defaults for the
verification deck.

Expected MTest verification (`materials/hoek_brown/verify_hydrostatic.mtest`
— a reproduction of OGS' `HoekBrown_hydrostatic.mtest`): all three normal
strains ramp to 5e-3 over 100 steps with the benchmark material set, and
the run ends

```
-number of period:     100
-number of iterations: 300
-number of sub-steps:  0
Result of test 'unit behaviour test' of group 'MTest' : SUCCESS
End of Test Suite                                     : SUCCESS
```

MTest exits 0 when the integration converges at every step — the Stage-1
acceptance test. This was executed and passed on the reference host
(`docs/STAGE1_VERIFICATION.md` §7.2). MTest's `@MaximumNumberOfSubSteps 10`
is required by this model; the deck sets it.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| *MFront not found* in Settings/Materials | Not installed, or installed outside the panel's PATH. `source <prefix>/share/tfel/env/env.sh` before starting the panel, or set `mfront_exe` in Settings (autodetection already scans `~/.local/bin` and `/usr/local/bin`). |
| `mfront: error while loading shared libraries: libTFELMFront-….so` | `LD_LIBRARY_PATH` lacks `<prefix>/lib` — source the TFEL env script (above). The panel sets this for its own subprocesses automatically. |
| MGIS row says *not importable* | MGIS was built without python bindings, or against another python. Set *mgis_python* in Settings to the interpreter TFEL/MGIS were built with. |
| ⚠ *expected MGIS x.y for this TFEL version* | Mixed install (e.g. MGIS 2.2 with TFEL 5.1). Reinstall the matching pair (§3). |
| `mfront --obuild` fails with compiler errors | TFEL 5.x needs a C++20 compiler (gcc ≥ 11). Check `g++ --version`. |
| MTest fails immediately on the library | Path problem: use an absolute library path in the deck, and `LD_LIBRARY_PATH` must contain the TFEL/MGIS `lib` directories. |
| Hoek–Brown compilation errors | Only for very old TFEL versions — the model needs TFEL ≥ 4 behaviour bricks (`StandardElasticity`). Use the paired version from §3. |
| Marmot row empty | Install via conda (§4) or build from source; then set *marmot_dir* in Settings to the prefix containing `include/Marmot`. |

## 9. What Stage 2 / Stage 3 add (GEOS-side work)

The GEOS–MGIS interface is a GEOS source-tree extension, not a panel
feature: a new solid model in
`src/coreComponents/constitutive/solid` that calls
`mgis::behaviour::integrate` per integration point and maps GEOS state
(stress/strain, internal variables, temperature) onto the MFront contract.
Requirements, design options and the effort estimate are in
`report/constitutive_libraries_report.md` §5. The Marmot interface follows
the same pattern with Marmot's material-point API. The `<MFront>` snippet
generated by the panel is the data contract both interfaces are expected to
consume.

## 10. References

* TFEL/MFront: <https://thelfer.github.io/tfel/web/>
* MGIS: <https://thelfer.github.io/mgis/web/index.html> and the JOSS paper
  (doi:10.21105/joss.02003)
* MFrontGallery: <https://github.com/thelfer/MFrontGallery>
* Marmot: <https://materialmodelingtoolbox.github.io/Marmot/>
* Hoek–Brown benchmark (OpenGeoSys):
  <https://www.opengeosys.org/docs/benchmarks/small-deformations/hoekbrownyieldcriterion/>
* GEOS constitutive solid module:
  <https://github.com/GEOS-DEV/GEOS/tree/develop/src/coreComponents/constitutive/solid>
