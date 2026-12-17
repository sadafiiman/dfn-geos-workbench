# GEOS `inputFiles` — sample readiness report

Every runnable deck under `GEOS/inputFiles` (635), with its dependencies, whether the panel's **Quick process** can start it, and what **built-in GEOS / Marmot / MFront** can do.

**How to read it**

- **Quick process** — `yes — single XML` (drop just the deck), `yes — upload the XML + N file(s)` (upload the listed files with it), or `no — missing data` (the corpus omits a mesh/table).
- **Verdict** — 🟢 `compatible` runs as-is; 🟡 `limited` runs with a labelled approximation; 🔴 `incompatible` cannot run for that family (the reason is shown).
- **run (b/m/f)** — the observed runtime status from the last local matrix: ✅ pass · ❌ fail · ⏱ timeout · 🚫 blocked · `·` not run yet.
- Where a local run exists, the verdict reflects the **observation**, not just the engine's prediction: a family the engine calls compatible but that actually failed is 🔴 `incompatible` with a `runtime.*` reason. Columns without a run are the engine's **prediction** and may still be optimistic.
- A colored **HTML** version (real green/red) is written alongside this file: `SAMPLE_READINESS.html`.

## Summary

* decks: **635**  ·  quick-process-able: **616** (**91** as a single XML)  ·  blocked (missing data): **19**

| family | 🟢 compatible | 🟡 limited | 🔴 incompatible |
|---|---:|---:|---:|
| builtin | 615 | 0 | 20 |
| marmot | 20 | 108 | 507 |
| mfront | 9 | 63 | 563 |

*Observed in the last local matrix* — where a run exists, the verdict above already reflects it.

| family | ✅ pass | ❌ fail | ⏱ timeout | 🚫 blocked |
|---|---:|---:|---:|---:|
| builtin | 30 | 1 | 1 | 0 |
| marmot | 128 | 95 | 47 | 365 |
| mfront | 72 | 136 | 36 | 391 |

## Per-deck detail

| deck | deps | quick process | built-in | marmot | mfront | run (b/m/f) | marmot/mfront reason |
|---|---:|---|---|---|---|---|---|
| `compositionalMultiphaseFlow/2ph_cap_1d_ihu.xml` | 0 xml, 2 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/4comp_2ph_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/4comp_2ph_cap_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/SPE10/deadOilSpe10Layers84_85_benchmark.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/SPE10/deadOilSpe10Layers84_85_benchmark2.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/SPE10/deadOilSpe10Layers84_85_smoke_2d.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/SPE11/b/spe11b_vti_source_00840x00120.xml` | 4 xml, 1 data, **42 missing** | no — missing data: ../tables/gasRelperm_spe11b_1.txt, ../tables/gasRelperm_spe11b_2.txt, ../tables/gasRelperm_spe11b_3.txt | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/SPE11/b/tables/pvtdriver.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_benchmark.xml` | 1 xml, 2 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/buckleyLeverettProblem/buckleyLeverett_smoke.xml` | 1 xml, 2 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/isothermalLeakyWell/isothermalLeakyWell_benchmark.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/isothermalLeakyWell/isothermalLeakyWell_smoke_3d.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/thermalLeakyWell/thermalLeakyWell_base_iterative.xml` | 0 xml, 10 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/thermalLeakyWell/thermalLeakyWell_benchmark.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/benchmarks/thermalLeakyWell/thermalLeakyWell_smoke_3d.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/c1-ppu/grav_seg_c1ppu_drain.xml` | 1 xml, 6 data | yes — upload the XML + 7 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/c1-ppu/grav_seg_c1ppu_hyst.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/co2_flux_3d.xml` | 0 xml, 9 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/co2_flux_dirichlet.xml` | 0 xml, 4 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/co2_hybrid_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/bottom_layer_SPE10/bottom_layer_SPE10.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/bottom_layer_SPE10/bottom_layer_SPE10_DBC.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/buckleyLeverett_1d/buckleyLeverett_1d.xml` | 0 xml, 2 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/buckleyLeverett_1d/buckleyLeverett_1d_DBC.xml` | 0 xml, 2 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/grav_seg_1d/grav_seg_1d.xml` | 0 xml, 4 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/dbc/grav_seg_1d/grav_seg_1d_DBC.xml` | 0 xml, 4 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_2ph_staircase_gravity_segregation_3d.xml` | 0 xml, 10 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_baker_1d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_corey_1d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_corey_1d_fractured.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_3d_iterative.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_3d_transmi_output.xml` | 2 xml, 3 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_hybrid_3d.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_hybrid_3d_iterative.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_obl_3d.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_staircase_obl_3d_iterative.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/deadoil_3ph_stone2_1d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/initialization_2phase.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/initialization_2phase_4comp.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/initialization_2phase_no_cappres.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/initialization_3phase.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/overallCompositionFormulation/co2_2d_plume/co2_2d_plume_Z.xml` | 0 xml, 4 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/overallCompositionFormulation/gravitySegregation/grav_seg_drain_Z.xml` | 1 xml, 6 data | yes — upload the XML + 7 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/soreideWhitson/1D_100cells/1D_benchmark.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/soreideWhitson/1D_100cells/1D_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/soreideWhitson/gravSeg/gravSeg.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/soreideWhitson/lockExchange/lockExchange_Z.xml` | 1 xml, 7 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseFlow/soreideWhitson/lockExchange/lockExchange_rho.xml` | 1 xml, 7 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/benchmarks/Class09Pb3/class09_pb3_benchmark.xml` | 4 xml, 18 data, **1 missing** | no — missing data: ../../../../../GEOSDATA/DataSets/Class09_p3/Johansen_faces.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `compositionalMultiphaseWell/benchmarks/Class09Pb3/class09_pb3_benchmark_mc.xml` | 4 xml, 18 data, **1 missing** | no — missing data: ../../../../../GEOSXDATA/DataSets/Class09_p3/Johansen_faces.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `compositionalMultiphaseWell/benchmarks/Class09Pb3/class09_pb3_benchmark_mct.xml` | 4 xml, 18 data, **1 missing** | no — missing data: ../../../../../GEOSXDATA/DataSets/Class09_p3/Johansen_faces.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `compositionalMultiphaseWell/benchmarks/Class09Pb3/class09_pb3_smoke_3d.xml` | 1 xml, 15 data | yes — upload the XML + 16 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/benchmarks/Egg/deadOilEggVTK_benchmark.xml` | 1 xml, 2 data, **13 missing** | no — missing data: ../../../../../GEOSDATA/DataSets/Egg/egg.vtu, ../../../../../GEOSDATA/DataSets/Egg/wellInjector1.vtk, ../../../../../GEOSDATA/DataSets/Egg/wellInjector2.vtk | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `compositionalMultiphaseWell/benchmarks/Egg/deadOilEgg_benchmark.xml` | 1 xml, 2 data, **1 missing** | no — missing data: ../../../../../GEOSDATA/DataSets/Egg/egg.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `compositionalMultiphaseWell/benchmarks/Egg/deadOilEgg_smoke_3d.xml` | 1 xml, 2 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/black_oil_wells_saturated_3d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/black_oil_wells_saturated_3d_stone2.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/black_oil_wells_unsaturated_3d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/black_oil_wells_unsaturated_3d_stone2.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/bos.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/compositional_multiphase_wells_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/compositional_multiphase_wells_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/compositional_multiphase_wells_9comp_dirichlet_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dead_oil_wells_2d.xml` | 0 xml, 10 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dead_oil_wells_hybrid_2d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dome_kvalue_bench.xml` | 3 xml, 7 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dome_kvalue_smoke.xml` | 3 xml, 7 data | yes — upload the XML + 10 file(s) | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | ❌ 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dome_soreide_whitson_bench.xml` | 3 xml, 1 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/dome_soreide_whitson_smoke.xml` | 3 xml, 1 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/isothm_mass_inj_table.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/isothm_vol_inj_table.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/resvol_constraint.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/simpleCo2InjTutorial_iterative_smoke.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/simpleCo2InjTutorial_smoke.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staged_close_perf_1.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staged_close_perf_2.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staged_open_perf_1.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staged_open_perf_2.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staircase_co2_wells_3d.xml` | 0 xml, 5 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staircase_co2_wells_hybrid_3d.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staircase_co2_wells_hybrid_3d_iterative.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `compositionalMultiphaseWell/staircase_co2_wells_thermal_3d_iterative.xml` | 0 xml, 5 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `constitutiveDriver/testPVT.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_CO2Brine.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_CO2BrineTables.xml` | 0 xml, 4 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_Compositional.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_PhaseComposition.xml` | 0 xml, 5 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_ThreePhaseCompositional.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testPVT_docExample.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_3_phase_example.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_BrooksCorey.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_TableHyst2ph.xml` | 0 xml, 8 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_Table_2_phase.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_Table_3_phase.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_VanGenuchten.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testRelperm_docExample.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `constitutiveDriver/testTriaxial_delftEggCase1.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_delftEggCase2.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_delftEggLoadPathDryUseLinear.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_delftEggLoadPathWetUseLinear.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_delftEggUseLinear.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_druckerPragerExtended.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_elasticIsotropic.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_elasticIsotropicPressureDependent.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_modifiedCamClay.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/testTriaxial_modifiedCamClayVolumetric.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_DruckerPrager.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ExtendedDruckerPrager.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ExtendedDruckerPrager_basicExample.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ModifiedCamClay.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ViscoDruckerPrager.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ViscoExtendedDruckerPrager.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `constitutiveDriver/triaxialDriver_ViscoModifiedCamClay.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `efemFractureMechanics/EmbFrac_Compression_CoulombFriction_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/EmbFrac_Compression_Frictionless_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/SneddonRotated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/SneddonRotated_benchmark2.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ 🚫 | incompatible.runtime.solver |
| `efemFractureMechanics/SneddonRotated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFracShapes_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | ✅ ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_iterative_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_staticCondensation_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_staticCondensation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `efemFractureMechanics/Sneddon_embeddedFrac_verification.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🔴 incompatible | · ✅ 🚫 | incompatible.mfront-embedded-fracture |
| `hydraulicFracturing/Sneddon_hydroFrac_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `hydraulicFracturing/Sneddon_hydroFrac_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `hydraulicFracturing/heterogeneousInSitu_benchmark.xml` | 1 xml, 0 data, **11 missing** | no — missing data: $table_root$/bulkModulus.csv, $table_root$/flowRate.csv, $table_root$/flowRate_time.csv | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `hydraulicFracturing/heterogeneousInSitu_smoke.xml` | 1 xml, 11 data, **11 missing** | no — missing data: $table_root$/bulkModulus.csv, $table_root$/flowRate.csv, $table_root$/flowRate_time.csv | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `hydraulicFracturing/hydrofractureSinglePhase2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdEdgeBased_C3D6_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | ✅ ✅ ❌ | limited.runtime.solver |
| `hydraulicFracturing/kgdNodeBased_C3D6_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `hydraulicFracturing/kgdToughnessDominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdToughnessDominated_poroelastic_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdToughnessDominated_poroelastic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `hydraulicFracturing/kgdToughnessDominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/kgdToughness_Leakoff_Dominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdToughness_Leakoff_Dominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdToughness_Storage_Dominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdToughness_Storage_Dominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdValidation_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdValidation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `hydraulicFracturing/kgdViscosityDominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdViscosityDominated_poroelastic_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/kgdViscosityDominated_poroelastic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `hydraulicFracturing/kgdViscosityDominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pennyShapedAnisotropicScaledToughness_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedAnisotropicToughness_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedAnisotropicToughness_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pennyShapedToughnessDominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedToughnessDominated_poroelastic_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedToughnessDominated_poroelastic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pennyShapedToughnessDominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pennyShapedViscosityDominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedViscosityDominated_poroelastic_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pennyShapedViscosityDominated_poroelastic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pennyShapedViscosityDominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pknViscosityDominated_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pknViscosityDominated_poroelastic_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/pknViscosityDominated_poroelastic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `hydraulicFracturing/pknViscosityDominated_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `hydraulicFracturing/walshQuarterNoChombo_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/walshQuarterNoChombo_iterative_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `hydraulicFracturing/walshQuarterNoChombo_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `immiscibleMultiphaseFlow/immiscibleTwoPhase_BuckleyLeverett/buckleyLeverett_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `immiscibleMultiphaseFlow/immiscibleTwoPhase_CapillaryPressure/immiscibleTwoPhase_CapillaryPressure.xml` | 0 xml, 5 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_direct.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `immiscibleMultiphaseFlow/immiscibleTwoPhase_SPE10_layer84/immiscibleTwoPhase_SPE10_layer84_benchmark_iterative.xml` | 1 xml, 10 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `immiscibleMultiphaseFlow/immiscible_2phaseFlow_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `inducedSeismicity/SCEC_BP6_QD_S_explicit.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `inducedSeismicity/SCEC_BP6_QD_S_implicit.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `inducedSeismicity/SeismicityRate_analytical_verification_smoke.xml` | 0 xml, 2 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `inducedSeismicity/SeismicityRate_poromechanics_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `inducedSeismicity/SeismicityRate_poromechanics_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.solver |
| `inducedSeismicity/SpringSliderExplicit_A_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `inducedSeismicity/SpringSliderExplicit_S_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `inducedSeismicity/SpringSliderImplicit_A_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `inducedSeismicity/SpringSliderImplicit_S_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `initialization/gravityInducedStress_initialization_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `initialization/gravityInducedStress_initialization_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `initialization/userdefinedStress_initialization_benchmark.xml` | 1 xml, 7 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `initialization/userdefinedStress_initialization_smoke.xml` | 1 xml, 7 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | ✅ ✅ ✅ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_PassingCrack_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ALM_SimpleCubes_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ALM_SingleFracCompression_benchmark.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_SingleFracCompression_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_Sneddon_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ALM_Sneddon_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_TFrac_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ALM_TFrac_iterative_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_TFrac_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_UnstructuredCrack_benchmark.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_UnstructuredCrack_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `lagrangianContactMechanics/ALM_slippingFault_horizontal_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ALM_slippingFault_vertical_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_PEBICrack_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_PassingCrack_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_SimpleCubes_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_SingleFracCompression_benchmark.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_SingleFracCompression_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_Sneddon_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_Sneddon_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_TFrac_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_TFrac_iterative_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_TFrac_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_UnstructuredCrack_benchmark.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_UnstructuredCrack_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_slippingFault_horizontal_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/ContactMechanics_slippingFault_vertical_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `lagrangianContactMechanics/LagrangeContactBubbleStab_FixedSlip_iterative_smoke.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.adapter-crash |
| `lagrangianContactMechanics/LagrangeContactBubbleStab_FixedSlip_smoke.xml` | 1 xml, 4 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.adapter-crash |
| `lagrangianContactMechanics/LagrangeContactBubbleStab_singleFracCompression_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.adapter-crash |
| `materialPointMethod/dfgMovingGrid/mpm_dfgMovingGrid.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `materialPointMethod/particleRepartition/mpm_particleRepartition.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `materialPointMethod/singleParticle/mpm_singleParticle.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.solver |
| `meshGeneration/multiBodyMeshGen_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | ✅ ✅ ✅ | limited.runtime.solver |
| `multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_horizontalFrac_smoke.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `multiphaseFlowFractures/deadOil_fractureMatrixFlow_edfm_inclinedFrac_smoke.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multiphaseFlowFractures/deadoil_3ph_corey_2d_edfm.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multiphaseFlowFractures/deadoil_3ph_corey_2d_impermeableFault.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multiphaseFlowFractures/deadoil_3ph_corey_edfm_1d.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multiphaseFlowFractures/deadoil_3ph_corey_pedfm_impermeableFault_smoke.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multipleMeshBodies/testMultipleBodies.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | ✅ ✅ ✅ | limited.runtime.solver |
| `multiscalePreconditioner/singlePhaseFlow/cube_amg.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `multiscalePreconditioner/singlePhaseFlow/cube_msrsb.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `multiscalePreconditioner/singlePhasePoromechanics/cube_amg.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `multiscalePreconditioner/singlePhasePoromechanics/cube_msrsb.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `multiscalePreconditioner/solidMechanics/cube_amg.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `multiscalePreconditioner/solidMechanics/cube_msrsb.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `phaseField/PhaseFieldFracture_CohesiveModel.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_DamageAndLoad.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_DamageOnly.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_MultiRegion.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_Nucleation_benchmark.xml` | 1 xml, 5 data | yes — upload the XML + 6 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_Nucleation_calibration.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_Nucleation_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_SpectralSplit_Brittle.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_SpectralSplit_Cohesive.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_VolDevSplit_Brittle.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldFracture_VolDevSplit_Cohesive.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldPoromechanics_Nucleation_Injection.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldPoromechanics_Nucleation_Wellbore.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldPoromechanics_Nucleation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/PhaseFieldPoromechanics_multiCracks.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/singleEdgeNotch/PhaseFieldFracture_SingleEdgeNotchShear_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/singleEdgeNotch/PhaseFieldFracture_SingleEdgeNotchShear_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/singleEdgeNotch/PhaseFieldFracture_SingleEdgeNotchTension_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/singleEdgeNotch/PhaseFieldFracture_SingleEdgeNotchTension_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_benchmark.xml` | 1 xml, 0 data, **1 missing** | no — missing data: ../../../../../GEOSDATA/DataSets/PhaseField/threePointsBendSingleNotch/threePointsBendingSingleNotch.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `phaseField/benchmark/threePointsBending/PhaseFieldFracture_ThreePointsBending_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.solver |
| `phaseField/benchmark/threePointsBendingWithHoles/PhaseFieldFracture_ThreePointsBendWithHoles_benchmark.xml` | 1 xml, 0 data, **1 missing** | no — missing data: ../../../../../GEOSDATA/DataSets/PhaseField/threePointsBendWithHoles/threePointsBendingWithHoles.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `phaseField/benchmark/threePointsBendingWithHoles/PhaseFieldFracture_ThreePointsBendWithHoles_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solver |
| `poromechanics/PoroDelftEggWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | ✅ ✅ ⏱ | limited.runtime.solver |
| `poromechanics/PoroDruckerPragerWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroDruckerPragerWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElasticWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `poromechanics/PoroElasticWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `poromechanics/PoroElastic_CarmanKozenyPermeability_fim_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_CarmanKozenyPermeability_sequential_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_Mandel_benchmark_fim.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `poromechanics/PoroElastic_Mandel_benchmark_sequential.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `poromechanics/PoroElastic_Mandel_prism6_benchmark.xml` | 2 xml, 8 data, **1 missing** | no — missing data: ../../../GEOSDATA/DataSets/mandelMeshes/mandel_prism6_0430_cells.vtu | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanics/PoroElastic_Mandel_prism6_iterative_smoke.xml` | 2 xml, 9 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanics/PoroElastic_Mandel_prism6_smoke.xml` | 2 xml, 9 data | yes — upload the XML + 11 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanics/PoroElastic_Mandel_smoke_fim.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/PoroElastic_Mandel_smoke_sequential.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/PoroElastic_Terzaghi_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanics/PoroElastic_Terzaghi_iterative_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `poromechanics/PoroElastic_Terzaghi_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `poromechanics/PoroElastic_deadoil_3ph_baker_2d_fim.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `poromechanics/PoroElastic_deadoil_3ph_baker_2d_fim_iterative.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `poromechanics/PoroElastic_deadoil_3ph_baker_2d_sequential.xml` | 1 xml, 3 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `poromechanics/PoroElastic_gravity.xml` | 0 xml, 7 data | yes — upload the XML + 7 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/PoroElastic_hybridHexPrism_co2_fim_3d.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_hybridHexPrism_co2_sequential_3d.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_co2_3d_fim.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_co2_3d_fim_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_co2_3d_fim_stab.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_co2_3d_sequential.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_co2_3d_sequential_stab.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_singlephase_3d_fim.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_singlephase_3d_fim_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_singlephase_3d_fim_stab.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_singlephase_3d_sequential.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroElastic_staircase_singlephase_3d_sequential_stab.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroModifiedCamClayWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `poromechanics/PoroViscoDruckerPrager_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `poromechanics/PoroViscoExtendedDruckerPrager_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanics/PoroViscoModifiedCamClay_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/ReservoirThermoPoroElastic_Circulation_debug.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanics/ReservoirThermoPoroElastic_Circulation_iterative_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `poromechanics/impermeableFault_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/impermeableFault_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanics/nonlinearAcceleration/smallEggModel/smallEggModel.xml` | 0 xml, 0 data, **1 missing** | no — missing data: ../../../GEOSDATA/DataSets/Egg/egg_withBurdens_small.vts | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanics/nonlinearAcceleration/validationCase/validationCase.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `poromechanics/permeableFault_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `poromechanics/permeableFault_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ESG_friction_cohesion_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_DruckerPrager_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_well_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.adapter-crash |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_multiphasePoromechanics_curvedFrac_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/ALM_singlephasePoromechanics_curvedFrac_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/PoroElastic_ALM_conformingFracture_2d_openingFrac_horizontal_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/PoroElastic_ALM_conformingFracture_2d_openingFrac_vertical_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ESG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ISG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ESG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ISG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/ExponentialDecayPermeability_conformingFracture_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_BartonBandis_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_BartonBandis_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_sequential_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_horizontal_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_horizontal_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_sequential_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_dfm_PEBICrack_iterative_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/PoroElastic_dfm_PEBICrack_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_smoke.xml` | 1 xml, 9 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_well_fim_smoke.xml` | 1 xml, 9 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_well_seq_smoke.xml` | 1 xml, 9 data | yes — upload the XML + 10 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_well_fim_new_smoke.xml` | 0 xml, 0 data | yes — single XML | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_well_seq_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/singlePhasePoromechanics_WellInFault_fim_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/singlePhasePoromechanics_WellInFault_seq_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/yieldAcceleration/validation_case_smoke_fim.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/Contact/LagrangianMultipliers/yieldAcceleration/validation_case_smoke_seq.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/EDFM/ExponentialDecayPermeability_edfm_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_eggModel_large.xml` | 0 xml, 0 data, **1 missing** | no — missing data: ../../../GEOSDATA/DataSets/Egg/egg_withBurdens_large.vts | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_eggModel_small.xml` | 0 xml, 0 data, **1 missing** | no — missing data: ../../../GEOSDATA/DataSets/Egg/egg_withBurdens_small.vts | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_benchmark.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ 🚫 | incompatible.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_iterative_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_inclinedFrac_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | ✅ ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_pennyCrack_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ 🚫 | incompatible.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_pennyCrack_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ 🚫 | incompatible.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_pressurizedFrac_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_verticalFrac_benchmark.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ 🚫 | incompatible.runtime.solver |
| `poromechanicsFractures/EDFM/PoroElastic_efem-edfm_verticalFrac_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/SlipPermeability_embeddedFrac.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/SlipPermeability_pEDFM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/EDFM/WillisRichardsPermeability_efem-edfm_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ESG_friction_cohesion_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_DruckerPrager_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_inclinedFault_ISG_well_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.adapter-crash |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_multiphasePoromechanics_curvedFrac_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/ALM_singlephasePoromechanics_curvedFrac_smoke.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/PoroElastic_ALM_conformingFracture_2d_openingFrac_horizontal_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/PoroElastic_ALM_conformingFracture_2d_openingFrac_vertical_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ESG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ISG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_stable_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ESG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ESG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ISG_benchmark.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/AugmentedLagrangianMultipliers/verticalFault_unstable_ISG_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/ExponentialDecayPermeability_conformingFracture_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_BartonBandis_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_BartonBandis_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_sequential_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_faultSlip_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_horizontal_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_horizontal_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_sequential_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_sequential_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_conformingFracture_2d_openingFrac_vertical_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_dfm_PEBICrack_iterative_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/PoroElastic_dfm_PEBICrack_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_smoke.xml` | 1 xml, 1 data, **8 missing** | no — missing data: ../../MULTIPHASE_TABLES/elevation.txt, ../../MULTIPHASE_TABLES/initCO2CompFrac.txt, ../../MULTIPHASE_TABLES/initTemp.txt | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_well_fim_smoke.xml` | 1 xml, 1 data, **8 missing** | no — missing data: ../../MULTIPHASE_TABLES/elevation.txt, ../../MULTIPHASE_TABLES/initCO2CompFrac.txt, ../../MULTIPHASE_TABLES/initTemp.txt | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/multiphasePoromechanics_FaultModel_well_seq_smoke.xml` | 1 xml, 1 data, **8 missing** | no — missing data: ../../MULTIPHASE_TABLES/elevation.txt, ../../MULTIPHASE_TABLES/initCO2CompFrac.txt, ../../MULTIPHASE_TABLES/initTemp.txt | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_smoke.xml` | 1 xml, 1 data, **7 missing** | no — missing data: ../../DATATABLES/effectiveSigma_xx.csv, ../../DATATABLES/effectiveSigma_yy.csv, ../../DATATABLES/effectiveSigma_zz.csv | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_well_fim_new_smoke.xml` | 0 xml, 0 data | yes — single XML | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/singlePhasePoromechanics_FaultModel_well_seq_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/singlePhasePoromechanics_WellInFault_fim_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/singlePhasePoromechanics_WellInFault_seq_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/yieldAcceleration/validation_case_smoke_fim.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `poromechanicsFractures/test/Contact/LagrangianMultipliers/yieldAcceleration/validation_case_smoke_seq.xml` | 2 xml, 1 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `proppant/FlowProppantBedTransport2d_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `proppant/FlowProppantTransport2d_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `proppant/ProppantGelTransport_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `proppant/ProppantSlotTest_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `proppant/ProppantSlotTest_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/10x10x10Hex_LaplaceFEM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/10x10x10Hex_LaplaceVEM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/10x5x15Wedges_LaplaceVEM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/15x5x10Tets_LaplaceVEM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/50x10x5Hex_LaplaceFEM_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `simplePDE/hybridHexPrism_LaplaceVEM_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/3D_10x10x10_compressible_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/3D_10x10x10_thermalCompressible_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/FieldCaseTutorial3_Isothermal_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/FieldCaseTutorial3_Thermal_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/FieldCaseTutorial3_composite_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/FieldCaseTutorial3_smoke.xml` | 1 xml, 8 data | yes — upload the XML + 9 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/PressurePerm_1d_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/PressurePerm_2d_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/compressible_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/compressible_1d_2solids.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/compressible_2d_2fluids.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/compressible_2d_2fluids_hybrid.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/compressible_2d_2fluids_hybrid_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/incompressible_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/incompressible_pebi3d.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_consistency_mfd.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_consistency_mixed.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_consistency_tpfa.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_hybridMesh_mixed_iterative_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_hybridMesh_mixed_partialRegion_smoke.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_hybridMesh_mixed_prescribed_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/polyhedralDiscretizations/incompressible_hybridMesh_mixed_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/sourceFlux_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/sourceFlux_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/staircase_3d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressibleWell.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressibleWell_iterative_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_2d_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_2d_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_referenceConductivity.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_temperatureDependentSinglePhaseThermalConductivity_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_temperatureDependentSinglePhaseThermalConductivity_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_temperatureDependentVolumetricHeatCapacity_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalCompressible_temperatureDependentVolumetricHeatCapacity_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/thermalViscosity_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/vtk/3D_10x10x10_compressible_hex_gravity_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlow/vtk/3D_10x10x10_compressible_tetra_gravity_smoke.xml` | 1 xml, 1 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureFlowWithGravity_conforming_2d_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureFlow_conforming_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureFlow_conforming_2d_vtk_input.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureJunctionFlow_conforming_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlowWithGravity_conforming_2d_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlowWithGravity_edfm_verticalFrac_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_conforming_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_edfm_horizontalFrac_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_edfm_horizontalFrac_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_edfm_inclinedFrac_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_edfm_inclinedFrac_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/fractureMatrixFlow_pedfm_impermeableFracture_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/impermeableFault_conforming_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseFlowFractures/impermeableFault_conforming_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_benchmark.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/ChainSerial_1DAllKinetic_smoke.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/MoMaSEasy_1DAdvective_benchmark.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/MoMaSEasy_1DDiffusive_benchmark.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/MoMaSEasy_2DAdvective_benchmark.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/MoMaSMedium_1DAdvective_benchmark.xml` | 5 xml, 0 data | yes — upload the XML + 5 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/mixedReactionCarbonateSystemPorosityUpdateThermal_1D_smoke.xml` | 4 xml, 0 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/mixedReactionCarbonateSystemPorosityUpdate_1D_smoke.xml` | 4 xml, 0 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseReactiveTransport/mixedReactionCarbonateSystem_1D_smoke.xml` | 4 xml, 0 data | yes — upload the XML + 4 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/compressible_single_phase_wells_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/compressible_single_phase_wells_1d_skinFactor.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/compressible_single_phase_wells_hybrid_1d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/incompressible_single_phase_wells_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/incompressible_single_phase_wells_hybrid_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/perf_status_test.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/staircase_single_phase_wells_3d.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/staircase_single_phase_wells_3d_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/staircase_single_phase_wells_hybrid_3d.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `singlePhaseWell/staircase_single_phase_wells_hybrid_3d_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `solidMechanics/DruckerPragerWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `solidMechanics/DruckerPragerWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/ExtendedDruckerPragerWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `solidMechanics/ExtendedDruckerPragerWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `solidMechanics/KirschProblem_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/KirschProblem_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/ModifiedCamClayWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `solidMechanics/ModifiedCamClayWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/OpenWellbore.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/beamBending_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/beamBending_hybridHexPrism_smoke.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/beamBending_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/beamBending_tetra_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/beamBending_vem_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/beamBending_vem_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/beamBending_vem_tetra_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/benchmarks/SSLE-QS-small.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/benchmarks/SSLE-io.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `solidMechanics/benchmarks/VerticalElasticWellbore.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/casedWellbore.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/elasticHollowCylinder_isotropic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | ✅ ✅ ✅ | limited.runtime.solver |
| `solidMechanics/elasticHollowCylinder_orthotropic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/elasticHollowCylinder_transverseIsotropic_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/gravity.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/mechanicsWithHeterogeneousMaterials.xml` | 0 xml, 8 data | yes — upload the XML + 8 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/plasticCubeReset.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `solidMechanics/sedov_finiteStrain_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/sedov_ssle_benchmark1.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/sedov_ssle_benchmark2.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/sedov_ssle_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/sedov_with_bias.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `solidMechanics/solidMechBlock.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `solidMechanics/viscoExtendedDruckerPrager_relaxation_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `solidMechanics/viscoExtendedDruckerPrager_relaxation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `surfaceGeneration/DryFrac_StaticPenny_PrismElem.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `surfaceGeneration/DryFrac_ThreeNodesPinched_HorizontalFrac.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟢 compatible | 🟢 compatible | ✅ ✅ ✅ | ok |
| `surfaceGeneration/DryFrac_ThreeNodesPinched_SlantFrac.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `surfaceGeneration/SurfaceGenerator.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `surfaceGeneration/cube_8.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟢 compatible | 🟢 compatible | · ✅ ✅ | ok |
| `thermalMultiphaseFlow/co2_thermal_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalMultiphaseFlow/co2_thermal_2d_iterative.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `thermalMultiphaseFlow/co2_thermal_injwell_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalMultiphaseFlow/co2_thermal_obl_3d.xml` | 0 xml, 1 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalMultiphaseFlow/co2_thermal_prdwell_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalMultiphaseFlow/co2_thermal_well_2d.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/egsCollab_thermalFlow/egsCollab_thermalFlow_initialCond_coarse.xml` | 2 xml, 5 data | yes — upload the XML + 7 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/egsCollab_thermalFlow/egsCollab_thermalFlow_initialCond_fine.xml` | 2 xml, 5 data | yes — upload the XML + 7 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/egsCollab_thermalFlow/egsCollab_thermalFlow_injection_coarse.xml` | 2 xml, 11 data | yes — upload the XML + 13 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/egsCollab_thermalFlow/egsCollab_thermalFlow_injection_fine.xml` | 2 xml, 11 data | yes — upload the XML + 13 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_benchmark.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_conforming_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_edfm_benchmark.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermalSinglePhaseFlowFractures/fractureMatrixThermalFlow_edfm_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `thermoPoromechanics/ThermoDruckerPrager_1DCooling_fim_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `thermoPoromechanics/ThermoElastic_1DCooling_fim_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `thermoPoromechanics/ThermoElastic_1DCooling_sq_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `thermoPoromechanics/ThermoPoroDruckerPrager_consolidation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_SinglePhase_ThermalGradient_benchmark_fim.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_SinglePhase_ThermalGradient_benchmark_sequential.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_SinglePhase_ThermalGradient_smoke_fim.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_SinglePhase_ThermalGradient_smoke_sequential.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_consolidation_benchmark_fim.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_consolidation_benchmark_sequential.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_consolidation_iterative_smoke_fim.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_fim.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | ✅ ✅ ⏱ | limited.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_consolidation_smoke_sequential.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `thermoPoromechanics/ThermoPoroElastic_staircase_co2_iterative_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `thermoPoromechanics/ThermoPoroElastic_staircase_co2_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `thermoPoromechanics/ThermoPoroExtendedDruckerPrager_consolidation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `thermoPoromechanics/ThermoPoroMCC_consolidation_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `thermoPoromechanicsFractures/ThermoPoroElastic_conforming_benchmark.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `thermoPoromechanicsFractures/ThermoPoroElastic_conforming_smoke.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ ❌ ❌ | incompatible.runtime.solver |
| `thermoPoromechanicsFractures/ThermoPoroElastic_efem-edfm_eggModel_small.xml` | 0 xml, 0 data, **1 missing** | no — missing data: ../../../GEOSDATA/DataSets/Egg/egg_withBurdens_small.vts | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | inputs.missing-data |
| `thermoPoromechanicsFractures/ThermoPoroElastic_efem-edfm_verticalFrac_benchmark.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ 🚫 | incompatible.runtime.solver |
| `thermoPoromechanicsFractures/ThermoPoroElastic_efem-edfm_verticalFrac_smoke.xml` | 3 xml, 0 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ 🚫 | limited.runtime.solver |
| `wavePropagation/acous3D_Q1_srcTable_dtCFL_smoke.xml` | 0 xml, 3 data | yes — upload the XML + 3 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q3_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q3_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q3_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q3_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q5_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q5_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q5_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_Q5_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_pml_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acous3D_vti_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/acouselas3D_Q2_abc_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acous3D_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acous3D_benchmark_Q3.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acouselas3D_komatitsch_flu.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acouselas3D_komatitsch_sol.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acouselas3D_layers_aea.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/acouselas3D_layers_eae.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/elas3D_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/benchmarks/elas3D_benchmark_Q3.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_DAS_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q3_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q3_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q3_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q3_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q5_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q5_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q5_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_Q5_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_abc_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_att_smoke.xml` | 0 xml, 0 data | yes — single XML | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_firstOrder_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_firstOrder_fs_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wavePropagation/elas3D_vti_abc_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.solid |
| `wellbore/CasedElasticWellbore_ImperfectInterfaces_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/CasedElasticWellbore_ImperfectInterfaces_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `wellbore/CasedElasticWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `wellbore/CasedElasticWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `wellbore/CasedThermoElasticWellbore_ImperfectInterfaces_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/CasedThermoElasticWellbore_ImperfectInterfaces_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/CasedThermoElasticWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/CasedThermoElasticWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | ✅ ❌ ❌ | incompatible.runtime.solver |
| `wellbore/DeviatedElasticWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/DeviatedElasticWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🟡 limited | · ✅ ✅ | limited.runtime.solver |
| `wellbore/DeviatedPoroElasticWellbore_Drilling_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ❌ ❌ | incompatible.runtime.solver |
| `wellbore/DeviatedPoroElasticWellbore_Drilling_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `wellbore/DeviatedPoroElasticWellbore_Injection_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ❌ | incompatible.runtime.solver |
| `wellbore/DeviatedPoroElasticWellbore_Injection_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ❌ | limited.runtime.solver |
| `wellbore/ThermoPoroElasticWellbore_benchmark.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · ⏱ ⏱ | incompatible.runtime.solver |
| `wellbore/ThermoPoroElasticWellbore_smoke.xml` | 1 xml, 0 data | yes — upload the XML + 1 file(s) | 🟢 compatible | 🟡 limited | 🔴 incompatible | · ✅ ⏱ | limited.runtime.solver |
| `wellboreECP/compositionalMultiphaseFlow/level01/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/compositionalMultiphaseFlow/level02/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/compositionalMultiphaseFlow/level03/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/compositionalMultiphaseFlow/level04/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/compositionalMultiphaseFlow/level05/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/compositionalMultiphaseFlow/level06/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/mechanics/level01/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level01/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level02/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level02/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level03/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level03/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level04/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level04/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level05/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level05/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level06/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/mechanics/level06/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.runtime.blocked |
| `wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🔴 incompatible | 🔴 incompatible | 🔴 incompatible | ⏱ 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level01/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level02/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level02/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level03/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level03/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level04/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level04/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level05/ECP_Wellbore_cpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level05/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
| `wellboreECP/singlePhaseFlow/level06/ECP_Wellbore_gpu.xml` | 2 xml, 0 data | yes — upload the XML + 2 file(s) | 🟢 compatible | 🔴 incompatible | 🔴 incompatible | · 🚫 🚫 | incompatible.fluid-only |
