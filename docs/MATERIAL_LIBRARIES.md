# External constitutive material libraries — MFront/MGIS · Marmot

Task-2 extension of the dfn–GEOS Workbench: connect **external constitutive
material libraries** to the existing dfnWorks→GEOS workflow, starting with
**MFront/TFEL** (through **MGIS**) and **Marmot**, and independently
compiling the **Hoek–Brown** model developed for OpenGeoSys.

* **New here? Start with the beginner tutorial:**
  `docs/MATERIAL_LIBRARIES.md` (copy-paste install, click-by-click panel
  walkthrough, a 12-line model to write yourself).
* Feasibility study (dependencies, licensing, effort): 
  `report/constitutive_libraries_report.md`
* One-command install: `bash setup_materials_ubuntu.sh` (Ubuntu / WSL2)
* **Step-by-step install & verification record** (every command, with the
  real outputs of a completed Stage-1 run): `docs/VERIFICATION.md`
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
| **GEOS loading Marmot models** | ✅ Stage 3 for the **small-strain (hypoelastic)** family: `<Marmot name= model= materialProperties="p1;p2"/>` in the same patch; image `WITH_MARMOT=1`; verified by T6 (`docs/VERIFICATION.md` §4). The automatic-differentiation materials stay excluded (Eigen constraint, `docs/VERIFICATION.md` §7.6) |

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
   (see `docs/VERIFICATION.md` §3, gotcha 1);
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
   Details: `docs/VERIFICATION.md` §7.6. The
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
`docs/VERIFICATION.md` §7 for the status and what it would
take.

Keep the panel's *GEOS* configuration as documented in
`docs/BUILD.md` — the material stack does not change it.

**What is verified where** (so you know what to expect):

| Piece | Status |
|---|---|
| The panel's material code (detection, compilation, MGIS introspection, deck/MTest generation) | **CI on `windows-latest` + `ubuntu-latest`** — `.github/workflows/tests.yml` runs `tests/run_all.py` on both |
| Docker command construction (mounts, workdir, `--user`, container-path translation) | unit-tested (`tests/test_materials.py`: `BackendResolutionTests`, `ContainerPathTests`, `DockerOperationTests`) |
| Docker *plumbing* against a real container | exercised: the panel's `docker_shell(...)` argv was run against a local image and read a file from the mounted `materials/` folder at `/work` |
| Building `dfn-materials:1.0` | `.github/workflows/materials-image.yml` builds the image on a GitHub runner and smoke-tests `mfront`/`mtest`/`mgis`/Hoek–Brown inside it |
| Native Windows naming/layout in the panel | unit-tested: `mfront-5.1.0.exe`, `*.dll` behaviours, `Marmot*.dll`, `<prefix>\Lib\site-packages`, PATH-based DLL resolution |
| Native MSVC toolchain | out of scope here — deferred (`VERIFICATION.md` §7) |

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
   > `geos-tests/stage2/` (T1/T2/T2b, `docs/VERIFICATION.md`); the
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
(`docs/VERIFICATION.md` §7.2). MTest's `@MaximumNumberOfSubSteps 10`
is required by this model; the deck sets it.

> **Units (important for GEOS/MGIS).** This behaviour carries an *absolute*
> solver tolerance (`@Epsilon 1e-14`) and an absolute J2 regularisation
> (`InitialJ2`/`J2TOL`); neither is scale invariant. It converges while the
> stresses are O(1) — the OGS benchmark convention is **MPa** — and the OGS
> return mapping *fails* when the identical material set is supplied in Pa
> (`σ_ci = 30e6`, stresses ≈ 1e7): the Newton residual can never reach the
> `1e-14` tolerance. Give the properties in MPa exactly as in
> `verify_hydrostatic.mtest` and compare against the MTest reference
> `0.139535 MPa`. See `docs/VERIFICATION.md` §4.1 for the analysis.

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


---

# Beginner tutorial

<!-- merged from TUTORIAL_MATERIALS.md -->
## External material models (MFront/MGIS · Marmot)
### From zero — copy, paste, run

You do **not** need to know C++, Git or Linux to follow this. If you can copy
a line, paste it into a terminal and press **Enter**, you can install the
whole material-model toolchain, verify it, and use it from the workbench.

> **On Windows?** Everything below runs inside **WSL2** (Ubuntu in a window
> on Windows). Section 2.1 sets it up. If you already followed
> `TUTORIAL_windows.md`, you have WSL2 and the project already — jump to
> step 2.1.3.

**Time:** the install itself is 40–60 minutes, but **unattended** — the
compiler works while you get a coffee. The walkthrough after it takes about
15 minutes.

---

### What you are installing (in one sentence each)

| Program | In plain language |
|---|---|
| **MFront / TFEL** | A language for writing "how does this material behave?" equations, plus the compiler that turns them into a library. |
| **MGIS** | The *loader*: it lets a solver read a model library and see what inputs it needs. |
| **MFrontGallery** | A collection of ~40 ready-made models (plasticity, damage, creep…). |
| **Marmot** | A separate, bigger collection of material models written in C++ (optional). |
| **Hoek–Brown** | One specific model: the standard strength criterion for **fractured rock masses** — the interesting one for our DFN work. |

Why bother? The dfnWorks–GEOS workflow models flow through a **fractured
rock mass**. Out of the box GEOS only has a handful of built-in material
laws; MFront/MGIS lets you plug in *external* ones (including rock-mass
criteria like Hoek–Brown, or the ~40 gallery models) without rebuilding
GEOS from scratch later on.

---

### 0. Fast track (skip to here if you like)

**Windows (PowerShell)** — with Docker Desktop running (section 2.1):

```powershell
cd C:\dfn-project\dfn-geos-workbench
powershell -ExecutionPolicy Bypass -File .\setup_materials_windows.ps1 -WithMaterials
```

**Ubuntu (terminal)**:

```bash
cd dfn-geos-workbench
bash setup_materials_ubuntu.sh --apt
bash verify_materials.sh
```

That single command installs TFEL/MFront, MGIS, MFrontGallery, downloads and
compiles the Hoek–Brown model, verifies it, and prints a summary. Everything
else in this document is the same thing with the lid off.

---

### 1. Before you start

| You need | Windows | Ubuntu |
|---|---|---|
| An operating system with a terminal | Windows 10/11 + WSL2 (Ubuntu) | Ubuntu 22.04 or newer |
| ~8 GB free disk | ✅ | ✅ |
| Internet | ✅ (downloads ~500 MB of sources) | ✅ |
| A C++ compiler | comes with Ubuntu (installed by the script) | installed by `--apt` |
| Your Linux password | only if you let the script run `apt` (it asks once) | your `sudo` password |

Nothing is installed system-wide: everything lands in your home directory
(`~/.local` in WSL/Linux) and the project folder.

---

### 2. Install it, step by step

#### 2.1 Windows — Docker Desktop (the same way dfnWorks and GEOS run here)

Nothing is compiled on your PC: the toolchain lives in a **container image**
(`dfn-materials:1.0`), the panel talks to it, and everything you compile is
written to your normal project folder.

**2.1.1 — Install and start Docker Desktop** (once ever):
<https://docker.com/products/docker-desktop> — keep the default
**Linux containers**. Check it:

```powershell
docker run --rm hello-world
```

**2.1.2 — Get the project** (skip if you already followed
`TUTORIAL_windows.md`):

```powershell
git clone https://github.com/sadafiiman/dfn-geos-workbench.git C:\dfn-project\dfn-geos-workbench
cd C:\dfn-project\dfn-geos-workbench
```

**2.1.3 — Build the toolchain image** (once; ~40–60 minutes, mostly the
compiler working by itself):

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_materials_windows.ps1 -WithMaterials
```

The last lines tell you it worked — you should see a version and then
*"dfn-materials:1.0 is ready"*:

```
Version : 5.1.0
==> dfn-materials:1.0 is ready — the panel detects it automatically
```

**2.1.4 — Start the panel** (plain Windows Python is fine — the panel
orchestrates Docker for you):

```powershell
python run_panel.py --port 8765
```

Open <http://localhost:8765/materials>: the **Mode** row shows
*docker image `dfn-materials:1.0`*, and the components below are all green.

> **Prefer a Linux shell?** Everything also works inside WSL2 — run
> `setup_materials_windows.ps1` *without* `-WithMaterials` and start the
> panel from the WSL distro. Docker is the recommended route because it is
> what dfnWorks and GEOS already use on Windows.

#### 2.2 Ubuntu (or WSL2, by hand)

```bash
cd dfn-geos-workbench
bash setup_materials_ubuntu.sh --apt          # ~40–60 min, mostly unattended
```

Add `--with-marmot` to also build Marmot (see §7). The script is safe to
re-run: finished steps are skipped.

#### 2.3 What "done" looks like

At the end the script prints a report. This is a real one from a completed
run (yours will show your paths):

```
TFEL:      /home/you/.local/bin/mfront — version 5.1.0
MGIS:      python bindings OK (/usr/bin/python3)
Gallery:   built (rev 97ede8a) — 42 shared libraries in /home/you/.local/lib
HoekBrown: …/materials/hoek_brown/libHoekBrownC2.so (from libBehaviour.so)
MTest:     HoekBrownC2 hydrostatic verification PASSED
```

Read it as: the compiler works, the loader works, the 42 gallery models are
built, the rock-mass model is compiled **and** test-verified.

---

### 3. Check it worked (30 seconds)

**Windows (Docker route)** — the image smoke-tests itself at build time, so
two commands are enough:

```powershell
docker run --rm dfn-materials:1.0 mfront --version        # → Version : 5.1.0
docker run --rm dfn-materials:1.0 bash -lc "python3 -c 'import mgis; print(\"MGIS OK\")'"
```

then look at the panel: **Materials → Mode** = *docker image
dfn-materials:1.0* and every component row green.

**Ubuntu (native route)** — the full checklist:

```bash
bash verify_materials.sh
```

Expected — every required line says **PASS**:

```
1. TFEL / MFront        PASS  mfront 5.1.0 (the TFEL release paired with MGIS 3.1)
2. MTest                PASS  mtest at ~/.local/bin/mtest
3. MGIS                 PASS  mgis importable from …/python3
4. MFrontGallery        PASS  42 shared libraries installed in ~/.local/lib
5. Hoek–Brown behaviour PASS  compiled: …/libHoekBrownC2.so
                        PASS  MTest hydrostatic verification converged (exit 0)
6. Marmot               SKIP  (optional — §7)
7. Panel                PASS  panel reachable on :8765
```

Anything that says **FAIL** has a fix in the troubleshooting table (§8), and
`docs/MATERIAL_LIBRARIES.md` §8 has the longer list.

---

### 4. See it in the workbench (click by click)

1. Start the panel (from the project folder):
   ```bash
   python3 run_panel.py --port 8765
   ```
2. Open <http://localhost:8765> in your browser.
3. Click **Materials** in the top bar.
4. The first card, **Toolchain**, should look like this (green = found):

   | Component | Status |
   |---|---|
   | TFEL / MFront | found `~/.local/bin/mfront` (v5.1.0) |
   | MTest | `~/.local/bin/mtest` |
   | MGIS (python bindings) | found `present` |
   | Marmot | not found *(ok — optional)* |

   If a row is yellow/red, the panel tells you what to run — no guessing
   needed.
5. Scroll to **Behaviours in the install prefix** — the 40-odd gallery
   models are listed. Press **inspect** on any row to see what inputs that
   model expects (see §6 for what the table means).

That is the whole user interface for this feature: one page.

---

### 5. Your first external model: Hoek–Brown (click by click)

Still on the **Materials** page, find the **Hoek–Brown model
(OpenGeoSys benchmark)** card. Press the buttons in order:

| Button | What happens | What you should see |
|---|---|---|
| **⬇ Fetch HoekBrownC2.mfront from OpenGeoSys** | Downloads the model source (`BSD-3-Clause`) into the project | Green notice: *Hoek–Brown source fetched* |
| **⚙ Compile HoekBrownC2** | Runs MFront + the C++ compiler on it | *Compilation result — HoekBrownC2* with a green **ok**, the library path, a list of the model's inputs, and the compiler log behind a fold-out |
| **▶ Verify with MTest** | Loads the model and integrates it over 100 load steps, like OGS does | *MTest verification* with a green **passed** and the tail of the log ending in `SUCCESS` |

The **MGIS interface** table the compile step shows is the model's contract:

```
behaviour                 HoekBrownC2
hypothesis                Hypothesis.Tridimensional
gradients                 Strain
material_properties       YoungModulus, PoissonRatio,
                          UniaxialCompressiveStrengthF, CurveFittingParameterF,
                          ExponentF, EstimatedParameterF, J2TOL, InitialJ2,
                          TransitionAngle, UniaxialCompressiveStrengthG, …
external_state_variables  Temperature
internal_state_variables  ElasticStrain, EquivalentPlasticStrain
```

Read it as: *"give me a strain and a temperature plus those 13 numbers and
I'll give you a stress."* Those 13 numbers are the rock-mass parameters
(σ_ci, m_b, s, a …, in MPa) described in
`docs/MATERIAL_LIBRARIES.md` §7.

Finally, the **GEOS deck section** card generates the XML that will bind
this model into a GEOS input file, plus an MTest deck. A **stock** GEOS still
cannot read that `<MFront>` block, but the Stage-2 extension
(`geos-extension/`, a small additive patch) adds it and is verified end to end
— the Hoek–Brown behaviour runs inside GEOS and matches MTest on the
hydrostatic and confined benchmark paths (T1/T2/T2b,
`docs/VERIFICATION.md`). Two things to know when you use it:

* give the properties in the units the behaviour expects — the OGS Hoek–Brown
  benchmark is defined in **MPa** (`σ_ci = 30`, not `30e6`); its absolute
  tolerances make a Pa-scaled deck fail to converge;
* the deck section in the panel already produces the right attribute names
  (`output`, not `outputFile`; see the tutorial's deck snippet).

The interface design and cost are in
`report/constitutive_libraries_report.md` §5.

---

### 6. Write your own model (10-minute exercise)

Copy this 12-line model — a linear-elastic material — into the **Compile
your own behaviour** card's *paste the source* box and press **Compile**:

```
@DSL Implicit;
@Behaviour LinearElastic;
@Brick StandardElasticity;
@Algorithm NewtonRaphson;
@MaximumNumberOfIterations 20;
@Epsilon 1e-12;

@MaterialProperty stress young;
young.setGlossaryName("YoungModulus");
@MaterialProperty real nu;
nu.setGlossaryName("PoissonRatio");
```

Expected: a green **ok**, and the MGIS interface shows exactly
`YoungModulus, PoissonRatio` as properties — because that is all this model
asks for. (This exact example was compiled, loaded and run while writing
this tutorial.)

To *verify* it the strict way, save this next to it and run MTest with it
(one line on the command line — the panel already does this for Hoek–Brown):

```
@Behaviour<generic> 'libLinearElastic.so' 'LinearElastic';

@MaterialProperty<constant> 'YoungModulus' 2e11;
@MaterialProperty<constant> 'PoissonRatio' 0.3;

@ExternalStateVariable 'Temperature' 293.15;

@Real 'tmax' 1.;
@Real 'em' 1e-3;
@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EYY' {0 : 0, 'tmax' : 0};
@ImposedStrain 'EZZ' {0 : 0, 'tmax' : 0};
@NonLinearConstraint<Stress> 'SXY';
@NonLinearConstraint<Stress> 'SXZ';
@NonLinearConstraint<Stress> 'SYZ';
@Times{0., 'tmax' in 10};
```

```bash
mtest LinearElastic.mtest        # → "Result of test … SUCCESS"
```

That is the same 3-step loop you will use for every model:
**write → compile → verify**.

---

### 7. Adding Marmot (optional, advanced)

Marmot is a bigger C++ material library. On a machine with 8 GB of RAM its
compile is memory-hungry — the installer builds it with only 2 parallel jobs
by default for that reason:

```bash
bash setup_materials_ubuntu.sh --with-marmot --skip-gallery   # on Ubuntu/WSL2
```

If the log shows `c++: fatal error: Killed signal terminated program
cc1plus`, that is the compiler running out of RAM: retry with
`--marmot-jobs 1`. The easiest route is the conda package (needs
[Miniconda](https://docs.conda.io/en/latest/miniconda.html) in WSL):

```bash
conda create -n marmot -c https://repo.prefix.dev/matthiasneuner/edelweiss -c conda-forge marmot
```

The panel picks Marmot up automatically once a prefix with `include/Marmot`
exists (or set **Settings → Marmot install prefix**). Marmot's *models* are
used from C++, and the Stage-3 extension adds a `<Marmot>` block to GEOS for
the **small-strain (hypoelastic)** material family
(`docs/VERIFICATION.md` §4). The automatic-differentiation
materials stay excluded (they need a specific Eigen build), and the T6
acceptance test (`geos-tests/stage2/decks/t6_marmot_elastic.xml`) needs a GEOS
build with `ENABLE_MARMOT=ON`.

---

### 8. Troubleshooting (beginner list)

| What you see | What to do |
|---|---|
| *MFront not found* in the panel | The install has not finished, or ran in a different WSL distro/window. Run `bash verify_materials.sh` in the same terminal and read §3. |
| `wsl: command not found` (Windows) | WSL2 is not installed — run `wsl --install -d Ubuntu` and reboot. |
| Ubuntu asks for a password and then says "not in the sudoers" | You are not the admin user of that distro. Use `--noapt`/`-NoApt` after installing the prerequisites yourself, or re-run `wsl --install -d Ubuntu`. |
| Build stops with `Killed … cc1plus` | Out of RAM. Re-run with `--marmot-jobs 1` (Marmot) or `--tfel-jobs 2` (TFEL). |
| `expected MGIS x.y for this TFEL version` | Mixed versions. Re-run `setup_materials_ubuntu.sh` — it installs the matched pair (TFEL 5.1 + MGIS 3.1). |
| MTest says `behaviour integration failed` | You are running a *different load path* than the one OGS validates. The shipped deck (hydrostatic) passes; see `docs/VERIFICATION.md` §7.2. |
| Panel reachable but *MFront not found* | The panel is running in a different environment than the install. Start it in the same WSL/Ubuntu terminal, or set the paths in **Settings**. |
| Nothing else helps | `docs/MATERIAL_LIBRARIES.md` §8 (longer list) and `docs/VERIFICATION.md` §3 (the five real installation gotchas we hit, with fixes). |

---

### 9. One-page command summary

| Purpose | Command |
|---|---|
| **Windows: build the toolchain image** | `powershell -ExecutionPolicy Bypass -File .\setup_materials_windows.ps1 -WithMaterials` |
| Windows: start the panel | `python run_panel.py --port 8765` → <http://localhost:8765/materials> |
| Compile/verify one model inside the image | `docker run --rm -v "$PWD/materials:/work" -w /work dfn-materials:1.0 bash -lc "mfront --obuild --interface=generic sources/My.mfront"` |
| Install natively (Ubuntu/WSL2) | `bash setup_materials_ubuntu.sh --apt` |
| Install natively + Marmot | `bash setup_materials_ubuntu.sh --apt --with-marmot` |
| Build the image on Ubuntu/WSL2 | `bash setup_materials_ubuntu.sh --docker` (or `bash docker/build_materials_image.sh`) |
| Check every component (native) | `bash verify_materials.sh` |
| Panel-side tests | `python3 tests/test_materials.py` |

### 10. Where to read more

| Document | For |
|---|---|
| this tutorial | first-time, click-by-click |
| `docs/MATERIAL_LIBRARIES.md` | the reference: every flag, the version table, Hoek–Brown parameters |
| `docs/VERIFICATION.md` | the engineering record: exact commands, real outputs, the gotchas |
| `report/constitutive_libraries_report.md` | why we chose this stack; licensing; what Stage 2 (inside GEOS) costs |
| `docs/USER_GUIDE.md` §1.7 | the Materials page in the context of the whole panel |

**Want a printable PDF of this tutorial?** On a machine with Chrome or
Chromium on the PATH:

```bash
python docs/build_tutorial_pdf.py \
    --src docs/MATERIAL_LIBRARIES.md \
    --out docs/TUTORIAL_MATERIALS.pdf \
    --title "Material models tutorial (MFront/MGIS · Marmot)"
```