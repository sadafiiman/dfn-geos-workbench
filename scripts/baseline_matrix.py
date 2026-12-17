#!/usr/bin/env python3
"""Phase-0 runtime baseline: drive the *current* panel engine headless.

For every runnable GEOS deck under ``GEOS/inputFiles`` and every constitutive
family (``builtin`` | ``marmot`` | ``mfront``) this script reproduces exactly
what the panel's *Run GEOS* stage does — the same ``stage_geos_run`` builder and
the same docker wrapping as :meth:`panel.jobs.JobRunner._run` — and records the
outcome:

    sample, geos_family, model_family, model, status, rc, seconds, stage,
    outputs, log_tail

The results are appended to a JSONL cache keyed by a hash of (deck text +
family + parameters + GEOS image + behaviour-library hash), so an interrupted
run continues where it stopped and never repeats a case.

This is the "measure the current app" half of Phase 0 and the seed of the
Phase-4 resumable matrix runner.  It is intentionally standalone (no HTTP
server) and local only.

Usage
-----
    # quick smoke: 20 decks, built-in family only
    python3 scripts/baseline_matrix.py --max-decks 20 --families builtin

    # everything (slow): all decks x 3 families, 6 at a time, 150 s cap each
    python3 scripts/baseline_matrix.py --jobs 6 --timeout 150

    # resume / filter
    python3 scripts/baseline_matrix.py --failed-only
    python3 scripts/baseline_matrix.py --sample poromechanicsFractures
    python3 scripts/baseline_matrix.py --geos-family solidMechanics
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from panel.config import Config                     # noqa: E402
from panel.db import Database                       # noqa: E402
from panel import constitutive as CONST             # noqa: E402
from panel.jobs import (STAGE_GEOS_RUN, JobRunner, StageBlocked,  # noqa: E402
                        _missing_input_files, _resolve_deck,
                        _regions_external, stage_geos_run)

FAMILIES = {
    "builtin": {"constitutive": "builtin"},
    "marmot": {"constitutive": "marmot", "marmot_model": "LinearElastic"},
    "mfront": {"constitutive": "mfront"},
}

_print_lock = threading.Lock()


def _bounded(cmd: list[str], timeout: float = 30.0) -> None:
    """Run a docker housekeeping command, never blocking the harness."""
    try:
        subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        pass


# --------------------------------------------------------------- discovery --
def runnable_decks(inputs: Path) -> list[Path]:
    all_xml = sorted(inputs.rglob("*.xml"))
    fragments: set[Path] = set()
    decks: list[Path] = []
    for p in all_xml:
        try:
            text = p.read_text(errors="ignore")
        except OSError:
            continue
        for ref in re.findall(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"', text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                fragments.add((p.parent / ref).resolve())
        if (re.search(r"<Problem[\s>]", text[:8000])
                and not p.stem.lower().endswith("_base")):
            decks.append(p)
    return [p for p in decks if p.resolve() not in fragments]


# Bump when the harness's run semantics change, so stale cache rows are ignored.
# v4: the run stage now refuses MFront on the embedded-fracture solver before it
#     starts, so earlier MFront rows for those decks are stale.
HARNESS_VERSION = 4

_REF_RE = re.compile(
    r'\b(?:file|files|tableFiles|rockTableFiles|fluidTableFiles|voxelFile|'
    r'coordinateFiles|particleFile|OBLOperatorsTableFile)\s*=\s*"([^"]*)"',
    re.I)
_INC_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')


def _referenced_files(deck: Path) -> list[str]:
    """Relative file= / tableFiles= / include refs of a deck (+ its includes)."""
    refs: list[str] = []
    seen: set[Path] = set()

    def scan(path: Path) -> None:
        try:
            rp = path.resolve()
        except OSError:
            return
        if rp in seen or not path.is_file():
            return
        seen.add(rp)
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return
        for value in _REF_RE.findall(text):
            for name in re.split(r"[,\s]+", value.strip().strip("{}'\" ")):
                if name:
                    refs.append(name)
        for ref in _INC_RE.findall(text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                refs.append(ref)
                scan(path.parent / ref)

    scan(deck)
    return refs


def _cache_key(deck: Path, family: str, params: dict, image: str,
               tools: dict) -> str:
    try:
        text = deck.read_text(errors="ignore")
    except OSError:
        text = ""
    blob = json.dumps({"deck": text, "family": family, "params": params,
                       "image": image, "tools": tools,
                       "harness": HARNESS_VERSION}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


def _load_done(results: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if results.is_file():
        for line in results.read_text(errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("key"):
                done[row["key"]] = row
    return done


# ------------------------------------------------------------- classification --
def classify_stage(rc: int, out: str, status: str) -> str:
    """Best-effort failing stage: parse|convert|model-load|solver|output."""
    low = out.lower()
    if status in ("blocked-config", "blocked-unsupported"):
        return "model-load"
    if status == "blocked-files":
        return "parse"
    if status == "timeout":
        return "solver"
    if rc == 0:
        return "postprocess"
    if any(m in low for m in ("error parsing xml", "not a recognized extension",
                              "could not open", "no such file",
                              "xml validation", "invalid xml")):
        return "parse"
    if "redistributed3d->getnumberofcells() == 0" in low:
        return "model-load"
    model_markers = ("cannot load behaviour", "cannot open shared object",
                     "unknown state variable", "constitutive model was not "
                     "dispatched", "undefined symbol", "is invalid",
                     "not registered", "failed to load")
    if any(m in low for m in model_markers):
        return "model-load"
    if "converge" in low or "residual" in low or "linear solver" in low \
            or "nonlinear" in low:
        return "solver"
    return "solver"


def _log_tail(path: Path, n: int = 50) -> str:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n:])


_ERR_NEEDLES = ("***** error", "error:", "error ", "runtimeerror",
                "exception", "abort", "not converge", "failed", "invalid",
                "could not open", "cannot open", "not found", "unrecognized")


def error_excerpt(path: Path, n: int = 14) -> str:
    """The lines around the most informative error in a run log.

    Prefers the first ``***** Error`` / ``***** Exception`` block (GEOS's real
    message), falling back to the first error-needle hit — never the trailing
    ``MPI_ABORT`` boilerplate.
    """
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    strong = [i for i, l in enumerate(lines)
              if l.strip().startswith("*****") and
              ("rror" in l or "xception" in l)]
    if strong:
        i = strong[0]
    else:
        hits = [i for i, l in enumerate(lines)
                if any(nd in l.lower() for nd in _ERR_NEEDLES)]
        i = hits[0] if hits else max(0, len(lines) - n)
    return "\n".join(lines[max(0, i - 1):i + n])


# ------------------------------------------------------------------- runner --
class _PrepTimeout(Exception):
    """The run preparation (deck rewrite / behaviour compilation) timed out."""


class Headless:
    """Mirror of :meth:`panel.jobs.JobRunner._run` with a per-run timeout."""

    def __init__(self, config: Config, db: Database, cases_root: Path,
                 timeout: int, prep_timeout: int = 600):
        self.config = config
        self.db = db
        self.cases_root = Path(cases_root)
        self.timeout = timeout
        self.prep_timeout = prep_timeout
        self.runner = JobRunner(config, db, cases_root)  # for _dockerize

    def _prepare(self, case: dict, case_dir: Path):
        """Build the run command, bounding the (possibly compiling) prep."""
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(stage_geos_run, self.config, case, case_dir)
            try:
                return fut.result(timeout=self.prep_timeout)
            except TimeoutError as exc:
                self._kill_named(case)
                raise _PrepTimeout() from exc

    def _backend_for(self, stage: str, case: dict):
        params = case.get("params") or {}
        if (CONST.needs_rewrite(params.get("constitutive"))
                or _regions_external(params)):
            if self.config.geos_mat_ready():
                return "docker", self.config.geos_mat_image()
        return self.config.resolve_backend("geos")

    def run(self, case: dict, case_dir: Path) -> dict:
        """Run the GEOS stage synchronously; return a result dict."""
        log_path = case_dir / "logs" / "run_geos.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            argv, env, cwd, _shell = self._prepare(case, case_dir)
        except _PrepTimeout:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write("\nPREP TIMEOUT: the run preparation did not finish "
                         "in time\n")
            return self._result("fail", -4, round(time.time() - t0, 2),
                                "preparation timed out", log_path, "model-load")
        except StageBlocked as blocked:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(f"BLOCKED ({blocked.status}): {blocked}\n")
            dt = round(time.time() - t0, 2)
            return self._result("blocked-" + blocked.status.replace("needs-", ""),
                                -3, dt, str(blocked), log_path)
        backend, _img = self._backend_for(STAGE_GEOS_RUN, case)

        commands = argv if argv and isinstance(argv[0], (list, tuple)) else [argv]
        rc, timed_out = 0, False
        with open(log_path, "a", encoding="utf-8") as logf:
            name = "geosbase-" + re.sub(r"[^A-Za-z0-9_.-]", "_",
                                        case["name"])[:50]
            for cmd in commands:
                if backend == "docker":
                    cmd, env = self.runner._dockerize(list(cmd), env, case_dir,
                                                      STAGE_GEOS_RUN, case)
                    # give the container a name so a timeout can kill it too
                    cmd = [cmd[0], cmd[1], "--name", name] + cmd[2:]
                    _bounded(["docker", "rm", "-f", name])
                logf.write(f"$ {' '.join(cmd)}\n  (backend={backend}, "
                           f"cwd={cwd})\n\n")
                logf.flush()
                try:
                    proc = subprocess.run(cmd, cwd=str(cwd), env=env,
                                          stdout=logf, stderr=subprocess.STDOUT,
                                          timeout=self.timeout)
                    rc = proc.returncode
                except subprocess.TimeoutExpired:
                    rc, timed_out = -1, True
                    if backend == "docker":
                        # kill the *container* — killing the docker client alone
                        # leaves it running under emulation and blocks cleanup
                        _bounded(["docker", "kill", name])
                        _bounded(["docker", "rm", "-f", name])
                except OSError as exc:
                    logf.write(f"\nRUNNER ERROR: {exc}\n")
                    rc = -2
                if rc != 0:
                    break
        if timed_out:
            self._kill_named(case)
        dt = round(time.time() - t0, 2)
        out = _log_tail(log_path, 400)
        status = "timeout" if timed_out else ("pass" if rc == 0 else "fail")
        stage = classify_stage(rc, out, status)
        outputs = self._outputs(case_dir)
        if rc == 0 and not outputs:
            status, stage = "fail", "output"
        return self._result(status, rc, dt, "", log_path, stage, outputs)

    def _result(self, status, rc, dt, message, log_path, stage="", outputs=None):
        return {"status": status, "rc": rc, "seconds": dt, "message": message,
                "stage": stage, "outputs": outputs or [],
                "log_path": str(log_path),
                "log_tail": _log_tail(log_path, 50),
                "error_excerpt": error_excerpt(log_path)}

    def _outputs(self, case_dir: Path) -> list[str]:
        out = []
        for pat in ("**/*.pvd", "**/*.pvtu", "**/*.vtu", "**/*.vtp", "**/*.vtk"):
            out.extend(str(p.relative_to(case_dir)) for p in case_dir.glob(pat))
        return sorted(set(out))[:40]

    def _kill_named(self, case: dict) -> None:
        name = "geosbase-" + re.sub(r"[^A-Za-z0-9_.-]", "_", case["name"])[:50]
        _bounded(["docker", "kill", name])
        _bounded(["docker", "rm", "-f", name])


# ------------------------------------------------------------------- files --
_SKIP_DIRS = {".git", "__pycache__"}


def copy_sample(deck: Path, inputs: Path, case_dir: Path) -> Path:
    """Mirror the corpus layout under *case_dir*, so relative refs resolve.

    Copies the deck's directory to ``case_dir/<deck dir relative to inputs>``
    and then any ``file=``/``tableFiles=``/include targets that live in a
    sibling or ancestor directory (``../../MESH/x.vtm``), preserving the
    relative layout.  Returns the run-relative path of the deck.
    """
    rel_dir = deck.parent.relative_to(inputs)
    dest_dir = case_dir / rel_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    for p in sorted(deck.parent.iterdir()):
        if p.name in _SKIP_DIRS:
            continue
        target = dest_dir / p.name
        if p.is_dir():
            shutil.copytree(p, target, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(
                                *_SKIP_DIRS, "*_restart_*", "*.hdf5"))
        else:
            shutil.copy2(p, target)
    for ref in _referenced_files(deck):
        if ref.startswith(("/", "\\")) or "://" in ref or "$" in ref:
            continue
        src = deck.parent / ref
        if not src.is_file():
            continue
        target = dest_dir / ref
        if target.exists():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
        except OSError:
            pass
    return rel_dir / deck.name


def _one_per_family(decks: list[Path], inputs: Path) -> list[Path]:
    """Smallest deck per top-level family (smoke preferred) — a fast tier."""
    best: dict[str, Path] = {}
    for d in decks:
        fam = d.relative_to(inputs).parts[0]
        cand = best.get(fam)
        if cand is None:
            best[fam] = d
            continue
        # prefer a smoke deck, then the smaller file
        d_key = ("smoke" not in d.name.lower(), d.stat().st_size)
        c_key = ("smoke" not in cand.name.lower(), cand.stat().st_size)
        if d_key < c_key:
            best[fam] = d
    return [best[f] for f in sorted(best)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=str(ROOT.parent / "GEOS" / "inputFiles"))
    ap.add_argument("--work", default=str(ROOT / "docs" / "refactor" /
                                         "baseline" / "work"))
    ap.add_argument("--results", default=str(ROOT / "docs" / "refactor" /
                                             "baseline" / "matrix.jsonl"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=180,
                    help="per-run GEOS timeout (seconds)")
    ap.add_argument("--prep-timeout", type=int, default=600,
                    help="per-run preparation timeout (rewrite/compile)")
    ap.add_argument("--one-per-family", action="store_true",
                    help="one (smoke) deck per top-level family")
    ap.add_argument("--families", default="builtin,marmot,mfront")
    ap.add_argument("--geos-family", default="",
                    help="only decks whose top-level dir matches this")
    ap.add_argument("--sample", default="", help="only decks whose path contains this")
    ap.add_argument("--model", default="", help="only this model/behaviour name")
    ap.add_argument("--failed-only", action="store_true")
    ap.add_argument("--max-decks", type=int, default=0)
    ap.add_argument("--refresh", action="store_true", help="ignore the cache")
    args = ap.parse_args()

    inputs = Path(args.inputs).resolve()
    work = Path(args.work).resolve()
    results = Path(args.results).resolve()
    results.parent.mkdir(parents=True, exist_ok=True)
    cases_root = work / "cases"
    cases_root.mkdir(parents=True, exist_ok=True)

    config = Config(ROOT)
    # The baseline always runs in docker (the only GEOS in this environment).
    config["geos_backend"] = config["geos_backend"] or "auto"
    db = Database(work / "baseline.db")
    hl = Headless(config, db, cases_root, args.timeout, args.prep_timeout)

    fams = [f.strip() for f in args.families.split(",") if f.strip()]
    decks = runnable_decks(inputs)
    if args.geos_family:
        decks = [d for d in decks
                 if d.relative_to(inputs).parts[0] == args.geos_family]
    if args.sample:
        decks = [d for d in decks if args.sample in str(d.relative_to(inputs))]
    if args.one_per_family:
        decks = _one_per_family(decks, inputs)
    if args.max_decks:
        decks = decks[:args.max_decks]

    image = config.geos_mat_image()
    tools = {"mfront": "", "image": image}

    done = {} if args.refresh else _load_done(results)
    if args.failed_only:
        decks_by_path = {str(d.relative_to(inputs)): d for d in decks}
        failed_samples = {r["sample"] for r in done.values()
                          if r.get("status") not in ("pass",)}
        decks = [decks_by_path[s] for s in failed_samples if s in decks_by_path]

    # build the work list
    todo = []
    for deck in decks:
        rel = deck.relative_to(inputs)
        for family in fams:
            params = dict(FAMILIES.get(family, {}))
            if args.model:
                if family == "marmot":
                    params["marmot_model"] = args.model
                elif family == "mfront":
                    params["mfront_behaviour"] = args.model
            key = _cache_key(deck, family, params, image, tools)
            if key in done:
                continue
            todo.append((deck, rel, family, params, key))

    total = len(todo)
    print(f"decks={len(decks)} families={fams} todo={total} "
          f"(cache has {len(done)}) image={image or '(none)'}", flush=True)
    if not todo:
        return 0

    t_start = time.time()
    completed = 0
    tag = Path(args.results).stem
    with results.open("a") as fh, ThreadPoolExecutor(args.jobs) as ex:
        futs = {}
        for deck, rel, family, params, key in todo:
            case_name = "base_" + hashlib.md5(
                f"{rel}::{family}::{tag}".encode()).hexdigest()[:10]
            futs[ex.submit(_one, config, db, hl, cases_root, inputs, deck, rel,
                           family, params, key, case_name)] = (rel, family)
        for fut in as_completed(futs):
            rel, family = futs[fut]
            try:
                row = fut.result()
            except Exception as exc:  # noqa: BLE001
                row = {"sample": str(rel), "model_family": family,
                       "status": "harness-error", "rc": -9, "seconds": 0,
                       "stage": "harness", "message": str(exc)[:400],
                       "log_tail": ""}
            with _print_lock:
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                completed += 1
                mark = {"pass": "PASS", "fail": "FAIL", "timeout": "TIME"}.get(
                    row["status"], row["status"][:4].upper())
                eta_min = (time.time() - t_start) / completed * (total - completed) / 60
                print(f"[{completed:4d}/{total}] {mark:4s} "
                      f"{row.get('seconds', 0):6.1f}s eta {eta_min:5.1f}m "
                      f"{rel} :: {family}", flush=True)
    print(f"\ndone: {completed} runs in {(time.time()-t_start)/60:.1f} min",
          flush=True)
    return 0


def _one(config, db, hl, cases_root, inputs, deck, rel, family, params, key,
         case_name):
    case_dir = cases_root / case_name
    if case_dir.exists():
        shutil.rmtree(case_dir, ignore_errors=True)
    run_rel = copy_sample(deck, inputs, case_dir)
    full = dict(params)
    full["deck"] = run_rel.as_posix()
    # drop any stale case row of the same name, then create
    old = next((c for c in db.list_cases() if c["name"] == case_name), None)
    if old:
        db.delete_case(old["id"])
    case_id = db.create_case(case_name, "baseline", full)
    case = db.get_case(case_id)
    res = hl.run(case, case_dir)
    row = {
        "key": key,
        "sample": str(rel),
        "geos_family": rel.parts[0],
        "model_family": family,
        "model": params.get("marmot_model") or params.get("mfront_behaviour")
                 or ("builtin" if family == "builtin" else family),
        "params": full,
        **res,
    }
    return row


if __name__ == "__main__":
    raise SystemExit(main())
