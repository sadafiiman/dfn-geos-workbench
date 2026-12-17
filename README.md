# dfn–GEOS Workbench

A management panel and integration toolkit for the two open-source projects
**[dfnWorks](https://github.com/lanl/dfnWorks)** (3-D discrete fracture network
generator) and **[GEOS](https://geosx-geosx.readthedocs-hosted.com/en/latest/)**
(subsurface coupled simulator).

It delivers **Task 1 — Technical Feasibility Assessment: dfnWorks–GEOS Mesh
Compatibility** as a complete, runnable package:

* a working **web panel** to create cases, upload/manage inputs and outputs,
  and drive the whole pipeline (`dfnWorks mesh → convert → GEOS`) with live
  logs — cross-platform: Ubuntu *and* Windows, standard library only;
* a **DFN designer** (`✎ Edit DFN`): change model dimensions and the
  **fracture count (nPoly)**, edit fracture families / user fractures as
  table rows, import an existing dfnGen `.dat` deck, and see an SVG preview
  of the network (XY/XZ/YZ) before meshing — dfnWorks first, GEOS after;
* separate downloads for every stage: **full mesh (.inp)**, **dfnWorks
  output (.zip)** (the whole `output/` folder) and the full **results
  (.zip)**;
* a **mesh converter** (`dfnWorks AVS/UCD → GEOS VTK multi-block`) that
  preserves fracture surfaces, connectivity and fracture–matrix incidence;
* a **material-library manager** (`Materials` page): the external
  constitutive-model extension (Task 2) — detects/installs **MFront/TFEL +
  MGIS**, compiles `.mfront` behaviours into shared libraries, fetches,
  compiles and verifies the **Hoek–Brown** model from the OpenGeoSys
  benchmark standalone, and generates the GEOS deck sections that bind them
  (GEOS-side loading = Stage 2, see the report);
* a **proof of concept** generated from a real dfnWorks run, verified against
  the VTK library with the same lookup pattern GEOS uses;
* the **technical report** answering all five deliverable questions
  (`report/feasibility_report.md`);
* a **sample-results report generator** (`samples/`): one shipped sample —
  the dfnWorks `examples/constant` deck — processed end-to-end by the
  features above (DFN designer, dfnWorks→GEOS pipeline, Materials page,
  Marmot) with every stage's real output written to a single PDF
  (`docs/SAMPLES_REPORT.pdf`).

```
dfn-geos-workbench/
├── report/feasibility_report.md   ← Task-1 deliverable (start here)
├── report/constitutive_libraries_report.md ← Task-2 feasibility (MFront/MGIS · Marmot)
├── conversion/                    ← dfnWorks → GEOS converters
│   ├── dfn_to_geos.py             ← conformal path (DFM mesh → VTM + XML)
│   ├── poly_to_geos_edfm.py       ← EDFM path (fracture outlines → XML)
│   ├── avs_ucd.py                 ← AVS/UCD reader (LaGriT flavour)
│   └── vtk_xml.py                 ← VTK XML writers (vtu/vtp/vtm)
├── poc/                           ← proof of concept
│   ├── run_dfn_example.py         ← dfnGen + LaGriT meshing (docker or native)
│   ├── run_dfm.py                 ← conforming fracture–matrix (DFM) mesh
│   ├── output/                    ← the real dfnWorks run produced here
│   ├── geos_case/                 ← converted GEOS case (VTM + XML)
│   └── geos_case_edfm/            ← EDFM variant (InternalMesh + Rectangles)
├── panel/                         ← the management panel (stdlib web app)
│   ├── webapp.py                  ← HTTP server + UI + APIs
│   ├── dfn_input.py               ← dfnGen .dat input parser (DFN editor)
│   ├── preview.py                 ← SVG fracture-network preview (XY/XZ/YZ)
│   ├── materials.py               ← MFront/MGIS · Marmot toolchain (Task 2)
│   ├── jobs.py / pipeline.py      ← job runner & pipeline stages
│   ├── config.py / db.py          ← settings + sqlite storage
│   └── static/                    ← css/js
├── workbench/                     ← the engine core (stdlib, layered)
│   ├── loader.py / catalog.py     ← resolve <Included>/$vars; per-sample catalog
│   ├── compat.py                  ← (sample × family × model) verdict + reason
│   ├── registries.py / descriptors.py ← built-in (schema.xsd) · Marmot · MFront
│   ├── converter.py               ← solid rewrite + VTK output + GlobalIds repair
│   ├── validator.py / postprocess.py ← pre-run errors; VTK/output validation
│   └── pipeline.py / reporter.py  ← QuickProcess pipeline; REPORT builder
├── scripts/                       ← setup + local test/report tooling (no CI)
│   ├── setup.sh                   ← one-command environment check/config
│   ├── baseline_matrix.py         ← resumable sample×model matrix runner
│   ├── baseline_taxonomy.py / make_report.py ← cluster + REPORT.{md,csv,html}
│   └── generate_catalogs.py / generate_compat.py / run_coverage.py
├── patches/                       ← documented upstream (GEOS) patches
├── Makefile                       ← test-fast/-smoke/-matrix/-ui/coverage/report
├── compat/, vendor/               ← lightweight shims (pandas/pyvtk/h5py/fpdf/
│                                    seaborn/mplstereonet) + vendored networkx
│                                    so pydfnworks runs with numpy only
├── tools/                         ← LaGriT binaries used during the study
├── run_panel.py                   ← panel entry point
├── setup_windows.ps1 / .cmd       ← one-command Windows setup (clone/pull/config/start)
├── start_windows.cmd              ← daily Windows launcher
├── setup_materials_ubuntu.sh      ← Task-2 stage 1: TFEL/MFront + MGIS + MFrontGallery
│                                    + Hoek–Brown (+ Marmot); --docker builds the image
├── setup_materials_windows.ps1    ← Windows: -WithGeosMat adds the whole
│                                      material extension with Docker Desktop,
│                                      one command; -WithMaterials = stage 1 only
├── verify_materials.sh            ← PASS/FAIL checklist for every component (native)
├── docker/                        ← materials.Dockerfile (dfn-materials:1.0) +
│                                    build_materials_image.sh (restricted-Docker fallback)
│                                    build_geos_mat_image.sh/.ps1 → dfn-geos-mat:1.0
│                                    (GEOS with <MFront>/<Marmot>; the .ps1 is Windows)
├── geos-extension/                ← Stages 2/3: GEOS patch adding <MFront> (MGIS) + <Marmot>
├── geos-tests/stage2/             ← T1/T2/T2b (+T6) acceptance tests (TriaxialDriver decks)
├── geos-tests/stage3/             ← T3: Hoek-Brown in a full FEM simulation (circular hole)
├── samples/                       ← flagship sample run → results PDF
│   ├── flagship_report.py         ← run one dfnWorks example through every feature
│   └── pdf_writer.py              ← stdlib-only PDF writer (vector network previews)
└── docs/
    ├── PANEL_WALKTHROUGH.pdf     ← beginner, click-by-click panel guide (screenshots)
    ├── PANEL_WALKTHROUGH.md      ← its Markdown source + docs/img/panel/ screenshots
    ├── TUTORIAL_windows.pdf      ← illustrated input→output walkthrough
    ├── TUTORIAL_MATERIALS.md      ← beginner tutorial: install, verify, first model
    ├── INSTALL_ubuntu.md          ← development platform
    ├── INSTALL_windows.md         ← deployment platform
    ├── MATERIAL_LIBRARIES.md      ← MFront/MGIS · Marmot install & usage
    ├── STAGE1_VERIFICATION.md     ← step-by-step install + verified results
    ├── STAGE2_VERIFICATION.md     ← GEOS-side build + T1/T2/T2b results
    ├── GEOS_MATERIAL_INTERFACE_PLAN.md ← Stages 2–3 + Windows plan (what's left)
    ├── ARCHITECTURE.md            ← the engine layers + compatibility model
    ├── TESTING.md                 ← local make targets, matrix runner, allow-list
    ├── BUILD.md                   ← one-command reproducible local setup
    ├── USER_GUIDE.md              ← panel manual
    └── refactor/                  ← Phase 0/1 analysis + baseline evidence
        ├── 00-current-state.md    ← pre-refactor snapshot (module map, data flow)
        ├── 01-failure-taxonomy.md ← root causes, fixes, verified baseline→final
        └── baseline/              ← catalog.json, compat_matrix.json,
                                     matrix.jsonl, taxonomy.json (evidence)
```

## Quick start

```bash
# 1) panel (no dependencies beyond Python + numpy)
#    Windows, complete from zero (installs everything, starts the panel):
#      git clone https://github.com/sadafiiman/dfn-geos-workbench.git C:\dfn-project\dfn-geos-workbench
#      cd C:\dfn-project\dfn-geos-workbench
#      setup_windows.cmd
#      (add -WithGeos to also build the GEOS solver image; start_windows.cmd next time)
#    then (every platform):
python3 run_panel.py --port 8765        # open http://localhost:8765

# Simplest workflow - upload in, ZIP out:
#   open the panel -> "Quick process" -> drop a single GEOS XML deck, a zip of
#   dfnWorks files/outputs, or a few loose files -> Process -> "Download
#   results (.zip)". The panel auto-detects what to run (docs/USER_GUIDE.md).

# 2) proof of concept (CLI variant)
cd poc
docker run --rm -v "$(pwd)/..":/app -w /app ees16/dfnworks:latest \
    python3 /app/poc/run_dfn_example.py                 # DFN mesh
docker run --rm -v "$(pwd)/..":/app -w /app ees16/dfnworks:latest \
    python3 /app/poc/run_dfm.py                         # conforming DFM mesh
cd ../conversion
python3 dfn_to_geos.py --dfm-dir ../poc/output/dfm_mesh --out ../poc/geos_case
python3 poly_to_geos_edfm.py --job-dir ../poc/output --out ../poc/geos_case_edfm

# 3) run GEOS (wherever a geos binary is available)
geosx -i ../poc/geos_case_edfm/geos_dfn_edfm.xml   # EDFM deck (runs today)

# 4) optional — external constitutive material libraries (Task 2):
bash setup_materials_ubuntu.sh          # native: TFEL/MFront + MGIS + MFrontGallery + Hoek–Brown
bash setup_materials_ubuntu.sh --docker # or build the dfn-materials:1.0 image
bash verify_materials.sh                # PASS/FAIL checklist (native route)
#    Windows: docker, like dfnWorks/GEOS ->
#      setup_materials_windows.ps1 -WithGeosMat   # one command: toolchain +
#      GEOS<MFront>/<Marmot> image + acceptance tests + panel config
#    then open the panel -> "Materials"; beginners: docs/TUTORIAL_MATERIALS.md

# 5) flagship sample run -> results PDF (what the features produce, end-to-end)
python3 samples/flagship_report.py            # docs/SAMPLES_REPORT.pdf
#    --reuse reuses finished stages; --skip marmot etc. skips docker stages
```

The panel drives the same three stages with one click; stage 1 runs natively
or inside the official `ees16/dfnworks` docker image (recommended), stage 2
always runs locally (numpy only), stage 3 needs a GEOS solver — a compiled
binary or a `dfn-geos` docker image (detected automatically) in *Settings*.

## The engine (`workbench/`)

The panel is a thin UI over a layered, standard-library-only engine:

```
loader → catalog → compat → registries → validator
              └→ assignment → converter → runner → postprocess → reporter
```

* **catalog** — every deck reduced to solvers/physics/mesh/regions/constitutive/
  outputs (`workbench.catalog`).
* **compat** — `(sample × family × model) → compatible | limited | incompatible`
  with a stable reason token, decided **before** the run and shown as a badge
  (`workbench.compat`). No `if`-soup in the UI.
* **registries** — all models, discovered: built-in from GEOS `schema.xsd`,
  Marmot from its headers, MFront from the catalog + libraries
  (`workbench.registries`).
* **converter** — replaces the chosen solid per region, **wires a VTK output**
  so every run reaches ParaView, and repairs `<VTKMesh useGlobalIds>` drift
  (`workbench.converter`).
* **runner** — deterministic work dirs, timeouts, docker/native wrapping
  (`panel/jobs.py`); **QuickProcess is the same pipeline with defaults**.

See `docs/ARCHITECTURE.md` for the layers and `docs/TESTING.md` for the local
test entry points.

## Testing (local only)

```bash
make test-fast      # unit + contract (seconds)
make test-smoke     # integration: tiny decks through GEOS
make test-matrix    # FULL sample × model matrix (resumable, parallel)
make test-ui        # panel/API tests
make coverage       # statement coverage gate (>= 90% on workbench/)
make report         # report/REPORT.{md,csv,html}
```

There is **no CI**; everything runs on this machine. The full matrix is
resumable (`docs/refactor/baseline/matrix.jsonl`) and filterable
(`FAMILY=`, `SAMPLE=`, `MODEL=`, `FAILED_ONLY=1`).

## Key results of the feasibility study

| Question | Answer |
|---|---|
| Direct import of dfnWorks meshes into GEOS | **No** — GEOS reads VTK only; dfnWorks writes AVS/UCD, UGE, LaGriT binary, Exodus |
| Explicit fracture representation in GEOS | **Yes** — conformal `SurfaceElementRegion` (face elements from a `.vtm` face block) or EDFM/EFEM embedded elements |
| Required conversion | UCD → VTK multi-block with `GlobalIds` + `collocated_nodes` + `attribute` regions + `aperture` field — implemented and verified |
| Recommended approach | **Option B** (conversion): EDFM executed and converged; conformal path generated, needs a split matrix |
| Validation against GEOS samples | **78 runnable decks from `GEOS/inputFiles`: 62 pass**; every explicit-fracture (27/27), conformal (18/18) and fracture–matrix coupling (27/27) deck passes |

See `report/feasibility_report.md` for the full assessment, including the
LaGriT deployment caveats discovered during the study.

The **Task-2 extension** (external constitutive material libraries —
MFront/TFEL + MGIS, Marmot, and the standalone Hoek–Brown compilation) is
assessed in `report/constitutive_libraries_report.md` and supported by the
panel's *Materials* page (`docs/MATERIAL_LIBRARIES.md`). **Stage 1 is
installed and verified end-to-end**: `docs/STAGE1_VERIFICATION.md` records
every step, the confirmed version pair (TFEL 5.1.0 + MGIS 3.1, python
bindings working), the compiled OpenGeoSys Hoek–Brown behaviour and its
passing MTest hydrostatic verification.

**Stage 2 is implemented and verified**: `geos-extension/` adds the `<MFront>`
solid model (an MGIS adapter, `ENABLE_MFRONT`-gated, patch against GEOS
`2a2ebd174e`), and `docker/build_geos_mat_image.sh` produces
**`dfn-geos-mat:1.0`** — a GEOS that loads MFront behaviours at runtime.
Acceptance tests T1/T2/T2b pass (`geos-tests/stage2/`, results in
`docs/STAGE2_VERIFICATION.md` §4; CI: `.github/workflows/geos-mfront.yml`).
The models also run in a **full simulation**: `geos-tests/stage3/` (T3) drives
Hoek–Brown through `SolidMechanicsLagrangianFEM` on GEOS' circular-hole
(`InternalWellbore`) mesh, reproducing the elastic Kirsch concentration and a
localised plastic zone around the hole.

**Stage 3 is implemented and verified** for the small-strain (hypoelastic)
Marmot family: the same patch adds a `<Marmot>` solid model and
`docker/build_geos_mat_image.sh WITH_MARMOT=1` builds the image with it; T6
(Marmot `LinearElastic` vs built-in `ElasticIsotropic`) passes. The
automatic-differentiation materials stay excluded (Eigen constraint). The
`dfn-geos-mat:1.0` image (built by `docker/build_geos_mat_image.sh
WITH_MARMOT=1`) carries all of it and passes the full T1/T2/T2b/T6 suite
inside the container. See `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` §10 for the
milestone table.

The patch also registers the models as **porous** solids
(`PorousMarmot`/`PorousMFront`), so the `poromechanicsFractures` decks can run
with an external model too, and both adapters now tolerate a material or
behaviour that declares no `ElasticStrain` state variable (previously a
full-FEM run aborted with *"Unknown state variable: ElasticStrain"*). The
panel exposes the choice: **Quick process → Constitutive model**
(Built-in GEOS / Marmot / MFront) rewrites the deck's `<Constitutive>` block
(the solid model replaced in place, the porous wrapper retagged), writes a
`*__marmot.xml` / `*__mfront.xml` variant and runs it in the
materials-enabled image — see `docs/USER_GUIDE.md` §1.2 and §7E, and
`geos-tests/stage3/README.md` (T7).
