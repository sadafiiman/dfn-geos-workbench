# User Guide — working with the dfn–GEOS Workbench panel

> **New to the panel?** Start with
> [`PANEL_WALKTHROUGH.pdf`](PANEL_WALKTHROUGH.pdf) — a click-by-click,
> screenshot-by-screenshot guide that builds the shipped sample case from
> scratch and covers every screen. This document is the full reference:
> every screen, every stage, and what to do with the files you get.
>
> **On Windows?** Read the 5-page
> [`TUTORIAL_windows.pdf`](TUTORIAL_windows.pdf) first — it is the short
> copy-and-run walkthrough.

The panel is a small web app that manages **cases** for the
dfnWorks → GEOS integration. Each case owns its input parameters, input
files, output files and job history, and offers a three-stage pipeline:

```
   ┌──────────────────────┐   ┌──────────────────────┐   ┌─────────────────┐
   │ 1 · dfnWorks mesh    │ → │ 2 · Convert → GEOS   │ → │ 3 · Run GEOS    │
   │ dfnGen → LaGriT →    │   │ UCD → VTK multi-block│   │ coupled flow in │
   │ full_mesh(.uge) +    │   │ main.vtu + fracture  │   │ matrix + frac-  │
   │ DFM mesh + facets    │   │ .vtu + XML decks     │   │ tures → *.pvd   │
   └──────────────────────┘   └──────────────────────┘   └─────────────────┘
```

* **Stage 1** runs dfnWorks — natively, or inside the official
  `ees16/dfnworks` docker image (recommended, especially on Windows).
* **Stage 2** always runs locally; it needs only Python + numpy.
* **Stage 3** runs the deck with a compiled GEOS binary *or* a GEOS docker
  image (see §3). It is optional: stages 1–2 already produce the complete
  model.

---

## 0. The simplest way — *Quick process* (upload → results)

If you just want to feed files in and get results out, skip the manual steps
below and use **Quick process** in the top bar:

1. **Pack your files — or don't.** You can upload:
   - a single **GEOS XML deck** (best if the deck is self-contained, e.g. the
     EDFM `geos_dfn_edfm.xml` this panel generates — it builds its own matrix
     mesh, so nothing else is needed);
   - a **ZIP** of a dfnWorks output folder (`full_mesh.inp`, `params.txt`,
     `polys/`, optionally `dfm_mesh/`), your own driver/inputs, or a GEOS
     XML + mesh files;
   - just a few **loose files** (dfnWorks-like files are placed in `output/`
     automatically).
   A zip whose contents sit inside one top-level folder is fine (the folder is
   stripped).
2. **Open Quick process** → optionally give a name → choose
   *Auto-detect* (default) → **Process**.
3. The panel inspects the upload and **runs the right stage(s) by itself**:

   | Found in the upload | Pipeline run |
   |---|---|
   | `full_mesh.inp` / `params.txt` / `polys/` / `dfm_mesh/…` | **convert** → GEOS case + XML deck(s) |
   | a runnable GEOS `*.xml` (self-contained, or uploaded with its mesh/tables) | **run GEOS** on that exact deck |
   | `dfn_driver.py` / `input_generator.dat` / `case_params.json` | **dfnWorks mesh → convert** (→ GEOS if configured) |
   | nothing recognised | full pipeline |

   Stages run **chained**: when one finishes successfully the next starts
   automatically. The case page auto-refreshes while jobs are running.
4. **Download the result** with the **⬇ Download results (.zip)** button on
   the case page. The archive contains your uploaded inputs *and* the
   generated `geos_case/` (`case.vtm`, `main.vtu`, `fracture.vtu`,
   `geos_dfn_fractures.xml`) plus the EDFM deck
   (`geos_case_edfm/geos_dfn_edfm.xml`, the runnable one), plus the GEOS
   results (`*.pvd` + per-step `*.vtu`) when stage 3 ran.

That's the whole loop: **one deck (or one ZIP) in → ZIP out**. Everything below
is the manual route when you want to control parameters or inspect each stage.

---

## 1. The panel, screen by screen

The top bar is always visible:

| Item | What it is |
|---|---|
| **dfn–GEOS Workbench** | the title; clicking it returns to the Dashboard |
| **Quick process** | the one-page upload → run → download screen (§0) |
| **Materials** | external constitutive material libraries (MFront/MGIS · Marmot) — §1.7 |
| **＋ New case** | the manual case-creation form (§4) |
| **Settings** | paths, backends and docker images — set once (§3) |
| **Docs** | renders this guide inside the browser |

### 1.1 Dashboard

Lists every case with its name, description, creation time and the status of
its last job. Under the title it prints the **three resolved paths**
(dfnWorks repository, GEOS executable, python) so you can see immediately
whether configuration was picked up. Buttons per case: **open**, **download
results (.zip)**, **delete**.

### 1.2 Quick process page

One form: *name* (optional), a file drop area (a single XML deck, a ZIP, or
several loose files), an *action* selector (*Auto-detect* is the default;
*Convert only*, *Full pipeline*, *Run GEOS only* force a specific path), a
**constitutive model** selector and a **Process** button. Submitting creates
the case, extracts the upload and starts the chained jobs. You land directly
on the new case page.

The *constitutive model* selector chooses how the GEOS deck's
`<Constitutive>` block is treated (§7E):

| Choice | What happens |
|---|---|
| **Built-in GEOS** (default) | the deck runs exactly as uploaded |
| **Marmot** | the deck's solid model is replaced by `<Marmot>` (name kept); give a Marmot model (`LinearElastic`) and properties, or leave the properties blank to map the deck's elastic moduli (`E;nu`) |
| **MFront** | the solid model is replaced by `<MFront>` with a behaviour library — **none of that needs you**: the panel compiles its built-in linear-elastic behaviour on first use and caches it. The optional fields pick a different behaviour (a compiled one, or the OGS Hoek–Brown that ships in the solver image); *Fill the OGS Hoek–Brown properties* fills the reference set |

Marmot/MFront cases are rewritten as a `*__marmot.xml` / `*__mfront.xml`
variant next to the original deck (which is never modified) and run in the
GEOS build that has the external models (`dfn-geos-mat`, Settings). With no
such image the panel refuses to start the run and says so, rather than
failing mid-simulation.

A single self-contained deck is a supported upload: drop `geos_dfn_edfm.xml`
(or any deck that generates its own mesh) and the panel runs GEOS straight
away — no zip, no other files.

### 1.3 New case page

The manual form: name, description, domain size, mesh size `h`, seed,
threads, the DFM checkbox and the two optional JSON inputs. See §4 for each
field. **Create** makes `cases/<name>/` and opens the case page.

### 1.4 Case page

The working screen, top to bottom:

| Area | Contents |
|---|---|
| **Header** | case name/description, **✎ Edit DFN**, **⬇ Full mesh (.inp)**, **⬇ dfnWorks output (.zip)**, **⬇ Results (.zip)** |
| **Status banner** | only the **latest** job: a blocked/failed run shows its plain-language reason here; **once a later job succeeds the banner disappears** (no stale alerts). |
| **Pipeline** | the three stage buttons — `1 · dfnWorks mesh`, `2 · Convert → GEOS`, `3 · Run GEOS` |
| **Assign constitutive model per region** | one row per **constitutive entry**: backend (built-in/Marmot/MFront) + model/behaviour/properties, and **editable parameters** for built-in entries — every layer's model and values are applied at the GEOS stage |
| **Jobs** | one row per run: stage, status, duration, return code, **log** link, **cancel** |
| **Results** | **one row per successful GEOS run**, by model (`Built-in` · `Marmot · …` · `MFront · …` · `Mixed`): the ParaView `.pvd`, output count, when, the job log and `run_geos.sh`, plus **⬇ Download results (.zip)**. With no run yet but a deck present, it shows the ready state and an **⬇ Inputs (.zip)** button. |
| **Constitutive model / Compatibility / review** | the active family + each family's saved settings, the up-front verdicts, and the per-region review |
| **Parameters (JSON)** *(collapsed)* | the full case parameters |
| **Upload input files** *(collapsed)* | send files into the case — a **sub-directory** keeps a deck and its includes together (every file of the request lands in it); a dfnGen `.dat` deck pre-fills the DFN editor, a GEOS XML deck becomes the stage-3 default |
| **Files** *(collapsed)* | the complete case tree with preview / `raw` download / `del` |
| **Fracture network preview** | the network as SVG (XY / XZ / YZ) |

Each model's run writes its **own** ParaView time series
(`…__builtin.pvd` / `…__marmot.pvd` / `…__mfront.pvd` / `…__regions.pvd`), so
the results ZIP keeps every run — open the suffix that matches the model you
want (see §11).

The three downloads are deliberately separate: **Full mesh** is just
`full_mesh.inp` (the final surface mesh), **dfnWorks output** bundles the
whole `output/` folder (mesh `.inp`/`.uge`, `polys/`, `params.txt`, DFM mesh)
without the GEOS results, and **Results** is the entire case.

Buttons are independent: you may run stage 2 on a mesh produced earlier, or
re-run only stage 3 after changing a deck. Jobs never block the page.

### 1.5 Settings page

One form for every path and backend (§3), including *Material libraries
backend* (`auto|native|docker`, §1.7) and its docker image, plus the
*Prepend compat/vendor* checkbox. **Save** writes `config.json` next to the
panel and returns you to the Dashboard. The material-library status line
under the form shows which route is active and which tools were found.

### 1.6 Log page

Full stdout+stderr of one job, auto-refreshing while it runs. This is the
first place to look when a stage fails — the panel also stores the tail of
the log in the job row. A **⧉ Copy log** button copies the whole log to the
clipboard; the same copy button appears on every file preview in the panel
(job logs, dfnGen decks, driver scripts, …).

### 1.7 Materials page

The screen for the **external constitutive material libraries** (MFront/MGIS
· Marmot — the Task-2 extension). Four areas:

| Area | What it does |
|---|---|
| **Toolchain** | live detection of TFEL/MFront (+version), MTest, the MGIS python bindings and Marmot, with install hints when something is missing |
| **Hoek–Brown** | fetch → compile → verify-with-MTest of the OpenGeoSys `HoekBrownC2` model (BSD-3-Clause) — no OpenGeoSys install required |
| **Compile your own behaviour** | upload or paste any `.mfront` source; the panel compiles it through the MFront *generic* interface and shows the library, the compiler log and the MGIS interface (gradients / material properties / state variables) |
| **Behaviours in the install prefix** | every behaviour library found in the TFEL/MGIS prefix — e.g. everything built from **MFrontGallery** — with an *inspect* button that lists its MGIS interface |
| **GEOS deck section** | generates the `<Constitutive>` entry (and an MTest deck) that binds a compiled behaviour into a GEOS deck |

Everything is stored under `materials/` next to the cases. The toolchain
itself is either installed natively (`setup_materials_ubuntu.sh`,
Ubuntu/WSL2) or, **on Windows always**, provided as the docker image
`dfn-materials:1.0` (Docker Desktop — the same route as dfnWorks and GEOS
here; the panel mounts `materials/` at `/work`). *Settings → Material
libraries* selects `auto|native|docker`. Beginner click-by-click in
[`MATERIAL_LIBRARIES.md`](MATERIAL_LIBRARIES.md), full reference in
[`MATERIAL_LIBRARIES.md`](MATERIAL_LIBRARIES.md). The dfnWorks→GEOS pipeline
is not affected; loading these models *inside GEOS* is the implemented
Stage-2/3 interface (`geos-extension/`, verified in
[`VERIFICATION.md`](VERIFICATION.md)), designed in
`report/constitutive_libraries_report.md`.

---

## 2. Start the panel

```bash
cd dfn-geos-workbench
python run_panel.py                 # default port 8765
# or: python run_panel.py --port 9000 --home /path/to/panel_data
```

The banner tells you exactly where it listens:

```
dfn-GEOS Workbench panel → http://localhost:8765
```

Open that address. Keep the terminal running; `Ctrl+C` stops the panel.

If the port is already used the panel **stops with a clear message** instead
of half-starting:

```
cannot listen on port 8765: [Errno 98] Address already in use
another program is already using it — try:
    python run_panel.py --port 8766
```

Runtime data (SQLite database, cases, logs) lives next to the code in
`panel.db` and `cases/` unless `--home` says otherwise.

## 3. Configure it once (Settings page)

Click **Settings** in the top bar and fill in:

| Field | What to put | Example |
|---|---|---|
| dfnWorks repository | path to your dfnWorks clone | `/home/you/dfnWorks` |
| LaGriT executable | a working `lagrit` binary (empty → docker is used) | *(empty)* |
| GEOS executable | path to a compiled `geosx` binary (**leave empty** with the docker backend) | *(empty)* |
| Python for dfnWorks | leave blank to use the panel's Python | *(blank)* |
| dfnWorks backend | `auto`, `native` or `docker` | `docker` |
| dfnWorks docker image | image used for the docker backend | `ees16/dfnworks:latest` |
| GEOS backend | `auto`, `native` or `docker` | `auto` |
| GEOS docker image | image containing `geosx`; **blank = auto-detect** a locally built `dfn-geos:*` image | `dfn-geos:1.1` |
| *Prepend compat/vendor* | keep checked unless your Python has the full pydfnworks dependencies | ✓ |

Click **Save**. The dashboard then shows the resolved paths.

**How `auto` decides.** `auto` uses a configured binary if one is set,
otherwise a docker image — the one named in Settings, or any `dfn-geos:*`
image that already exists locally. So after `setup_windows.ps1 -WithGeos`
you can leave *GEOS docker image* empty and the panel still finds
`dfn-geos:1.1`; it runs `/opt/geos/bin/geosx` inside it and never needs a
GEOS executable on the host.

> **Tip (recommended on any OS):** `docker pull ees16/dfnworks:latest` and set
> *dfnWorks backend* = `docker`. Stage 1 then needs no native LaGriT build
> (released LaGriT binaries do not support current dfnWorks).

## 4. Create a case

Dashboard → **＋ New case**. Fill in:

* **Name** — letters/digits/`-`/`_` only; becomes the folder name under `cases/`.
* **Description** — free text.
* **Domain X/Y/Z (m)** — the box size; it is centred on the origin, so
  `6 × 6 × 6` means x,y,z ∈ [−3, 3].
* **Mesh h (m)** — target triangle edge length. Smaller = finer mesh and
  slower. Start around `0.3 – 0.4` for a 6 m domain.
* **Seed** — fixes the random fracture network (reproducibility).
* **Threads** — LaGriT/dfnGen parallelism (`4` is fine on a laptop).
* **Also build conforming fracture–matrix DFM mesh** — keep checked if you
  want the *conformal* GEOS path (the converter needs it). Uncheck to only
  produce the DFN surface mesh.
* **Stochastic families (JSON, optional)** — leave empty for the default
  network (two orthogonal constant-size families, 24 fractures).
* **User fractures (JSON, optional)** — explicit rectangular fractures.

Create → you land on the case page.

### Input JSON formats

*Stochastic families* (list of objects):

```json
[
  {"distribution": "constant", "constant": 2.0, "probability": 1.0,
   "trend": 0.0, "plunge": 0.0, "aspect": 1.0, "kappa": 20.0},
  {"distribution": "constant", "constant": 2.0, "probability": 1.0,
   "trend": 35.0, "plunge": 90.0, "aspect": 1.0, "kappa": 20.0}
]
```

*User fractures* (list of objects):

```json
[
  {"radii": 2.0, "translation": [-1.6, 0, 0], "normal": [0, 0, 1]},
  {"radii": 2.0, "translation": [ 1.6, 0, 0], "normal": [0, 0, 1]}
]
```

⚠️ dfnGen/FRAM rules: an intersection **shorter than `h`** is rejected, and
so are fractures whose edges run **closer than `h`** to another fracture's
edge. Keep overlaps well above `h` — if a run ends with *"no intersecting
fractures"*, enlarge the fractures or reduce `h`.

## 4b. Edit the DFN — designer page (✎ Edit DFN)

You never need the JSON textareas: every case has a **✎ Edit DFN** button
that opens a structured editor. It is the right place to

* **change the model dimensions** (domain X/Y/Z) and mesh resolution `h`,
* set the **number of fractures** (*nPoly*) — the total count dfnGen accepts
  before stopping (leave blank for the default 24; it must be ≥ 1 whenever
  stochastic families are in play),
* add/remove **stochastic families** as table rows (shape, distribution
  `constant`/`log_normal`/`tpl`/`exp`, size, aspect, probability, trend/
  plunge, kappa, beta rotation). Probabilities are relative weights — they
  don't need to sum to 1, dfnGen rescales them automatically. **Kappa** (the
  Fisher orientation concentration) may be left blank and defaults to 20;
  dfnGen requires one value per family, so the panel always writes one.
* add/remove **user fractures** as table rows (shape, radius, aspect, exact
  center and normal vector, permeability).

Buttons: **💾 Save** keeps the parameters (the dfnWorks driver is
regenerated from them on the next mesh run); **💾 Save & run mesh** saves and
starts stage 1 immediately; **↺ Reset to defaults** (asks for confirmation)
restores the standard setup a new case gets — useful to abandon an imported
or experimental configuration. The page also shows a live **SVG preview** of
the network in the XY/XZ/YZ planes from the current parameters (user
fractures exact, families sampled with the case seed), so you can judge size,
orientation and density *before* spending a meshing run.

### Start from an existing dfnGen input

On the case page, upload a dfnGen **`.dat`** input deck (e.g. the
`output_dfnGen_input_clean.dat` dfnWorks writes next to every run). The panel
parses it and **redirects you to the editor pre-filled** with the model it
describes: domain, `h`, seed, boundary faces, `nPoly` and the per-family
arrays. Keys the panel does not model are listed below the form as read-only
reference; nothing is lost. Edit the count/network there, **Save & run mesh**,
and GEOS then processes the network as you defined it.

## 5. Run the pipeline — what each stage does

On the case page, click the three buttons in order. Each click creates a
**job** that runs in the background — the page never blocks.

### Stage 1 · dfnWorks mesh

| | |
|---|---|
| **Does** | generates the stochastic DFN (dfnGen/FRAM), meshes it with LaGriT, then builds the conforming DFM tetrahedral mesh |
| **Consumes** | the case parameters (domain, `h`, seed, threads, families/user fractures) |
| **Produces** | `output/full_mesh.inp` + `.uge` + `.stor`, `params.txt`, `poly_info.dat`, `materialid.dat`, `polys/`, and `output/dfm_mesh/dfm_tet_mesh.inp` + `facets_merged.inp` |
| **Time** | seconds (tiny networks) to minutes |
| **Verify** | job row turns **done**; the log ends with the node/element counts; the Artifacts table lists `full_mesh.inp` |
| **Typical failures** | *"no intersecting fractures"* (FRAM rules above), `MO DOES NOT EXIST: mo_poisson_pts` (released LaGriT → use docker), *"Missing percent of mesh is larger than tolerance"* (slivers; refine `h`) |

### Stage 2 · Convert → GEOS

| | |
|---|---|
| **Does** | translates the dfnWorks meshes into GEOS' VTK input: one multi-block file plus two XML decks |
| **Consumes** | `output/dfm_mesh/` (conforming) and `output/` (fracture polygons, for EDFM) |
| **Produces** | `geos_case/case.vtm`, `geos_case/main.vtu` (rock matrix, tetrahedra, region attribute + GlobalIds), `geos_case/fracture.vtu` (explicit fracture surfaces: triangles, `collocated_nodes`, `fracture_id`, `aperture`), `geos_case/geos_dfn_fractures.xml` (conformal deck) **and** `geos_case_edfm/geos_dfn_edfm.xml` (EDFM deck) |
| **Time** | seconds |
| **Verify** | log prints `matrix nodes / cells`, `fractures`, `fracture triangles`; the Artifacts table lists both decks |
| **Notes** | `fracture.vtu` keeps every fracture element that survived the DFM meshing (slivers at intersection lines can be dropped — the log reports the percentage) |

### Stage 3 · Run GEOS

| | |
|---|---|
| **Does** | runs a coupled single-phase flow simulation with the fracture network embedded in the rock matrix |
| **Consumes** | the decks from stage 2, plus the GEOS backend configured in Settings |
| **Produces** | a time series — `<name>.pvd` + `<name>/0000N0/matrix/Level0/{RockMatrix,Fracture}/rank_0.vtu` — with `pressure` and derived fields |
| **Time** | ~10 s for a small network; minutes for dense ones |
| **Verify** | job row **done**, return code 0; the Artifacts table lists the `.pvd` and several `.vtu`; each log line shows `Linear Solver | Success | Iterations: n` |
| **Deck choice** | the deck you uploaded (if any), then `geos_case_edfm/geos_dfn_edfm.xml` (proven end-to-end), then the conformal deck, then any runnable `*.xml` in the case |
| **If it fails** | *"GEOS is not configured"* → set the GEOS backend (§3) or build `dfn-geos:1.1`; a local image is detected automatically. If the deck needs mesh files you did not upload, the log names them. The model artifacts from stage 2 are complete and unaffected |

### Watching a job

Click **log** in the Jobs table (or the job number) to open the live log page;
it refreshes automatically while the job runs and reloads when it finishes.
**Cancel** stops a running job. Failed jobs keep their full log for diagnosis.

## 6. Files: upload, browse, preview, download

The case page has three file areas:

* **Upload input files** — send files *into* the case (e.g. your own
  `pflotran.in`, a custom GEOS XML, or a pre-computed `full_mesh.inp`). Use the
  *Sub-directory* field to place them, e.g. `geos_case` or `uploads`.
* **Artifacts** — the notable outputs registered automatically by each job
  (stage 1 lists the dfnWorks meshes, stage 2 the decks and VTK files,
  stage 3 the `.pvd`/`.vtu` results).
* **Files** — the complete case directory tree (`output/`, `geos_case/`,
  `logs/`, uploads…). Click a file to preview it (text formats) or `raw` to
  download it. `del` removes it.

Everything lives under `cases/<case-name>/` on disk, so you can also work
with it from the shell or an editor.

## 7. Typical end-to-end sessions

**A. Study a network and produce a GEOS case (no GEOS binary needed)**

```
Settings (once) → New case (6×6×6, h=0.35, DFM ✓)
→ "1 · dfnWorks mesh"   → wait for done
→ "2 · Convert → GEOS"  → wait for done
→ open Files ▸ geos_case ▸ geos_dfn_fractures.xml to preview the deck
→ download case.vtm / main.vtu / fracture.vtu for inspection (§10)
```

**B. Full simulation** — same, then (after configuring the GEOS backend)

```
→ "3 · Run GEOS" → wait for done → open dfn_edfm.pvd in ParaView (§10)
```

**C. Bring your own mesh** — create a case, upload a
`dfm_tet_mesh.inp` + `facets_merged.inp` into `output/dfm_mesh/` (using the
Sub-directory field), then run stage 2 only.

**D. Bring your own GEOS sample** — upload a folder of GEOS XML (e.g. a copy
of `GEOS/inputFiles/<category>/`) through **Quick process**; the panel
detects `*.xml` and runs stage 3 on the runnable deck. Decks that only
`<Included>` other files are skipped automatically.

**E. Run a GEOS sample with Marmot or MFront** — same upload, but set
*Constitutive model* to **Marmot** (or **MFront**) before **Process**.

That is the whole flow: **upload + pick the backend**. The panel does the rest
in the backend — it reads the deck's solid, converts its elastic moduli, writes
the `<Marmot>`/`<MFront>` element into a variant deck, and for MFront compiles
its built-in behaviour the first time (nothing to set up first).

* The deck's `<Constitutive>` solid model is replaced in place, keeping its
  `name`, so every solver and `ElementRegions` reference keeps working; the
  poromechanics wrapper is replaced too
  (`PorousElasticIsotropic` → `PorousMarmot` / `PorousMFront`). Fluids,
  porosity, permeability, contact and `NullModel` are left alone.
* The `Constitutive` block is often in an `<Included>` fragment
  (`*_base.xml`) rather than in the runnable deck: the panel rewrites that
  file and repoints the include, so the runnable deck still leads to the
  rewritten model. Originals are never modified — the variants are
  `*__marmot.xml` / `*__mfront.xml`, listed in the case's *Files* table.
* Properties: **Marmot** takes a flat `E;nu` array, mapped from the deck's
  elastic moduli unless you type one. **MFront** needs a compiled behaviour
  (Materials page) + behaviour name + `Name:value;…` properties; the
  *Hoek–Brown* button fills the OGS reference set.
* The run uses the GEOS build with the external models (`dfn-geos-mat`), not
  the stock image. The rewrite report is appended to
  `logs/constitutive.log`, and the case page shows the chosen model.

Example: a `poromechanicsFractures` deck (e.g.
`Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ESG_smoke.xml`
zipped with its `MESH/` folder) run with **Marmot** becomes
`PorousMarmot` + `Marmot` with `materialProperties="1.495e10;0.15"` from the
deck's `YoungModulus`/`PoissonRatio`.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Browser shows **gibberish / binary** instead of the panel | You are on a port owned by another program — start with `--port 9000` and open that |
| Opening a `.pvd` / `.vtu` shows **only XML text** | That is correct — those files are data, not pictures. Open them in **ParaView** (see §10.2); the panel now says so on the preview page |
| `cannot listen on port N` at startup | Port already used; the message prints the next port to try |
| `'python' not found` (Ubuntu) | Use `python3` (or `apt install python-is-python3`) |
| *"no intersecting fractures"* in the log | With *ignoreBoundaryFaces* unchecked, dfnGen only keeps fracture clusters that touch the flagged boundary faces — check the box **"Keep every cluster of intersecting fractures…"**, or flag all six faces. If no fracture pair intersects at all, raise the density (see next row) |
| *"No fractures in the network are in the requested family. N."* at meshing | dfnGen removed the isolated fractures and family *N* ended up empty. The network is too sparse for the domain: raise **Number of fractures (nPoly)** (24 works in a 6×6×6 domain with radius-2 fractures), enlarge the family sizes (radius ≈ half the domain edge is dense), or shrink the domain. dfnGen keeps only *connected* fractures — a mesh of 10 isolated circles is not possible |
| *"Provided value of h is greater 1/10th the minimum fracture size"* warning | The mesh will be coarse and may reject many intersections; lower `h` (⩽ size/10) or accept it for quick tests |
| Stage 1 fails with `MO DOES NOT EXIST: mo_poisson_pts` | You are using a released LaGriT binary; use the docker backend or a LaGriT built from source (see `docs/BUILD.md`) |
| Stage 1 fails with `Missing percent of mesh is larger than tolerance` | The conforming DFM mesh lost sliver triangles; the panel already passes `allowed_percentage=5` — for very dense networks refine `h` |
| Stage 3 fails: *"GEOS is not configured"* | Set *GEOS backend* = `docker` (leave the image blank — a local `dfn-geos:*` image is auto-detected), or point *GEOS executable* at a binary. Build the image once; if you only need the mesh and the decks, ignore this stage |
| Stage 3 fails: *"needs files that are not in this case"* | Upload the named files (mesh `.vtm`/`.vtu`, PVT/relative-permeability tables `.txt`) together with the XML — loose files are fine, no zip needed. A single XML only works for self-contained decks such as `geos_dfn_edfm.xml` |
| A job shows **`needs-files`** (amber badge) instead of failing | The panel already knows what is missing: it lists the files the deck points at that are not in the case. Upload them and run the stage again |
| A job shows **`unsupported`** (violet badge) | The deck's solid model cannot stand in for the chosen backend — only elastic solids can (Marmot's `LinearElastic`, the MFront behaviours). The message names the model; either choose **Built-in GEOS**, or upload a deck whose solid is elastic (`ElasticIsotropic`, or `PorousElasticIsotropic` in a poromechanics deck) |
| A job failed and the page shows **“What this means”** | The panel decoded the solver output: a plastic behaviour on too large a load step, a library/behaviour mismatch, or an image that predates a fix. The text says what to change |
| A job shows **`needs-config`** (blue badge) | Something the panel cannot find on its own: no materials toolchain for the built-in MFront behaviour (build `dfn-materials:1.0`), no solver image with the external models, or an MFront library picked without a behaviour name. The message says which |
| GEOS deck fails with *"this FieldSpecification targets (an) empty set(s)"* | A source/sink box in your own deck captures no cells; align it with the mesh cell centres |
| Output files owned by `root` after a docker job | Should not happen (the panel runs GEOS as your user and restores ownership); if it does, `docker run --rm --entrypoint chown -v "$PWD":/w ees16/dfnworks:latest -R $(id -u):$(id -g) /w` |
| `docker: permission denied` | Add your user to the `docker` group and re-login, or run the panel with sufficient rights |
| Files missing after cloning the repo | Heavy artifacts are git-ignored; regenerate with the `poc/` scripts (see README) |

## 9. Command-line equivalents

Everything the panel does has a script equivalent:

```bash
# stage 1 (docker backend)
docker run --rm -v "$PWD":/app -w /app ees16/dfnworks:latest python3 /app/poc/run_dfn_example.py
docker run --rm -v "$PWD":/app -w /app ees16/dfnworks:latest python3 /app/poc/run_dfm.py

# stage 2
python conversion/dfn_to_geos.py --dfm-dir poc/output/dfm_mesh --out poc/geos_case
python conversion/poly_to_geos_edfm.py --job-dir poc/output --out poc/geos_case_edfm

# stage 3 (EDFM deck, GEOS in a container)
docker run --rm -v "$PWD":/app -w /app --user "$(id -u):$(id -g)" -e HOME=/tmp \
    dfn-geos:1.1 /opt/geos/bin/geosx -i /app/geos_case_edfm/geos_dfn_edfm.xml

# layer-0 tests
python tests/test_converters.py
```

## 10. Using the outputs

After stage 3 the case directory contains a **time series**. Here is what to
open, and why.

### 10.1 The files, in the order you will want them

| File (relative to `cases/<case>/`) | What it is | Open with |
|---|---|---|
| `dfn_edfm.pvd` | **the simulation** — index of every time step, matrix + fractures | **ParaView** (this is the one) |
| `dfn_edfm/0000N0/matrix/Level0/RockMatrix/rank_0.vtu` | rock matrix at one step (pressure, mass, permeability…) | ParaView (single step) |
| `dfn_edfm/0000N0/matrix/Level0/Fracture/rank_0.vtu` | fracture network at one step (pressure, aperture, area) | ParaView |
| `geos_case/case.vtm` | the **conforming** model: rock block + explicit fracture surfaces | ParaView (geometry) |
| `geos_case/fracture.vtu` | fractures alone (`fracture_id`, `aperture`, `collocated_nodes`) | ParaView |
| `geos_case/main.vtu` | rock matrix alone (tetrahedra) | ParaView |
| `geos_case_edfm/geos_dfn_edfm.xml`, `geos_case/geos_dfn_fractures.xml` | the GEOS input decks | text editor / GEOS |
| `validation/velocity/velocity.vtu` | Darcy velocity derived from the solution | ParaView |

> **Open the `.pvd`, not the `.vtu`.** A single `rank_0.vtu` is one time step
> of one region; the `.pvd` loads the whole series with the time slider.

### 10.2 ParaView recipe

1. **File → Open** → `dfn_edfm.pvd` → **Apply**.
   The pipeline tree shows both regions:
   `matrix/Level0/RockMatrix` and `matrix/Level0/Fracture`.
2. **Animate** with the ▶ button / time slider (steps `000000 … 000050`,
   i.e. t = 0 … 50 000 s).
3. **Colour by pressure** — select a region, then choose **`pressure`** in the
   colouring dropdown. Use the *Rescale to data range over all time steps*
   button to keep colours comparable while animating.
4. **Show the fractures** — select `Fracture`, Apply, colour by `pressure` or
   `elementAperture`. They are 2-D elements embedded in the rock; switch to
   **Surface With Edges** (or increase point size) to make them visible.
5. **Empty colour dropdown?** GEOS writes cell data — toggle the
   Point/Cell-array button next to the array selector.
6. **Velocity** — open `validation/velocity/velocity.vtu` (or the copy in the
   downloaded zip) and colour by `velocityMagnitude`, or add a **Glyph**
   filter on `velocity` to draw arrows.

### 10.3 Beyond ParaView

* The `.vtu` files are plain XML+ASCII — the numbers can be read with Python
  (`numpy`), or in VisIt, or converted with `meshio` to `.vtk`/`.xdmf`.
* `validation/velocity/velocity.csv` is the tabular form of the velocity
  field (element index, centre, velocity components, magnitude) — convenient
  for spreadsheets and plots.
* The decks are ordinary GEOS XML: copy one, change pressures/aperture/
  permeability, and re-run stage 3 on the same mesh without re-meshing.

---

## 8. Compatibility badges (which model can run your deck)

The panel now decides, **before** a run, whether a sample can run under each
constitutive family, and shows the verdict on the case page.

Open a case that has a GEOS deck. The **Compatibility** card lists three rows —
**Built-in GEOS / Marmot / MFront** — each with a verdict and the reason:

| Verdict | Meaning | Example reason |
|---|---|---|
| **compatible** (green) | runs as-is, or with a value-preserving mapping | `ok` |
| **limited** (amber) | runs with a *labelled* approximation | `limited.properties` (only E;nu mapped), `limited.wrapper`, `limited.adapter-crash` |
| **incompatible** (red) | cannot run; the reason says why | `incompatible.fluid-only`, `incompatible.mfront-embedded-fracture`, `incompatible.marmot-embedded-fracture`, `inputs.missing-data` |

Examples:

* a **fluid-only** deck (compositional/immiscible flow): Marmot/MFront are
  **incompatible** (`incompatible.fluid-only`) — there is no solid to replace.
  Built-in GEOS is compatible.
* a deck whose deck **names files the upload does not include**:
  **incompatible** (`inputs.missing-data`) — upload the mesh/tables too.
* a **solid** deck: all three are compatible; Marmot maps the deck's `E;nu`
  automatically, other Marmot models show **limited** until you give their full
  property list.
* an **embedded-fracture** solid deck (`SolidMechanicsEmbeddedFractures`):
  the solver builds its fracture/matrix coupling from the model's **elastic
  stiffness**, so only stateless elastic models are safe.
  * **MFront** — `incompatible.mfront-embedded-fracture` (the MFront generic
    interface does not supply the coupling at all; the residual stalls and GEOS
    aborts with *“Nonconverged solutions not allowed”*).
  * **Marmot with an inelastic regime** (`VONMISES`,
    `RANKINESOFTENINGPLASTICITY`) —
    `incompatible.marmot-embedded-fracture`: it only fails **once it yields**,
    so it can pass on an easy load and stall on a hard one. Verified on
    `Sneddon_embeddedFrac_benchmark`: `VONMISES` converges
    (`4.6e5 → 2.6e-11`) when its yield stress is set high enough never to
    yield, and stalls at ~`1` once it yields. `LinearElastic` is fine.

  In both cases the per-region table shows the option **disabled** with the
  reason and the run stage refuses it **before** starting, so a deck like this
  never burns ten minutes to a non-convergence.

The verdicts come from the same engine the run uses (`workbench.compat`), so the
badge and the run can never disagree. The panel also exposes them as JSON:

```
GET /api/registry            # every model (built-in/Marmot/MFront), with parameters
GET /api/catalog?case=<id>   # the deck catalog + per-family verdicts
```

### Verdicts that come from measurement, not just rules

Besides the hand-written rules above, the engine also consults
**`workbench/compat_observed.json`** — a file `scripts/learn_compat.py`
derives from the local runtime matrix (`make learn`). It keys a
*(family, primary solver, physics)* signature and says, from measurement:

* **every observed run failed** → 🔴 `incompatible.runtime.<stage>` — the run
  stage refuses it up front. With the current matrix that is 32 decks' worth of
  `MFront` combinations (e.g. `SinglePhaseFVM` on a *contact + poromechanics*
  deck: 23 of 23 runs failed).
* **some runs passed, some failed** → 🟡 `limited.runtime.<stage>` — still
  offered, but the badge says it only sometimes works (e.g. `MFront` on
  `SolidMechanicsLagrangianFEM`: 28 of 41 passed).

Because a rule keys on the solver and the physics — not on a deck path — it
applies to any deck the panel sees, uploaded or from the corpus. Re-running a
deck after a fix and re-learning clears the refusal, so the file is evidence,
not a permanent verdict.

## 9. ParaView output is always wired

A sample deck that never wrote VTK is prepared so every successful run produces
ParaView output: the panel adds a `<VTK>` output and an event targeting it, and
records the addition in `logs/constitutive.log`. It also repairs
`<VTKMesh useGlobalIds="1">` when the mesh carries no `GlobalIds`, following the
`.vtm → .vtu` references. Nothing is silent: every change is in the run report.

## 10. Re-running a case (`run_geos.sh`)

Every Run-GEOS stage writes **`run_geos.sh`** into the case folder: the exact
command the panel used (native or `docker run … dfn-geos-mat …`), plus the path
of the newest `.pvd` time series for ParaView. Register it as an artifact so the
run is reproducible outside the panel:

```bash
cd cases/<name>
bash run_geos.sh          # re-run
paraview "$(ls -1 *.pvd | tail -1)"
```

## 11. Telling runs apart (built-in vs Marmot vs MFront)

If you run the *same case* several times with different constitutive models
(built-in, Marmot, MFront, or a per-region mix), each run writes its own
ParaView output — the panel tags the VTK output root with the family, so the
files never overwrite each other (a built-in run keeps the deck's own root):

```
sneddon_embFrac.pvd                       (built-in GEOS — the deck's own root)
sneddon_embFrac__marmot-LinearElastic.pvd (Marmot, LinearElastic)
sneddon_embFrac__marmot-VONMISES.pvd      (Marmot, J2 plasticity)
sneddon_embFrac__mfront-HoekBrownC2.pvd   (MFront, HoekBrownC2)
sneddon_embFrac__regions-1a2b.pvd         (per-region mix)
```

So running the **same case** with different models (e.g. LinearElastic, then
J2, then MFront) leaves **one time series per model** — open the suffix that
names the model you want to compare.

The tag is re-derived from the deck every run (never accumulated), so changing
the per-region assignment and re-running gives a fresh `__regions` time series
that reflects the new model.

So **Download results (.zip)** keeps one time series per family: open the
`*.pvd` whose suffix matches the model you want to compare. The rewrite of each
run (which model replaced which solid, parameters, output wiring) is recorded
in `logs/constitutive.log`, and each job's full solver output in
`logs/job_<id>.log`. The case page's **Results** card lists them per run.

## 12. Marmot models that need more than E;nu

Some Marmot models are not 2-value elastic. `VONMISES` (J2 plasticity) needs
`young;poisson;yieldStress;HLin;deltaYieldStress;delta;density`; `RANKINE…`
needs `…;tensileStrength;…`.

You do **not** have to type them all: when you leave **Material properties**
blank the panel maps what the deck provides (`young`, `poisson`, `density`) and
fills the rest from each property's **registry default**, which is **flagged in
the report**. Strength defaults scale with the deck's stiffness
(`yieldStress`/`tensileStrength = E/1000`) so a plastic model is physically
plausible and converges:

```
logs/constitutive.log:
  rock: Marmot defaults used (yieldStress=2.5e7, HLin=0.0, deltaYieldStress=0.0, delta=1.0e-3)
```

The model list is grouped by what the solver image actually registers:

* **Supported (small-strain)** — `LinearElastic`, `VONMISES`,
  `RANKINESOFTENINGPLASTICITY`: auto-mapped, they run from the deck's moduli.
* **Registered in the solver — needs a full property list** — `B4`,
  `MICROPLANEM7`, `RANKINEDAMAGEPLASTICITY`, the Wiechert/PowerLaw
  viscoelastics: the image knows them, but each needs its own **calibrated**
  parameter set (e.g. `B4` wants 22 values, `LINEARVISCOELASTICPOWERLAW` 7 with
  power-law `m`, `n` and timescales). These are shown **disabled** in the model
  dropdown — they are not selectable, so a run cannot fail on one.

Models the image does **not** register (e.g. `GM7`, `HUGHESWINGET`,
`DUVAUTLIONSVISCOSITY`) are not offered — they would fail with *“Material … not
registered”* at runtime.

To set real values instead, type them in model order, e.g.
`2.5e10;0.25;3.0e7;1.0e9;0.0;1.0e-3;2700`. The property order (and each
default) is shown in the **Marmot property order** reference on the Quick page
and under the per-region table on the case page.

> If a plastic run still prints *“Nonconverged solutions not allowed”*, the
> yield strength is too low for the load step — set a larger `yieldStress`, or
> reduce the load step (`forceDt`/`maxEventDt` in the deck's `<Events>`).

For an external model the panel also **relaxes the deck's nonlinear solver**:
many samples ship `newtonMaxIter="2" maxTimeStepCuts="1"`, which a nonlinear
model cannot satisfy, so it raises them to at least `25` / `10` (never lowers
them) and records it in `logs/constitutive.log`:

```
SneddonRotated_benchmark__marmot.xml: solver relaxed: newtonMaxIter=25, maxTimeStepCuts=10
```

That is what lets a J2 run on a large benchmark converge (verified:
`efemFractureMechanics/SneddonRotated_benchmark` → `rc=0`).

## 13. Editing a layer's parameters in the review

The **Assign constitutive model per region** table (case page) is the editable
constitutive review. Every `<Constitutive>` entry the deck defines gets a row:

* **Backend** — built-in GEOS / Marmot / MFront (only for replaceable solids).
* **Model / behaviour** + **Properties** — for Marmot/MFront.
* **Parameters (editable)** — the built-in entry's own attributes (e.g. a
  fluid's `defaultViscosity`, a porosity's `defaultReferencePorosity`), each an
  input box. Save, then **3 · Run GEOS**: the values are written into the
  deck's `<Constitutive>` entry (a `__regions.xml` variant) before the run.
  Only attributes the deck already declares can be changed — a typo cannot
  invent an unknown GEOS attribute.

### Why some decks can't use Marmot/MFront (e.g. `FieldCaseTutorial3`)

The model choice only applies where there is a **solid**. A **flow-only** deck
(`SinglePhaseFVM`, compositional/immiscible/thermal flow, `CompressibleSolid*`
porous solids) has **no solid-mechanics solver and no replaceable solid**, so
Marmot and MFront are `incompatible.fluid-only` — there is nothing for them to
act on. **No parameter can change that**: it is the physics, not a setting. To
use an external solid model you need a deck with mechanics — e.g. a
`SolidMechanicsLagrangianFEM` or `SinglePhasePoromechanics` deck (the workbench
ships many compatible ones; see `docs/SAMPLE_READINESS.md`). Built-in GEOS is
correct for flow-only decks, and its parameters are still editable here.
