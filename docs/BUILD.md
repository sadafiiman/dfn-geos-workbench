# Building and running the dfn–GEOS Workbench locally

This is the single source of truth for a **reproducible local setup**. There is
no CI and no hosted pipeline: every command below runs on this machine.

```
bash scripts/setup.sh            # check + write config.json
bash scripts/setup.sh --check    # check only, change nothing
python3 run_panel.py             # start the panel on http://localhost:8765
```

If `scripts/setup.sh` prints **Environment OK**, the workbench is ready.

---

## 1. What the workbench needs

| Piece | Required? | Used for | Provided by |
|---|---|---|---|
| Python 3.10+ (stdlib) | yes | the panel, converters, tests | system python |
| Docker | yes (portable) | runs GEOS and the material toolchain | Docker Desktop / OrbStack |
| `dfn-geos-mat:*` image | yes | the GEOS solver **with** `<Marmot>`/`<MFront>` | `docker/build_geos_mat_image.sh` |
| `dfn-geos:*` image | optional | plain GEOS (no external models) | `docker/build_geos_image.sh` |
| `dfn-materials:*` image | for MFront | compiles `.mfront` behaviours | `docker/materials.Dockerfile` |
| native TFEL/MFront + Marmot | optional | host-side MTest, introspection | `setup_materials_ubuntu.sh` |
| `GEOS/inputFiles` corpus | for the test matrix | samples under test | the GEOS clone |

The panel is standard-library only; the only Python dependency anywhere is
`numpy` (for the converters), which the container images already carry.

---

## 2. Host architecture (read this first)

The reference machine for this workspace is **`aarch64`**. The GEOS trees
(`geos-build/`, `geos-install/`) here are **x86-64** binaries and do **not** run
natively on an arm64 host — invoking `geos-build/bin/geosx` directly prints an
OrbStack "Dynamic loader not found: /lib64/ld-linux-x86-64.so.2" error.

The working route on arm64 is the **amd64 docker image** (`dfn-geos-mat:1.0`),
run under OrbStack/Rosetta emulation. It is 2-4× slower than native but fully
functional; the panel already prefers it (see `panel/config.py`).

Native TFEL/MFront 5.1.0 and Marmot (`~/.local`, built for aarch64) run
natively and are used for host-side `mtest`/introspection. **A behaviour
compiled natively (aarch64) cannot be loaded by the emulated amd64 GEOS** — so
when GEOS runs in docker, MFront compilation must also run in docker. The
shipped `config.json` pins `materials_backend = "docker"` for exactly this
reason.

| Host | GEOS | MFront compilation | Notes |
|---|---|---|---|
| x86-64 | native `geos-build/bin/geosx` **or** docker | native or docker | match the solver's arch |
| arm64 | docker `dfn-geos-mat` (amd64, emulated) | docker `dfn-materials` (amd64) | the supported route here |

---

## 3. Docker images

Build (once) if a required image is missing:

```bash
# GEOS + <MFront> + <Marmot>, the solver every stage uses
bash docker/build_geos_mat_image.sh WITH_MARMOT=1      # -> dfn-geos-mat:1.0

# material toolchain (TFEL 5.1.0 + MGIS 3.1 + MFrontGallery), amd64
docker build -f docker/materials.Dockerfile -t dfn-materials:1.0 .
```

`scripts/setup.sh` detects what is present and writes it into `config.json`; the
panel auto-detects the same images when the config fields are blank.

---

## 4. Native toolchain (optional)

Only needed for host-side `mtest` verification and MGIS introspection:

```bash
bash setup_materials_ubuntu.sh          # TFEL/MFront + MGIS + MFrontGallery (+ Marmot)
bash verify_materials.sh                # PASS/FAIL checklist
```

The panel calls `mfront` with `LD_LIBRARY_PATH` pointing at the TFEL prefix
(`panel/materials.py::_tfel_env`), so it works even when the shell never sourced
`<prefix>/share/tfel/env/env.sh`.

---

## 5. Running the panel

```bash
python3 run_panel.py --port 8765
# open http://localhost:8765
```

Quick checks:
* **Dashboard** shows the resolved dfnWorks / GEOS / MFront paths.
* **Settings** lets you override backend and image names.
* **Quick process** uploads a deck/ZIP and runs the detected stage(s).

---

## 6. Running the tests

All local, no CI:

```bash
python3 tests/run_all.py              # every unit module
python3 tests/run_all.py materials    # modules whose name matches

# Phase-0 / Phase-1 static tools
python3 scripts/generate_catalogs.py    # catalog.json for every sample
python3 scripts/generate_compat.py      # the (deck × family) compatibility matrix
python3 scripts/baseline_matrix.py --sample smoke --jobs 6 # runtime matrix
```

`make test-fast`, `make test-smoke`, `make test-matrix`, `make coverage`,
`make report` are added in Phase 4 and are documented in `docs/TESTING.md`.

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Dynamic loader not found: /lib64/ld-linux-x86-64.so.2` | running the x86-64 `geos-build` binary on arm64 | use the docker image (`dfn-geos-mat`), not the native binary |
| `libTFELMFront.so.5.1.0: cannot open shared object file` | TFEL libs not on `LD_LIBRARY_PATH` | `export LD_LIBRARY_PATH=$HOME/.local/lib:$LD_LIBRARY_PATH` |
| `cannot load behaviour` in a GEOS run | behaviour `.so` built for the wrong arch | set `materials_backend=docker` and recompile in dfn-materials |
| GEOS run fails with `Could not resolve absolute path` | a deck references data the corpus does not ship | upload the file, or the run is reported BLOCKED (needs-files) |
| docker permission denied writing case files | container wrote as root | the panel runs GEOS as the host user; dfnWorks stages `chown` afterwards |
| `Permission denied` reading `GEOS/inputFiles/...` | earlier root-owned run artifacts | `sudo chown -R "$USER" ../GEOS/inputFiles` |

See `docs/refactor/00-current-state.md` for the module map and
`docs/refactor/01-failure-taxonomy.md` for the measured failure causes.
