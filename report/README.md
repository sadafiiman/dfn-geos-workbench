# Reports

| File | What |
|---|---|
| `REPORT.md` / `REPORT.html` / `REPORT.csv` | Generated from the local test matrix (`make report`): per-family pass rates, root-cause categories, the full compatibility matrix, per-case detail (status, rc, runtime, outputs), and a baseline-vs-final section. |
| `feasibility_report.md` | Task-1 feasibility study (dfnWorks → GEOS integration). |
| `constitutive_libraries_report.md` | Task-2 feasibility (MFront/MGIS · Marmot). |

Regenerate with:

```bash
make report
# or
python3 scripts/baseline_taxonomy.py
python3 scripts/make_report.py --matrix docs/refactor/baseline/matrix.jsonl \
    --baseline docs/refactor/baseline/matrix_baseline.jsonl
```

`make report` exits non-zero when a non-pass is not explained by the allow-list
(`docs/refactor/01-failure-taxonomy.md`), i.e. it is a genuine defect.
