# Architecture — the dfn–GEOS Workbench engine

The engine is a layered, standard-library-only Python package,
`workbench/`, plus the panel UI (`panel/`). Each layer has one job and a small
interface, so the panel, the CLI tools and the tests all share it.

```
            ┌──────────────────────────────────────────────────────────┐
            │ panel/ (webapp, jobs, materials, render) + CLI scripts    │
            └──────────────────────────────────────────────────────────┘
                                     │  uses
        ┌────────────────────────────────────────────────────────────────┐
        │ workbench/                                                      │
        │                                                                 │
  sample │  loader ──▶ catalog ──▶ compat ──▶ registries ──▶ validator    │
        │                                     (descriptors)              │
        │        assignment ──▶ converter ──▶ runner ──▶ postprocess      │
        │                                          │                      │
        │                                          ▼                      │
        │                                      reporter                   │
        └────────────────────────────────────────────────────────────────┘
```

## Layers

| Layer | Module | Responsibility |
|---|---|---|
| Loader | `workbench/loader.py` | Resolve `<Included>` / `<Parameters>` / `$vars` and relative paths; parse a deck into one merged `<Problem>` tree with provenance. |
| Catalog | `workbench/catalog.py` | Structured record per sample: solvers, physics, mesh, regions, constitutive models + parameters, outputs + event wiring, missing files, cost estimate. |
| Descriptors | `workbench/descriptors.py` | The one `ModelDescriptor` shape (id, family, parameters, state vars, physics, source) + JSON schema. |
| Registries | `workbench/registries.py` | Discover models: built-in (from GEOS `schema.xsd`), Marmot (headers), MFront (catalog + libraries). |
| Compatibility | `workbench/compat.py` | `(sample × family × model) → compatible | limited | incompatible` + stable reason token, decided up front. Data-driven rules, no scattered `if`s. |
| Converter | `workbench/converter.py` | Rewrite a deck's constitutive assignment (built-in/Marmot/MFront, single or per-region), **wire a VTK output**, **repair `useGlobalIds`**. Pure text in/out + an include-chain walk. |
| Validator | `workbench/validator.py` | Structured, actionable pre-run errors: model known, parameters in range, required values present. |
| Runner | `panel/jobs.py` (uses the converter) | Deterministic work dirs, per-run timeouts, dock/native wrapping, structured logs, artifact collection. |
| Post-process | `workbench/postprocess.py` | Validate the produced VTK/PVD (fields, NaN/Inf, time series) and extract metrics. |
| Reporter | `workbench/reporter.py` | Build `REPORT.{md,csv,html}` from matrix results; the "unexplained non-pass" gate. |
| Pipeline | `workbench/pipeline.py` (thin) | Wire the layers for one run; **QuickProcess is the same pipeline with default assignment**. |

## The compatibility model

Every sample is reduced to a `Catalog`; every family+model to a
`ModelDescriptor`. `compat.evaluate(catalog, family, model)` returns a verdict
with a machine-stable reason token:

| verdict | meaning | example reason |
|---|---|---|
| `compatible` | runs as-is, or with a value-preserving mapping | `ok` |
| `limited` | runs with a *labelled* approximation | `limited.properties`, `limited.wrapper`, `limited.adapter-crash` |
| `incompatible` | cannot run; the reason says why | `incompatible.fluid-only`, `incompatible.solid`, `inputs.missing-data` |

Reason tokens are the allow-list the test matrix gates on: a non-pass is
acceptable only if its reason is reviewed and allowed; otherwise it is a defect.

## What the converter changes (and preserves)

For a chosen backend the converter replaces **only** the solid model element(s)
in `<Constitutive>` (keeping every name), retags plain `Porous<Solid>` wrappers
to match, and preserves mesh, BCs, loads, events and outputs. It additionally:

* **wires a VTK output** the deck may be missing (adds `<VTK>` + an event
  targeting it) so every successful run yields ParaView output;
* **repairs `<VTKMesh useGlobalIds="1">`** to `0` when the referenced mesh has
  no `GlobalIds` arrays, following `.vtm → .vtu`.

Every approximation (an `E;nu`-only mapping, an elastic stand-in, an added
output) is recorded in `logs/constitutive.log` and the run report — nothing is
silent.

## Backends

* **GEOS** runs natively or in a docker image (`dfn-geos*`); the panel picks
  docker when the case needs an external model and a `dfn-geos-mat` image
  exists.
* **Marmot** and **MFront** models live in the `dfn-geos-mat` image; MFront
  behaviours are compiled on demand (in `dfn-materials`) and cached.
* On an arm64 host the amd64 images run under emulation (see `docs/BUILD.md`).

## Non-goals / honest limits

* The engine never fabricates data for a deck whose mesh/tables are absent — it
  reports `inputs.missing-data`.
* A pair that the physics forbids is `incompatible` with a reason, never
  force-passed.
* The Marmot/MFront adapter's known crash on contact/hydrofracture regions is
  surfaced as `limited.adapter-crash` until the adapter is fixed (tracked in
  the failure taxonomy).
