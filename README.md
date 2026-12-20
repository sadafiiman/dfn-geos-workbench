# dfn–GEOS Workbench

A management panel and integration toolkit that connects two open-source
projects — **[dfnWorks](https://github.com/lanl/dfnWorks)** (3-D discrete
fracture-network generator) and
**[GEOS](https://geosx-geosx.readthedocs-hosted.com/en/latest/)** (subsurface
coupled simulator) — and drives the whole `dfnWorks → convert → GEOS` pipeline
from one place, with **per-region constitutive models** (built-in GEOS, Marmot,
MFront), a **compatibility engine** that says up front what can run, and a
**local test matrix** that proves it.

Everything is **standard-library Python** (plus numpy for the converters);
there is **no CI** — every command below runs on your machine.

---

## Contents

- [Feature overview](#feature-overview)
- [Quick start](#quick-start)
- [The panel](#the-panel)
- [The pipeline](#the-pipeline)
- [Constitutive models: built-in · Marmot · MFront](#constitutive-models)
- [Compatibility engine](#compatibility-engine)
- [ParaView output](#paraview-output)
- [External material libraries (MFront / TFEL / MGIS / Marmot)](#external-material-libraries)
- [The engine (`workbench/`)](#the-engine-workbench)
- [Testing](#testing)
- [CLI tools](#cli-tools)
- [Project layout](#project-layout)
- [Feasibility results (Task 1 & Task 2)](#feasibility-results)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)

---

## Feature overview

**Panel (web UI, stdlib HTTP server)**
- **Dashboard** — cases, recent jobs, and the resolved dfnWorks / LaGriT / GEOS /
  MFront paths at a glance.
- **New case** — domain size, mesh resolution, seed, threads, DFM checkbox,
  fracture families and user fractures.
- **Case page** — run each pipeline stage, upload inputs, browse/download every
  file, watch jobs, and read the **constitutive review**, **per-region
  assignment table** and **compatibility badges**.
- **✎ Edit DFN** — change dimensions and the **fracture count (nPoly)**, edit
  fracture families / user fractures as table rows, import a dfnGen `.dat`
  deck, and see an **SVG preview** (XY/XZ/YZ) before meshing.
- **Quick process** — drop a single GEOS XML deck, a ZIP, or loose files; the
  panel auto-detects the right stages and runs them chained; download a results
  ZIP.
- **Layered model** — generate a solid-mechanics deck with **one element region
  per layer**, the starting point for per-layer constitutive models.
- **Materials** — detect the TFEL/MFront/MGIS/Marmot toolchain, compile
  `.mfront` behaviours, introspect them (MGIS), run MTest verification, fetch
  and compile the OpenGeoSys **Hoek–Brown** model, and generate the GEOS
  `<Constitutive>` / MTest snippets.
- **Run on your own mesh** — a case can use an **uploaded VTK mesh** as the rock
  matrix instead of the generated box: stage 1 puts the fracture network inside
  the mesh's extent, stage 2 builds the EDFM deck on the mesh
  (`<VTKMesh>` + embedded fractures), and stage 3 solves it. Set it on the case
  page (*Run GEOS on an uploaded mesh*) — see `docs/INPUT_MESH.md`.
- **Assistant** — an OpenRouter chat page with two modes: a **Workbench
  Engineer** onboarded on this project and its dependency chain (helps build
  MFront/Marmot constitutive models, maps parameters, wires decks) and a
  role-free general assistant. Sessions, files and history are local
  (`panel.db` + `chats/`); you can attach files, download the files the
  assistant hands back, and change the model/credits/key from *Settings*. The
  model picker lists **every** OpenRouter model with live search (type `glm`,
  `qwen` or `free`).
  **Neither mode can change the source tree** — it advises, plans and hands you
  files to apply by hand (see `docs/AI_ASSISTANT.md`).
- **Settings** — paths and backends (native vs docker, image names) and the
  OpenRouter key/model for the Assistant.
- **Downloads** — full mesh (`.inp`), dfnWorks output (`.zip`), full results
  (`.zip`), and a per-run **`run_geos.sh`** launch script.
- **APIs** (JSON): `/api/registry`, `/api/catalog`, `/api/materials/env`,
  `/api/job`, `/api/cases`, `/api/chat/models`, `/api/chat/credits`,
  `/api/chat/<id>/messages`.

**Pipeline**
- **dfnWorks mesh** — dfnGen + LaGriT (native or the `ees16/dfnworks` docker
  image) → `full_mesh`, `dfm_mesh`, facets.
- **Convert → GEOS** — two converters: the **conformal DFM** path
  (AVS/UCD → VTK multi-block, `case.vtm` = `main.vtu` + `fracture.vtu`) and the
  **EDFM** path (fracture polygons → `InternalMesh` + oriented `Rectangle`s +
  `EmbeddedSurfaceGenerator`).
- **Run GEOS** — native binary or docker image, optional `mpiexec`, structured
  logs, and a reproducible `run_geos.sh`.

**Constitutive models**
- Built-in GEOS solids, **all discoverable Marmot models**, and **MFront
  behaviours** (catalog + compiled libraries), assigned **per region/layer** or
  for the whole deck.
- A **compatibility engine** decides `compatible | limited | incompatible` with
  a reason **before** the run and shows it as a badge.
- Manual parameter editing with **validation** (units, ranges, required values,
  defaults).
- The converter **preserves** mesh, BCs, loads, events and outputs, and
  **wires a VTK output** so every successful run reaches ParaView.

**Engine & tooling**
- A layered, tested engine (`workbench/`): loader → catalog → compat →
  registries → validator → converter → runner → postprocess → reporter.
- A **resumable, parallel, filterable** local test matrix, a coverage gate, and
  a report generator (`REPORT.md/html/csv`).
- Documented upstream patches (`patches/`).

---

## Quick start

```bash
# 1) Check the environment and write a machine-correct config.json
bash scripts/setup.sh

# 2) Start the panel
python3 run_panel.py --port 8765      # open http://localhost:8765
```

New here? **`docs/QUICKSTART.md`** has a step-by-step guide for Windows and for
this machine, and **`docs/SAMPLE_READINESS.md`** lists every sample with its
dependencies, whether Quick process can start it, and what
built-in / Marmot / MFront can do (`make samples` regenerates it).
**`docs/models/README.md`** is the inverse — one document per constitutive
model listing the corpus decks it is compatible with, with the configuration
(`make models` regenerates it).

*Simplest workflow — upload in, ZIP out:* open the panel → **Quick process** →
drop a single GEOS XML deck, a `dfnWorks` output ZIP, or a few loose files →
**Process** → **Download results (.zip)**. The panel auto-detects what to run.

Windows, from zero:

```
git clone https://github.com/sadafiiman/dfn-geos-workbench.git C:\dfn-project\dfn-geos-workbench
cd C:\dfn-project\dfn-geos-workbench
setup_windows.cmd            :: -WithGeos also builds the GEOS solver image
start_windows.cmd            :: next time
```

The panel runs stage 1 natively or in the `ees16/dfnworks` docker image, stage 2
locally (numpy only), and stage 3 with a compiled GEOS binary or a `dfn-geos`
docker image — all detected automatically, overridable in *Settings*.

---

## The panel

`panel/webapp.py` is a dependency-free `ThreadingHTTPServer` + hand-rolled
routing; `panel/jobs.py` runs each stage in a background thread with live logs.
The panel stores cases, jobs and artifacts in a small SQLite database
(`panel/db.py`) and settings in `config.json` (`panel/config.py`).

Screens: **Dashboard · Quick process · New case · Case · Edit DFN · Layered
model · Materials · Settings · Docs**. Every screen is rendered from the engine
— there are no hard-coded model lists; the dropdowns come from the registry API.

---

## The pipeline

```
case params ──▶ [1] dfnWorks mesh ──▶ [2] convert → GEOS ──▶ [3] run GEOS
 (DFN editor)      dfnGen + LaGriT       UCD → VTK + XML        geosx
                   full_mesh.inp/.uge     geos_case(_edfm)/      *.pvd/*.vtu
                   dfm_mesh/              *.xml decks           run_geos.sh
```

Converters live in `conversion/`: `avs_ucd.py` (AVS/UCD reader),
`vtk_xml.py` (VTU/VTP/VTM writers), `dfn_to_geos.py` (conformal DFM),
`poly_to_geos_edfm.py` (EDFM), `layers.py` (layered column decks).

---

## Constitutive models

<a id="constitutive-models"></a>

The workbench can run a deck with the solid model **you choose, per region**:

| Family | What it is | How the model list is built |
|---|---|---|
| **built-in GEOS** | the deck's own solid (`ElasticIsotropic`, `DruckerPrager`, …) | parsed from the installed GEOS `schema.xsd` |
| **Marmot** | MATeRIals MOdeling Toolbox models (`LinearElastic`, `BONMISES`, `GM7`, …) | discovered from the Marmot headers + curated property lists |
| **MFront** | MFront/TFEL behaviours (generic interface, loaded through MGIS) | the built-in catalog + every library in the install prefixes |

Where each layer/region may run a **different** family — one deck mixing
built-in GEOS, Marmot and MFront is supported (`prepare_case_mixed`).

**Parameter editing & validation.** Each model exposes its parameters
(name, unit, default, range, description). The per-region form is generated
from the registry; values are validated before the run (numeric, in range,
required present) and unmapped parameters fall back to the descriptor default —
**flagged in the report**, never silently guessed.

**Parameter mapping.** When the deck's solid carries elastic moduli, the
converter maps them onto the target model: `E;nu` for linear-elastic models,
`bulk+shear → E;nu` otherwise, `density` where present. Anything it cannot map
is reported.

---

## Compatibility engine

`workbench.compat` answers `(sample × family × model) → verdict`, data-driven
and unit-tested, **before any solver runs**:

| verdict | meaning | example reason |
|---|---|---|
| **compatible** | runs as-is (or with a value-preserving mapping) | `ok` |
| **limited** | runs with a *labelled* approximation | `limited.properties`, `limited.wrapper`, `limited.adapter-crash` |
| **incompatible** | cannot run; the reason says why | `incompatible.fluid-only`, `incompatible.solid`, `incompatible.solver`, `inputs.missing-data` |

The verdict is shown as a badge on the case page and as JSON via
`/api/catalog`. The run stage consults the same engine, so **the badge and the
run can never disagree**.

**Static compatibility matrix** over **all 635 runnable decks** in
`GEOS/inputFiles` (`docs/refactor/baseline/compat_matrix.json`):

| family | compatible | limited | incompatible |
|---|---:|---:|---:|
| built-in GEOS | 617 | 0 | 18 (missing data) |
| Marmot | 149 | 155 | 331 |
| MFront | 149 | 155 | 331 |

Every non-compatible pair carries a reason token — nothing fails silently.

---

## ParaView output

Every successful run produces ParaView-readable output with the physics fields
(stress, strain, displacement, plastic strain, state variables). Because many
sample decks never wire a VTK output to an event, the converter **adds a `<VTK>`
output and an event that targets it** (fired once at the deck's `maxTime`) and
records the change in `logs/constitutive.log`. It also **repairs**
`<VTKMesh useGlobalIds="1">` when the referenced mesh carries no `GlobalIds`
(following `.vtm → .vtu`). Each run also writes **`run_geos.sh`** to re-run the
case and print the newest `.pvd`.

---

## External material libraries

The **Materials** page and the `setup_materials_*` / `verify_materials.sh`
scripts manage the Task-2 extension:

- detect **TFEL/MFront**, **MGIS** python bindings and **Marmot** (versions,
  pairing);
- **compile** a `.mfront` behaviour into a generic-interface shared library
  (native or inside `dfn-materials:1.0`), cached under `materials/compiled/`;
- **introspect** a compiled behaviour through MGIS (gradients, material
  properties, state variables, hypothesis);
- generate and run an **MTest** verification deck;
- fetch, compile and verify the OpenGeoSys **Hoek–Brown** model standalone;
- generate the GEOS `<Constitutive>` / `<MFront>` / `<Marmot>` snippets.

GEOS side: `geos-extension/geos-mfront.patch` adds the `<MFront>` (MGIS) and
`<Marmot>` solid models plus their porous wrappers
(`PorousMFront`/`PorousMarmot`), `ENABLE_MFRONT`/`ENABLE_MARMOT`-gated against
GEOS `2a2ebd174e`. `docker/build_geos_mat_image.sh WITH_MARMOT=1` builds
**`dfn-geos-mat:1.0`** — the solver image that loads them at runtime
(acceptance decks in `geos-tests/`). See `docs/MATERIAL_LIBRARIES.md` and
`docs/VERIFICATION.md`.

---

## The engine

<a id="the-engine-workbench"></a>

`workbench/` is the single source of truth; the panel is a thin UI over it.

```
loader → catalog → compat → registries → validator
              └→ assignment → converter → runner → postprocess → reporter
                                     ▲
                                  pipeline  (QuickProcess = defaults)
```

| Layer | Module | Responsibility |
|---|---|---|
| loader | `loader.py` | resolve `<Included>` / `<Parameters>` / `$vars` + relative paths |
| catalog | `catalog.py` | per-sample record: solvers, physics, mesh, regions, constitutive, outputs |
| descriptors | `descriptors.py` | the one `ModelDescriptor` shape (+ JSON schema) |
| registries | `registries.py` | built-in (schema.xsd) · Marmot · MFront discovery |
| compat | `compat.py` | `(sample × family × model)` verdict + reason |
| converter | `converter.py` | constitutive rewrite + VTK wiring + GlobalIds repair |
| validator | `validator.py` | structured pre-run errors |
| runner | `panel/jobs.py` | work dirs, timeouts, docker/native, logs, launch script |
| postprocess | `postprocess.py` | VTK/PVD validation, field/NaN checks, metrics |
| reporter | `reporter.py` | `REPORT.{md,csv,html}` |
| pipeline | `pipeline.py` | wire the layers for one run |

See **`docs/ARCHITECTURE.md`** for the full picture.

---

## Testing

Local only, no CI:

```bash
make test-fast      # unit + contract tests (seconds)
make test-smoke     # integration: one deck per family through GEOS (minutes)
make test-matrix    # FULL sample × model matrix (slow, resumable, parallel)
make test-ui        # panel/API tests
make coverage       # statement coverage gate (>= 90% on workbench/)
make report         # report/REPORT.{md,csv,html}
make catalog        # catalog.json + compat_matrix.json (static, seconds)
```

The matrix is **resumable** (`docs/refactor/baseline/matrix.jsonl`, keyed by
deck + family + params + tool versions) and filterable with
`FAMILY=`, `SAMPLE=`, `MODEL=`, `FAILED_ONLY=1`. A non-pass is acceptable only
if its root cause is on the reviewed allow-list; otherwise `make report` exits
non-zero. See **`docs/TESTING.md`**.

**Verified result** (smoke tier, 32 decks × 3 families): pre-fix **36/96** →
post-fix **47/96**, **zero regressions**; built-in 30/32 (93.8%), Marmot 11/14
attempts (78.6%), MFront 6/14 (42.9%). Full detail in
`docs/refactor/01-failure-taxonomy.md` §7 and `report/REPORT.md`.

---

## CLI tools

| Tool | Purpose |
|---|---|
| `scripts/setup.sh` | detect the host/toolchain/images, write `config.json`, PASS/FAIL checklist |
| `scripts/baseline_matrix.py` | resumable, parallel sample × model matrix runner (+ `--one-per-family`, filters) |
| `scripts/baseline_taxonomy.py` | cluster the matrix into root causes |
| `scripts/make_report.py` | build `REPORT.md/html/csv` |
| `scripts/generate_catalogs.py` / `generate_compat.py` | `catalog.json` / `compat_matrix.json` |
| `scripts/run_coverage.py` | stdlib coverage gate |
| `conversion/*.py`, `poc/*.py`, `samples/flagship_report.py` | converters, proof of concept, sample report |

---

## Project layout

```
dfn-geos-workbench/
├── workbench/                     ← the engine core (stdlib, layered)
├── panel/                         ← the management panel (stdlib web app)
├── conversion/                    ← dfnWorks → GEOS converters
├── scripts/                       ← setup + local test/report tooling (no CI)
├── patches/                       ← documented upstream (GEOS) patches
├── geos-extension/                ← <MFront>/<Marmot> GEOS patch
├── geos-tests/stage2, stage3/     ← acceptance decks (T1/T2/T2b/T3/T6)
├── materials/                     ← compiled behaviours (dfn-materials image)
├── samples/                       ← flagship + external-model + per-region demos
├── poc/                           ← proof of concept (real dfnWorks run)
├── compat/, vendor/               ← numpy-only shims for pydfnworks
├── docker/                        ← materials.Dockerfile + GEOS-with-materials image
├── report/                        ← feasibility reports + generated REPORT.*
├── docs/                          ← see Documentation below
├── Makefile                       ← test-fast/-smoke/-matrix/-ui/coverage/report/catalog
├── run_panel.py                   ← panel entry point
└── setup_* / start_windows.cmd    ← one-command Windows setup & launcher
```

---

## Feasibility results

**Task 1 — dfnWorks–GEOS mesh compatibility** (`report/feasibility_report.md`):

| Question | Answer |
|---|---|
| Direct import of dfnWorks meshes into GEOS | **No** — GEOS reads VTK only; dfnWorks writes AVS/UCD, UGE, LaGriT binary, Exodus |
| Explicit fracture representation in GEOS | **Yes** — conformal `SurfaceElementRegion` (face elements) or EDFM/EFEM embedded elements |
| Required conversion | UCD → VTK multi-block with `GlobalIds` + `collocated_nodes` + `attribute` regions + `aperture` — implemented & verified |
| Recommended approach | **Conversion** — the EDFM deck runs and converges; the conformal path needs a split matrix |
| Validation | explicit-fracture 27/27, conformal 18/18, fracture–matrix coupling 27/27 sample decks pass |

**Task 2 — external constitutive libraries** (`report/constitutive_libraries_report.md`):
TFEL 5.1.0 + MGIS 3.1 installed and verified; the OpenGeoSys Hoek–Brown
behaviour compiles and passes MTest; `<MFront>` and `<Marmot>` run inside GEOS
(full-FEM T3 and T6 pass). See `docs/VERIFICATION.md`.

---

## Documentation

| Doc | What |
|---|---|
| `docs/QUICKSTART.md` | serve the app + use the features (this machine & Windows step-by-step) |
| `docs/SAMPLE_READINESS.md` | every sample: dependencies, Quick-process readiness, per-family verdicts |
| `docs/AVAILABLE_MODELS.md` | one entry per Marmot/MFront model: properties, what really runs, what the panel over-lists |
| `docs/ARCHITECTURE.md` | the engine layers + the compatibility model |
| `docs/TESTING.md` | local make targets, the matrix runner, the allow-list |
| `docs/BUILD.md` | one-command reproducible setup + platform install guides |
| `docs/USER_GUIDE.md` | the full panel manual |
| `docs/MATERIAL_LIBRARIES.md` | MFront/MGIS · Marmot install, usage and beginner tutorial |
| `docs/AI_ASSISTANT.md` | the OpenRouter assistant: key, the two modes, the no-source-code rule, files, credits |
| `docs/VERIFICATION.md` | Task-2 plan + Stage-1/Stage-2 verification records |
| `docs/PANEL_WALKTHROUGH.md` / `.pdf` | click-by-click panel walkthrough (screenshots) |
| `docs/TUTORIAL_windows.md` / `.pdf` | illustrated input→output walkthrough |
| `docs/SAMPLES_REPORT.pdf` | end-to-end sample-results report |
| `docs/refactor/` | Phase 0/1 analysis + baseline evidence (`00-current-state`, `01-failure-taxonomy`, `baseline/`) |

---

## Known limitations

- **Full-corpus runtime matrix is slow** under amd64 emulation on an arm64 host;
  the report uses the smoke tier (`--one-per-family`) plus the complete static
  635 × 3 compatibility matrix. The full run is `make test-matrix` (resumable).
- **Marmot/MFront on contact & hydrofracture regions** carries a known adapter
  crash/`Nonconverged` caveat; it is reported as `limited.adapter-crash` /
  `limited.adapter-nonconvergence`, and `patches/001-…` (a guard in
  `allocateConstitutiveData`) fixes the crash once the image is rebuilt.
- The **automatic-differentiation Marmot materials** stay excluded (Eigen
  constraint) — the small-strain hypoelastic family is exposed.
- The **conformal DFM** path needs a fracture-split matrix; the EDFM path is the
  one proven end-to-end.
- The **`GEOSDATA/` / `MESH/` payloads** some sample decks reference are not
  shipped; those pairs are reported as `inputs.missing-data`, never faked.
