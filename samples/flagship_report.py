#!/usr/bin/env python3
"""Flagship sample: one dfnWorks example through every recent feature, in PDF.

The dfnWorks ``examples/dfm_4_frac`` deck (four deterministic user
fractures in a 1 m domain, meshed with the DFN surface mesh *and* the
conforming DFM mesh) is run through the workbench features added most
recently, and every stage's real output is collected into a single PDF
report (``docs/SAMPLES_REPORT.pdf``):

1. **DFN designer**     — user-fracture table rows mirrored from the example,
                          network preview (XY/XZ/YZ) as vector drawings;
2. **dfnWorks stage**   — the panel-generated driver meshed inside the
                          official ``ees16/dfnworks`` docker image (DFN +
                          conforming DFM mesh);
3. **DFN designer, real**— the produced ``dfnGen`` deck imported through the
                          ``.dat`` parser and the *real* fracture polygons
                          previewed from the run outputs;
4. **mesh converters**  — the conformal path (``dfn_to_geos.py``) and the
                          EDFM path (``poly_to_geos_edfm.py``);
5. **GEOS stage**       — the EDFM deck solved inside the ``dfn-geos`` image;
6. **Materials page**   — toolchain detection, MFront compilation of the
                          OpenGeoSys Hoek-Brown behaviour, MGIS introspection,
                          MTest verification and the generated GEOS deck
                          snippets for ``<MFront>`` / ``<Marmot>``;
7. **Marmot flow**      — the ``dfn-geos-mat`` image runs the stage-2
                          acceptance suite (T1/T2/T2b/T6) and the T3
                          full-simulation check (Hoek-Brown on the
                          circular-hole geometry).

Everything is stdlib-only.  Docker is required for stages 2, 5 and 7.

    python3 samples/flagship_report.py                 # full run + PDF
    python3 samples/flagship_report.py --reuse         # keep finished stages
    python3 samples/flagship_report.py --skip marmot   # e.g. no docker GEOS-mat
    python3 samples/flagship_report.py --report-only   # re-render the PDF
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from panel import materials as MAT                     # noqa: E402
from panel.dfn_input import parse_dfn_dat              # noqa: E402
from panel.pipeline import write_driver_script         # noqa: E402
from panel.preview import (count_label, fractures_from_case,   # noqa: E402
                           fractures_from_params, svg_network)
from pdf_writer import PDF                             # noqa: E402  (samples/)

WORK = HERE / "flagship"
CASE = WORK / "case"
STATE_PATH = WORK / "state.json"
REPORT_DEFAULT = ROOT / "docs" / "SAMPLES_REPORT.pdf"

DFN_IMAGE = "ees16/dfnworks:latest"
GEOS_IMAGE = "dfn-geos:1.1"
GEOS_MAT_IMAGE = "dfn-geos-mat:1.0"
GEOSX = "/opt/geos/bin/geosx"
MFRONT_IN_IMAGE = "/opt/materials/bin/mfront"
SAMPLE = ROOT.parent / "dfnWorks" / "examples" / "dfm_4_frac"

# The flagship case: the shipped dfnWorks examples/dfm_4_frac deck, run
# exactly as shipped — four deterministic user fractures in a 1 m domain
# (h = 0.1 m), meshed with the DFN surface mesh *and* the conforming DFM
# mesh (mesh_dfm), so both converters have real input.  User fractures are
# deterministic, which makes the flagship reproducible (the stochastic
# examples/constant deck, by contrast, ends up with an empty fracture
# family after dfnGen's cluster filtering, which pydfnworks refuses).
# The panel's "fractures" rows mirror the example's add_user_fract calls.
PARAMS = {
    "domain": [1.0, 1.0, 1.0],
    "h": 0.1,
    "ncpu": 4,
    "mesh_dfm": True,             # the example meshes the conforming DFM too
    "geos_nproc": 1,
    "families": [],               # no stochastic families in this example
    "fractures": [
        {"shape": "rect", "radii": 0.6, "translation": [-0.4, 0.0, 0.0],
         "normal": [0.0, 0.0, 1.0], "permeability": 1.0e-12},
        {"shape": "rect", "radii": 1.0, "aspect_ratio": 0.65,
         "translation": [0.0, 0.0, 0.0], "normal": [1.0, 0.0, 0.0],
         "permeability": 1.0e-12},
        {"shape": "rect", "radii": 0.6, "translation": [0.4, 0.0, 0.2],
         "normal": [0.0, 0.0, 1.0], "permeability": 2.0e-12},
        {"shape": "rect", "radii": 0.6, "translation": [0.4, 0.0, -0.2],
         "normal": [0.0, 0.0, 1.0], "permeability": 1.0e-12},
    ],
}

STAGE_ORDER = ["designer", "mesh", "designer_real", "convert", "geos",
               "materials", "marmot"]
STAGE_TITLES = {
    "designer": "DFN designer (user fractures + preview)",
    "mesh": "dfnWorks meshing (docker, DFN + DFM)",
    "designer_real": "DFN designer on the real run (.dat import)",
    "convert": "Mesh converters (conformal DFM + EDFM)",
    "geos": "GEOS solver run (docker)",
    "materials": "Materials page (MFront / MGIS / MTest)",
    "marmot": "Marmot flow (dfn-geos-mat image)",
}


# --------------------------------------------------------------- utilities --
def log(msg: str) -> None:
    print(f"[flagship] {msg}", flush=True)


def tail(text: str, n: int = 26) -> str:
    lines = text.rstrip().splitlines()
    return "\n".join(lines[-n:]) if len(lines) > n else text.rstrip()


def head(text: str, n: int = 8) -> str:
    lines = text.rstrip().splitlines()
    return "\n".join(lines[:n])


def run(argv: list[str], cwd: Path, timeout: float = 3600.0,
        env: dict | None = None) -> tuple[int, str, float]:
    """Run a command, capture combined output, return (rc, output, seconds)."""
    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(cwd), capture_output=True,
                          text=True, timeout=timeout, env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), \
        time.perf_counter() - t0


def docker(argv: list[str], image: str, mount: Path, workdir: str = "/app",
           env: dict | None = None, host_user: bool = False,
           timeout: float = 3600.0, entrypoint: str | None = None) \
        -> tuple[int, str, float]:
    """Run *argv* inside *image* with *mount* at *workdir* (like the panel)."""
    cmd = ["docker", "run", "--rm"]
    if host_user:
        import os
        cmd += ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp"]
    for k, v in (env or {}).items():
        cmd += ["-e", f"{k}={v}"]
    if entrypoint:
        cmd += ["--entrypoint", entrypoint]
    cmd += ["-v", f"{mount}:{workdir}", "-w", workdir, image] + argv
    return run(cmd, cwd=mount, timeout=timeout)


def chown_tree(path: Path, image: str = DFN_IMAGE) -> None:
    """Give files a root container wrote back to the host user (jobs.py)."""
    import os
    if os.name != "posix" or os.getuid() == 0:
        return
    docker(["chown", "-R", f"{os.getuid()}:{os.getgid()}", "/w"], image,
           mount=path, workdir="/w", timeout=900)


def artifact_rows(case_dir: Path, rels: list[str]) -> list[list[str]]:
    rows = []
    for rel in rels:
        p = case_dir / rel
        if p.is_file():
            size = p.stat().st_size
            rows.append([rel, f"{size / 1024:.1f} KiB" if size < 10 * 2**20
                         else f"{size / 2**20:.1f} MiB"])
        elif p.is_dir():
            n = sum(1 for _ in p.rglob("*") if _.is_file())
            rows.append([rel + "/", f"{n} files"])
    return rows


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"stages": {}}


def save_state(state: dict) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ stages --
def stage_designer(state: dict, skip: bool) -> None:
    """DFN designer: parameters mirrored from the example + sampled preview."""
    if skip:
        state["stages"]["designer"] = {"status": None, "note": "skipped"}
        return
    t0 = time.perf_counter()
    data = fractures_from_params(PARAMS)
    svgs = svg_network(data, px=300)
    dur = time.perf_counter() - t0
    state["stages"]["designer"] = {
        "status": True, "seconds": round(dur, 2),
        "n_preview": len(data["fractures"]),
        "count_label": count_label(data),
        "svgs": [svgs["xy"], svgs["xz"], svgs["yz"]],
        "params": PARAMS,
    }
    log(f"designer: preview of {len(data['fractures'])} sampled fractures")


def stage_mesh(state: dict, skip: bool) -> None:
    """dfnWorks stage: panel-generated driver inside the dfnworks image."""
    if skip:
        state["stages"]["mesh"] = {"status": None, "note": "skipped"}
        return
    CASE.mkdir(parents=True, exist_ok=True)
    driver = write_driver_script(CASE, "flagship-constant", PARAMS)
    t0 = time.perf_counter()
    rc, out, dur = docker(["python3", "/app/dfn_driver.py"], DFN_IMAGE,
                          mount=CASE, timeout=7200.0)
    log_text = out
    if rc == 0:
        chown_tree(CASE)
    artifacts = []
    if rc == 0:
        for rel in ("output/full_mesh.inp", "output/full_mesh.uge",
                    "output/params.txt", "output/poly_info.dat",
                    "output/materialid.dat", "output/polys"):
            p = CASE / rel
            if p.exists():
                artifacts.append(rel)
    n_poly = 0
    pi = CASE / "output" / "poly_info.dat"
    if pi.is_file():
        n_poly = sum(1 for line in pi.open(errors="ignore")
                     if line.strip() and not line.startswith("#"))
    state["stages"]["mesh"] = {
        "status": rc == 0, "seconds": round(dur, 2), "rc": rc,
        "driver": driver.read_text(encoding="utf-8"),
        "command": f"docker run --rm -v case:/app -w /app {DFN_IMAGE} "
                   "python3 /app/dfn_driver.py",
        "artifacts": artifacts, "n_poly": n_poly,
        "log_head": head(log_text, 10), "log_tail": tail(log_text, 30),
    }
    log(f"mesh: rc={rc} in {dur:.0f}s, poly_info fractures={n_poly}")


def stage_designer_real(state: dict, skip: bool) -> None:
    """DFN designer on the real run: .dat import + real polygon preview."""
    if skip:
        state["stages"]["designer_real"] = {"status": None, "note": "skipped"}
        return
    dat_path = CASE / "output" / "dfnGen_output" / "output_dfnGen_input_clean.dat"
    if not dat_path.is_file():
        alt = list((CASE / "output").rglob("*dfnGen_input*.dat"))
        dat_path = alt[0] if alt else None
    if dat_path is None:
        state["stages"]["designer_real"] = {
            "status": False, "error": "no dfnGen .dat deck in the outputs"}
        return
    t0 = time.perf_counter()
    parsed = parse_dfn_dat(dat_path.read_text(encoding="utf-8",
                                              errors="ignore"))
    data = fractures_from_case(CASE)
    svgs = svg_network(data, px=300) if data else []
    real = data or {}
    n_int = 0
    ilist = CASE / "output" / "dfnGen_output" / "intersection_list.dat"
    if ilist.is_file():
        n_int = sum(1 for line in ilist.open(errors="ignore")
                    if line.strip() and not line.startswith("#"))
    conn = CASE / "output" / "dfnGen_output" / "connectivity.dat"
    if conn.is_file():
        n_int = max(n_int, sum(1 for line in conn.open(errors="ignore")
                               if line.strip()
                               and not line.startswith("#")) // 2)
    state["stages"]["designer_real"] = {
        "status": True,
        "seconds": round(time.perf_counter() - t0, 2),
        "dat_file": str(dat_path.relative_to(CASE)),
        "params": parsed["params"], "families": parsed["families"],
        "unmapped": parsed["unmapped"],
        "n_real": len(real.get("fractures", [])),
        "count_label": count_label(real) if real else "",
        "n_intersections": n_int,
        "svgs": [svgs["xy"], svgs["xz"], svgs["yz"]] if data else [],
        "notes": parsed["notes"],
    }
    log(f"designer_real: .dat imported ({len(parsed['families'])} families, "
        f"{len(parsed['unmapped'])} extra keys), "
        f"{len(real.get('fractures', []))} real polygons")


def stage_convert(state: dict, skip: bool) -> None:
    """Mesh converters: dfnWorks outputs -> GEOS conformal + EDFM decks."""
    if skip:
        state["stages"]["convert"] = {"status": None, "note": "skipped"}
        return
    out_edfm = CASE / "geos_case_edfm"
    out_conf = CASE / "geos_case"
    for out in (out_edfm, out_conf):
        if out.exists():
            shutil.rmtree(out)
    conv = ROOT / "conversion"
    commands = []
    dfm_dir = CASE / "output" / "dfm_mesh"
    if (dfm_dir / "dfm_tet_mesh.inp").is_file():
        commands.append(("conformal (DFM mesh → VTM + XML)",
                         [sys.executable, str(conv / "dfn_to_geos.py"),
                          "--dfm-dir", str(dfm_dir), "--out", str(out_conf)]))
    commands.append(("EDFM (fracture outlines → XML)",
                     [sys.executable, str(conv / "poly_to_geos_edfm.py"),
                      "--job-dir", str(CASE / "output"),
                      "--out", str(out_edfm)]))
    results, all_text = [], ""
    t0 = time.perf_counter()
    for label, cmd in commands:
        rc, text, _ = run(cmd, cwd=ROOT)
        all_text += text
        results.append({"what": label, "rc": rc})
    dur = time.perf_counter() - t0
    files = sorted(
        str(p.relative_to(CASE)) for p in
        list(out_edfm.rglob("*")) + list(out_conf.rglob("*"))
        if p.is_file()) if out_edfm.is_dir() else []
    deck = out_edfm / "geos_dfn_edfm.xml"
    stats = {}
    if deck.is_file():
        dtext = deck.read_text(encoding="utf-8", errors="ignore")
        stats = {
            "rectangles": len(re.findall(r"<Rectangle\b", dtext)),
            "max_time": (re.search(r'<Events maxTime="([^"]+)"', dtext)
                         or [None, ""])[1],
            "bytes": deck.stat().st_size,
        }
    vtm = out_conf / "geos_dfn.vtm"
    conf_stats = {}
    if vtm.is_file():
        conf_stats = {"vtm": f"{vtm.stat().st_size / 1024:.1f} KiB",
                      "blocks": len(re.findall(r"<Block ", vtm.read_text(
                          encoding="utf-8", errors="ignore")))}
    state["stages"]["convert"] = {
        "status": all(r["rc"] == 0 for r in results) and bool(files),
        "seconds": round(dur, 2),
        "commands": results,
        "files": files, "deck_stats": stats, "conformal": conf_stats,
        "log_tail": tail(all_text, 12),
    }
    log(f"convert: {len(results)} converter(s) rc={[r['rc'] for r in results]}"
        f", {len(files)} files, "
        f"{stats.get('rectangles', '?')} fracture rectangles")


def stage_geos(state: dict, skip: bool) -> None:
    """GEOS stage: solve the generated EDFM deck in the dfn-geos image."""
    if skip:
        state["stages"]["geos"] = {"status": None, "note": "skipped"}
        return
    deck = CASE / "geos_case_edfm" / "geos_dfn_edfm.xml"
    if not deck.is_file():
        state["stages"]["geos"] = {
            "status": False, "error": "no geos_dfn_edfm.xml — run convert"}
        return
    t0 = time.perf_counter()
    rc, out, dur = docker([GEOSX, "-i", "/app/geos_case_edfm/"
                           "geos_dfn_edfm.xml"], GEOS_IMAGE, mount=CASE,
                          host_user=True, timeout=7200.0)
    cycles = re.findall(r"Time: \S+ s, dt: \S+ s, Cycle: (\d+)", out)
    final_t = re.findall(r"Time: (\S+) s", out)
    outputs = []
    # GEOS writes its plots relative to its working directory (the case
    # root), so scan the whole case for plot files
    skip_dirs = ("output", "geos_case", "logs")
    for p in sorted(CASE.rglob("*")):
        if p.suffix not in (".pvd", ".vtu", ".pvtu", ".vtp") or not p.is_file():
            continue
        rel = p.relative_to(CASE)
        if rel.parts[0] in skip_dirs:
            continue
        outputs.append([str(rel), f"{p.stat().st_size / 1024:.1f} KiB"])
    state["stages"]["geos"] = {
        "status": rc == 0, "seconds": round(dur, 2), "rc": rc,
        "command": f"docker run --rm {GEOS_IMAGE} {GEOSX} -i "
                   "geos_case_edfm/geos_dfn_edfm.xml",
        "cycles": len(cycles),
        "final_time": final_t[-1] if final_t else "",
        "outputs": outputs,
        "log_tail": tail(out, 34),
    }
    log(f"geos: rc={rc} in {dur:.0f}s, {len(cycles)} time steps")


def stage_materials(state: dict, skip: bool) -> None:
    """Materials page backend: detect, compile, introspect, verify, snippets."""
    if skip:
        state["stages"]["materials"] = {"status": None, "note": "skipped"}
        return
    cfg_env = {"mfront_exe": "", "mgis_python": "", "marmot_dir": ""}
    env = MAT.detect_environment(**cfg_env)
    src = ROOT / "materials" / "hoek_brown" / "HoekBrownC2.mfront"
    out_dir = WORK / "materials" / "compiled" / "HoekBrownC2"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    t0 = time.perf_counter()
    comp = MAT.compile_behaviour(env["mfront_exe"], src, out_dir)
    comp["seconds"] = round(time.perf_counter() - t0, 1)

    intro = {}
    lib = (comp.get("libraries") or [""])[0]
    if comp["ok"] and lib:
        intro = MAT.mgis_introspect(sys.executable, lib,
                                    comp.get("behaviour", "HoekBrownC2"))

    mtest = {}
    mtest_log = ""
    if comp["ok"] and lib:
        deck = out_dir / "verify_hydrostatic.mtest"
        deck.write_text(MAT.hoek_brown_mtest(lib), encoding="utf-8")
        res = MAT.run_mtest(env["mtest_exe"], deck)
        mtest_log = tail(res["log"], 22)
        mtest = {"ok": res["ok"], "cmd": res["cmd"]}

    snippets = {
        "mfront": MAT.geos_solid_snippet(
            comp.get("behaviour", "HoekBrownC2"), lib,
            MAT.HOEK_BROWN["properties"]),
        "marmot": MAT.marmot_solid_snippet("LinearElastic", ["1.0e10", "0.2"]),
    }
    state["stages"]["materials"] = {
        "status": bool(comp["ok"]) and bool(mtest.get("ok")),
        "seconds": round(time.perf_counter() - t0, 1),
        "env": {k: env.get(k) for k in
                ("mfront_exe", "mfront_version", "mtest_exe", "mgis_version",
                 "expected_mgis", "pairing_ok", "marmot_dir")},
        "compile": {"ok": comp["ok"], "behaviour": comp.get("behaviour"),
                    "libraries": [Path(p).name for p in comp["libraries"]],
                    "seconds": comp["seconds"],
                    "log_tail": tail(comp["log"], 14)},
        "introspect": {k: intro.get(k) for k in
                       ("behaviour", "hypothesis", "gradients",
                        "material_properties", "external_state_variables",
                        "internal_state_variables", "error")},
        "mtest": mtest, "mtest_log": mtest_log,
        "snippets": snippets,
    }
    log(f"materials: compile ok={comp.get('ok')}, mtest ok={mtest.get('ok')}")


def _stage2_env() -> dict:
    return {
        "WORK": "/tests/work",
        "PATH": "/tests/shims:/opt/materials/bin:/usr/local/sbin:"
                "/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "GEOSX": GEOSX,
        "MFRONT": MFRONT_IN_IMAGE,
        "HB_SOURCE": "/tests/hb/HoekBrownC2.mfront",
        "HOME": "/tmp",
    }


SHIM = "#!/bin/sh\nexec /opt/geos/bin/geosx \"$@\"\n"


def stage_marmot(state: dict, skip: bool) -> None:
    """Marmot flow: stage-2 acceptance suite + T3 inside dfn-geos-mat."""
    if skip:
        state["stages"]["marmot"] = {"status": None, "note": "skipped"}
        return
    tests = WORK / "marmot_tests"
    if tests.exists():
        shutil.rmtree(tests, ignore_errors=True)
    tests.mkdir(parents=True)
    shutil.copytree(ROOT / "geos-tests" / "stage2", tests / "stage2")
    shutil.copytree(ROOT / "geos-tests" / "stage3", tests / "stage3")
    (tests / "stage2" / "hb").mkdir(exist_ok=True)
    shutil.copy(ROOT / "materials" / "hoek_brown" / "HoekBrownC2.mfront",
                tests / "stage2" / "hb" / "HoekBrownC2.mfront")
    (tests / "stage2" / "shims").mkdir(exist_ok=True)
    (tests / "stage2" / "shims" / "geosx").write_text(SHIM)
    (tests / "stage3" / "shims").mkdir(exist_ok=True)
    (tests / "stage3" / "shims" / "geosx").write_text(SHIM)

    env = _stage2_env()
    t0 = time.perf_counter()
    rc2, out2, dur2 = docker(["bash", "/tests/run_stage2.sh"],
                             GEOS_MAT_IMAGE, mount=tests / "stage2",
                             workdir="/tests", env=env, host_user=True,
                             timeout=3600.0)
    checks2 = re.findall(r"(PASS|FAIL)\s+(T\S+\s+.*)", out2)
    suite_ok = "All Stage-2 acceptance checks passed" in out2

    # T3 needs the Hoek-Brown library stage 2 just built
    lib_src = tests / "stage2" / "work" / "libHoekBrownC2.so"
    hb_ok = False
    out3, dur3, rc3 = "", 0.0, 1
    checks3: list[tuple[str, str]] = []
    if lib_src.is_file():
        shutil.copy(lib_src, tests / "stage3" / "libHoekBrownC2.so")
        t0 = time.perf_counter()
        rc3, out3, dur3 = docker(["bash", "/tests/run_t3.sh"],
                                 GEOS_MAT_IMAGE, mount=tests / "stage3",
                                 workdir="/tests",
                                 env={"WORK": "/tests/work",
                                      "PATH": "/tests/shims:/usr/local/sbin:"
                                              "/usr/local/bin:/usr/sbin:"
                                              "/usr/bin:/sbin:/bin",
                                      "GEOSX": GEOSX,
                                      "HB_LIB": "/tests/libHoekBrownC2.so",
                                      "HOME": "/tmp"},
                                 host_user=True, timeout=3600.0)
        checks3 = re.findall(r"(PASS|FAIL)\s+(T3\w*\s+.*)", out3)
        hb_ok = "All T3 acceptance checks passed" in out3
    state["stages"]["marmot"] = {
        "status": bool(suite_ok) and bool(hb_ok),
        "seconds": round(dur2 + dur3, 1),
        "image": GEOS_MAT_IMAGE,
        "stage2": {"rc": rc2, "seconds": round(dur2, 1),
                   "suite_ok": suite_ok,
                   "log_tail": tail(out2, 20),
                   "checks": [[s, m] for s, m in checks2]},
        "stage3": {"rc": rc3, "seconds": round(dur3, 1), "hb_lib": hb_ok,
                   "checks": [[s, m] for s, m in checks3]},
        "log_tail": tail(out3 or out2, 24),
    }
    log(f"marmot: stage2 suite_ok={suite_ok} ({dur2:.0f}s), "
        f"t3 ok={hb_ok} ({dur3:.0f}s)")


STAGES = {
    "designer": stage_designer,
    "mesh": stage_mesh,
    "designer_real": stage_designer_real,
    "convert": stage_convert,
    "geos": stage_geos,
    "materials": stage_materials,
    "marmot": stage_marmot,
}


# ------------------------------------------------------------------- PDF --
def _kv_rows(d: dict, keys: list[str], labels: dict | None = None) \
        -> list[list[str]]:
    labels = labels or {}
    rows = []
    for k in keys:
        v = d.get(k, "")
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        if v is None:
            v = ""
        rows.append([labels.get(k, k), str(v)])
    return rows


def render_report(state: dict, out: Path) -> Path:
    import datetime
    st = state["stages"]
    pdf = PDF(
        title="dfn-GEOS Workbench — flagship sample results",
        subject="One dfnWorks example through every recent feature",
        footer="dfn-geos-workbench — flagship sample results")
    today = datetime.date.today().isoformat()

    # ---------------------------------------------------------- cover page --
    pdf.h1("dfn-GEOS Workbench — flagship sample results")
    pdf.para(
        "One shipped sample — the dfnWorks “dfm_4_frac” example — processed "
        "end-to-end by the features added to the "
        "workbench most recently: the DFN designer (user-fracture rows, .dat "
        "import + network preview), the dfnWorks → GEOS pipeline (Quick-"
        "process stages), both mesh converters, the GEOS solver stage, the "
        "Materials page (MFront / MGIS / MTest, Hoek-Brown) and the "
        "Marmot-enabled GEOS image.  Every "
        "number in this report comes from the run recorded next to this PDF "
        f"(samples/flagship/), executed on {today}.")
    pdf.muted("Sample provenance: dfnWorks/examples/dfm_4_frac (driver.py "
              "with four add_user_fract calls), run exactly as shipped — "
              "domain 1 m, h = 0.1 m, DFM meshing on.  User fractures are "
              "deterministic, which makes every number in this report "
              "reproducible; the stochastic examples (e.g. examples/"
              "constant) depend on dfnGen's cluster filter, which can leave "
              "a fracture family empty after isolation removal — a case "
              "pydfnworks refuses to process.")
    if SAMPLE.is_dir():
        pdf.muted("Sample location: " + str(SAMPLE))

    pdf.h2("Run summary")
    rows = []
    total = 0.0
    for name in STAGE_ORDER:
        s = st.get(name) or {}
        ok = s.get("status")
        dur = s.get("seconds")
        total += dur or 0
        rows.append([STAGE_TITLES[name],
                     pdf.chip(ok)[0] if ok is not None else "SKIP",
                     f"{dur:.1f} s" if dur is not None else "-"])
    rows.append(["Total", "", f"{total:.1f} s"])
    pdf.table(["Stage", "Status", "Duration"], rows,
              aligns=["l", "c", "r"])
    pdf.sp(2)
    pdf.muted("Environment: " + ", ".join([
        f"dfnWorks image {DFN_IMAGE}", f"GEOS image {GEOS_IMAGE}",
        f"GEOS+materials image {GEOS_MAT_IMAGE}",
        "native MFront " + (st.get("materials", {}).get("env", {})
                            .get("mfront_version") or "?")]))

    # ------------------------------------------------------------- sample --
    pdf.h1("1  The flagship sample and the DFN designer")
    pdf.para(
        "The case is the shipped dfnWorks example “dfm_4_frac”, run exactly "
        "as it ships: four deterministic user fractures in a 1 m cubic "
        "domain (mesh edge h = 0.1 m) — two horizontal squares, one 1 m "
        "vertical square (aspect 0.65) crossing both, and one more "
        "horizontal pair offset in z.  User fractures are deterministic, so "
        "the flagship run is reproducible bit-for-bit, and the DFN designer "
        "shows them as editable table rows (the *User fractures* table).")
    pdf.table(["Parameter", "Value"], [
        ["Domain (m)", "{1, 1, 1}"],
        ["Mesh edge h (m)", f"{PARAMS['h']:g}"],
        ["Fractures", "4 user fractures (no stochastic families)"],
        ["DFM mesh", "yes — the example also builds the conforming "
         "fracture–matrix mesh"],
    ], aligns=["l", "l"])
    pdf.h3("User fractures (DFN designer table rows)")
    pdf.table(["#", "Shape", "Radius (m)", "Aspect", "Translation (m)",
               "Normal", "Permeability (m²)"],
              [[str(i + 1), f["shape"], f"{f['radii']:g}",
                f"{f.get('aspect_ratio', 1.0):g}",
                "{%s}" % ", ".join(f"{v:g}" for v in f["translation"]),
                "{%s}" % ", ".join(f"{v:g}" for v in f["normal"]),
                f"{f['permeability']:g}"]
               for i, f in enumerate(PARAMS["fractures"])],
              aligns=["c", "l", "r", "r", "l", "l", "r"], size=7.8)
    d = st.get("designer", {})
    if d.get("svgs"):
        pdf.h3("Designer preview (exact user fractures)")
        pdf.svg_row(d["svgs"], 158,
                    captions=["XY projection", "XZ projection",
                              "YZ projection"])
        pdf.muted(d.get("count_label", ""))

    # ---------------------------------------------------------------- mesh --
    m = st.get("mesh", {})
    pdf.h1("2  dfnWorks meshing stage")
    if m.get("status") is None:
        pdf.status(None, "stage skipped")
    else:
        ok = m.get("status")
        pdf.status(ok, f"finished in {(m.get('seconds') or 0):.1f} s" if ok
                   else f"return code {m.get('rc')}")
        pdf.para("The panel generated the dfnWorks driver script from the "
                 "case parameters (dfnGen network generation → LaGriT "
                 "meshing → UGE export) and ran it inside the official "
                 "ees16/dfnworks docker image.")
        if m.get("driver"):
            pdf.mono(m["driver"], max_lines=30, title="Generated "
                     "dfn_driver.py (excerpt)")
        if m.get("command"):
            pdf.mono("$ " + m["command"])
        arts = artifact_rows(CASE, m.get("artifacts") or [])
        if arts:
            arts.append(["fractures in poly_info.dat",
                         str(m.get("n_poly", "?"))])
            pdf.table(["Artifact", "Size"], arts, aligns=["l", "r"])
        if m.get("log_tail"):
            pdf.mono(m["log_tail"], title="Log excerpt (tail)")

    # ------------------------------------------------------ designer real --
    dr = st.get("designer_real", {})
    pdf.h1("3  DFN designer on the real run (.dat import)")
    if dr.get("status") is None:
        pdf.status(None, "stage skipped")
    elif dr.get("status") is False:
        pdf.status(False, dr.get("error", ""))
    else:
        pdf.status(True, f"imported {dr['dat_file']}")
        pdf.para("The dfnGen deck produced by the run is imported through "
                 "the panel's own .dat parser — the same code path the "
                 "*Edit DFN → import* button uses — and pre-fills the "
                 "designer form.  The imported global parameters are "
                 "compared with the authored case to show the round trip "
                 "is lossless.")
        imp = dr.get("params", {})
        rows = [
            ["Domain (m)", "{%s}" % ", ".join(f"{v:g}" for v in
                                              PARAMS["domain"]),
             "{%s}" % ", ".join(f"{v:g}" for v in (imp.get("domain") or [])),
             pdf.chip(list(map(float, imp.get("domain") or []))
                      == [float(v) for v in PARAMS["domain"]])[0]],
            ["Mesh edge h (m)", f"{PARAMS['h']:g}", f"{imp.get('h', 0):g}",
             pdf.chip(float(imp.get("h", 0)) == float(PARAMS["h"]))[0]],
        ]
        pdf.table(["", "authored in designer", "imported from .dat",
                   "match"], rows, aligns=["l", "l", "l", "c"])
        unmapped = dr.get("unmapped") or {}
        if unmapped:
            keys = sorted(unmapped)[:8]
            pdf.muted("The dfnGen deck also carries (read-only in the "
                      "designer): " + ", ".join(
                          f"{k} = {unmapped[k]}" for k in keys
                          if k != "polyA") + (" …" if len(unmapped) > 8
                                              else ""))
        if dr.get("notes"):
            pdf.bullets(dr["notes"])
        if dr.get("svgs"):
            pdf.h3("Real fracture network (dfnWorks polygons)")
            pdf.svg_row(dr["svgs"], 158,
                        captions=["XY projection", "XZ projection",
                                  "YZ projection"])
            pdf.muted(dr.get("count_label", "")
                      + (f" — {dr['n_intersections']} fracture–fracture "
                         "intersections" if dr.get("n_intersections") else ""))

    # ------------------------------------------------------------- convert --
    c = st.get("convert", {})
    pdf.h1("4  Mesh converters (dfnWorks → GEOS)")
    if c.get("status") is None:
        pdf.status(None, "stage skipped")
    else:
        pdf.status(c.get("status"),
                   f"finished in {(c.get('seconds') or 0):.2f} s")
        pdf.para("Because the example also builds the conforming DFM mesh, "
                 "both converters run — exactly what the panel's "
                 "*Convert to GEOS* stage does when a DFM mesh is present: "
                 "the conformal path turns the fracture–matrix mesh into a "
                 "VTK multi-block case, and the EDFM path turns the "
                 "fracture outlines into a self-contained deck (InternalMesh "
                 "matrix plus one Rectangle geometry per dfnWorks fracture).")
        for r in c.get("commands") or []:
            pdf.status(r.get("rc") == 0, r.get("what", ""))
        s = c.get("deck_stats") or {}
        cf = c.get("conformal") or {}
        rows = []
        if s:
            rows += [["EDFM deck geos_dfn_edfm.xml",
                      f"{s.get('bytes', 0) / 1024:.1f} KiB"],
                     ["Embedded fractures (Rectangle)",
                      str(s.get("rectangles"))],
                     ["Simulation end time (maxTime)",
                      f"{s.get('max_time')} s"]]
        if cf:
            rows.append(["Conformal case geos_dfn.vtm", cf.get("vtm", "")])
            rows.append(["Conformal multi-block dataset blocks",
                         str(cf.get("blocks", ""))])
        if rows:
            pdf.table(["Artifact", "Value"], rows, aligns=["l", "l"])
        if c.get("files"):
            pdf.table(["Files produced", ""], [[f, ""] for f in c["files"]],
                      aligns=["l", "l"])

    # ---------------------------------------------------------------- geos --
    g = st.get("geos", {})
    pdf.h1("5  GEOS solver stage")
    if g.get("status") is None:
        pdf.status(None, "stage skipped")
    else:
        ok = g.get("status")
        pdf.status(ok, f"solved in {g.get('seconds', 0):.1f} s"
                   if ok else f"return code {g.get('rc')}")
        pdf.para("The generated deck is solved inside the dfn-geos docker "
                 "image (GEOS "
                 f"{GEOS_IMAGE.split(':')[1]}), exactly like the panel's "
                 "*Run GEOS* stage: the container runs as the host user and "
                 "writes its restart/plot files back into the case.")
        if g.get("command"):
            pdf.mono("$ " + g["command"])
        if g.get("cycles") is not None:
            pdf.table(["Result", "Value"], [
                ["Time steps completed", str(g.get("cycles"))],
                ["Final simulation time",
                 f"{g.get('final_time', '?')} s"
                 + ("  (maxTime reached)" if ok else "")],
                ["Plot files written", str(len(g.get("outputs") or []))],
            ], aligns=["l", "l"])
        outs = g.get("outputs") or []
        if outs:
            pdf.table(["Output", "Size"], outs[:12], aligns=["l", "r"])
            if len(outs) > 12:
                pdf.muted(f"… and {len(outs) - 12} more files")
        if g.get("log_tail"):
            pdf.mono(g["log_tail"], title="Solver log (tail)")

    # ------------------------------------------------------------ materials --
    mat = st.get("materials", {})
    pdf.h1("6  Materials page (MFront / MGIS / MTest)")
    if mat.get("status") is None:
        pdf.status(None, "stage skipped")
    else:
        env = mat.get("env", {})
        pdf.status(mat.get("status"), "toolchain round trip complete"
                   if mat.get("status") else "see below")
        pdf.h3("Detected toolchain (native backend)")
        pdf.table(["Component", "Detected"], _kv_rows(env, [
            "mfront_exe", "mfront_version", "mtest_exe", "mgis_version",
            "expected_mgis", "pairing_ok", "marmot_dir"],
            labels={"mfront_exe": "mfront executable",
                    "mfront_version": "MFront/TFEL version",
                    "mtest_exe": "mtest executable",
                    "mgis_version": "MGIS (python)",
                    "expected_mgis": "MGIS expected for this TFEL",
                    "pairing_ok": "TFEL ↔ MGIS pairing ok",
                    "marmot_dir": "Marmot prefix"}), aligns=["l", "l"])
        comp = mat.get("compile", {})
        pdf.h3("MFront compilation — OpenGeoSys Hoek-Brown behaviour")
        pdf.status(comp.get("ok"),
                   f"behaviour '{comp.get('behaviour', '')}' compiled in "
                   f"{(comp.get('seconds') or 0):.1f} s → "
                   + ", ".join(comp.get("libraries") or []))
        pdf.para("Source: materials/hoek_brown/HoekBrownC2.mfront "
                 "(BSD-3-Clause, OpenGeoSys), compiled with the MFront "
                 "generic interface — the same path the Materials page "
                 "drives from the browser.", size=8.8)
        if comp.get("log_tail"):
            pdf.mono(comp["log_tail"], title="mfront log (tail)")
        intro = mat.get("introspect", {})
        if intro and not intro.get("error"):
            pdf.h3("MGIS introspection of the compiled behaviour")
            pdf.table(["Interface part", "Variables"], [
                ["Gradients", ", ".join(intro.get("gradients") or [])],
                ["Material properties",
                 ", ".join(intro.get("material_properties") or [])],
                ["External state variables",
                 ", ".join(intro.get("external_state_variables") or [])],
                ["Internal state variables",
                 ", ".join(intro.get("internal_state_variables") or [])],
                ["Hypothesis", str(intro.get("hypothesis", ""))],
            ], aligns=["l", "l"])
        elif intro.get("error"):
            pdf.muted("MGIS introspection: " + intro["error"])
        mt = mat.get("mtest", {})
        pdf.h3("MTest verification (OGS hydrostatic load path)")
        pdf.status(mt.get("ok"),
                   "Hoek-Brown stress matches the OGS MTest reference"
                   if mt.get("ok") else "verification failed")
        if mat.get("mtest_log"):
            pdf.mono(mat["mtest_log"], title="mtest log (tail)")
        sn = mat.get("snippets", {})
        if sn:
            pdf.h3("Generated GEOS deck sections (panel snippets)")
            pdf.muted("These are the <Constitutive> entries the Materials "
                      "page generates to bind the compiled behaviour (or a "
                      "Marmot model) into any GEOS deck:")
            if sn.get("mfront"):
                pdf.mono(sn["mfront"])
            if sn.get("marmot"):
                pdf.mono(sn["marmot"])

    # --------------------------------------------------------------- marmot --
    ma = st.get("marmot", {})
    pdf.h1("7  External models inside GEOS (Marmot flow)")
    if ma.get("status") is None:
        pdf.status(None, "stage skipped")
    else:
        pdf.status(ma.get("status"),
                   f"dfn-geos-mat image, stage-2 suite + T3")
        pdf.para("The materials-enabled GEOS image (built with "
                 "ENABLE_MFRONT and ENABLE_MARMOT) runs the stage-2 "
                 "acceptance suite and the T3 full-simulation check.  T1 "
                 "proves the MFront/MGIS adapter reproduces GEOS' built-in "
                 "elastic model exactly, T2/T2b prove the Hoek-Brown "
                 "behaviour matches its MTest reference across stress "
                 "paths, T6 proves the Marmot LinearElastic model matches "
                 "the built-in one, and T3 drives Hoek-Brown through a full "
                 "FEM simulation of the circular-hole geometry.")
        s2 = ma.get("stage2", {})
        pdf.h3(f"Stage-2 acceptance suite ({s2.get('seconds', 0):.0f} s)")
        pdf.table(["Check", "Result"], [[m, s] for s, m in
                                        s2.get("checks") or []],
                  aligns=["l", "l"])
        if not s2.get("checks"):
            pdf.muted("suite output: " + tail(str(s2.get("rc", "")), 3))
        s3 = ma.get("stage3", {})
        if s3.get("checks"):
            pdf.h3(f"T3 — full simulation, circular hole "
                   f"({s3.get('seconds', 0):.0f} s)")
            pdf.table(["Check", "Result"], [[m, s] for s, m in
                                            s3.get("checks") or []],
                      aligns=["l", "l"])
        if ma.get("log_tail"):
            pdf.mono(ma["log_tail"], title="Runner output (tail)")

    # ----------------------------------------------------------- coverage --
    pdf.h1("8  Feature coverage")
    pdf.para("Where each recently added feature was exercised in this run:")
    rows = [
        ["DFN designer — user fractures & preview", "§1", st.get("designer", {})],
        ["dfnWorks stage (docker backend, DFN + DFM)", "§2", st.get("mesh", {})],
        ["DFN designer — .dat import, real preview", "§3",
         st.get("designer_real", {})],
        ["Mesh converters (conformal DFM + EDFM deck)", "§4",
         st.get("convert", {})],
        ["GEOS stage (docker backend)", "§5", st.get("geos", {})],
        ["Materials page — compile/introspect/verify/snippets", "§6",
         st.get("materials", {})],
        ["Stage-2/3 tests — MFront + Marmot in GEOS", "§7",
         st.get("marmot", {})],
    ]
    pdf.table(["Feature", "§", "Status"],
              [[f, sec, pdf.chip(s.get("status"))[0]
                if s.get("status") is not None else "SKIP"]
               for f, sec, s in rows],
              aligns=["l", "c", "c"])
    pdf.sp(4)
    pdf.muted("All artifacts, logs and the machine-readable state of this run "
              "are kept in samples/flagship/ (state.json + case/ + "
              "marmot_tests/).  Re-run with:  python3 samples/"
              "flagship_report.py --reuse")
    return pdf.save(out)


# -------------------------------------------------------------------- main --
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reuse", action="store_true",
                    help="reuse stages already recorded in state.json")
    ap.add_argument("--skip", action="append", default=[],
                    choices=STAGE_ORDER, help="skip a stage (repeatable)")
    ap.add_argument("--report-only", action="store_true",
                    help="only re-render the PDF from state.json")
    ap.add_argument("--out", default=str(REPORT_DEFAULT),
                    help="PDF destination (default docs/SAMPLES_REPORT.pdf)")
    args = ap.parse_args()

    if not SAMPLE.is_dir() and not args.report_only:
        print(f"[flagship] sample not found: {SAMPLE} — the dfnWorks "
              "checkout is expected next to the workbench", file=sys.stderr)
        return 1

    state = load_state()
    done = state.get("stages", {})
    if not args.report_only:
        for idx, name in enumerate(STAGE_ORDER):
            if name in args.skip:
                STAGES[name](state, skip=True)
                continue
            if args.reuse and done.get(name, {}).get("status") is True:
                log(f"{name}: reusing previous result")
                continue
            log(f"{name}: running …")
            STAGES[name](state, skip=False)
            # a re-run invalidates everything downstream (later stages build
            # on this stage's artifacts)
            for later in STAGE_ORDER[idx + 1:]:
                state["stages"].pop(later, None)
            save_state(state)
        save_state(state)
    out = Path(args.out)
    pdf_path = render_report(state, out)
    log(f"report written: {pdf_path} "
        f"({pdf_path.stat().st_size / 1024:.0f} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
