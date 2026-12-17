# Refactor: analysis, evidence and results

| File | What it is |
|---|---|
| `00-current-state.md` | **Pre-refactor snapshot** — module map, data flow, QuickProcess path, how GEOS/Marmot/MFront are invoked, how XML is converted. |
| `01-failure-taxonomy.md` | The baseline failure taxonomy (root causes), the fix per cause, and the **verified baseline→final** result (§7). |
| `baseline/catalog.json` | Structured record of every runnable sample (solvers, physics, mesh, regions, constitutive, outputs) — 635 decks. |
| `baseline/compat_matrix.json` | The full `(deck × family)` compatibility matrix: 635 × 3 verdicts + reason counts. |
| `baseline/matrix_baseline.jsonl` | Runtime matrix, **pre-fix** (`DFN_WORKBENCH_NO_FIX=1`). |
| `baseline/matrix.jsonl` | Runtime matrix, **post-fix** (resumable cache; the source of `report/REPORT.*`). |
| `baseline/taxonomy.json` | The matrix clustered into root causes. |

Regenerate:

```bash
make catalog        # catalog.json + compat_matrix.json
make test-matrix    # (or test-smoke) fill matrix.jsonl
make report         # taxonomy.json + report/REPORT.{md,csv,html}
```

The engine these describe is in `../ARCHITECTURE.md`; the local test entry
points are in `../TESTING.md`.
