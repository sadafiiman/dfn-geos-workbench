# Quick start — serve the app and use the new features

Two scenarios:

- **[A. This machine (Linux / arm64)](#a--this-machine-linux--arm64)** — serve
  the panel here and pick samples from the generated readiness report.
- **[B. Windows](#b--windows-step-by-step)** — step-by-step from zero.

The sample list referenced throughout is **`docs/SAMPLE_READINESS.md`**
(regenerate with `python3 scripts/sample_report.py`).

---

## A. This machine (Linux / arm64)

Docker images already present here: `dfn-geos-mat:1.0`, `dfn-materials:1.0`,
`dfn-geos:1.1`, `ees16/dfnworks:latest`. GEOS is an **amd64** image and runs
under emulation on this **arm64** host (slower, fully functional).

### 1. Check the environment (once)

```bash
cd ~/projects/dfn-workbench/dfn-geos-workbench
bash scripts/setup.sh          # writes config.json for this machine; PASS/FAIL
```

### 2. Serve the panel

```bash
python3 run_panel.py --port 8765
# open http://localhost:8765
```

To keep it running in the background:

```bash
nohup python3 run_panel.py --port 8765 > /tmp/panel.log 2>&1 &
# stop:  pkill -f run_panel.py
```

Sanity check:

```bash
curl -s http://localhost:8765/api/registry | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["models"]),"models")'
```

### 3. Pick a sample from the readiness report

`docs/SAMPLE_READINESS.md` lists every deck with:

- its **dependencies** (includes + mesh/tables) and whether they are present,
- whether **Quick process** can start it (`yes — single XML`,
  `yes — upload the XML + N file(s)`, `no — missing data`),
- the **built-in / Marmot / MFront** verdict and reason,
- the **observed** runtime status (`✓` / `✗` / `t` / `bloc…`).

**Recommended starters** — single XML, compatible with **all three families**:

```
solidMechanics/gravity.xml
solidMechanics/OpenWellbore.xml
solidMechanics/solidMechBlock.xml
solidMechanics/plasticCubeReset.xml
solidMechanics/benchmarks/SSLE-QS-small.xml
meshGeneration/multiBodyMeshGen_smoke.xml
multipleMeshBodies/testMultipleBodies.xml
poromechanics/nonlinearAcceleration/validationCase/validationCase.xml
poromechanicsFractures/EDFM/PoroElastic_efem-edfm_pressurizedFrac_smoke.xml
```

Browse the report:

```bash
grep 'yes — single XML' docs/SAMPLE_READINESS.md | head
grep 'solidMechanics/' docs/SAMPLE_READINESS.md          # a family
```

### 4. Run one from the panel

1. Open **Quick process**.
2. **Name** it, drop the XML (e.g. `GEOS/inputFiles/solidMechanics/gravity.xml`).
3. **What to do**: *Run GEOS only*. **Constitutive model**: *Built-in GEOS*.
4. **Process** → open the case → watch the **job log** → on success,
   **⬇ Results (.zip)**. The `Compatibility` card shows the verdicts; the
   output folder has `*.pvd` + `*.vtu` and `run_geos.sh`.

### 5. Try Marmot / MFront on the same deck

Back on **Quick process**, pick **Marmot** (leave properties blank → the deck's
`E;nu` are mapped) or **MFront** (the panel compiles its linear-elastic
behaviour automatically). Process; the deck is rewritten to a
`*__marmot.xml` / `*__mfront.xml` variant and run in `dfn-geos-mat:1.0`.

### 6. Per-layer / per-region models

Use **Layered model** to generate a 5-layer column (or upload
`samples/per-region/layered_5x4m.xml`), open the case, and in
**Assign constitutive model per region** set each solid to built-in / Marmot /
MFront, then **3 · Run GEOS**.

### 7. Headless matrix (optional)

```bash
python3 scripts/baseline_matrix.py --sample gravity --families builtin,marmot,mfront \
    --jobs 2 --timeout 120 --refresh
python3 scripts/make_report.py            # report/REPORT.md
```

---

## B. Windows — step by step

On Windows everything heavy runs in **Docker Desktop** (Linux containers):
dfnWorks, GEOS and the material toolchain. There is no native TFEL/Marmot/GEOS
build.

### 1. Install prerequisites

1. **Docker Desktop** — https://www.docker.com/products/docker-desktop —
   install with the **WSL 2** backend, then start it and confirm:
   ```powershell
   docker run --rm hello-world
   ```
2. **Python 3.10+** — https://www.python.org/downloads/windows/ — tick
   *Add python.exe to PATH*.
3. **Git for Windows** — https://git-scm.com/download/win.

### 2. Get the project

```powershell
git clone https://github.com/sadafiiman/dfn-geos-workbench.git C:\dfn-project\dfn-geos-workbench
cd C:\dfn-project\dfn-geos-workbench
git checkout feat/per-region-constitutive      # the branch with the new features
```

### 3. One-command setup (base)

```powershell
setup_windows.cmd
```

This configures the panel and pulls/builds what it needs. Stages 1–2 (dfnWorks
mesh + convert) work immediately; the GEOS solver image is optional here.

### 4. Enable the constitutive features (GEOS + Marmot + MFront)

```powershell
setup_windows.cmd -WithGeos
```

builds the plain GEOS solver image (≈45–60 min), or — for **all** the new
features — build the materials-enabled solver once:

```powershell
powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -WithGeosMat
```

This builds `dfn-materials:1.0` (TFEL/MFront + MGIS + Marmot) and
**`dfn-geos-mat:1.0`** (GEOS with `<MFront>`/`<Marmot>`), runs the acceptance
suite (T1/T2/T2b/T6), and writes the panel configuration. Verify any time with:

```powershell
bash verify_materials.sh
```

### 5. Start the panel

```powershell
start_windows.cmd            :: default port 8765
start_windows.cmd 9000       :: or pick a port
```

Open **http://localhost:8765**.

### 6. Quick process (the new features)

1. **Quick process** → **Name**.
2. **ZIP, one XML deck, or loose files** — drop a single GEOS XML deck (a
   self-contained one from `docs/SAMPLE_READINESS.md`, e.g.
   `solidMechanics\gravity.xml`), a `dfnWorks` output ZIP, or loose files.
3. **What to do**: *Auto-detect* (recommended).
4. **Constitutive model**:
   - *Built-in GEOS* — runs the deck as uploaded.
   - *Marmot* — replaces the solid; leave properties blank to map the deck's
     `E;nu`, or pick a model / type the property list.
   - *MFront* — the panel compiles its linear-elastic behaviour on first use
     and caches it; pick a compiled library or the OGS Hoek–Brown (in the
     image) if you want a different behaviour.
5. **Process** → open the case → read the **Compatibility** badges, watch the
   **job log**, then **⬇ Results (.zip)**. Outputs include `*.pvd` + `*.vtu`
   and a `run_geos.sh`.

> If no `dfn-geos-mat` image is found, the panel refuses to start a Marmot/MFront
> run and tells you — build it as in step 4.

### 7. Per-layer models

1. **Layered model** (top bar) → e.g. layers `4,4,4,4,4` → **Create layered
   case**.
2. Open the case → **Assign constitutive model per region** → set each row to
   *built-in GEOS / Marmot / MFront* → **Save assignments**.
3. **3 · Run GEOS** → the per-layer outputs land in the results ZIP.

### 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `docker: ... is not running` | Start Docker Desktop; wait for "Engine running". |
| `docker run` platform warning | normal on ARM hosts; on Windows it is native amd64. |
| Panel says *no dfn-geos-mat image* | run step 4 (`setup_materials_windows.ps1 -WithGeosMat`). |
| A deck is `no — missing data` | the corpus omits a mesh/table; pick another from the readiness report, or upload the listed files with the deck. |
| Build seems stuck | the first GEOS build is long (45–60 min); watch `docker build` output. |
