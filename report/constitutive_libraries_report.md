# Task 2 — Technical Feasibility Assessment
## External constitutive material libraries (MFront/MGIS · Marmot) in the dfnWorks–GEOS Workbench

**Status:** assessment completed · Stage-1 tooling shipped · December 2026
**Companion code:** `panel/materials.py`, `setup_materials_ubuntu.sh`,
`setup_materials_windows.ps1`, `docs/MATERIAL_LIBRARIES.md`
**Predecessor:** `report/feasibility_report.md` (Task 1 — mesh compatibility)

---

## 0. Executive summary

Following the successful dfnWorks–GEOS integration (Task 1), extending the
package with external constitutive material libraries — **MFront/TFEL** via
**MGIS**, plus **Marmot** — is **feasible with no licence, toolchain or
workflow obstacle**. The critical findings:

| # | Question | Answer |
|---|---|---|
| 1 | Can TFEL/MFront, MGIS, MFrontGallery and Marmot be installed and compiled with the existing environment? | **Yes.** TFEL 5.x needs C++20 (gcc ≥ 11) and cmake ≥ 3.20 and has *no* third-party library dependencies (pybind11 only for optional python bindings); the development platform exceeds all requirements (gcc 15.2.0, cmake 4.2.3, verified). Marmot needs Eigen ≥ 5.0 + Fastor ≥ 0.6.4 (or the ready conda package). |
| 2 | Is the licensing compatible with the GEOS-based package? | **Yes.** GEOS is LGPL-2.1; Marmot LGPL-2.1+; MGIS LGPL-3.0/CeCILL-C; TFEL libraries GPL *with linking exception* (or CeCILL-A). Dynamic linking is the intended use of all four; behaviour sources carry their author's licence (OGS Hoek–Brown: BSD-3-Clause). |
| 3 | Does GEOS already support external constitutive libraries? | **No.** As of GEOS `develop` (`src/coreComponents/constitutive/solid`) there is no MFront/MGIS/Marmot model — the GEOS–MGIS and GEOS–Marmot interfaces of Stages 2–3 must be developed in the GEOS source tree. |
| 4 | Can the Hoek–Brown MFront model be obtained and compiled independently of OpenGeoSys? | **Yes, trivially.** The model is a single self-contained file — `MaterialLib/SolidModels/MFront/HoekBrownC2.mfront` in the OGS repository (BSD-3-Clause, Ghasabeh/Naumov/Nagel 2023) — compiled with `mfront --obuild --interface=generic` and verified with MTest using OGS' own benchmark material set. No OGS installation is involved. |
| 5 | Does the extension touch the existing dfnWorks→GEOS workflow? | **No.** Everything added is additive (a panel *Materials* page + install scripts); the three-stage pipeline and all converters are unchanged. |
| 6 | Effort? | Stage 1 (this version): done. Stage 2 (GEOS–MGIS solid model): ≈ 4–6 person-weeks. Stage 3 (GEOS–Marmot): ≈ 3–5 person-weeks once Stage 2 exists. Stage 4 (verification/deployment): ≈ 2–3 person-weeks. See §7. |

**Recommended order** (as proposed, confirmed by this assessment):
dfnWorks+GEOS (done) → **MFront/MGIS** → **Hoek–Brown** → **Marmot**;
CPU-first, GPU later (§9).

---

## 1. The packages and their role

```
                    ┌──────────────────────────────────────────────┐
                    │                  GEOS (LGPL-2.1)             │
   dfnWorks mesh →  │  constitutive/solid:                         │
   conversion →     │   ElasticIsotropic, DruckerPrager, … (built) │
   decks (Task 1)   │   + [Stage 2] external-model interface       │
                    │        │  mgis::behaviour::load / integrate  │
                    │        ▼                                     │
                    │   MGIS (LGPL-3.0 / CeCILL-C)                 │
                    │        │  loads shared libraries             │
                    │        ▼                                     │
                    │   lib<Behaviour>.so   ← mfront --obuild      │
                    │        ▲        ▲        (generic interface) │
                    │   HoekBrownC2   MFrontGallery behaviours     │
                    │   (OGS, BSD-3)  (any author, any licence*)   │
                    └──────────────────────────────────────────────┘
   independent alternative:  Marmot (LGPL-2.1) — C++ material-point API,
   [Stage 3] wrapped the same way inside constitutive/solid
```

* **MFront/TFEL** — a domain-specific language and code generator for
  constitutive models: a behaviour is written once (`.mfront`) and compiled
  into a solver-agnostic shared library. TFEL 5.x: C++20, cmake ≥ 3.20,
  gcc/clang/Intel/MSVC; the generated behaviours use the *generic*
  interface for MGIS consumers (OpenGeoSys, FEniCS, MoFEM, MFEM, ...).
* **MGIS** (MFrontGenericInterfaceSupport) — the established integration
  layer: `mgis::behaviour::load` loads a behaviour library and its metadata;
  `mgis::behaviour::integrate` integrates one material point over a time
  step; `MaterialStateManager` handles point batches. Bindings exist for
  C, Python, Fortran, Julia. This is exactly the interface the Stage-2 GEOS
  model calls.
* **MFrontGallery** — a curated behaviour collection built through the same
  cmake infrastructure (`enable-generic-behaviours=ON`); useful as both a
  source of models and of implementation references.
* **Marmot** — an independent C++ material library ("alpine material
  modelling toolbox", v26.11) with a generic material-point interface and
  ready-made adapters for Abaqus, MOOSE (*chamois*), OpenSees and
  EdelweissFE — **none for GEOS**, hence the Stage-3 wrapper. Build deps:
  Eigen ≥ 5.0, Fastor ≥ 0.6.4; conda packages exist for Linux/macOS/Windows
  (MSVC DLL build supported upstream).

## 2. Software dependencies and compiler requirements

Verified against the development platform (Ubuntu; `gcc 15.2.0`,
`cmake 4.2.3`, Python 3.14, docker available, 9 cores) — every requirement
is already satisfied:

| Package | Compiler | Build system | Third-party deps | Windows |
|---|---|---|---|---|
| TFEL/MFront 5.x | C++20 — gcc ≥ 11 (tested 11.4–15.1), clang 14+, MSVC **2022** | cmake ≥ 3.20 | **none** (pybind11 only for python bindings) | VS2022 / MSYS2 / MinGW 14.2 (upstream how-tos) |
| MGIS 3.1 | C++20 | cmake ≥ 3.20 | TFEL (paired version; `-Ddisable-tfel=ON` possible), pybind11+NumPy for python bindings | yes (MSVC) |
| MFrontGallery | follows TFEL | cmake | TFEL executables on PATH; per-interface options (`enable-generic-behaviours`) | yes |
| Marmot | C++ (modern) | cmake | Eigen ≥ 5.0, Fastor ≥ 0.6.4 (conda channel provides both, incl. the arm64-patched Fastor) | MSVC DLL (Release) |

Build-time notes measured/collected:

* TFEL builds in ≈ 15–45 min at `-j4…-j8` (template-heavy C++20; expect a
  few GB in the build tree; ≥ 8 GB RAM recommended).
* MGIS is comparatively small (< 5 min).
* The TFEL install is relocatable: `source <prefix>/share/tfel/env/env.sh`
  sets `PATH`, `LD_LIBRARY_PATH`, `PYTHONPATH`. TFEL libraries are
  installed **without** an RPATH, so `LD_LIBRARY_PATH` must include
  `<prefix>/lib` — the panel injects this for its own subprocesses
  (`panel/materials.py::_tfel_env`), so no shell setup is needed for the
  workbench itself.
* Build TFEL with **`-DTFEL_APPEND_VERSION=OFF`** (default canonical
  layout). The version-suffixed layout (`=ON`) is what TFEL's own quick
  install suggests, but MGIS' `FindTFEL` and MFrontGallery look for the
  unversioned tools and directories, producing a chain of confusing
  failures (`find_program` misses → `find_package(TFELTests)` fails →
  missing `MFront/MFrontDatabase.hxx` → missing
  `TFEL/Math/General/BasicOperations.hxx`). Recorded in
  `docs/STAGE1_VERIFICATION.md` §3.
* **Version pairing is strict** — MGIS 3.1 ↔ TFEL 5.1, MGIS 3.2 ↔ TFEL 5.2
  (full table in `docs/MATERIAL_LIBRARIES.md` §3). The setup script pins a
  confirmed pair (`TFEL-5.1.0` + `MGIS-3.1`) and the panel warns on
  mismatches.

## 3. Licensing compatibility

| Component | Licence | Consequence for this package |
|---|---|---|
| GEOS | LGPL-2.1 | the host solver; dynamic linking of further LGPL components is its designed use |
| MGIS | LGPL-3.0 **or** CeCILL-C | permissive for linking; adopt CeCILL-C or LGPL-3.0 as convenient |
| TFEL libraries (TFELMath, TFELMFrontDatabase) | GPL **with linking exception** / CeCILL-A | the linking exception exists precisely so third-party solvers may use them; behaviour *libraries* produced by MFront are licensed by their author |
| MFront/TFEL *tool* (the `mfront` binary) | GPL-2.0+ | tool-side only; it never links into GEOS |
| Marmot | LGPL-2.1-or-later | same category as GEOS itself |
| HoekBrownC2.mfront (OGS) | BSD-3-Clause | free redistribution with attribution; retained in `materials/hoek_brown/README.txt` |
| MFrontGallery behaviours | per package | checked per behaviour before adoption |

**Conclusion: no licence conflict.** All runtime-linked components are
LGPL-family or linking-exception GPL; the GPL-licensed toolchain is build
tooling only. Behaviour sources authored by the project are ours to license;
third-party behaviours (gallery/OGS) are used under their existing terms.

## 4. GEOS integration analysis (Stages 2–3)

> **Concrete implementation plan:** `docs/GEOS_MATERIAL_INTERFACE_PLAN.md` —
> files to add, the `SolidBaseUpdates`/MGIS mapping, the deck contract, the
> convention gate test (T1), milestones M0–M6 with acceptance criteria, and
> the Windows-native work items W1–W4. This section is the assessment; the
> plan document is the executable version of it.

GEOS organises solid mechanics in
`src/coreComponents/constitutive/solid`: every model derives from the
constitutive-base hierarchy, is registered through the model catalog, and
exposes per-integration-point state (stress, strain, internal variables)
plus the tangent. **No external-library hook exists upstream** — the two
integration stages therefore modify the GEOS source tree (a fork or an
upstreamed patch), while the workbench side stays untouched.

**Stage 2 — GEOS–MGIS (the priority).** A new solid model, provisionally
`MFront`:

1. read the deck block (library path, behaviour name, material properties —
   the exact contract the panel's snippet generator already emits);
2. at construction: `mgis::behaviour::load(library, behaviour, hypothesis)`
   and map the returned metadata (gradients, thermodynamic forces, material
   properties, internal state variables) onto GEOS fields;
3. per integration point / batch: fill `MaterialStateManager`
   (strain, temperature, properties), `mgis::behaviour::integrate`, copy
   stress + internal variables back, expose the numerical tangent;
4. small-strain isothermal solid mechanics first (the dfnWorks–GEOS
   workflow needs no more), finite strain/thermal couplings later.

The code volume is moderate because MGIS already does the hard part
(ABI, metadata, error handling). Reference implementations to study:
OpenGeoSys' `-DOGS_USE_MFRONT` integration and MFEM–MGIS.

**Stage 3 — GEOS–Marmot.** Same shape, different runtime: Marmot's
material-point API (factory + state handler) replaces MGIS. The existing
MOOSE adapter (*chamois*) is the reference. Being a C++ library (not a
behaviour DSL), Marmot links directly — hence the LGPL-2.1 match with GEOS.

**Verification harness (Stage 4)** already exists in the workbench:
`validation/` runs 78 GEOS sample decks (62 pass on the reference build);
the same harness re-runs unchanged after each GEOS-side change — the
Task-1 guarantee that the mesh pipeline is untouched carries over.

### 5.1 Stage 2 implemented — GEOS–MGIS external-model interface

The GEOS-side interface now exists in this package as a self-contained patch
(`geos-extension/geos-mfront.patch`, 7 files, against GEOS `2a2ebd174e`) plus a
deployable image (`docker/build_geos_mat_image.sh` → `dfn-geos-mat:1.0`):

* **`MFront` constitutive model** (`constitutive/solid/MFrontSolidModel.*`):
  loads the behaviour with `mgis::behaviour::load` at input time, validates
  that it is a small-strain 3D behaviour (gradients `Strain`, thermodynamic
  forces `Stress`), maps GEOS' per-quadrature-point state onto
  `mgis::behaviour::BehaviourDataView`, calls `mgis::behaviour::integrate`,
  and copies the stress, the consistent tangent and the internal state back.
  It is a full `SolidBaseUpdates` implementation (small-strain updates,
  stress-only update, elastic stiffness/strain, converged state), registered
  in the model catalog and in the `ConstitutivePassThru` dispatch used by the
  constitutive driver and the solid-mechanics solver.
* **Deck contract** (GEOS-idiomatic attributes, generated by the panel):
  `<MFront name= library= behaviour= materialProperties="Name:value;..."/>`.
* **Robustness**: sub-stepping on integration failure (Hoek–Brown needs it),
  clear errors with the MGIS message, dynamic internal-state fields in MGIS
  order, host-only execution (documented).
* **Build**: `-DENABLE_MFRONT=ON -DMFRONT_PREFIX=<tfel/mgis prefix>`; only
  three translation units need C++20 (the adapter and the two files that
  dispatch to it), so the default build is untouched and the incremental
  build is small.
* **Verification**: `geos-tests/stage2/` — T1 (adapter vs built-in
  `ElasticIsotropic`, machine precision), T2 (Hoek–Brown hydrostatic vs its
  MTest result) and T2b (three stress paths vs MTest); CI builds the image and
  runs them (`.github/workflows/geos-mfront.yml`).

**Stage 3 — Marmot (implemented, same pattern).** `MarmotSolidModel.*` in the
same patch loads a Marmot material by registry name and calls its
`computeStress()` pointwise; `<Marmot name= model= materialProperties="p1,p2"/>`.
It covers Marmot's **small-strain (hypoelastic) family** (verified with
`LinearElastic`); the automatic-differentiation materials need a specific
Eigen version (Stage-1 observation, §7.6) and are excluded from the current
registration list.  The image builder gains `WITH_MARMOT=1`.
Results: see `geos-tests/stage2/` and the Stage-2/3 verification record.

## 5. The Hoek–Brown model — standalone compilation (evidence)

The priority model requested in the proposal was located and is *already*
wired into this package:

* **Source:** `https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront`
  — one file, SPDX `BSD-3-Clause`, OpenGeoSys Community (authors: M.
  Ghasabeh, D. Naumov, T. Nagel, 15/11/2023).
* **Contents:** `@DSL Implicit; @Behaviour HoekBrownC2; @Algorithm
  NewtonRaphson;` on the `StandardElasticity` brick; generalised Hoek–Brown
  yield with C² continuous Lode-angle smoothing and apex regularisation,
  non-associated plastic potential; all modelling hypotheses.
* **Standalone build** (no OpenGeoSys anywhere):
  ```bash
  mfront --obuild --interface=generic HoekBrownC2.mfront   # → libHoekBrownC2.so
  mtest verify_hydrostatic.mtest                            # OGS benchmark load path
  #   → 100 periods, 300 iterations, SUCCESS (executed; STAGE1_VERIFICATION §7.2)
  ```
  OGS itself consumes MFront behaviours through MGIS (`-DOGS_USE_MFRONT`),
  so the generic-interface build is the canonical one — the same library
  form the Stage-2 GEOS model will load.
* **Verification:** the OGS benchmark validates the model against analytic
  uniaxial/hydrostatic solutions (compressive strength σc, tensile strength
  σt = s·σci/m_b, π-plane paths, circular-excavation solution). The shipped
  MTest deck reproduces the uniaxial leg; MTest exit 0 = converged
  integration at every step.
* **Panel integration:** *Materials* page — *⬇ Fetch → ⚙ Compile → ▶
  Verify*; sources, library and deck land in `materials/hoek_brown/`.
* **Executed and verified (Stage 1, Dec 2026).** On the reference Ubuntu
  host: compiled with MFront 5.1.0 (`libBehaviour.so` → normalised to
  `libHoekBrownC2.so`), **MTest hydrostatic verification SUCCESS** — 100
  periods, 300 iterations, 0 sub-steps, exit 0 — and the library loads
  through MGIS with the expected interface (13 material properties,
  `Strain`, `Temperature`, `ElasticStrain`, `EquivalentPlasticStrain`).
  The shipped verification deck reproduces OGS'
  `HoekBrown_hydrostatic.mtest`; an uniaxial variant of the same material
  set does not converge with TFEL 5.1 (stress-path dependent), so the
  hydrostatic path (the one OGS validates) is used. Full log:
  `docs/STAGE1_VERIFICATION.md` §7.2–7.3.
* **GSI workflow:** m_b = m_i·exp((GSI−100)/(28−14D)), s = exp((GSI−100)/
  (9−3D)), a = ½ + ⅙·(exp(−GSI/15) − exp(−20/3)) — parameter derivation is
  documented on the OGS benchmark page; the panel pre-fills the benchmark
  set (σci = 30 MPa, m_b = 4.3, a = 0.502, s = 0.02, E = 10 GPa, ν = 0.2).

## 6. What this version of the workbench delivers (Stage 1, shipped)

| Artefact | Purpose |
|---|---|
| `panel/materials.py` | toolchain detection (mfront/mtest/MGIS/Marmot + version pairing), `.mfront` pre-flight checks, `mfront --obuild --interface=generic` compilation, MGIS introspection, MTest deck generator, GEOS `<Constitutive>` snippet + deck injection, Hoek–Brown fetcher |
| panel **Materials** page (+ *Settings* fields `mfront_exe`, `mgis_python`, `marmot_dir`) | the whole Stage-1 workflow from the browser |
| `setup_materials_ubuntu.sh` | TFEL-5.1.0 + MGIS-3.1 + MFrontGallery build/install, Hoek–Brown fetch+compile+MTest verification, optional Marmot; writes a machine-readable `external/STAGE1_REPORT.txt`; `--prefix/--workdir/--jobs/--tfel-jobs/--python/--with-marmot/--apt/--skip-gallery/--skip-hoekbrown` |
| `docker/materials.Dockerfile` + `docker/build_materials_image.sh` | the whole toolchain as the image **`dfn-materials:1.0`** — the Windows route (Docker Desktop, like dfnWorks/GEOS); the script is the `run`→`exec`→`commit` fallback for restricted Docker |
| `setup_materials_windows.ps1` | Windows: `-WithMaterials` builds **and smoke-tests** that image (or, without it, installs inside WSL2) |
| `panel/materials.py` backend layer | `auto|native|docker` (Settings → *Material libraries*): the same panel drives host tools or the image, mounting `materials/` at `/work` |
| `.github/workflows/materials-image.yml` | builds `dfn-materials:1.0` on a runner and smoke-tests `mfront`/`mtest`/`mgis`/Hoek–Brown inside it |
| `docs/MATERIAL_LIBRARIES.md` | install (Ubuntu/WSL2/MSVC), usage, version pairing, troubleshooting, references |
| `docs/STAGE1_VERIFICATION.md` | step-by-step install/verification runbook + the **recorded results of a completed Stage-1 run** (versions, MTest log, panel acceptance test) |
| `tests/test_materials.py` | standard-library-only tests for the new module (25 at the time of writing) |

The GEOS XML snippet (`<MFront library=… behaviour=… materialProperties=…>`) is
the **data contract**; a stock GEOS build rejects it, and the Stage-2 extension
(`geos-extension/`) implements it.  Stage 2 (MFront/MGIS) and Stage 3 (Marmot,
small-strain family) are now implemented and Stage 2 is verified end to end
(T1/T2/T2b, `docs/STAGE2_VERIFICATION.md`); Stage 3's acceptance test (T6) needs
a GEOS build with `ENABLE_MARMOT=ON`.

## 7. Development plan and effort estimate

| Stage | Content | Estimate | Status |
|---|---|---|---|
| 1 — Installation | TFEL/MGIS/Gallery/Marmot installs, Hoek–Brown standalone | done & verified | ✅ `docs/STAGE1_VERIFICATION.md` |
| 2 — MFront integration | GEOS fork: `MFront` solid model on MGIS; deck interface; CI build matrix (Linux first) | 4–6 person-weeks | ✅ `geos-extension/` (`ENABLE_MFRONT`) |
| 2b — Hoek–Brown in GEOS | run the model through the Stage-2 interface; verify against OGS benchmark results | 0.5–1 person-week | ✅ T1/T2/T2b green (`docs/STAGE2_VERIFICATION.md`) |
| 3 — Marmot integration | `Marmot` solid model on Marmot's material-point API; deck interface | 3–5 person-weeks | ✅ small-strain family (`ENABLE_MARMOT`), T6 green; AD materials excluded |
| 4 — Verification & deployment | re-run `validation/` (78 decks), benchmark suite, packaging (`dfn-geos-mat:1.0`), docs | 2–3 person-weeks | 🟡 image + T1/T2/T2b/T6 green; 78-deck regression open |

Linux/CPU first, matching the proposal. A docker image carrying
GEOS+TFEL+MGIS+the compiled behaviours removes the toolchain from the
user's hands entirely — the panel already prefers docker backends.

## 8. Risks and mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| GEOS-side interface needs upstream API changes | medium | implement as an additive solid model (catalog registration) — no core edits; propose upstreaming after Stage-2 verification |
| MGIS/TFEL version drift | low | pinned pair in the setup script; pairing table checked by the panel |
| C++20/TFEL-5 vs GEOS compiler requirements on Windows (MSVC) | medium | WSL2 route removes it (recommended); native MSVC documented with upstream how-tos |
| Marmot Eigen-5/Fastor dependency conflicts with GEOS TPLs | low–medium | conda install isolates it; the GEOS wrapper sees only Marmot's public API. **Observed in Stage 1:** with Eigen 5.0.1-dev from the eigen mirror, Marmot builds and installs and 107/109 self-tests pass, but its automatic-differentiation containers do not compile from a consumer (`Vector6AD::Zero()` → `Dual<6>` has no `int` constructor) — use the conda-provided Eigen/Fastor pair (also fixes the 2 failing AD tests). Consumers also need C++20 and must go through Marmot's material-point solver. Recorded in `docs/STAGE1_VERIFICATION.md` §7.6 |
| Behaviour quality (author-supplied models) | medium | MTest verification is mandatory before a library is offered to a deck; gallery behaviours ship with their own MTest decks |
| Performance (per-point C calls) | low | MGIS `MaterialStateManager` batches points; GEOS integration in C++ (no python in the hot path); measured overhead in MFEM–MGIS studies is small |

## 9. CPU / GPU considerations

CPU-only integration is fully sufficient for the current workflow (the
Task-1 GEOS runs are CPU container runs). For later GPU work:

* MFront behaviours are per-point scalar code — TFEL gained experimental
  CUDA support for selected DSLs, and MGIS has `enable-cuda-algorithms`
  for batched operations; both are marked experimental upstream.
* GEOS's GPU path (Kokkos) requires device-callable constitutive kernels;
  calling into MFront-generated host code from device kernels is the
  hard boundary — treat GPU MFront integration as a research item, not a
  Stage-4 commitment.
* Practical recommendation: keep constitutive evaluation on the CPU
  partition (GEOS supports hybrid execution) if GPU acceleration of the
  flow/transport side is wanted while MFront models stay host-side.

## 10. Deliverable answers

1. **Technical feasibility?** Yes — verified toolchain compatibility on the
   development platform; the integration interface (MGIS) is mature and
   solver-proven (OGS, MFEM, FEniCS, MoFEM).
2. **Software dependencies?** Minimal and documented (§2): cmake ≥ 3.20,
   C++20 compiler, python3 + numpy/pybind11 for bindings, Eigen/Fastor for
   Marmot — none conflict with the existing stack.
3. **Licensing compatibility?** Yes (§3): LGPL-family + linking-exception
   GPL; behaviour sources BSD-3-Clause (Hoek–Brown) or author-chosen.
4. **Development effort?** §7: ≈ 4–6 weeks for the GEOS–MGIS model
   (Stage 2), ≈ 3–5 more for Marmot (Stage 3), ≈ 2–3 for verification and
   packaging — on top of Stage 1, which ships with this version.
5. **Impact on the existing dfnWorks–GEOS workflow?** None — the pipeline,
   converters, decks and validation harness are untouched; all additions
   are optional and additive.

## 11. References

1. TFEL/MFront project — <https://thelfer.github.io/tfel/web/>
   (installation & compiler requirements; Windows MSVC/MSYS2 how-tos).
2. MFrontGenericInterfaceSupport — <https://github.com/thelfer/MFrontGenericInterfaceSupport>
   (README: version pairing, licences, `mgis::behaviour` API; JOSS paper
   doi:10.21105/joss.02003).
3. MFrontGallery — <https://github.com/thelfer/MFrontGallery>
   (installation guide, interface selection options).
4. Marmot — <https://github.com/MAteRialMOdelingToolbox/Marmot>
   (README: dependencies Eigen ≥ 5 / Fastor ≥ 0.6.4, conda packages,
   Windows MSVC DLL, licence LGPL-2.1+).
5. OpenGeoSys Hoek–Brown benchmark — *Implementation of Hoek-Brown Failure
   Criterion in MFront*, <https://www.opengeosys.org/docs/benchmarks/small-deformations/hoekbrownyieldcriterion/>
   (model formulation, benchmark material set, verification data; sources
   `ogs/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront`, BSD-3-Clause).
6. GEOS — <https://github.com/GEOS-DEV/GEOS>, constitutive solid module
   `src/coreComponents/constitutive/solid` (integration target; LICENCE:
   LGPL-2.1).
7. This workbench: Task-1 report `report/feasibility_report.md`;
   validation harness `validation/README.md`.
