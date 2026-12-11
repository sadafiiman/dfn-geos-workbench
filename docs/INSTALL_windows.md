# Installation & operation — Windows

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

## 0. Fast path (from zero)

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

## 1. Prerequisites

1. **Python 3.10+** from python.org (tick *Add to PATH*). `numpy` is required
   by the converters/driver: `pip install numpy`.
2. **Docker Desktop** (uses WSL2 backend) — recommended path for dfnWorks.
3. Git for Windows (to clone the repos).

## 2. Get the projects

```bat
git clone https://github.com/lanl/dfnWorks.git
git clone https://github.com/sadafiiman/dfn-geos-workbench.git
docker pull ees16/dfnworks:latest
:: optional — only to build the GEOS solver (section 5):
git clone https://github.com/GEOS-DEV/GEOS.git
```

You do **not** need `thirdPartyLibs`: it is only used by a fully local GEOS
build, and the `geosx/ubuntu24.04-gcc13` image already ships every dependency.

## 3. Run the panel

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

## 4. Native dfnWorks on Windows (optional, partial)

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

## 5. GEOS on Windows

GEOS is built for Linux and ships **no Windows binary** (its Docker Hub images
are toolchain images, not a ready-to-run solver). Two workable options:

### 5a. Run the whole panel inside WSL2 (recommended)

This is the simplest route: inside WSL the workbench is just a Linux app.

```bat
wsl --install -d Ubuntu
:: then, inside Ubuntu:
::   follow docs/INSTALL_ubuntu.md exactly (git clone, pip install numpy,
::   build GEOS, python run_panel.py)
```

Open <http://localhost:8765> from Windows — WSL2 forwards the port. Cases are
created inside the WSL filesystem, which is also much faster than `/mnt/c`.

### 5b. Native Windows panel + GEOS in a container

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

## 6. Notes

* Paths in generated GEOS XML files are **relative** to the XML location, so
  cases move freely between Ubuntu and Windows.
* All text outputs use LF line endings; editors on Windows handle this fine.

## 7. Optional: external constitutive material libraries (MFront/MGIS · Marmot)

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
`docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §7.

**Beginners:** follow `docs/TUTORIAL_MATERIALS.md` — click-by-click, with
the Docker route first and the expected outputs at every step. Full
reference (image contents, version pairing, troubleshooting):
`docs/MATERIAL_LIBRARIES.md` §5. Dependencies, licensing and the GEOS-side
integration plan: `report/constitutive_libraries_report.md`.
