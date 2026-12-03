# External material models (MFront/MGIS · Marmot)
## From zero — copy, paste, run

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

## What you are installing (in one sentence each)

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

## 0. Fast track (skip to here if you like)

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

## 1. Before you start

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

## 2. Install it, step by step

### 2.1 Windows — Docker Desktop (the same way dfnWorks and GEOS run here)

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

### 2.2 Ubuntu (or WSL2, by hand)

```bash
cd dfn-geos-workbench
bash setup_materials_ubuntu.sh --apt          # ~40–60 min, mostly unattended
```

Add `--with-marmot` to also build Marmot (see §7). The script is safe to
re-run: finished steps are skipped.

### 2.3 What "done" looks like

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

## 3. Check it worked (30 seconds)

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

## 4. See it in the workbench (click by click)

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

## 5. Your first external model: Hoek–Brown (click by click)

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
`docs/STAGE2_VERIFICATION.md`). Two things to know when you use it:

* give the properties in the units the behaviour expects — the OGS Hoek–Brown
  benchmark is defined in **MPa** (`σ_ci = 30`, not `30e6`); its absolute
  tolerances make a Pa-scaled deck fail to converge;
* the deck section in the panel already produces the right attribute names
  (`output`, not `outputFile`; see the tutorial's deck snippet).

The interface design and cost are in
`report/constitutive_libraries_report.md` §5.

---

## 6. Write your own model (10-minute exercise)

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

## 7. Adding Marmot (optional, advanced)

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
(`docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §4). The automatic-differentiation
materials stay excluded (they need a specific Eigen build), and the T6
acceptance test (`geos-tests/stage2/decks/t6_marmot_elastic.xml`) needs a GEOS
build with `ENABLE_MARMOT=ON`.

---

## 8. Troubleshooting (beginner list)

| What you see | What to do |
|---|---|
| *MFront not found* in the panel | The install has not finished, or ran in a different WSL distro/window. Run `bash verify_materials.sh` in the same terminal and read §3. |
| `wsl: command not found` (Windows) | WSL2 is not installed — run `wsl --install -d Ubuntu` and reboot. |
| Ubuntu asks for a password and then says "not in the sudoers" | You are not the admin user of that distro. Use `--noapt`/`-NoApt` after installing the prerequisites yourself, or re-run `wsl --install -d Ubuntu`. |
| Build stops with `Killed … cc1plus` | Out of RAM. Re-run with `--marmot-jobs 1` (Marmot) or `--tfel-jobs 2` (TFEL). |
| `expected MGIS x.y for this TFEL version` | Mixed versions. Re-run `setup_materials_ubuntu.sh` — it installs the matched pair (TFEL 5.1 + MGIS 3.1). |
| MTest says `behaviour integration failed` | You are running a *different load path* than the one OGS validates. The shipped deck (hydrostatic) passes; see `docs/STAGE1_VERIFICATION.md` §7.2. |
| Panel reachable but *MFront not found* | The panel is running in a different environment than the install. Start it in the same WSL/Ubuntu terminal, or set the paths in **Settings**. |
| Nothing else helps | `docs/MATERIAL_LIBRARIES.md` §8 (longer list) and `docs/STAGE1_VERIFICATION.md` §3 (the five real installation gotchas we hit, with fixes). |

---

## 9. One-page command summary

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

## 10. Where to read more

| Document | For |
|---|---|
| this tutorial | first-time, click-by-click |
| `docs/MATERIAL_LIBRARIES.md` | the reference: every flag, the version table, Hoek–Brown parameters |
| `docs/STAGE1_VERIFICATION.md` | the engineering record: exact commands, real outputs, the gotchas |
| `report/constitutive_libraries_report.md` | why we chose this stack; licensing; what Stage 2 (inside GEOS) costs |
| `docs/USER_GUIDE.md` §1.7 | the Materials page in the context of the whole panel |

**Want a printable PDF of this tutorial?** On a machine with Chrome or
Chromium on the PATH:

```bash
python docs/build_tutorial_pdf.py \
    --src docs/TUTORIAL_MATERIALS.md \
    --out docs/TUTORIAL_MATERIALS.pdf \
    --title "Material models tutorial (MFront/MGIS · Marmot)"
```
