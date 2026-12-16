# Sample runs → results PDF

Turns the workbench's recent features into a **verifiable, portable record**:
one shipped sample input is processed end-to-end by each feature and every
stage's real output is written into a single PDF report
(`docs/SAMPLES_REPORT.pdf`).

## The flagship sample

The sample is the **`dfnWorks/examples/dfm_4_frac`** deck (shipped with
dfnWorks), run exactly as it ships: **four deterministic user fractures**
in a 1 m cubic domain (mesh edge `h = 0.1 m`) — two horizontal squares, one
1 m vertical square (aspect 0.65) crossing both, and another horizontal
pair offset in z.  It also builds the **conforming DFM mesh** (`mesh_dfm`),
so both mesh converters have real input.

User fractures are deterministic, which makes the whole run reproducible —
the stochastic examples (e.g. `examples/constant`) depend on dfnGen's
cluster filter, which can leave a fracture family empty after isolation
removal, a case pydfnworks refuses to process.

## What gets run

| # | Stage | Feature exercised | Backend |
|---|---|---|---|
| 1 | `designer` | DFN designer: user-fracture table rows + network preview (XY/XZ/YZ) | native (numpy) |
| 2 | `mesh` | dfnWorks stage: panel-generated driver, dfnGen → LaGriT → UGE (+ DFM mesh) | docker `ees16/dfnworks:latest` |
| 3 | `designer_real` | DFN designer: `.dat` import round-trip + real polygons preview | native |
| 4 | `convert` | both converters: conformal DFM → VTM, fracture outlines → GEOS EDFM deck | native |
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

## Other sample folders

* `external-models/` — self-contained decks that bind a Marmot model or an
  MFront behaviour (one material point, or the Kirsch / wellbore decks in
  several constitutive versions).  See `external-models/README.md`.
* `per-region/` — the **per-region constitutive model** demo: a five-layer,
  20 m column (`layered_5x4m.xml`, built-in) and the same deck already mixed
  (`layered_5x4m_mixed.xml`, Marmot + built-in).  Step-by-step in
  `per-region/README.md`.

