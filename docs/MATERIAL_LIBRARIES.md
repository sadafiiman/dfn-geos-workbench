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
| Run the whole toolchain **as a container image** (the Windows route: Docker Desktop, like dfnWorks/GEOS) | ✅ `docker/materials.Dockerfile` + `docker/build_materials_image.sh`; panel backend `docker` (Settings → *Material libraries*) |
| Detect the toolchain (mfront, mtest, MGIS python bindings, Marmot) | ✅ panel *Materials* page + `panel/materials.py` |
| Install TFEL/MFront + MGIS + MFrontGallery from source (version-pinned pair) | ✅ `setup_materials_ubuntu.sh` (Windows: `setup_materials_windows.ps1` via WSL2) |
| Compile any `.mfront` behaviour into a shared library (generic interface) | ✅ panel *Materials → Compile* |
| Fetch + compile the OpenGeoSys **Hoek–Brown** model standalone (no OGS install) | ✅ panel *Materials → Hoek–Brown* |
| Verify a behaviour with **MTest** (OGS hydrostatic benchmark load) | ✅ panel *Materials → Verify* |
| Introspect a compiled library through MGIS (gradients, properties, state variables) | ✅ when MGIS python bindings are installed |
| Generate the GEOS `<Constitutive>` section binding a behaviour | ✅ snippet generator (see §6 caveat) |
| **GEOS itself loading MFront models** | ✅ Stage 2 — `geos-extension/` (patch: `MFront` solid model on MGIS) + `docker/build_geos_mat_image.sh` (`dfn-geos-mat:1.0`); verified by `geos-tests/stage2/` (T1/T2/T2b) |
| **GEOS loading Marmot models** | ✅ Stage 3 for the **small-strain (hypoelastic)** family: `<Marmot name= model= materialProperties="p1;p2"/>` in the same patch; image `WITH_MARMOT=1`; verified by T6 (`docs/STAGE2_VERIFICATION.md` §4). The automatic-differentiation materials stay excluded (Eigen constraint, `docs/STAGE1_VERIFICATION.md` §7.6) |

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
bash setup_materials_ubuntu.sh --docker        # build dfn-materials:1.0 instead
```

**Prefer a container on Ubuntu too?** `--docker` builds the same image
instead of touching the host (`docker build` under the hood; the fallback
for restricted Docker is `bash docker/build_materials_image.sh`). The
panel's *Material libraries backend* (`auto`) then uses the image and the
workflow is identical to Windows — see §5.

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

## 5. Installation — Windows (**Docker**, like dfnWorks and GEOS)

On Windows the toolchain runs in a container, exactly like `dfnWorks`
(`ees16/dfnworks:latest`) and GEOS (`dfn-geos:1.1`) already do — Docker
Desktop with **Linux containers**, no WSL distro and no C++ toolchain on the
host. The panel detects the image automatically and runs
compile / verify / introspect through it.

```powershell
# one command (from the project folder; builds dfn-materials:1.0 and smoke-tests it)
powershell -ExecutionPolicy Bypass -File .\setup_materials_windows.ps1 -WithMaterials
```

or by hand:

```powershell
docker build -f docker/materials.Dockerfile -t dfn-materials:1.0 .
docker run --rm dfn-materials:1.0 mfront --version     # → Version : 5.1.0
```

The image contains TFEL/MFront 5.1.0, MGIS 3.1 (python bindings),
MFrontGallery and the compiled Hoek–Brown behaviour. Build it with
`--build-arg WITH_MARMOT=1` to add Marmot (on Windows,
`setup_materials_windows.ps1 -WithMaterials -WithMarmot` passes it for you).

Marmot is the only opt-in part, so it is fine to leave it out. The panel does
look for Marmot under *either* prefix (the GEOS image ships it at `/opt/marmot`),
but **`dfn-geos-mat:1.0` is not a substitute for this image**: it builds TFEL and
MGIS with `-Denable-python-bindings=OFF` (GEOS needs only the C++ library), so
the Materials page loses the *MGIS (python bindings)* row — and with it the
*inspect* feature — as well as the MFrontGallery behaviour list. Use
`dfn-materials:1.0` for the Materials page and `dfn-geos-mat:1.0` for the GEOS
stages; each image is built for its role.

Then start the panel — **natively on Windows is fine**, it talks to the
image:

```powershell
python run_panel.py --port 8765      # → Materials page: Mode "docker image dfn-materials:1.0"
```

**Settings → Material libraries** has two relevant fields:
*backend* = `auto` (native tools first, else the image) / `native` /
`docker`, and *image* (blank = auto-detect `dfn-materials:1.0`).
`auto` is the right setting in practice: it uses the image on Windows and
either route on Ubuntu.

Workflow inside the panel: the panel mounts the project's `materials/`
folder at `/work` in the image, so *everything you compile stays on your
Windows disk* (sources, `compiled/<Behaviour>/`, verification decks) —
and the same files are visible to the container. That mount, the workdir
and the container paths are exercised by `tests/test_materials.py`.

**Alternative — WSL2** (if you prefer a shell-based install):
`powershell -ExecutionPolicy Bypass -File .\setup_materials_windows.ps1`
runs `setup_materials_ubuntu.sh` inside the distro and the panel (also in
WSL) picks the tools up natively.

**Native MSVC** builds (TFEL 5 needs Visual Studio 2022, Marmot builds as an
MSVC DLL) are possible but *not part of this package* — see
`docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §7 for the status and what it would
take.

Keep the panel's *GEOS* configuration as documented in
`docs/INSTALL_windows.md` — the material stack does not change it.

**What is verified where** (so you know what to expect):

| Piece | Status |
|---|---|
| The panel's material code (detection, compilation, MGIS introspection, deck/MTest generation) | **CI on `windows-latest` + `ubuntu-latest`** — `.github/workflows/tests.yml` runs `tests/run_all.py` on both |
| Docker command construction (mounts, workdir, `--user`, container-path translation) | unit-tested (`tests/test_materials.py`: `BackendResolutionTests`, `ContainerPathTests`, `DockerOperationTests`) |
| Docker *plumbing* against a real container | exercised: the panel's `docker_shell(...)` argv was run against a local image and read a file from the mounted `materials/` folder at `/work` |
| Building `dfn-materials:1.0` | `.github/workflows/materials-image.yml` builds the image on a GitHub runner and smoke-tests `mfront`/`mtest`/`mgis`/Hoek–Brown inside it |
| Native Windows naming/layout in the panel | unit-tested: `mfront-5.1.0.exe`, `*.dll` behaviours, `Marmot*.dll`, `<prefix>\Lib\site-packages`, PATH-based DLL resolution |
| Native MSVC toolchain | out of scope here — deferred (`GEOS_MATERIAL_INTERFACE_PLAN.md` §7) |

> **Sandbox note:** building the image needs a normal Docker. In a nested /
> restricted Docker (where `apt` cannot unpack because of overlayfs
> `Invalid cross-device link`), use the fallback builder, which performs the
> same install through a running container (`run` → `exec` → `commit`) — the
> technique this project already uses for its GEOS image:
> `bash docker/build_materials_image.sh` (Linux/WSL).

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
   compiled behaviour into a GEOS deck.  Two forms are produced: `<MFront>`
   for MFront/MGIS behaviours and `<Marmot>` for Marmot materials in the
   small-strain family:

   ```xml
   <MFront name="rock_hoek_brown"
     library="materials/compiled/HoekBrownC2/libHoekBrownC2.so"
     behaviour="HoekBrownC2"
     materialProperties="YoungModulus:1.0e4;PoissonRatio:0.2;UniaxialCompressiveStrengthF:30.0;…"
     maxSubSteps="10" />

   <Marmot name="rock"
     model="LinearElastic"
     materialProperties="1.0e10;0.2" />   <!-- flat numeric array, ";"-separated -->
   ```

   > GEOS' XML input-string validator rejects `,`, `{` and `}` in an attribute,
   > so both forms use `;` as the separator.

   > **Scope:** the snippet binds a behaviour into a GEOS build that provides
   > the external-material solid model — the `geos-extension/` patch
   > (`ENABLE_MFRONT` / `ENABLE_MARMOT`). A stock GEOS rejects the block.
   > The Hoek–Brown `<MFront>` block is verified inside GEOS in
   > `geos-tests/stage2/` (T1/T2/T2b, `docs/STAGE2_VERIFICATION.md`); the
   > generated **MTest deck** verifies the behaviour standalone.
   > Give the properties in the behaviour's units — the OGS Hoek–Brown
   > benchmark is MPa, not Pa (see §7).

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

> **Units (important for GEOS/MGIS).** This behaviour carries an *absolute*
> solver tolerance (`@Epsilon 1e-14`) and an absolute J2 regularisation
> (`InitialJ2`/`J2TOL`); neither is scale invariant. It converges while the
> stresses are O(1) — the OGS benchmark convention is **MPa** — and the OGS
> return mapping *fails* when the identical material set is supplied in Pa
> (`σ_ci = 30e6`, stresses ≈ 1e7): the Newton residual can never reach the
> `1e-14` tolerance. Give the properties in MPa exactly as in
> `verify_hydrostatic.mtest` and compare against the MTest reference
> `0.139535 MPa`. See `docs/STAGE2_VERIFICATION.md` §4.1 for the analysis.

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
