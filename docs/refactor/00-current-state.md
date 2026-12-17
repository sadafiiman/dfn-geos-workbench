# 00 — Current state of the dfn–GEOS Workbench

> Phase 0 deliverable. Written after reading the repository, its docs, the git
> log of `feat/per-region-constitutive`, and the GEOS sample corpus
> (`GEOS/inputFiles`, 927 XML files → **635 runnable decks**). No app code was
> changed to produce this document; the only additions are
> `scripts/setup.sh`, `scripts/baseline_matrix.py`, `scripts/generate_catalogs.py`
> and `docs/BUILD.md`.
>
> **This is the pre-refactor snapshot.** The refactor that followed is
> described in `docs/ARCHITECTURE.md`; the measured improvement is in
> `01-failure-taxonomy.md` §7 and `report/REPORT.md`.

## 1. What the app is

A standard-library Python web panel plus a CLI toolkit that manages **cases**
for the dfnWorks → GEOS workflow and drives a three-stage pipeline:

```
case params ──▶ [1] dfnWorks mesh ──▶ [2] convert → GEOS ──▶ [3] run GEOS
 (DFN editor)      dfnGen + LaGriT       UCD → VTK + XML        geosx
                   full_mesh.inp         geos_case(_edfm)/      *.pvd/*.vtu
```

A case also supports a **per-region constitutive** view: a deck's element
regions can each be assigned a different solid model — built-in GEOS, Marmot, or
MFront — and the deck is rewritten accordingly before the run.

## 2. Module map

| Module | LOC | Responsibility |
|---|---|---|
| `panel/webapp.py` | 2588 | HTTP server + all UI pages/actions (`ThreadingHTTPServer`, hand-rolled routing), Quick process, layered form, settings, materials page |
| `panel/materials.py` | 1185 | TFEL/MFront/MGIS/Marmot detection, `.mfront` compilation (native + docker), MGIS introspection, MTest decks, GEOS snippet generators |
| `panel/jobs.py` | 837 | `JobRunner`, the three stage builders, docker wrapping, deck resolution, missing-file check, `StageBlocked` statuses, artifact collection |
| `panel/constitutive.py` | 656 | **Write side** — rewrite a deck's `<Constitutive>` for a backend (`rewrite_deck`) or per solid (`rewrite_deck_mixed`); walk the `<Included>` chain (`prepare_case*`) |
| `panel/regions.py` | 492 | **Read side** — parse a deck into `DeckModel` (regions, cell blocks, constitutive entries, mesh), review markdown/HTML, per-region assignment forms |
| `panel/ingest.py` | 276 | Upload ingestion: safe ZIP extraction, loose-file placement, action detection, runnable-deck picking, dfnWorks output resolution |
| `panel/pipeline.py` | 204 | dfnWorks driver-script generation from case params (`dfn_driver.py`) |
| `panel/config.py` | 236 | JSON settings, backend resolution, docker-image detection (`dfn-geos*`, `dfn-materials*`) |
| `panel/db.py` | 180 | SQLite storage: cases, jobs, artifacts |
| `panel/mfront_catalog.py` | 121 | Built-in MFront behaviours compiled on demand (`IsotropicLinearElasticity`) |
| `panel/render.py`, `dfn_input.py`, `preview.py` | ~600 | HTML helpers, dfnGen `.dat` parser, SVG DFN preview |
| `conversion/dfn_to_geos.py` | 384 | Conformal DFM path: AVS/UCD (or Exodus) tet mesh → VTK multiblock (`case.vtm` = `main.vtu` + `fracture.vtu`) + GEOS deck |
| `conversion/poly_to_geos_edfm.py` | 277 | EDFM path: dfnWorks polygons → `InternalMesh` + oriented `Rectangle`s + `EmbeddedSurfaceGenerator` deck |
| `conversion/layers.py` | 209 | Generate a layered solid-mechanics deck (one `CellElementRegion` per layer) |
| `conversion/avs_ucd.py`, `vtk_xml.py` | 343 | AVS/UCD reader; VTK XML writers (`vtu`/`vtp`/`vtm`) |
| `compat/*` | ~300 | Shims (pandas/pyvtk/h5py/fpdf/seaborn/mplstereonet) so pydfnworks runs numpy-only |
| `validation/*` | ~500 | The earlier Task-1 sample-deck validation harness (`select_geos_decks.py`, `run_decks.py`, `summarize.py`) |
| `geos-extension/geos-mfront.patch` | — | GEOS patch adding `<MFront>` (MGIS) and `<Marmot>` solid models + porous wrappers |
| `geos-tests/stage2`, `stage3` | — | Acceptance decks T1/T2/T2b (drivers) and T3/T6 (full FEM) |
| `samples/*` | — | Flagship end-to-end run, external-model demos, per-region demo |

Vendored/`external*` trees (`vendor/`, `compat/`, `external/`,
`external-amd64/`, `poc/`, `cases/`, `tools/`) are not part of the app logic.

## 3. Data flow

```
┌────────────┐   create    ┌──────────────┐   run    ┌───────────────────────┐
│ webapp.py  │────────────▶│ panel.db     │◀────────▶│ panel.jobs.JobRunner  │
│ (routes)   │  case row   │ (SQLite)     │ job rows │  (thread per job)     │
└────────────┘             └──────────────┘          └───────────┬───────────┘
      │  params JSON                                             │ builds argv
      ▼                                                          ▼
 cases/<name>/  ◀── ingest.place_loose_files / safe_extract_zip ──┐
      │                                                           │
      │  stage_dfn_mesh → pipeline.write_driver_script → pydfnworks
      │  stage_convert  → conversion/dfn_to_geos.py | poly_to_geos_edfm.py
      │  stage_geos_run → (constitutive.prepare_case*) → geosx -i deck
      ▼
 logs/job_<id>.log, artifacts, outputs (*.pvd/*.vtu)
```

* **Case** = a DB row + `cases/<name>/` directory. `params` is a JSON blob on
  the row (domain, mesh, families/fractures, `constitutive`, `regions`,
  `marmot_*`, `mfront_*`, `deck`, …).
* **Job** = a DB row + a background thread; every stage is one or more
  subprocesses whose stdout/stderr is appended to `logs/job_<id>.log`.
* **Jobs chain**: `Quick process` submits the first stage with `chain=[...]`;
  on success `JobRunner._run` submits the next (`details['chain']`).
* **Recovery**: jobs left `running` at panel start are marked `failed`
  (`JobRunner._recover`).

## 4. The QuickProcess path (one click)

`POST /quick` → `webapp.action_quick` (webapp.py:1315):

1. Parse the multipart body by hand (no `cgi`); collect uploaded files and the
   text fields (`action`, `constitutive`, `marmot_*`, `mfront_*`).
2. Derive a unique case name; `db.create_case`; make `cases/<name>/`.
3. Extract ZIPs (`ingest.safe_extract_zip`, strips one common top dir) and/or
   save loose files (`ingest.place_loose_files`, dfnWorks outputs → `output/`).
4. `ingest.detect_action(files, geos_ok, case_dir)` picks one of
   `full | convert | geos` from the content (`full_mesh.inp`/`params.txt` →
   convert; runnable `*.xml` → geos; driver/inputs → full; nothing → full).
5. Build the chain (`ingest._chain_for`) — `run_geos` is appended only when
   `config.geos_ready()`.
6. **Constitutive guard**: if `constitutive ∈ {marmot, mfront}` but no
   `dfn-geos-mat` image exists, it is silently reset to `builtin`
   (webapp.py:1402-1406) — so the user never starts a doomed run.
7. Persist `params`, then `runner.submit(case_id, chain[0], chain=chain[1:])`.

So QuickProcess and the manual route share the **same** stage builders,
`JobRunner`, and `constitutive` rewriter — the only "default" is the detected
action and the constitutive backend. There is **no** separate engine, but the
`/case/new` + manual stage buttons path does not exercise the same *assignment*
defaults, and per-region assignment is only reachable from the case page.

## 5. How GEOS / Marmot / MFront are invoked

### 5.1 GEOS (stage 3)

`stage_geos_run` (jobs.py:721) resolves the deck (`_resolve_deck`: uploaded
`params['deck']` first, then generated `geos_case_edfm/geos_dfn_edfm.xml`, then
`geos_case/geos_dfn_fractures.xml`, then any non-fragment `*.xml`), rewrites it
for the selected backend, checks for missing referenced files
(`_missing_input_files`), and returns `[geos, "-i", deck]` (or `mpiexec`).

`JobRunner._run` then:
* picks the backend — `docker` when the case needs an external model **and**
  `geos_mat_ready()`, else `config.resolve_backend("geos")` (auto: native
  binary if `geos_exe` set, else a detected `dfn-geos*` image);
* wraps the command with `_dockerize`: `docker run --rm -v <case>:/app -w /app
  [--user uid:gid -e HOME=/tmp for the GEOS stage] <image> geosx -i /app/<deck>`;
* native runs use `_base_env` (`PYTHONPATH` = `compat/` + `vendor/` + pydfnworks).

### 5.2 Marmot

The deck's solid element is replaced by
`<Marmot name="…" model="LinearElastic" materialProperties="E;nu"/>`
(`constitutive._build_external`). Properties are a **flat numeric list** in the
order the model expects; only `LinearElastic` can be auto-mapped from the deck's
elastic moduli (`E;nu`), every other model needs an explicit list. Marmot lives
inside the `dfn-geos-mat` image, so a Marmot case is forced into that image.

### 5.3 MFront

Replaced by `<MFront name="…" library="…" behaviour="…"
materialProperties="Name:value;…"/>`. The behaviour library is
* **given** (`mfront_library`), or
* **inferred** from the library file name (`libHoekBrownC2.so` →
  `HoekBrownC2`), or
* **built** from the panel's `mfront_catalog` (compiled once, cached under
  `materials/compiled/<Behaviour>/`), or
* **already declared** in the deck (`declares_model` skips preparation).

The `.so` is copied next to the deck and referenced as `./lib…so` (docker) or an
absolute host path (native); MGIS `dlopen()`s it relative to the process working
directory. Compilation runs in `dfn-materials` (docker) or native `mfront`.

### 5.4 Per-region (mixed) assignment

`params['regions'] = {solid_name: {backend, model|behaviour|library,
properties}}`. `stage_geos_run` detects any external backend
(`_regions_external`) and calls `_prepare_regions_deck` →
`constitutive.prepare_case_mixed`, writing `<stem>__regions.xml`. Built-in
solids are left untouched; a name no `<Constitutive>` entry defines is *added*.
Porous wrappers follow their solid (`PorousElasticIsotropic` → `PorousMarmot`
/`PorousMFront`), but only the plain `Porous<Solid>` form (no Carman-Kozeny).

## 6. How XML is converted

Two converter paths, both pure Python + numpy:

* **Conformal DFM** (`conversion/dfn_to_geos.py`): reads the dfnWorks DFM tet
  mesh (`dfm_mesh/dfm_tet_mesh.inp`, AVS/UCD or Exodus via `avs_ucd.py`),
  writes `main.vtu` (matrix tets, point+cell `GlobalIds`) and `fracture.vtu`
  (facets with `collocated_nodes`, `fracture_id`, `aperture`), wraps them in
  `case.vtm`, and emits a `VTKMesh file="case.vtm" faceBlocks="{fracture}"`
  deck. GEOS requires each fracture face to be a **boundary face of the
  matrix**; the shipped DFM matrix is *unsplit*, so this path is generated but
  not runnable end-to-end (report §6.3).
* **EDFM** (`conversion/poly_to_geos_edfm.py`): reads dfnWorks polygons
  (`polys/poly_i.inp`), fits a plane per fracture, and emits an `InternalMesh`
  hex grid plus oriented `Rectangle` geometries assembled by
  `EmbeddedSurfaceGenerator` → `geos_dfn_edfm.xml`. **This is the path proven
  end-to-end** (rc=0, coupled matrix–fracture flow).

`conversion/layers.py` generates a third, self-contained deck family (layered
column) used by the per-region demo and the panel's *Layered model* page.

## 7. Configuration & backends (as shipped)

`config.json` on the reference machine:

```json
{ "geos_backend": "auto", "geos_docker_image": "",
  "geos_mat_docker_image": "",
  "materials_backend": "docker", "materials_docker_image": "dfn-materials:1.0",
  "dfnworks_backend": "auto", "dfnworks_docker_image": "ees16/dfnworks:latest" }
```

Detected images here: `dfn-geos-mat:1.0`, `dfn-geos:1.1`, `dfn-materials:1.0`,
`ees16/dfnworks:latest`. The host is **aarch64**; the GEOS images are **amd64**
and run under emulation (see `docs/BUILD.md` §2).

## 8. Observed weak points (carried into Phases 1–3)

These are the concrete concerns found while reading; the runtime evidence and
counts are in `01-failure-taxonomy.md`.

1. **No compatibility model upfront.** Whether a sample can take Marmot/MFront
   is only discovered at run time by `constitutive.REPLACEABLE_SOLIDS` /
   wrapper checks; there is no `(sample × family × model) → reason` engine and
   no badge in the UI.
2. **Deck as-uploaded for built-in.** Many corpus decks reference data the
   repository does not ship (`MESH/`, `GEOSDATA/`, `tables/`) or encode a
   different GEOS version's schema; the app surfaces a missing-file *block*
   for referenced files but other schema/physics failures only appear in the
   solver log.
3. **Model registries are hard-coded.** `MAT.MARMOT_MODELS` lists 4 models;
   MFront offers `mfront_catalog`'s single behaviour plus scanned libraries.
   There is no discovery of *all* Marmot models the image exposes, nor
   MFrontGallery-wide introspection.
4. **Parameter editing is partial.** Per-region properties are free-text
   strings (`properties__<solid>`); there are no per-parameter units, ranges,
   defaults or reset-to-sample, and no structured validation before the run.
5. **Backend/arch coupling is implicit.** Native MFront produces aarch64
   libraries that the emulated amd64 GEOS cannot load; nothing warns if the
   materials backend and solver backend disagree.
6. **Tests are unit-level only.** 18 modules, no GEOS execution, no
   compatibility/contract tests, no matrix, no coverage gate; the earlier
   `validation/` harness ran a *subset* (78 decks) and is not wired to the app
   engine.
7. **Deviations are not labeled.** When the rewriter skips a solid or maps only
   `E;nu`, the reason goes to `logs/constitutive.log` but not to a report the
   user sees.
