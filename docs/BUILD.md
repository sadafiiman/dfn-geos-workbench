# Building and running the dfn–GEOS Workbench locally

This is the single source of truth for a **reproducible local setup**. There is
no CI and no hosted pipeline: every command below runs on this machine.

```
bash scripts/setup.sh            # check + write config.json
bash scripts/setup.sh --check    # check only, change nothing
python3 run_panel.py             # start the panel on http://localhost:8765
```

If `scripts/setup.sh` prints **Environment OK**, the workbench is ready.

---

## 1. What the workbench needs

| Piece | Required? | Used for | Provided by |
|---|---|---|---|
| Python 3.10+ (stdlib) | yes | the panel, converters, tests | system python |
| Docker | yes (portable) | runs GEOS and the material toolchain | Docker Desktop / OrbStack |
| `dfn-geos-mat:*` image | yes | the GEOS solver **with** `<Marmot>`/`<MFront>` | `docker/build_geos_mat_image.sh` |
| `dfn-geos:*` image | optional | plain GEOS (no external models) | `docker/build_geos_image.sh` |
| `dfn-materials:*` image | for MFront | compiles `.mfront` behaviours | `docker/materials.Dockerfile` |
| native TFEL/MFront + Marmot | optional | host-side MTest, introspection | `setup_materials_ubuntu.sh` |
| `GEOS/inputFiles` corpus | for the test matrix | samples under test | the GEOS clone |

The panel is standard-library only; the only Python dependency anywhere is
`numpy` (for the converters), which the container images already carry.

---

## 2. Host architecture (read this first)

The reference machine for this workspace is **`aarch64`**. The GEOS trees
(`geos-build/`, `geos-install/`) here are **x86-64** binaries and do **not** run
natively on an arm64 host — invoking `geos-build/bin/geosx` directly prints an
OrbStack "Dynamic loader not found: /lib64/ld-linux-x86-64.so.2" error.

The working route on arm64 is the **amd64 docker image** (`dfn-geos-mat:1.0`),
run under OrbStack/Rosetta emulation. It is 2-4× slower than native but fully
functional; the panel already prefers it (see `panel/config.py`).

Native TFEL/MFront 5.1.0 and Marmot (`~/.local`, built for aarch64) run
natively and are used for host-side `mtest`/introspection. **A behaviour
compiled natively (aarch64) cannot be loaded by the emulated amd64 GEOS** — so
when GEOS runs in docker, MFront compilation must also run in docker. The
shipped `config.json` pins `materials_backend = "docker"` for exactly this
reason.

| Host | GEOS | MFront compilation | Notes |
|---|---|---|---|
| x86-64 | native `geos-build/bin/geosx` **or** docker | native or docker | match the solver's arch |
| arm64 | docker `dfn-geos-mat` (amd64, emulated) | docker `dfn-materials` (amd64) | the supported route here |

---

## 3. Docker images

Build (once) if a required image is missing:

```bash
# GEOS + <MFront> + <Marmot>, the solver every stage uses
bash docker/build_geos_mat_image.sh WITH_MARMOT=1      # -> dfn-geos-mat:1.0

# material toolchain (TFEL 5.1.0 + MGIS 3.1 + MFrontGallery), amd64
docker build -f docker/materials.Dockerfile -t dfn-materials:1.0 .
```

`scripts/setup.sh` detects what is present and writes it into `config.json`; the
panel auto-detects the same images when the config fields are blank.

---

## 4. Native toolchain (optional)

Only needed for host-side `mtest` verification and MGIS introspection:

```bash
bash setup_materials_ubuntu.sh          # TFEL/MFront + MGIS + MFrontGallery (+ Marmot)
bash verify_materials.sh                # PASS/FAIL checklist
```

The panel calls `mfront` with `LD_LIBRARY_PATH` pointing at the TFEL prefix
(`panel/materials.py::_tfel_env`), so it works even when the shell never sourced
`<prefix>/share/tfel/env/env.sh`.

---

## 5. Running the panel

```bash
python3 run_panel.py --port 8765
# open http://localhost:8765
```

Quick checks:
* **Dashboard** shows the resolved dfnWorks / GEOS / MFront paths.
* **Settings** lets you override backend and image names.
* **Quick process** uploads a deck/ZIP and runs the detected stage(s).

---

## 6. Running the tests

All local, no CI:

```bash
python3 tests/run_all.py              # every unit module
python3 tests/run_all.py materials    # modules whose name matches

# Phase-0 / Phase-1 static tools
python3 scripts/generate_catalogs.py    # catalog.json for every sample
python3 scripts/generate_compat.py      # the (deck × family) compatibility matrix
python3 scripts/baseline_matrix.py --sample smoke --jobs 6 # runtime matrix
```

`make test-fast`, `make test-smoke`, `make test-matrix`, `make coverage`,
`make report` are added in Phase 4 and are documented in `docs/TESTING.md`.

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Dynamic loader not found: /lib64/ld-linux-x86-64.so.2` | running the x86-64 `geos-build` binary on arm64 | use the docker image (`dfn-geos-mat`), not the native binary |
| `libTFELMFront.so.5.1.0: cannot open shared object file` | TFEL libs not on `LD_LIBRARY_PATH` | `export LD_LIBRARY_PATH=$HOME/.local/lib:$LD_LIBRARY_PATH` |
| `cannot load behaviour` in a GEOS run | behaviour `.so` built for the wrong arch | set `materials_backend=docker` and recompile in dfn-materials |
| GEOS run fails with `Could not resolve absolute path` | a deck references data the corpus does not ship | upload the file, or the run is reported BLOCKED (needs-files) |
| docker permission denied writing case files | container wrote as root | the panel runs GEOS as the host user; dfnWorks stages `chown` afterwards |
| `Permission denied` reading `GEOS/inputFiles/...` | earlier root-owned run artifacts | `sudo chown -R "$USER" ../GEOS/inputFiles` |

See `docs/refactor/00-current-state.md` for the module map and
`docs/refactor/01-failure-taxonomy.md` for the measured failure causes.


---

# Platform install guides


<!-- merged from INSTALL_ubuntu.md -->

## Installation & operation — Ubuntu (development platform)

### 1. Prerequisites

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git g++ make cmake docker.io
```

* **Python ≥ 3.10** — the panel needs only the standard library.
* **Docker** (recommended, see §3) gives a known-good dfnWorks toolchain.

### 2. Clone the two open-source projects

```bash
git clone https://github.com/lanl/dfnWorks.git
git clone https://github.com/GEOS-DEV/GEOS.git          # optional: XML templates/schema
```

### 3. dfnWorks toolchain

#### Option A — Docker (recommended, works identically on Windows)

```bash
docker pull ees16/dfnworks:latest
```

No other dfnWorks setup is needed; the panel and the POC scripts can execute
the whole generation+meshing stage inside this image (`dfnworks_backend=auto`
falls back to docker when no native LaGriT is configured).

> **Caveat:** the image's LaGriT is *not* linked against Exodus, so
> `dump / exo` in the DFM stage fails — but all AVS/UCD outputs
> (`dfm_tet_mesh.inp`, `facets_f*.inp/table`) are still produced, and those
> are exactly what the converter consumes.

#### Option B — native

1. Build the small dfnWorks C++ helpers:

   ```bash
   cd dfnWorks/DFNGen                 && make
   cd ../DFNTrans                     && make
   cd ../CPP_correct_volumes          && make
   cd ../DFN_Mesh_Connectivity_Test   && make
   ```

2. Install pydfnworks:

   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r dfnWorks/pydfnworks/requirements.txt
   pip install ./dfnWorks/pydfnworks
   ```

3. LaGriT: **do not use the release binaries from the LaGriT GitHub page** —
   they lack the `poisson_disk` module required by current dfnWorks (verified;
   meshing fails with `MO DOES NOT EXIST: mo_poisson_pts`). Build LaGriT from
   source instead:

   ```bash
   git clone https://github.com/LANL/LaGriT.git && cd LaGriT
   make static WITH_EXODUS=0        # add Exodus libs (seacas) for full DFM
   cp src/lagrit /path/to/workbench/tools/lagrit
   ```

   or extract the docker image's LaGriT (it has poisson_disk but no Exodus):

   ```bash
   id=$(docker create ees16/dfnworks:latest)
   docker cp $id:/dfnWorks/bin/lagrit ./tools/lagrit && docker rm $id
   ```

4. Create `~/.dfnworksrc`:

   ```json
   {
       "dfnworks_PATH": "/absolute/path/to/dfnWorks/",
       "LAGRIT_EXE": "/absolute/path/to/lagrit",
       "PETSC_DIR": "",
       "PETSC_ARCH": "",
       "PFLOTRAN_EXE": "",
       "FEHM_EXE": ""
   }
   ```

   (PFLOTRAN/FEHM are only needed for the flow/transport stages of dfnWorks,
   not for mesh generation or for the GEOS integration.)

### 4. GEOS

The panel can run GEOS in a container, so you only need to build it **once**.
The TPL image supplies every third-party library — you do **not** need the
`thirdPartyLibs` directory (it is only used for a fully local build).

```bash
git clone https://github.com/GEOS-DEV/GEOS.git ~/GEOS
docker pull geosx/ubuntu24.04-gcc13:364-1112
cd ~/GEOS
git submodule update --init --recursive
UID_GID="$(id -u):$(id -g)"

docker run --rm --user "$UID_GID" -e HOME=/tmp \
  -v "$PWD/..:/work" -w /work/GEOS geosx/ubuntu24.04-gcc13:364-1112 \
  bash -lc "git config --global --add safe.directory '*' && \
  python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release \
  -bp /work/geos-build -ip /work/geos-install \
  -DENABLE_HYPRE=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre \
  -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
  -DDISABLE_UNIT_TESTS=ON"

docker run --rm --user "$UID_GID" -e HOME=/tmp \
  -v "$PWD/..:/work" -w /work/geos-build geosx/ubuntu24.04-gcc13:364-1112 \
  make -j6 geosx
```

> Build the **`geosx`** target (not `install`), and leave HPCReact enabled —
> `-DENABLE_HPCREACT=OFF` breaks the reactive-transport sources in 1.1.0.

Package the build so the panel can use it:

```bash
docker create --name geosimg geosx/ubuntu24.04-gcc13:364-1112
docker cp ../geos-build geosimg:/opt/geos
docker commit -c 'ENV LD_LIBRARY_PATH=/opt/geos/lib' geosimg dfn-geos:1.1
docker rm -f geosimg
```

Then in **Settings** set:

| Field | Value |
|---|---|
| GEOS backend | `docker` (or `auto`) |
| GEOS docker image | `dfn-geos:1.1` |
| GEOS executable | leave empty — the panel uses `/opt/geos/bin/geosx` inside the image |

Stage 3 now runs as your user, so results stay writable without `sudo`.
Without a GEOS image the panel still performs stages 1–2 and delivers the
ready-to-run decks.

### 5. Run the panel

```bash
cd dfn-geos-workbench
python3 run_panel.py --port 8765
## open http://localhost:8765
```

Nothing else to install: the panel, the converters and the POC scripts use
only the Python standard library plus `numpy` (already present on Ubuntu).

### 6. Run the proof of concept (CLI variant)

```bash
cd dfn-geos-workbench/poc
PYTHONPATH=../compat:../vendor:../dfnWorks/pydfnworks python3 run_dfn_example.py
cd ../conversion
python3 dfn_to_geos.py      --dfm-dir ../poc/output/dfm_mesh --out ../poc/geos_case
python3 poly_to_geos_edfm.py --job-dir ../poc/output --out ../poc/geos_case_edfm
## then, with a GEOS build available (EDFM deck is the one that runs today):
geosx -i ../poc/geos_case_edfm/geos_dfn_edfm.xml
## the conformal deck loads but needs a split matrix (report §6.3):
##   geosx -i ../poc/geos_case/geos_dfn_fractures.xml
```

The 78-deck validation of GEOS' own samples and the exact GEOS build used are
documented in `validation/README.md`.

### 7. Optional: external constitutive material libraries (MFront/MGIS · Marmot)

The workbench can manage external constitutive models for GEOS — MFront
behaviours loaded through MGIS, plus the Marmot C++ library — starting with
the **Hoek–Brown** model from the OpenGeoSys benchmark, compiled standalone
(no OpenGeoSys install needed):

```bash
bash setup_materials_ubuntu.sh                 # TFEL/MFront + MGIS + Hoek–Brown
bash setup_materials_ubuntu.sh --with-marmot   # + Marmot
```

Then start the panel and open the **Materials** page: it detects the
toolchain, compiles `.mfront` behaviours, verifies them with MTest and
generates the GEOS deck section. Loading those behaviours **inside GEOS** is
the added `<MFront>`/`<Marmot>` solid model (Stage 2/3,
`geos-extension/`; verified in `docs/VERIFICATION.md`). Beginner
walkthrough: `docs/MATERIAL_LIBRARIES.md`; full reference, Windows notes and
troubleshooting: `docs/MATERIAL_LIBRARIES.md`; dependencies, licensing and
the GEOS-side integration plan: `report/constitutive_libraries_report.md`.

Note: TFEL 5.x needs a C++20 compiler (gcc ≥ 11) and cmake ≥ 3.20 — Ubuntu
24.04 is fine out of the box; on older releases update cmake first
(`python3 -m pip install --user cmake`).



<!-- merged from INSTALL_windows.md -->

## Installation & operation — Windows

> **New here?** Start with the short
> [`TUTORIAL_windows.pdf`](TUTORIAL_windows.pdf) (input → results). This file
> is the reference for every option below.

The workbench is developed on Ubuntu and runs on Windows **without code
changes**. Two levels of support:

| Stage | Windows support |
|---|---|
| Management panel (UI, file upload/download, logs, DB) | ✔ native (pure Python) |
| dfnWorks→GEOS converters | ✔ native (pure Python + numpy) |
| dfnWorks generation/meshing | ✔ via **Docker Desktop** (recommended) or native LaGriT (partial) |
| GEOS solver | WSL2 (native Linux) or Docker; no Windows build exists |
| Converted *conformal* deck | generated, but needs a split matrix (see report §6.3) |
| Converted *EDFM* deck | ✔ runs today (executed 49-step PoC) |

### 0. Fast path (from zero)

With Git, Python 3.10+ and Docker Desktop already installed (section 1), one
command sets everything up:

```bat
git clone https://github.com/sadafiiman/dfn-geos-workbench.git C:\dfn-project\dfn-geos-workbench
cd C:\dfn-project\dfn-geos-workbench
setup_windows.cmd
```

(or double-click `setup_windows.cmd` in Explorer if the folder is already
there). The script checks the prerequisites, starts Docker Desktop if it is
closed, clones dfnWorks next to itself, installs `numpy`, pulls the dfnWorks
image, writes `config.json`, launches the panel and opens the browser.

| Option | Effect |
|---|---|
| (none) | stages 1–2 ready (dfnWorks mesh + GEOS input decks) |
| `-WithGeos` | also builds the `dfn-geos:1.1` solver image (~45–60 min, ~8 GB) |
| `-NoStart` | set up only; launch later with `start_windows.cmd` |
| `-Force` | overwrite an existing `config.json` |
| `-Root D:\dfn` | use a different project folder (default `C:\dfn-project`) |
| `-Port 9000` | use a different panel port (default 8765) |

Everything after that happens in the panel: **Quick process** → drop a ZIP →
**Process** → **Download results (.zip)**.

Doing it by hand instead:

```bat
mkdir C:\dfn-project
cd C:\dfn-project
git clone https://github.com/lanl/dfnWorks.git
git clone https://github.com/sadafiiman/dfn-geos-workbench.git
cd dfn-geos-workbench
python -m pip install numpy
docker pull ees16/dfnworks:latest
python run_panel.py
:: open http://localhost:8765 → Settings → backend "docker"
```

In **Settings** set *dfnWorks backend* = `docker`,
*dfnWorks docker image* = `ees16/dfnworks:latest`,
*dfnWorks repository* = the folder where you cloned dfnWorks.
A step-by-step version written for people new to Git/Docker is
[`TUTORIAL_windows.pdf`](TUTORIAL_windows.pdf).

### 1. Prerequisites

1. **Python 3.10+** from python.org (tick *Add to PATH*). `numpy` is required
   by the converters/driver: `pip install numpy`.
2. **Docker Desktop** (uses WSL2 backend) — recommended path for dfnWorks.
3. Git for Windows (to clone the repos).

### 2. Get the projects

```bat
git clone https://github.com/lanl/dfnWorks.git
git clone https://github.com/sadafiiman/dfn-geos-workbench.git
docker pull ees16/dfnworks:latest
:: optional — only to build the GEOS solver (section 5):
git clone https://github.com/GEOS-DEV/GEOS.git
```

You do **not** need `thirdPartyLibs`: it is only used by a fully local GEOS
build, and the `geosx/ubuntu24.04-gcc13` image already ships every dependency.

### 3. Run the panel

```bat
cd dfn-geos-workbench
python run_panel.py --port 8765
:: open http://localhost:8765
```

In **Settings**:

* set *dfnWorks backend* to `docker` (image `ees16/dfnworks:latest`);
* set *dfnworks_path* to your `dfnWorks` checkout (used by the generated
  drivers when running native);
* leave `geos_exe` empty unless you have a GEOS build (WSL2 path or remote).

### 4. Native dfnWorks on Windows (optional, partial)

* LaGriT provides a Windows build
  (`lagrit-windows-cygwin-no-exodus.exe`, LaGriT v3.3.2 release). Without
  Exodus, the **conforming DFM mesh** stage is unavailable on native Windows —
  use the docker backend for the full pipeline, or WSL2.
* The dfnWorks C++ helpers compile with MinGW/MSVC (`DFNGen`, `DFNTrans`,
  `CPP_correct_volumes`, `DFN_Mesh_Connectivity_Test` each ship a makefile).
* pydfnworks installs normally: `pip install -r dfnWorks\pydfnworks\requirements.txt`
  and `pip install .\dfnWorks\pydfnworks`.
* Create `%USERPROFILE%\.dfnworksrc` with the same JSON keys as on Ubuntu
  (use Windows paths, e.g. `C:\\Users\\you\\dfnWorks\\`).

### 5. GEOS on Windows

GEOS is built for Linux and ships **no Windows binary** (its Docker Hub images
are toolchain images, not a ready-to-run solver). Two workable options:

#### 5a. Run the whole panel inside WSL2 (recommended)

This is the simplest route: inside WSL the workbench is just a Linux app.

```bat
wsl --install -d Ubuntu
:: then, inside Ubuntu:
::   follow docs/BUILD.md exactly (git clone, pip install numpy,
::   build GEOS, python run_panel.py)
```

Open <http://localhost:8765> from Windows — WSL2 forwards the port. Cases are
created inside the WSL filesystem, which is also much faster than `/mnt/c`.

#### 5b. Native Windows panel + GEOS in a container

The panel supports `geos_backend = docker`. You need an image that contains a
built `geosx`. `setup_windows.ps1 -WithGeos` does the whole thing; the
equivalent by hand (the command set validated on Windows) is:

```bat
:: 1. build once (adapt paths), inside the container for speed
docker run -d --name geosbuild geosx/ubuntu24.04-gcc13:364-1112 sleep infinity
docker cp GEOS geosbuild:/opt/GEOS
docker exec geosbuild bash -lc "git config --global --add safe.directory '*' && cd /opt/GEOS && git submodule update --init --recursive && python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release -bp /work/geos-build -ip /work/geos-install -DENABLE_HYPRE=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF -DDISABLE_UNIT_TESTS=ON"
docker exec geosbuild bash -lc "cd /work/geos-build && make -j4 geosx"
docker exec geosbuild bash -lc "rm -rf /opt/geos && mkdir -p /opt/geos && cp -a /work/geos-build/. /opt/geos/"
docker commit -c "ENV LD_LIBRARY_PATH=/opt/geos/lib" geosbuild dfn-geos:1.1
docker rm -f geosbuild
```

Then in **Settings**: *GEOS backend* = `docker`, *GEOS docker image* =
`dfn-geos:1.1` (or leave it blank — the panel detects the local image), and
leave *GEOS executable* empty — the panel uses `/opt/geos/bin/geosx` inside
the image.

Notes from the reference build (Ubuntu 24.04, TPL tag `364-1112`):

* HPCReact must stay **ON** (it is included unconditionally by
  `ReactiveSinglePhaseFluid.hpp`); build only the `geosx` target, not
  `install`/`all`, otherwise HPCReact unit tests pull in gtest.
* `-j4` is a safe default under Docker Desktop's default memory; give Docker
  12 GB+ and raise to `-j6` if you want it faster.
* Expect 30–60 minutes. The resulting binary is
  `/opt/geos/bin/geosx` (~324 KB launcher + shared libraries).
* Build inside the container (`docker exec`), not on a `-v C:\...` bind mount:
  reading/writing C: through Docker Desktop is several times slower and this
  is a 3000-file C++ build.

Without a GEOS binary you still get every model artifact (mesh + decks); only
stage *3 · Run GEOS* is unavailable.

### 6. Notes

* Paths in generated GEOS XML files are **relative** to the XML location, so
  cases move freely between Ubuntu and Windows.
* All text outputs use LF line endings; editors on Windows handle this fine.

### 7. Optional: external constitutive material libraries (MFront/MGIS · Marmot)

**One command adds everything** (Docker Desktop with Linux containers
running — the toolchain, the extension-enabled GEOS solver, its acceptance
verification and the panel configuration):

```powershell
:: once — ~45-60 min (the geosx compile inside Docker), everything after
:: this is just docker pulls/builds of the small images
powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -WithGeosMat
```

That single file:

1. builds **`dfn-materials:1.0`** — Stage 1: TFEL/MFront + MGIS +
   MFrontGallery + the Hoek–Brown behaviour (skipped when the image exists);
2. builds **`dfn-geos-mat:1.0`** — Stages 2/3: GEOS with the added
   `<MFront>` (MGIS) and `<Marmot>` solid models
   (`docker/build_geos_mat_image.ps1`; skipped when the image exists);
3. runs the **Stage-2 acceptance suite** (T1/T2/T2b/T6) inside the new
   image and fails loudly if anything is off;
4. writes **`config.json`** so the panel's *Run GEOS* stage uses the
   extension-enabled solver.

Then just start the panel (`python run_panel.py --port 8765`): the
*Materials* page compiles behaviours, introspects them through MGIS,
verifies them with MTest and generates the GEOS deck sections; GEOS runs
pick up `dfn-geos-mat:1.0` automatically (the panel prefers it over the
stock `dfn-geos:1.1`).

Settings → *Material libraries*: *backend* `auto` (native if present, else
the image) or force `docker`; *image* blank = auto-detect
`dfn-materials:1.0`. The panel mounts the project's `materials/` folder at
`/work`, so compiled behaviours land on your Windows disk.

**WSL2** remains an alternative (`setup_materials_windows.ps1` without
`-WithMaterials` installs natively inside the distro; `-WithGeosMat` is
the Docker route). A **native MSVC**
toolchain is out of scope for now — status in
`docs/VERIFICATION.md` §7.

**Beginners:** follow `docs/MATERIAL_LIBRARIES.md` — click-by-click, with
the Docker route first and the expected outputs at every step. Full
reference (image contents, version pairing, troubleshooting):
`docs/MATERIAL_LIBRARIES.md` §5. Dependencies, licensing and the GEOS-side
integration plan: `report/constitutive_libraries_report.md`.

