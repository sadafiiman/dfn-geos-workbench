# Sample runs → results PDF

Turns the workbench's recent features into a **verifiable, portable record**:
one shipped sample input is processed end-to-end by each feature and every
stage's real output is written into a single PDF report
(`docs/SAMPLES_REPORT.pdf`).

## The flagship sample

The sample is the **`dfnWorks/examples/constant`** deck (shipped with
dfnWorks): three constant-size rectangular fracture families
(trend/plunge (0°, 0°), (35°, 90°), (70°, 45°), probabilities 0.25 / 0.25 /
0.5) in a 10 m cubic domain, seed 6969420.  The panel mesh resolution
`h = 0.3 m` is the panel's own default — the example ships `h = 0.1 m` for
flow post-processing, which the pipeline does not run.

## What gets run

| # | Stage | Feature exercised | Backend |
|---|---|---|---|
| 1 | `designer` | DFN designer: parameters + sampled network preview (XY/XZ/YZ) | native (numpy) |
| 2 | `mesh` | dfnWorks stage: panel-generated driver, dfnGen → LaGriT → UGE | docker `ees16/dfnworks:latest` |
| 3 | `designer_real` | DFN designer: `.dat` import round-trip + real polygons preview | native |
| 4 | `convert` | mesh converter: dfnWorks job dir → GEOS EDFM deck | native |
| 5 | `geos` | GEOS stage: solve `geos_dfn_edfm.xml` | docker `dfn-geos:1.1` |
| 6 | `materials` | Materials page: MFront compile, MGIS introspection, MTest verification, GEOS deck snippets | native MFront/TFEL |
| 7 | `marmot` | Stage-2 acceptance suite (T1/T2/T2b/T6) + T3 full simulation (Hoek-Brown, circular hole) | docker `dfn-geos-mat:1.0` |

Every stage writes its artifacts under `samples/flagship/`:

```
samples/flagship/
├── state.json          machine-readable results of every stage
├── case/               the panel case (dfn_driver.py, output/, geos_case_edfm/)
├── materials/          the compiled Hoek-Brown behaviour library
└── marmot_tests/       stage-2/stage-3 work dirs (logs, tables, VTK)
```

## Usage

```bash
python3 samples/flagship_report.py                 # full run + PDF
python3 samples/flagship_report.py --reuse         # only run missing stages
python3 samples/flagship_report.py --skip marmot   # skip any stage (repeatable)
python3 samples/flagship_report.py --report-only   # re-render the PDF only
python3 samples/flagship_report.py --out my.pdf    # different destination
```

The PDF lands in `docs/SAMPLES_REPORT.pdf` by default.  Standard library
only; docker is needed for stages 2, 5 and 7 (detected automatically —
skipped stages are reported as `SKIP` with `--skip`, and a failed docker
stage is reported as `FAIL` with its log excerpt).

## PDF rendering

`samples/pdf_writer.py` is a small dependency-free PDF writer (A4 pages,
headings, tables, monospace log blocks, PASS/FAIL chips and the fracture
previews as *vector* polygons — the exact same shapes `panel.preview`
renders as SVG).  It exists because the workbench is stdlib-only and
headless Chrome (used for the tutorial PDF) is not always available.
