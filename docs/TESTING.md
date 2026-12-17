# Testing — local only, no CI

Everything runs on this machine through a handful of `make` targets. There is
**no** CI configuration and nothing depends on a hosted pipeline.

```bash
make test-fast      # unit + contract tests (seconds)
make test-smoke     # integration: tiny decks through GEOS, per family (minutes)
make test-matrix    # FULL sample × model matrix (slow, resumable)
make test-ui        # panel/API tests
make coverage       # fast+smoke coverage, gate >= 90% on workbench/
make report         # build report/REPORT.{md,csv,html}
```

## The pyramid

| Tier | What | Entry point |
|---|---|---|
| Unit | loader, catalog, registries, compat, converter, validator, postprocess, reporter | `python3 tests/run_all.py` |
| Contract | `ModelDescriptor` JSON schema; API/response shapes; property/fuzz on parameter editing | `tests/test_workbench_contract.py` |
| Integration | converter → GEOS run → VTK validity, one sample per family | `make test-smoke` |
| Full matrix | every deck × {builtin, marmot, mfront} where compat ≠ incompatible | `make test-matrix` |
| UI/API | sample → per-layer model → run → results; compat badges; APIs | `make test-ui` |

## Coverage gate

`scripts/run_coverage.py` runs the suite under the standard-library
:mod:`trace` module and reports **statement coverage** for `workbench/`. It
fails below `--min-line` (default **90%**). UI-rendering modules
(`panel/webapp.py`, `panel/render.py`) are exercised by `make test-ui` and are
excluded from the engine gate.

```bash
make coverage
python3 scripts/run_coverage.py --min-line 90 --html docs/coverage.html
```

Branch coverage is not gated yet (the stdlib `trace` module has no branch
mode); the statement gate plus the matrix are the current bar.

## The full matrix (`make test-matrix`)

Resumable, parallel, filterable. Results append to
`docs/refactor/baseline/matrix.jsonl`, keyed by
`hash(deck text + family + params + image + tool versions + harness version)`,
so an interrupted run continues where it stopped and never repeats a case.

```bash
make test-matrix                       # all decks × 3 families, 6 at a time
make test-matrix FAMILY=marmot         # one family
make test-matrix SAMPLE=poromechanics  # substring filter
make test-matrix MODEL=LinearElastic   # one model/behaviour
make test-matrix FAILED_ONLY=1         # re-run only the cache's non-passes
```

The fast integration tier is one smoke deck per top-level family
(`--one-per-family`); the full corpus is the slow tier. Both bound the
*preparation* phase (deck rewrite / behaviour compilation) with
`--prep-timeout`, not just the solver run.

Equivalent CLI:

```bash
python3 scripts/baseline_matrix.py --families builtin,marmot,mfront \
    --jobs 6 --timeout 180 --sample poromechanics --failed-only
```

Per case it records: `sample, geos_family, model_family, model, status, rc,
seconds, stage, outputs, error_excerpt, log_tail`. It prints progress + ETA.

## Assertions and the allow-list

A **pass** requires: exit code 0, output files exist, and the VTK/PVD opens with
the expected fields and no NaN/Inf (`workbench.postprocess`). Where the same
elastic parameters are used, the Marmot/MFront result is compared to the
built-in result (cross-family consistency).

A **non-pass** is acceptable only if its root cause is on the reviewed
allow-list:

```
incompatible-physics   missing-input-data   build-limit   schema-drift
mesh-error             timeout              harness-error
```

`make report` fails (exit 1) if any non-pass is **not** explained, listing each
as a defect. This is the "no unexplained failures" gate.

## Failure taxonomy

`python3 scripts/baseline_taxonomy.py` clusters `matrix.jsonl` into root causes
(`adapter-crash`, `model-load`, `output-not-written`, `solver-failure`, …) and
writes `docs/refactor/baseline/taxonomy.json`. See
`docs/refactor/01-failure-taxonomy.md`.

## How to add a test

* Unit/contract tests live in `tests/test_*.py`, are plain `unittest`, and run
  via `python3 tests/run_all.py` (each module runs as a script too).
* Keep tests hermetic (no network, no GEOS) for `test-fast`; use
  `scripts/baseline_matrix.py` for anything that runs the solver.
* A converter/engine fix must come with a regression test that reproduces the
  original failure first.

## Toolchain assumptions

`make test-smoke`/`test-matrix` need a GEOS solver: the `dfn-geos-mat` docker
image (see `docs/BUILD.md`). `make test-fast`, `make coverage` and
`make report` need only Python 3.
