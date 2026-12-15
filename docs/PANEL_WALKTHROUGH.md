# The dfn–GEOS Workbench panel — a beginner's walkthrough

This is a **click-by-click guide** to the workbench's web panel. It assumes you
have never seen the panel before, and no knowledge of dfnWorks, GEOS or
fracture modelling. Follow it top to bottom and you will end up with a solved
fracture-flow simulation and know your way around every screen.

Every picture below is a real screenshot of the panel, taken while it displayed
the **sample case this guide builds** — so your screen should look the same at
each step.

**Time:** 20 minutes of clicking, plus waiting for the computer (the mesh takes
seconds, the GEOS run under a minute on the sample).

---

## What you need before you start

| You need | Why | How to check |
|---|---|---|
| The workbench folder | it contains the panel | `C:\dfn-project\dfn-geos-workbench` on Windows |
| Python 3 | runs the panel itself | `python --version` in a terminal |
| Docker Desktop | runs dfnWorks and GEOS for you — no compilers, no installs | the Docker whale icon is running |
| A web browser | the panel is a web page | Edge, Chrome, Firefox all work |
| ParaView (optional) | to *look at* the simulation result | free download from paraview.org |

On Windows the workbench ships everything else as Docker images (`ees16/dfnworks`
for the meshing, `dfn-geos` for the solver). You do **not** need to compile
anything.

---

## The sample we use

The workbench ships a sample that the whole guide follows: dfnWorks'
`examples/dfm_4_frac` deck — **four hand-placed fractures inside a 1 m cube**,
meshed with a target edge length of `h = 0.1 m`. It is small (it meshes in
seconds), deterministic (everybody gets the same result) and complete (it feeds
all three pipeline stages).

![The four-fracture network of the sample case, as the panel previews it (XY, XZ and YZ planes)](img/panel/network-preview.png)

The real copy of this case also lives in the repository under
`samples/flagship/case/` — that is where the screenshots come from. Step 3 shows
you how to build it yourself in the panel.

---

## Step 1 — Start the panel

Open a terminal (**PowerShell** on Windows) and start the panel from the
workbench folder:

```
cd C:\dfn-project\dfn-geos-workbench
python run_panel.py
```

The panel prints where it listens:

```
dfn-GEOS Workbench panel -> http://localhost:8765
  cases:    ...\cases
```

Leave that window open — it *is* the panel. Open **http://localhost:8765** in
your browser. You land on the **Dashboard**:

![The Dashboard: the four detected tools at the top, then the Quick process shortcut, your cases and the most recent jobs](img/panel/dashboard.png)

The Dashboard is the panel's home page. Four things are worth knowing:

* **The four chips at the top** (`DFNWORKS`, `LAGRIT`, `GEOS`, `MFRONT`) are the
  panel telling you what it found on this machine. Green means ready. If one is
  red, that stage cannot run yet — Step 2 fixes it.
* **Quick process** — the one-page "drop files in, get results out" shortcut
  (Step 11).
* **Cases** — every case you own, with `open`, `download` and `delete`. This is
  where the work happens.
* **Recent jobs** — the last runs across all cases, with their status.

> **Port already in use?** The panel stops with a clear message and suggests the
> next port. Run `python run_panel.py --port 8766` and open that address instead.

---

## Step 2 — Tell the panel where things are (Settings, once)

Click **Settings** in the top bar. You only do this once per machine.

![The Settings page: paths, backends and docker images, with the resolved status line underneath](img/panel/settings.png)

Fill it in like this (the values in *italics* are the recommended ones for a
Windows machine that uses Docker):

| Field | What to put |
|---|---|
| dfnWorks repository | the folder that contains `pydfnworks` (e.g. `C:\dfn-project\dfnWorks`) |
| LaGriT executable | leave **empty** — the docker backend supplies LaGriT |
| GEOS executable | leave **empty** — the docker backend supplies the solver |
| Python for dfnWorks | leave **empty** to reuse the panel's Python |
| dfnWorks backend | *docker* |
| dfnWorks docker image | *ees16/dfnworks:latest* |
| GEOS backend | *docker* |
| GEOS docker image | leave **empty** — the panel auto-detects a locally built `dfn-geos:*` image |
| Material libraries backend | *auto* (uses the `dfn-materials:1.0` image when present) |
| Prepend compat/vendor | keep **checked** |

Click **Save**. You are returned to the Dashboard and the chips at the top now
show the tools the panel resolved. From now on, every stage runs inside Docker:
nothing else to install.

---

## Step 3 — Create your first case

A **case** is one model: its parameters, its files, its outputs and its job
history, all in one folder. Back on the Dashboard, click **＋ New case**.

![The New case form: name, description, the box size, the mesh size, seed, threads, the DFM checkbox and the two optional JSON fields](img/panel/new-case-form.png)

Fill it in with the sample values:

| Field | Value | Why |
|---|---|---|
| Name | `flagship` | letters, digits, `-` and `_` only — it becomes the folder name |
| Description | `four-fracture sample` | free text, just for you |
| Domain X / Y / Z (m) | `1` / `1` / `1` | a 1 m cube, centred on the origin |
| Mesh h (m) | `0.1` | triangle edge length — smaller means finer and slower |
| Seed | `42` | fixes the randomness, so runs repeat exactly |
| Threads | `4` | how many cores the mesher may use |
| Also build conforming fracture–matrix DFM mesh | **checked** | the converter in Step 6 needs it |
| Stochastic families (JSON) | `[]` | this sample has no random fractures |
| User fractures (JSON) | the block below | the four hand-placed fractures |

Paste this into **User fractures**:

```json
[
 {"shape": "rect", "radii": 0.6, "translation": [-0.4, 0, 0],
  "normal": [0, 0, 1], "permeability": 1e-12},
 {"shape": "rect", "radii": 1.0, "aspect_ratio": 0.65,
  "translation": [0, 0, 0], "normal": [1, 0, 0], "permeability": 1e-12},
 {"shape": "rect", "radii": 0.6, "translation": [0.4, 0, 0.2],
  "normal": [0, 0, 1], "permeability": 2e-12},
 {"shape": "rect", "radii": 0.6, "translation": [0.4, 0, -0.2],
  "normal": [0, 0, 1], "permeability": 1e-12}
]
```

Click **Create**. The panel makes `cases/flagship/` and opens the case page.

> **Not comfortable with JSON?** You never have to type it: leave the two JSON
> boxes empty, click **Create**, then use **✎ Edit DFN** on the case page to add
> the same four fractures as table rows (Step 10). The two routes write the same
> parameters.

---

## Step 4 — The case page, area by area

This is the screen you will live in. Everything the panel does to your model
happens from here.

![The case page: the case header and download buttons, the three pipeline buttons, and the parameters the case was created with](img/panel/case-page.png)

| Area | What it is |
|---|---|
| **Header** | case name and description, **✎ Edit DFN**, and the three downloads: **⬇ Full mesh (.inp)**, **⬇ dfnWorks output (.zip)**, **⬇ Results (.zip)** |
| **Pipeline** | the three stage buttons — the actual work (Steps 5–7) |
| **Parameters** | the values the case was created with, so you can check them at a glance |
| **Fracture network preview** | your network drawn in the XY, XZ and YZ planes |
| **Upload input files** | send files into the case (Step 14) |
| **Jobs** | one row per run: stage, status, duration, **log**, **cancel** |
| **Artifacts** | the notable outputs each successful stage registered, ready to preview or download |
| **Files** | the complete folder tree of the case |

The three stage buttons are the heart of it:

![The three pipeline stages: 1 dfnWorks mesh, 2 Convert to GEOS, 3 Run GEOS](img/panel/pipeline.png)

```
   ┌──────────────────────┐   ┌──────────────────────┐   ┌─────────────────┐
   │ 1 · dfnWorks mesh    │ → │ 2 · Convert → GEOS   │ → │ 3 · Run GEOS    │
   │ generate + mesh the  │   │ translate to VTK     │   │ coupled flow in │
   │ fracture network     │   │ files + XML decks    │   │ matrix + fracs  │
   └──────────────────────┘   └──────────────────────┘   └─────────────────┘
```

Click them **in order**. Each click starts a background **job**: the page never
freezes, you can close the tab, and you can always come back.

---

## Step 5 — Stage 1: build the mesh

Click **1 · dfnWorks mesh**. A new row appears under **Jobs** with status
`queued`, then `running`, then `done`.

![The Jobs table after the three stages: one row per run, with status, backend, duration and a log link](img/panel/jobs.png)

What happens inside, in plain words: dfnWorks throws the four fractures into the
box (`dfnGen`), cuts them into triangles (`LaGriT`) and then builds a
*conforming* tetrahedral mesh of the rock around them — a mesh whose elements
stop exactly at the fracture surfaces, so the fractures become real faces in the
rock. That is what the DFM checkbox in Step 3 asked for.

**Watch it:** click **log** on the job row to follow the run live.

![A job log page: the full output of the run, refreshed while it is going, with a copy button](img/panel/job-log.png)

**When it is done** the row turns green and the Artifacts table fills up with
what it produced: `full_mesh.inp`, `full_mesh.uge`, `params.txt`, `poly_info.dat`
and the conforming `dfm_mesh/dfm_tet_mesh.inp`.

![The Artifacts table: every notable output of the finished stages, one click away](img/panel/artifacts.png)

**Typical first-run problems** (all of them are in Step 15 with the fix):
*no intersecting fractures*, *MO DOES NOT EXIST*, or an empty fracture family
usually mean the network is too sparse or too small for the box.

---

## Step 6 — Stage 2: convert to GEOS

Click **2 · Convert → GEOS**. This stage is fast (about a second) and needs no
Docker — it is pure Python.

It reads the meshes from Stage 1 and writes GEOS' own input format:

* `geos_case/case.vtm` — the rock matrix plus the explicit fracture surfaces,
* `geos_case/main.vtu` and `geos_case/fracture.vtu` — the same, separately,
* `geos_case/geos_dfn_fractures.xml` — the *conforming* GEOS deck,
* `geos_case_edfm/geos_dfn_edfm.xml` — the **EDFM** deck: instead of meshing
  around the fractures, it hands GEOS the fracture polygons and lets the solver
  build the connection. This is the deck the sample runs.

Click the deck name in **Artifacts** to read it in the browser:

![Previewing a generated GEOS deck inside the panel, with a copy button at the top](img/panel/file-preview.png)

---

## Step 7 — Stage 3: run GEOS

Click **3 · Run GEOS**. The panel runs the EDFM deck from Stage 2 in the GEOS
Docker image — a coupled single-phase flow calculation with the fracture
network embedded in the rock.

On the sample this takes **under a minute**. When it finishes, the Artifacts
table gains a time series:

* `dfn_edfm.pvd` — the index of every time step,
* `dfn_edfm/000000/…/RockMatrix/rank_0.vtu` — the rock at step 0,
* `dfn_edfm/000000/…/Fracture/rank_0.vtu` — the fractures at step 0,
* and one folder per step after that (`000010`, `000020`, … `000050`).

In the log you can check the run really converged: every step prints
`Linear Solver | Success | Iterations: n`, and the summary at the end shows
`50` time steps and `0` failures.

> **If Stage 3 says "GEOS is not configured"**: go back to Step 2 and set
> *GEOS backend* to `docker`. If you have not built the solver image yet, the
> mesh and the decks from Stages 1–2 are still complete and useful — the
> simulation is optional.

---

## Step 8 — Take the results out

Three buttons in the case header, three different bundles:

| Button | Contains | Use it when |
|---|---|---|
| **⬇ Full mesh (.inp)** | just the final surface mesh | you want the mesh in another tool |
| **⬇ dfnWorks output (.zip)** | the whole `output/` folder: mesh, `polys/`, `params.txt`, DFM mesh | you want to re-mesh elsewhere |
| **⬇ Results (.zip)** | everything — inputs, meshes, decks and the GEOS time series | you want the complete case in one file |

Your browser saves the ZIP to the Downloads folder. Unzip it anywhere; the case
folder structure is preserved, so `dfn_edfm.pvd` sits next to the `.vtu` files
it refers to.

---

## Step 9 — Look at the simulation in ParaView

The `.vtu`/`.pvd` files are data, not pictures — opening them in a browser shows
XML text, which is correct. To *see* the result, install ParaView (free) and:

1. **File → Open** → choose `dfn_edfm.pvd` → **Apply**.
2. The pipeline tree on the left now shows two regions:
   `matrix/Level0/RockMatrix` and `matrix/Level0/Fracture`.
3. Press **▶** (or drag the time slider) — steps `000000 … 000050` are
   t = 0 … 50 000 s.
4. Select a region and colour it by **`pressure`**. Use *Rescale to data range
   over all time steps* so colours stay comparable while you animate.
5. Select **Fracture** and colour by `pressure` or `elementAperture` — they are
   2-D elements embedded in the rock; switch to **Surface With Edges** to see
   them.
6. **Empty colour list?** GEOS writes *cell* data — toggle the Point/Cell
   selector next to the array dropdown.

---

## Step 10 — Change the network: the DFN designer (✎ Edit DFN)

Click **✎ Edit DFN** in the case header. This is the structured editor for the
network — no JSON required.

![The DFN designer: model dimensions, the stochastic families table, the user fractures table and a live preview](img/panel/designer.png)

* **Model** — domain X/Y/Z, mesh size `h`, seed, threads, the DFM checkbox, and
  *nPoly* (the number of fractures dfnGen will generate).
* **Stochastic families** — rows describing random fracture sets: shape,
  distribution (`constant`, `log_normal`, `tpl`, `exp`), size, aspect,
  probability, orientation (trend/plunge), kappa and beta rotation.
  Probabilities are relative weights — they do not need to sum to 1.
* **User fractures** — rows for exact fractures: shape, radius, aspect ratio,
  centre, normal vector and permeability. These are the four rows of our sample.
* **The preview** on the right redraws as you type, so you can judge size,
  orientation and density *before* spending a meshing run.

Three buttons: **💾 Save** (keeps the parameters; the next mesh run uses them),
**💾 Save & run mesh** (saves and starts Stage 1 immediately), and
**↺ Reset to defaults**.

**Starting from an existing deck:** on the case page, upload a dfnGen `.dat`
input (every dfnWorks run writes `output_dfnGen_input_clean.dat` next to its
results). The panel parses it and opens this editor pre-filled with that model —
domain, `h`, seed, `nPoly` and every family — ready to tweak and re-run.

---

## Step 11 — The one-page route: Quick process

If you do not want to configure anything, **Quick process** does upload →
run → download in a single screen.

![The Quick process page: a name, a drop area and an action selector](img/panel/quick-process.png)

1. Drag in **a single GEOS XML deck**, a **ZIP** of a dfnWorks output folder, or
   a handful of **loose files**.
2. Optionally name the case; leave the action on **Auto-detect**.
3. Click **Process**. The panel inspects what you gave it and runs the right
   stage(s) by itself:

| It finds | It runs |
|---|---|
| `full_mesh.inp` / `params.txt` / `polys/` / `dfm_mesh/…` | convert → GEOS case + decks |
| a runnable GEOS `*.xml` (self-contained, or with its mesh files) | run GEOS on that deck |
| `dfn_driver.py` / `input_generator.dat` / `case_params.json` | mesh → convert (→ GEOS if configured) |
| nothing it recognises | the full pipeline |

4. You land on the new case page; when the jobs are green, take
   **⬇ Results (.zip)**.

A single self-contained deck such as `geos_dfn_edfm.xml` is enough — no ZIP
needed.

---

## Step 12 — External material models (Materials)

Everything so far used GEOS' built-in rock models. The **Materials** page is
where the *external* constitutive libraries live: models written in MFront and
compiled into shared libraries that GEOS loads at run time.

![The Materials page: toolchain detection, the Hoek–Brown model, compiling your own behaviour, the installed behaviours and the GEOS deck snippets](img/panel/materials-toolchain.png)

| Area | What you do there |
|---|---|
| **Toolchain** | the panel reports which of MFront, MTest, the MGIS Python bindings and Marmot it found, with the version — and an install hint for whatever is missing |
| **Hoek–Brown model** | one click fetches the OpenGeoSys `HoekBrownC2` behaviour, compiles it and verifies it with MTest — no OpenGeoSys installation needed |
| **Compile your own behaviour** | upload or paste any `.mfront` source; the panel compiles it through the MFront *generic* interface and shows the library, the compiler log and the MGIS interface (gradients, material properties, state variables) |
| **Behaviours in the install prefix** | every behaviour library already installed — for example everything built from MFrontGallery — each with an **inspect** button that lists its interface |
| **GEOS deck section** | generates the `<Constitutive>` XML block that binds an external model into a GEOS deck — an **MFront** behaviour (plus an MTest deck to verify it) or a **Marmot** model |

![The Hoek–Brown area: fetch, compile and verify in three buttons](img/panel/materials-hoekbrown.png)

![Compile your own behaviour: paste a source, get the library, the log and the MGIS interface](img/panel/materials-compile.png)

![The behaviours found in the install prefix, each with an inspect button](img/panel/materials-behaviours.png)

![The GEOS deck section: the MFront form (behaviour, library, properties) and the Marmot form (model, flat property list)](img/panel/materials-deck-section.png)

On Windows the toolchain always comes from the **`dfn-materials:1.0`** Docker
image (built by `docker\build_geos_mat_image.ps1`), so you do not install MFront
by hand. The panel mounts its `materials/` folder into the container and runs
every compile there. The dfnWorks → GEOS pipeline is unaffected: this page adds
models *for* GEOS, it does not change the mesh or the decks — **Step 13** shows
how to actually run GEOS with one of them.

---

## Step 13 — Use these models inside a GEOS run

Step 12 *prepares* models. This step is the other half: making GEOS load them.
It needs one extra Docker image.

### 13.1 The image that can load external models

GEOS only understands `<MFront>` and `<Marmot>` if it was **built** with the
external-material interface — that build is the **`dfn-geos-mat:1.0`** image:

| | |
|---|---|
| Built by | `docker\build_geos_mat_image.ps1` (Windows) or `docker/build_geos_mat_image.sh` (Linux) |
| Contains | TFEL/MFront 5.1.0 + MGIS 3.1, GEOS + the `<MFront>` patch, Marmot, the Hoek–Brown behaviour |
| Build flags | `ENABLE_MFRONT=ON` with `MFRONT_PREFIX`, `ENABLE_MARMOT=ON` with `MARMOT_PREFIX` |
| Costs | 45–60 minutes and ~8 GB of disk, once |

You do **not** have to point the panel at it: when `dfn-geos-mat:1.0` exists the
panel prefers it over `dfn-geos:1.1` automatically, so Stage 3 (Step 7) runs
with the external models available. Rebuilding the case is not needed — the
mesh and the decks are unchanged.

### 13.2 Bind a model into a deck

Use the two forms from Step 12. **Generate `<MFront>` section + MTest deck**
gives you the `<Constitutive>` entry *and* the MTest deck that verifies the
behaviour on its own:

![The generated MFront section: the <Constitutive> entry plus the MTest deck that verifies it](img/panel/materials-mfront-generated.png)

**Generate `<Marmot>` section** gives you the Marmot equivalent:

![The generated Marmot section: a <Marmot> entry with the model and its flat property list](img/panel/materials-marmot-generated.png)

Paste the block into your deck's `<Constitutive>` section and re-run Stage 3 —
or run that deck directly in the image:

```bash
docker run --rm -v "$PWD":/app -w /app dfn-geos-mat:1.0 \
    /opt/geos/bin/geosx -i /app/geos_case_edfm/geos_dfn_edfm.xml
```

Two contracts, both written for you by the panel:

* **MFront** takes a behaviour *name*, a *library path*, and properties as
  `Name:value;Name:value` — `materialProperties="YoungModulus:2e10;PoissonRatio:0.25"`.
* **Marmot** takes a *model* name and a **flat list of numbers, in the order
  that model expects them** — `materialProperties="2e10;0.25"`.

> **Units matter.** The OpenGeoSys Hoek–Brown behaviour carries an absolute
> solver tolerance, so it is only well behaved while the stresses are O(1): the
> benchmark — and the MTest deck the panel generates — use **MPa**. The same
> material set in Pa makes the return mapping fail to converge.

### 13.3 The proof it works: the acceptance tests

The repository ships the tests that verified this interface; they run inside the
same image:

| Test | What it proves | Pass criterion | Where |
|---|---|---|---|
| **T1** | the `<MFront>` adapter reproduces GEOS' built-in `ElasticIsotropic` | 1e-9 relative (machine precision) | `geos-tests/stage2` |
| **T2** | Hoek–Brown through the adapter matches its own MTest result, hydrostatic path | 1e-4 relative of 0.139535 MPa | `geos-tests/stage2` |
| **T2b** | the same on three confined stress paths, MTest run side by side | 1e-4 relative | `geos-tests/stage2` |
| **T6** | `<Marmot>` + Marmot's `LinearElastic` inside GEOS | stress agreement; skipped cleanly when the build has no Marmot | `geos-tests/stage2` |
| **T3** | Hoek–Brown in a **full simulation**: the OGS circular-hole geometry (T3a/T3b/T3c) | the hole relieves, the far field stays elastic | `geos-tests/stage3` |

Run them yourself:

```bash
docker run --rm -v "$PWD/geos-tests/stage2":/tests \
    dfn-geos-mat:1.0 bash /tests/run_stage2.sh

docker run --rm -v "$PWD/geos-tests/stage3":/tests \
    -e GEOSX=/opt/geos/bin/geosx \
    -e HB_LIB=/opt/materials/hoek_brown/libHoekBrownC2.so \
    dfn-geos-mat:1.0 bash /tests/run_t3.sh
```

The recorded output — T1/T2/T2b/T6, the T3 acceptance checks and the compiled
Hoek–Brown library — is in `docs/STAGE2_VERIFICATION.md` and in
`samples/flagship/marmot_tests/`, and `samples/flagship_report.py` re-runs the
whole suite end to end.

### 13.4 A different model per layer (per-region constitutive models)

GEOS assigns constitutive models **per element region**: every
`CellElementRegion` (a layer or zone of the mesh) has its own `materialList`,
so one deck can run built-in GEOS, Marmot and MFront models in different
layers at the same time. The panel reads and drives that.

* **See what each layer uses.** On a case page the **Constitutive review**
  table lists every region, the constitutive model it uses, that model's
  parameter values and an *OK for run* / *needs changes* verdict.

* **Confirm or change it.** The **Assign constitutive model per region** table
  has one row per solid: pick the backend (built-in / Marmot / MFront) and,
  for the external backends, the model or behaviour and the property values.
  *Save assignments* stores the choices on the case. Layers that share a solid
  share a row, and *All built-in / All Marmot / All MFront* set every row at
  once, so a 100-layer deck stays manageable.

* **Start from a layered deck.** The **Layered model** page (`/layers`) builds
  a solid-mechanics deck with one element region per layer from a simple list
  of thicknesses — `4,4,4,4,4` for 20 m of five 4 m layers — and creates a case
  from it.

When the GEOS stage runs, each solid is rewritten to the backend it names,
producing a `<deck>__regions.xml` variant next to your upload (which is never
modified); every MFront behaviour library is staged next to the deck (a case
may use several), and the per-region report of the deck that will actually run
is written to `logs/constitutive_review.md`. A layer left as *built-in* keeps
its original GEOS model untouched.

> **Verified end to end.** A generated five-layer column with layer 1 on
> MFront, layers 2 and 5 built-in, and layers 3–4 on Marmot runs cleanly in the
> `dfn-geos-mat` image (`conversion/layers.py` builds the deck,
> `panel/constitutive.py` rewrites it).

---

## Step 14 — Files: upload, preview, download, delete

The bottom of the case page is the case's folder tree.

* **Upload input files** — send files *into* the case. Use the
  *Sub-directory* field to choose where they land (for example `geos_case`, or
  `output/dfm_mesh` when you bring your own mesh). A dfnGen `.dat` deck opens
  the designer pre-filled; a GEOS XML becomes the Stage-3 default.
* **Artifacts** — the curated list of stage outputs (Steps 5–7).
* **Files** — the raw tree: `output/`, `dfm_mesh/`, `geos_case/`,
  `geos_case_edfm/`, `dfn_edfm/`, `logs/` and your uploads. Click a file to
  **preview** it, `raw` to download it, `del` to remove it.

Every preview page has a **⧉ Copy** button, and so does every job log — handy
when you want to paste a compiler error into a chat or an issue.

---

## Step 15 — When something goes wrong

| What you see | What it means / what to do |
|---|---|
| Browser shows gibberish instead of the panel | the port belongs to another program — restart with `--port 9000` and open that |
| `cannot listen on port 8765` | same thing; the message prints the next port to try |
| Stage 1: *no intersecting fractures* | the network is too sparse for the box: enlarge the fractures, add more, or shrink the domain |
| Stage 1: *No fractures in the network are in the requested family* | dfnGen dropped the isolated fractures and left a family empty — raise *nPoly* or the family size |
| Stage 1: *MO DOES NOT EXIST: mo_poisson_pts* | you are using a released LaGriT binary — use the Docker backend |
| Stage 1: *Missing percent of mesh is larger than tolerance* | the conforming mesh lost slivers — refine `h` (smaller) |
| Stage 1: *Provided value of h is greater 1/10th the minimum fracture size* | lower `h`, or accept a coarse test mesh |
| Stage 3: *GEOS is not configured* | set *GEOS backend* = `docker` in Settings (Step 2) |
| Stage 3: *needs files that are not in this case* | upload the files the log names next to the XML deck |
| Opening `.pvd` / `.vtu` shows XML text | that is correct — those are data files, open them in ParaView (Step 9) |
| `docker: permission denied` | add your user to the `docker` group and log back in, or run the panel with sufficient rights |

The **log** link on any job row is the first place to look: it holds the
complete output of that run, even after it failed.

---

## Step 16 — The same thing without the browser (optional)

Every panel action has a script equivalent, for when you want to automate it:

```bash
# Stage 1 (docker backend)
docker run --rm -v "$PWD":/app -w /app ees16/dfnworks:latest \
    python3 /app/poc/run_dfn_example.py

# Stage 2
python conversion/dfn_to_geos.py --dfm-dir poc/output/dfm_mesh --out poc/geos_case
python conversion/poly_to_geos_edfm.py --job-dir poc/output --out poc/geos_case_edfm

# Stage 3
docker run --rm -v "$PWD":/app -w /app --user "$(id -u):$(id -g)" \
    dfn-geos:1.1 /opt/geos/bin/geosx -i /app/geos_case_edfm/geos_dfn_edfm.xml
```

---

## Where everything lives on disk

```
dfn-geos-workbench/
├── run_panel.py            the panel's entry point
├── config.json             what you set on the Settings page
├── panel.db                cases, jobs and artifacts (SQLite)
├── cases/<case-name>/      one folder per case
│   ├── dfn_driver.py       the dfnWorks driver the panel generates
│   ├── output/             dfnGen/LaGriT results + dfm_mesh/
│   ├── geos_case/          conforming VTK + XML deck
│   ├── geos_case_edfm/     EDFM XML deck
│   ├── dfn_edfm/           the GEOS time series
│   └── logs/job_N.log      one log per job
├── materials/              compiled behaviours + the Hoek–Brown model
└── samples/flagship/       the sample this guide walks through
```

You can work with all of it from the shell or an editor — the panel only reads
and writes these ordinary files.

---

## Mini glossary

| Term | Meaning |
|---|---|
| **DFN** | discrete fracture network — the fractures as explicit surfaces in the rock |
| **dfnGen** | the dfnWorks step that *generates* the fractures |
| **LaGriT** | the meshing engine dfnWorks uses |
| **DFM mesh** | a mesh whose elements conform to the fracture surfaces |
| **EDFM** | embedded discrete fracture model — fractures as 2-D elements inside a normal matrix mesh |
| **deck** | a GEOS input file (XML) that says what to simulate |
| **job** | one run of one stage, with its own log |
| **artifact** | a file a stage produced that the panel considers notable |
| **TFEL / MFront / MGIS** | the toolchain for writing constitutive models outside GEOS |
| **Marmot** | a library of such models |
| **element region** | a named group of cells (a layer or zone) that shares one material list |
| **per-region constitutive model** | giving each element region its own model (built-in, Marmot or MFront) in one deck |

---

*Built from the workbench's own sample (`samples/flagship`) — every screenshot
in this guide was taken from the running panel displaying that case.*
