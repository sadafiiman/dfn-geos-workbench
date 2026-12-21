"""Background job runner: stages executed as subprocesses with log capture."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path, PureWindowsPath

from .config import Config
from .db import Database
from . import constitutive as CONST
from . import regions as RG
from .ingest import included_deck_names, is_runnable_deck
from workbench import converter as WCONV

# Set DFN_WORKBENCH_NO_FIX=1 to bypass the converter's output-wiring and
# GlobalIds-repair fixes (used to capture a clean pre-fix baseline).
_NO_FIX = os.environ.get("DFN_WORKBENCH_NO_FIX") == "1"

# stage names
STAGE_DFN_MESH = "dfn_mesh"
STAGE_CONVERT = "convert_to_geos"
STAGE_GEOS_RUN = "run_geos"

# Job statuses beyond queued/running/done/failed/canceled.  These are the
# "the panel knows exactly what is missing" outcomes: shown with the reason
# and the next step instead of a red failure.
BLOCKED_FILES = "needs-files"          # the deck points at files not in the case
BLOCKED_UNSUPPORTED = "unsupported"    # the deck's solid cannot be mapped
BLOCKED_CONFIG = "needs-config"        # a toolchain/setting/library is missing
BLOCKED_STATUSES = (BLOCKED_FILES, BLOCKED_UNSUPPORTED, BLOCKED_CONFIG)


class StageBlocked(RuntimeError):
    """A stage cannot run, for a known and actionable reason.

    ``status`` is one of the ``BLOCKED_*`` values.  The message is what the user
    reads (case-page banner and job log), so it must say what to do next.
    """

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


# Signatures of the failures that are *not* obvious from the solver output, each
# with a plain-language hint.  The panel shows the hint next to the log so
# "MFront behaviour 'X' failed to integrate the increment at element 96" does
# not have to be decoded.  First match wins.
_LOG_HINTS = (
    # The kernel dispatch lists every (element, constitutive, FE) triple the
    # image was compiled with: the external solid models appear for the H1
    # elements only, and the virtual elements only with ElasticIsotropic.  A
    # rewritten VEM region therefore aborts here, deterministically.
    ("ConformingVirtualElementOrder1",
     "This deck uses virtual elements, and the solver image registers the "
     "Marmot/MFront solid models for the H1 elements only (hex, wedge, tet, "
     "pyramid) — there is no kernel for an external model on a virtual "
     "element, so GEOS aborts as soon as it assembles the first step. Run this "
     "deck with built-in GEOS, or switch to a finite-element deck."),
    ("failed to integrate the increment",
     "The behaviour could not integrate the load step. A plastic behaviour — "
     "the OGS Hoek–Brown is one — needs a confined initial state and small "
     "load increments: reduce the time step (forceDt in the deck's <Events>), "
     "give the deck an initial stress, or use the built-in elastic behaviour "
     "(leave the MFront fields blank)."),
    ("cannot load behaviour",
     "The deck names a behaviour the chosen library does not provide. Pick the "
     "library and its behaviour together in Quick process (the form fills the "
     "name in from the library), or compile the behaviour on the Materials "
     "page."),
    ("constitutive model was not dispatched",
     "This GEOS image predates the external-model fixes. Rebuild "
     "dfn-geos-mat:1.0 (setup_materials_windows.ps1 -WithGeosMat)."),
    ("Unknown state variable: ElasticStrain",
     "This GEOS image predates the ElasticStrain fix. Rebuild "
     "dfn-geos-mat:1.0."),
    ('tag "PorousMarmot" is invalid',
     "This GEOS image predates the poromechanics support. Rebuild "
     "dfn-geos-mat:1.0."),
    ("Nonconverged solutions not allowed",
     "The nonlinear solver did not converge. With a plastic behaviour, reduce "
     "the load step (forceDt) or loosen the tolerance; with an elastic one, "
     "check the boundary conditions of the deck."),
    ("no intersecting fractures",
     "The fracture network generated no intersections, so dfnGen stopped. "
     "For an uploaded mesh, make the fracture sizes suit the mesh extent "
     "(Quick process scales the default network automatically) — or increase "
     "the fracture count / sizes or shrink the domain on the Edit DFN page."),
)


def _log_hint(log_text: str) -> str:
    """A plain-language hint for a failed run, or ``""``."""
    for needle, hint in _LOG_HINTS:
        if needle in log_text:
            return hint
    return ""

# Default location of the GEOS binary inside the geos docker image (the image
# used by this project installs the build tree at /opt/geos).
GEOS_IN_CONTAINER = "/opt/geos/bin/geosx"

# External files a deck points at: mesh files (<VTKMesh file="..."/>) and the
# data tables used by constitutive models (tableFiles="{ a.txt, b.txt }").
_FILE_ATTR_RE = re.compile(
    r"\b(file|files|tableFiles|rockTableFiles|fluidTableFiles|voxelFile|"
    r"coordinateFiles|particleFile|OBLOperatorsTableFile)\s*=\s*\"([^\"]*)\"",
    re.I)
_INCLUDE_RE = re.compile(r"<File\b[^>]*\bname=\"([^\"]+)\"")


class JobRunner:
    def __init__(self, config: Config, db: Database, cases_root: Path):
        self.config = config
        self.db = db
        self.cases_root = Path(cases_root)
        self._threads: dict[int, threading.Thread] = {}
        self._procs: dict[int, subprocess.Popen] = {}
        self._lock = threading.Lock()
        self._recover()

    # ------------------------------------------------------------- recovery --
    def _recover(self) -> None:
        """Mark jobs that were running when the panel stopped as failed."""
        for row in self.db.running_jobs():
            self.db.update_job(row["id"], status="failed",
                               ended_at=time.time(), returncode=-1,
                               details={"error": "panel restarted during job"})

    # --------------------------------------------------------------- control --
    def submit(self, case_id: int, stage: str, details: dict | None = None,
               chain: list[str] | None = None) -> int:
        backend = ""
        if stage == STAGE_DFN_MESH:
            backend, _img = self.config.resolve_backend("dfnworks")
        elif stage == STAGE_GEOS_RUN:
            backend, _img = self.config.resolve_backend("geos")
            case = self.db.get_case(case_id)
            params = (case or {}).get("params") or {}
            if (CONST.needs_rewrite(params.get("constitutive"))
                    or _regions_external(params)) and self.config.geos_mat_ready():
                backend = "docker"       # the external models live in that image
        else:
            backend = "native"  # conversion runs natively (numpy only)
        details = dict(details or {})
        if chain:
            details["chain"] = list(chain)
        job_id = self.db.create_job(case_id, stage, backend=backend,
                                    details=details)
        t = threading.Thread(target=self._run, args=(job_id,), daemon=True)
        self._threads[job_id] = t
        t.start()
        return job_id

    def cancel(self, job_id: int) -> bool:
        with self._lock:
            proc = self._procs.get(job_id)
        if proc and proc.poll() is None:
            proc.terminate()
            return True
        return False

    # ----------------------------------------------------------------- runs --
    def _run(self, job_id: int) -> None:
        job = self.db.get_job(job_id)
        case = self.db.get_case(job["case_id"])
        case_dir = self.cases_root / case["name"]
        log_path = case_dir / "logs" / f"job_{job_id}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.db.update_job(job_id, status="running", started_at=time.time(),
                           log_path=str(log_path))

        label = model_label(case.get("params") or {})
        try:
            self._ensure_matrix_extent(case, case_dir, log_path)
            builder = STAGES[job["stage"]]
            argv, env, cwd, use_shell = builder(self.config, case, case_dir)
            backend = job["backend"]

            creationflags = 0
            if os.name == "nt":  # Windows: detach console windows
                creationflags = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]

            # a stage may produce several commands (e.g. conformal + EDFM decks)
            commands = argv if argv and isinstance(argv[0], (list, tuple)) \
                else [argv]
            rc = 0
            with open(log_path, "a", encoding="utf-8") as logf:
                for cmd in commands:
                    if backend == "docker":
                        cmd, env = self._dockerize(list(cmd), env, case_dir,
                                                   job["stage"], case)
                    logf.write(f"$ {' '.join(cmd)}\n"
                               f"  (backend={backend}, cwd={cwd})\n\n")
                    logf.flush()
                    proc = subprocess.Popen(
                        cmd, cwd=str(cwd), env=env, stdout=logf,
                        stderr=subprocess.STDOUT,
                        shell=False, creationflags=creationflags)
                    with self._lock:
                        self._procs[job_id] = proc
                    rc = proc.wait()
                    if rc != 0:
                        break

            if backend == "docker" and job["stage"] != STAGE_GEOS_RUN:
                self._chown_case(case_dir)

            details = collect_artifacts(job["stage"], case_dir, self.config, rc)
            details["model"] = label
            if job["stage"] == STAGE_GEOS_RUN and commands:
                details["deck"] = _deck_from_cmd(list(commands[-1]))
            if rc != 0:
                # explain the failures that the solver output does not
                try:
                    tail = log_path.read_text(errors="replace")[-40000:]
                except OSError:
                    tail = ""
                hint = _log_hint(tail)
                if hint:
                    details["hint"] = hint
            if rc == 0:
                self._register_artifacts(job["case_id"], job["stage"],
                                         case_dir, details)
            chain = list(job.get("details", {}).get("chain") or [])
            if rc == 0 and chain:
                details["chained_next"] = chain
            self.db.update_job(
                job_id, status="done" if rc == 0 else "failed",
                ended_at=time.time(), returncode=rc, details=details)
            if rc == 0 and chain:
                self.submit(job["case_id"], chain[0],
                            details={"chained_from": job_id},
                            chain=chain[1:])
        except StageBlocked as blocked:
            with open(log_path, "a", encoding="utf-8") as logf:
                logf.write(f"\nBLOCKED ({blocked.status}): {blocked}\n")
            self.db.update_job(job_id, status=blocked.status,
                               ended_at=time.time(),
                               details={"blocked": blocked.status,
                                        "message": str(blocked),
                                        "model": label})
        except Exception as exc:  # pragma: no cover - defensive
            with open(log_path, "a", encoding="utf-8") as logf:
                logf.write(f"\nPANEL ERROR: {type(exc).__name__}: {exc}\n")
            self.db.update_job(job_id, status="failed", ended_at=time.time(),
                               returncode=-1,
                               details={"error": f"{type(exc).__name__}: {exc}"})
        finally:
            with self._lock:
                self._procs.pop(job_id, None)

    def _register_artifacts(self, case_id: int, stage: str, case_dir: Path,
                            details: dict) -> None:
        """Expose the files a successful stage produced on the case page."""
        paths: list[str] = []
        if stage == STAGE_CONVERT:
            for sub, names in details.items():
                if isinstance(names, list):
                    paths.extend(f"{sub}/{n}" for n in names)
        elif stage == STAGE_GEOS_RUN:
            paths.extend(details.get("plots") or [])
        else:
            paths.extend(k for k, v in details.items() if isinstance(v, int))
        for rel in paths:
            p = case_dir / rel
            if p.is_file():
                self.db.add_artifact(case_id, stage, rel, p.stat().st_size)

    def _chown_case(self, case_dir: Path) -> None:
        """Restore host-user ownership of files written by a root container."""
        uid = getattr(os, "getuid", None)
        if uid is None or uid == 0:
            return
        image = self.config["dfnworks_docker_image"] or \
            "ees16/dfnworks:latest"
        try:
            proc = subprocess.run(
                ["docker", "run", "--rm", "--entrypoint", "chown",
                 "-v", f"{case_dir}:/w", image,
                 "-R", f"{uid}:{os.getgid()}", "/w"],
                capture_output=True, timeout=900)
            if proc.returncode != 0:
                err = proc.stderr
                err = (err.decode("utf-8", "replace")
                       if isinstance(err, bytes) else (err or ""))
                # a container without CAP_CHOWN can never succeed, so reporting
                # the failure on every stage is noise rather than information
                if "permission denied" not in err.lower():
                    print(f"warning: could not restore ownership of "
                          f"{case_dir} (chown rc={proc.returncode})", flush=True)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"warning: chown step failed: {exc}", flush=True)

    def _ensure_matrix_extent(self, case: dict, case_dir: Path,
                              log_path: Path) -> None:
        """Measure the uploaded mesh's extent before a stage that needs it.

        A case that runs on an uploaded mesh needs that mesh's bounding box:
        stage 1 generates the DFN inside it, stage 2 places the fractures and
        the source/sink slabs.  Asking for a button press per case is too much,
        so the first stage that runs measures it once and caches it beside the
        case (``matrix_box.json``).
        """
        from .ingest import (matrix_box_of, matrix_mesh_choice,
                             write_matrix_box)
        params = case.get("params") or {}
        chosen = matrix_mesh_choice(params, case_dir)
        if not chosen or len(matrix_box_of(params, case_dir)) == 6:
            return
        note = (f"\n# {chosen} is the matrix, so its extent is needed; the "
                "panel cannot read every VTK layout itself, so GEOS reads the "
                "file and the panel measures the ASCII copy it writes\n")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(note)
            fh.flush()
            box = self.measure_matrix_extent(case_dir, chosen, fh)
        if box:
            write_matrix_box(case_dir, box)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"# mesh extent measured: {box}\n")

    def measure_matrix_extent(self, case_dir: Path, mesh_rel: str,
                              stream=None) -> list[float] | None:
        """The uploaded mesh's bounding box, measured without asking the user."""
        from conversion.mesh_extent import (bounds_from_probe_output,
                                            box_of_mesh, write_probe_deck)
        import shutil as _shutil
        src = Path(case_dir) / mesh_rel
        if not src.is_file():
            return None
        box = box_of_mesh(src)                     # readable here? done
        if box:
            return box
        if src.suffix.lower() == ".inp":
            # GEOS cannot read AVS/UCD .inp at all, so the VTK probe cannot
            # help here: report why the panel could not parse it instead.
            if stream is not None:
                stream.write(
                    f"# could not measure {src.name}: no coordinates/cells could "
                    "be read from this AVS/UCD .inp mesh (check its header and "
                    "node/element lines).\n")
            return None
        probe = Path(case_dir) / "mesh_probe"
        probe.mkdir(parents=True, exist_ok=True)
        staged = probe / src.name
        if src.resolve() != staged.resolve():
            _shutil.copy2(src, staged)
        write_probe_deck(probe, staged.name)
        probe_case = {"params": {"deck": "mesh_probe/mesh_probe.xml"}}
        try:
            cmd, env, _cwd, _shell = stage_geos_run(self.config, probe_case,
                                                    Path(case_dir))
        except Exception as exc:                  # noqa: BLE001 - reported
            if stream is not None:
                stream.write(f"# probe could not start: {exc}\n")
            return None
        backend, _image = self.config.resolve_backend("geos")
        if backend == "docker" or not Path(str(cmd[0])).exists():
            cmd, env = self._dockerize(list(cmd), env, Path(case_dir),
                                       STAGE_GEOS_RUN, probe_case)
        target = stream
        close = False
        if target is None:
            target = open(Path(case_dir) / "logs" / "mesh_extent.log",
                          "a", encoding="utf-8")
            close = True
        try:
            target.write(f"$ {' '.join(cmd)}\n")
            target.flush()
            subprocess.run(cmd, cwd=str(case_dir), env=env, stdout=target,
                           stderr=subprocess.STDOUT, timeout=3600)
        except (OSError, subprocess.SubprocessError) as exc:
            target.write(f"\n{exc}\n")
        finally:
            if close:
                target.close()
        b = bounds_from_probe_output(probe)
        if not b:
            if stream is not None:
                text = ""
                for cand in sorted(probe.rglob("*"), key=lambda q: q.stat().st_mtime
                                   if q.is_file() else 0):
                    if cand.is_file() and cand.suffix in (".log", ".txt", ".vtu"):
                        text += cand.read_text(errors="replace")[-20000:]
                from conversion.mesh_extent import probe_failure
                stream.write(f"# could not measure the extent: "
                             f"{probe_failure(text)}\n")
                stream.flush()
            return None
        return [b["x"][0], b["x"][1], b["y"][0], b["y"][1],
                b["z"][0], b["z"][1]]

    def _dockerize(self, argv: list[str], env: dict, case_dir: Path,
                   stage: str, case: dict | None = None) -> tuple[list[str], dict]:
        """Wrap a native command into a docker run invocation."""
        if stage in (STAGE_DFN_MESH, STAGE_CONVERT):
            image = self.config["dfnworks_docker_image"]
        else:
            params = (case or {}).get("params") or {}
            if (CONST.needs_rewrite(params.get("constitutive"))
                    or _regions_external(params)):
                # Marmot/MFront only exist in the materials-enabled build
                image = self.config.geos_mat_image()
            else:
                # use the resolved image so a locally built dfn-geos image works
                # even when Settings leaves the image name blank
                _backend, image = self.config.resolve_backend("geos")
        workdir = "/app"
        inner = argv[:]
        # container python for dfnWorks stages: a host interpreter (e.g.
        # C:\...\python.exe on Windows) does not exist inside the Linux
        # container, so swap any python executable for the container's python3.
        # PureWindowsPath parses both separators, so this also recognises
        # POSIX paths and bare names regardless of the host OS.
        if stage in (STAGE_DFN_MESH, STAGE_CONVERT):
            stem = PureWindowsPath(str(inner[0])).stem
            if stem == "python" or stem.startswith("python3"):
                inner[0] = "python3"
        # translate absolute case paths to the mount point
        cased = str(case_dir)
        inner = [_container_path(a, cased) for a in inner]
        # the container carries its own dependencies; drop host PYTHONPATH
        env = {k: v for k, v in env.items()
               if k != "PYTHONPATH" and not k.startswith("LAGRIT")}
        argv = ["docker", "run", "--rm", "-v", f"{case_dir}:{workdir}",
                "-w", workdir]
        # The GEOS stage only reads the deck and writes plain files, so it can
        # run as the host user: outputs stay user-owned and need no chown.
        if stage == STAGE_GEOS_RUN and getattr(os, "getuid", lambda: 0)() != 0:
            argv += ["--user", f"{os.getuid()}:{os.getgid()}",
                     "-e", "HOME=/tmp"]
        argv += [image] + inner
        # NOTE: the container runs as root because pydfnworks writes an
        # .install_date marker into its site-packages at import time (which a
        # non-root user cannot do).  File ownership on the host is restored
        # after the run by _chown_case().
        return argv, env


# ------------------------------------------------------------------ stages --
def _container_path(arg: str, case_dir: str, workdir: str = "/app") -> str:
    """Map a host path under *case_dir* onto the container mount point.

    The translated path always uses POSIX separators: containers are Linux,
    and a Windows host would otherwise hand them ``/app\\name`` (a single
    name containing backslashes, which GEOS/pydfnworks cannot resolve).
    On Windows the case-dir prefix is matched case-insensitively, since
    drive-letter casing may differ between configuration and arguments.
    """
    hit = arg.startswith(case_dir) or (
        os.name == "nt" and arg.lower().startswith(case_dir.lower()))
    if not hit:
        return arg
    return workdir + arg[len(case_dir):].replace("\\", "/")


def _base_env(config: Config) -> dict:
    env = dict(os.environ)
    py_entries = config.pythonpath_entries()
    if py_entries:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(py_entries +
                                            ([existing] if existing else []))
    # pydfnworks reads ~/.dfnworksrc; expose the tool paths for driver scripts
    if config["lagrit_exe"]:
        env["LAGRIT_EXE"] = config["lagrit_exe"]
    if config["dfnworks_path"]:
        env["dfnWorks_PATH"] = config["dfnworks_path"]
    return env


def stage_dfn_mesh(config: Config, case: dict, case_dir: Path):
    """Generate the dfnWorks driver from case params and run it."""
    from .pipeline import write_driver_script
    params = case.get("params") or {}
    # route B: when the case runs on an uploaded mesh - chosen explicitly, or
    # automatically because exactly one mesh was uploaded - generate the DFN
    # inside that mesh's extent and *stop* (no LaGriT meshing); stage 2 embeds
    # the same network in the mesh.
    from .ingest import matrix_mesh_choice            # noqa: PLC0415
    chosen = matrix_mesh_choice(params, case_dir)
    from .ingest import matrix_box_of                  # noqa: PLC0415
    box = matrix_box_of(params, case_dir)
    if chosen and len(box) != 6:
        # without the extent the DFN would be generated in the case's own
        # (small) domain while the mesh is kilometre-scale - dfnGen would spin
        # forever trying to place model-sized fractures in it
        raise StageBlocked(
            BLOCKED_CONFIG,
            f"this case runs on the uploaded mesh {chosen!r}, but its extent "
            "is not known yet. Open the case page and press "
            "'Read the extent' (the panel measures it - letting GEOS read the "
            "file when the panel cannot), then run the stages again.")
    if chosen and len(box) == 6:
        try:
            span = [abs(float(box[1]) - float(box[0])),
                    abs(float(box[3]) - float(box[2])),
                    abs(float(box[5]) - float(box[4]))]
            if all(s > 0 for s in span):
                params = dict(params, domain=span)
                # Route B only needs polys/: keep every accepted fracture even
                # when the network has isolated members (dfnGen otherwise
                # aborts on "no intersecting fractures").  An explicitly saved
                # setting still wins.
                if params.get("keep_isolated_fractures") is None:
                    params["keep_isolated_fractures"] = True
                # A quick-process mesh upload has no DFN parameters; the
                # 6 m-box defaults (2 m fractures) are invisible in a
                # kilometre-scale mesh, so scale them to the mesh extent.
                if not params.get("families") and not params.get("fractures"):
                    from .pipeline import DEFAULT_FAMILIES   # noqa: PLC0415
                    scale = min(span) / 6.0
                    params["families"] = [
                        dict(f, constant=float(f.get("constant", 2.0)) * scale)
                        for f in DEFAULT_FAMILIES]
        except (TypeError, ValueError):
            pass
    driver = write_driver_script(
        case_dir, case["name"], params,
        dfn_only=bool(matrix_mesh_choice(params, case_dir)))
    python = config["python_exe"] or sys.executable
    return [python, str(driver)], _base_env(config), case_dir, False


def _stage_matrix_mesh(src: Path, out_dir: Path) -> Path:
    """Put the uploaded matrix mesh next to the deck in a GEOS-readable form.

    VTK files are copied as-is.  An AVS/UCD ``.inp`` mesh (LaGriT's format,
    which GEOS' ``VTKMesh`` cannot read) is translated to ``.vtu``; otherwise
    the deck would point GEOS at a file it rejects, or the panel would fall
    back to its generated box (the "everything is a cube" failure).
    """
    src = Path(src)
    out_dir = Path(out_dir)
    if src.suffix.lower() == ".inp":
        from conversion.mesh_extent import ucd_to_vtu       # noqa: PLC0415
        staged = out_dir / (src.stem + ".vtu")
        try:
            ucd_to_vtu(src, staged)
        except ValueError as exc:
            raise StageBlocked(
                BLOCKED_CONFIG,
                f"The uploaded mesh {src.name!r} cannot be used as the rock "
                f"matrix: {exc} Upload a volumetric mesh (tetrahedra/hexahedra "
                "in .vtu/.vtk or a volumetric .inp), or pick the generated box "
                "in the Matrix mesh card on the case page.") from exc
        return staged
    staged = out_dir / src.name
    if src.resolve() != staged.resolve():
        shutil.copy2(src, staged)
    return staged


def stage_convert(config: Config, case: dict, case_dir: Path):
    """Convert dfnWorks outputs into a GEOS case (VTM + XML decks).

    Searches the whole case directory for the dfnWorks outputs, so it works
    both for panel-generated cases and for uploaded/extracted archives.
    Produces the conformal case when a DFM mesh is present, and the EDFM deck
    whenever a DFN job directory (params.txt / polys / full_mesh.inp) exists.
    """
    from .ingest import resolve_dfn_outputs
    conv_dir = Path(__file__).resolve().parent.parent / "conversion"
    python = sys.executable
    params = case.get("params") or {}
    dfm_dir, job_dir = resolve_dfn_outputs(case_dir)

    commands = []
    if dfm_dir is not None:
        commands.append([python, str(conv_dir / "dfn_to_geos.py"),
                         "--dfm-dir", str(dfm_dir),
                         "--out", str(case_dir / "geos_case")])
    if job_dir is not None:
        edfm_out = case_dir / "geos_case_edfm"
        edfm_cmd = [python, str(conv_dir / "poly_to_geos_edfm.py"),
                    "--job-dir", str(job_dir), "--out", str(edfm_out)]
        # route B: run on the mesh the user uploaded instead of a generated box
        matrix = str(params.get("matrix_mesh") or "").strip()
        from .ingest import matrix_box_of               # noqa: PLC0415
        box = matrix_box_of(params, case_dir)
        from .ingest import GENERATED_BOX, matrix_mesh_choice  # noqa: PLC0415
        if matrix == GENERATED_BOX:
            matrix = ""                     # the user chose the generated box
        elif not matrix:
            # one uploaded mesh is unambiguous: use it rather than quietly
            # solving the generated box (the result would be a cube)
            matrix = matrix_mesh_choice(params, case_dir)
        if matrix:
            src = case_dir / matrix
            if not src.is_file():
                raise StageBlocked(
                    BLOCKED_FILES,
                    f"The matrix mesh {matrix!r} is not in this case. Upload it "
                    "to the case again, or choose another mesh in the Matrix "
                    "mesh card on the case page.")
            if len(box) != 6:
                raise StageBlocked(
                    BLOCKED_CONFIG,
                    "this case runs on an uploaded mesh, so it also needs the "
                    "mesh's extent (matrix_box = xmin, xmax, ymin, ymax, zmin, "
                    "zmax).  Open the case page, choose the mesh under "
                    "'Matrix mesh' and press 'Read the extent' - the panel "
                    "measures it for you (GEOS reads it when the panel cannot).")
            edfm_out.mkdir(parents=True, exist_ok=True)
            staged = _stage_matrix_mesh(src, edfm_out)
            edfm_cmd += ["--matrix-mesh", str(staged),
                         "--matrix-bounds", *[repr(v) for v in box]]
        commands.append(edfm_cmd)
    if not commands:
        raise RuntimeError(
            "no dfnWorks outputs found in the case (expected full_mesh.inp / "
            "params.txt / polys/ and optional dfm_mesh/dfm_tet_mesh.inp)")
    return commands, _base_env(config), case_dir, False


def _resolve_deck(case: dict, case_dir: Path) -> Path | None:
    """The deck this case should run: uploaded one first, then generated."""
    params = case.get("params") or {}
    fragments = included_deck_names(case_dir)

    def runnable(p: Path) -> bool:
        return (p.exists() and is_runnable_deck(p)
                and p.resolve() not in fragments)

    deck = str(params.get("deck") or "").strip()
    if deck:
        p = case_dir / deck
        if runnable(p):
            return p
    candidates = [case_dir / "geos_case_edfm" / "geos_dfn_edfm.xml",
                  case_dir / "geos_case" / "geos_dfn_fractures.xml"]
    # EDFM first: it is the path proven end-to-end (the conformal deck needs a
    # fracture-split matrix, see report §6.3).  Anything the user uploaded is
    # considered after the generated decks, shallow files first, and XML
    # fragments (`*_base.xml`, or any deck another deck <Included>) are
    # skipped — running a fragment fails with "No MeshBodies found".
    candidates += sorted(case_dir.rglob("geos_dfn_*.xml"))
    candidates += sorted(
        (p for p in case_dir.rglob("*.xml") if is_runnable_deck(p)),
        key=lambda p: (len(p.relative_to(case_dir).parts), str(p)))
    return next((p for p in candidates if runnable(p)), None)


def _split_refs(value: str) -> list[str]:
    """Split ``"a.txt"`` or ``"{ a.txt, b.txt }"`` into plain file names."""
    value = value.strip().strip("{}").strip()
    return [v.strip().strip("'\"") for v in re.split(r"[,\s]+", value)
            if v.strip()]


def _missing_input_files(xml: Path, case_dir: Path) -> list[str]:
    """Files a deck points at that are not in the case (relative to it).

    Follows the ``<Included>`` chain: a fragment's ``coordinateFiles`` /
    ``voxelFile`` / ``tableFiles`` / mesh ``file`` count just as much as the top
    deck's.  Scanning only the top file would let a missing table slip through
    and surface later as a GEOS crash ("Could not resolve absolute path ..."),
    which is exactly the confusing failure this check exists to prevent.
    """
    xml = Path(xml)
    missing: list[str] = []
    seen: set[Path] = set()

    def scan(path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            return
        if resolved in seen or not path.is_file():
            return
        seen.add(resolved)
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            return
        refs: list[str] = []
        for _attr, value in _FILE_ATTR_RE.findall(text):
            refs.extend(_split_refs(value))
        includes = [r.strip() for r in _INCLUDE_RE.findall(text)]
        refs.extend(includes)
        for ref in refs:
            if not ref or ref.startswith(("/", "\\")) or "://" in ref:
                continue          # absolute container path or remote URL
            if (path.parent / ref).is_file() or (case_dir / ref).is_file():
                continue
            missing.append(ref)
        for ref in includes:      # follow the chain (relative to this file)
            if ref.lower().endswith(".xml"):
                scan(path.parent / ref)

    scan(xml)
    return sorted(set(missing))


def _mfront_library(params: dict, case_dir: Path, docker: bool,
                    as_name: str = "") -> str:
    """Make the compiled behaviour available and return the deck's path to it.

    MGIS ``dlopen()``s ``library`` relative to the process working directory:
    the case root inside the container (``/app``), the deck's folder for a
    native run.  The ``.so`` is copied into the case root and referenced with a
    ``./`` prefix for docker (CWD = case root) or an absolute host path for a
    native run, which is independent of the working directory.

    ``as_name`` renames the copy (MFront's default output is the generic
    ``libBehaviour.so``; ``lib<Behaviour>.so`` reads better in the case).
    """
    raw = (params.get("mfront_library") or "").strip()
    if not raw:
        return ""
    src = Path(raw)
    if not src.is_file():
        return raw                  # e.g. a path baked into the image
    dest = Path(case_dir) / (as_name or src.name)
    try:
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
    except OSError:
        return raw
    return f"./{dest.name}" if docker else str(dest)


def _behaviour_property_gap(config, behaviour: str, given: str) -> list[str]:
    """Required properties *behaviour* declares that the deck does not set.

    The behaviour describes itself (``@MaterialProperty`` in its source), so a
    missing property is known *before* the run instead of surfacing as MFront's
    "failed to integrate the increment".  ``YoungModulus``/``PoissonRatio`` are
    excluded: ``_mfront_properties`` maps them from the deck automatically.
    """
    if not behaviour:
        return []
    try:
        from . import materials as MAT
        spec = MAT.behaviour_required_properties(
            behaviour, Path(config.home or "."))
    except Exception:  # noqa: BLE001 - never let the check break a valid run
        return []
    if not spec:
        return []
    have = {e.split(":", 1)[0].strip()
            for e in (given or "").split(";") if e.strip()}
    return [name for name, _kind in spec
            if name not in have and name not in ("YoungModulus", "PoissonRatio")]


def _behaviour_from_library(library: str) -> str:
    """The behaviour a ``lib<Behaviour>.so`` most likely implements.

    MFront's own default output name is the generic ``libBehaviour.so``, which
    says nothing, so that case returns "" (the caller then asks for the name).
    """
    if not library:
        return ""
    stem = Path(library).stem
    name = stem[3:] if stem.lower().startswith("lib") else stem
    if name.lower() in ("behaviour", "behavior", ""):
        return ""
    return name


def _behaviour_property_preset(behaviour: str) -> str:
    """A default property string for a behaviour the panel knows a preset for.

    Hoek–Brown C2 ships in the solver image but is not in the built-in catalog:
    beyond ``@RequireStiffnessTensor`` (E;nu) it declares its own
    ``@MaterialProperty`` set, and MFront refuses to create the material without
    it.  The OGS reference values are the only sane default, so they are filled
    (and flagged) when the user gives no properties.  ``YoungModulus`` /
    ``PoissonRatio`` are excluded so the *deck's* stiffness is used.
    """
    from . import materials as MAT
    hb = getattr(MAT, "HOEK_BROWN", None) or {}
    if behaviour and behaviour == hb.get("behaviour"):
        return MAT.hoek_brown_properties_string(exclude_elastic=True)
    return ""


def _mfront_inputs(config: Config, params: dict, case_dir: Path, docker: bool,
                   notes: list[str]) -> tuple[str, str]:
    """``(library, behaviour)`` for the MFront backend.

    What the case specifies wins.  A library on its own is enough when its name
    says which behaviour it holds (``libHoekBrownC2.so``); otherwise the
    built-in behaviour catalog is used — compiled on demand and cached — so
    uploading a deck and picking MFront needs no manual compile step.  Returns
    ``("", "")`` when nothing usable is available; the caller reports that.
    """
    library = _mfront_library(params, case_dir, docker)
    behaviour = (params.get("mfront_behaviour") or "").strip()
    if library:
        if behaviour:
            return library, behaviour
        inferred = _behaviour_from_library(
            params.get("mfront_library") or library)
        if inferred:
            notes.append(f"behaviour name not given: using '{inferred}' from "
                         f"the library name")
            return library, inferred
        return library, ""      # caller reports the missing name

    from . import mfront_catalog as CAT
    name = behaviour or CAT.DEFAULT
    entry = CAT.get(name)
    if entry is None:
        notes.append(f"unknown built-in behaviour '{name}'")
        return "", ""
    result = CAT.ensure_compiled(config, name)
    if not result["ok"]:
        notes.append(f"could not prepare the built-in behaviour "
                     f"'{entry.name}': {result['log'][-400:]}")
        return "", ""
    notes.append(f"built-in behaviour {entry.name}: "
                 f"{'reused' if result['cached'] else 'compiled'}"
                 + (f" ({result['backend']})" if result.get("backend") else ""))
    return (_mfront_library({"mfront_library": result["library"]}, case_dir,
                            docker, as_name=f"lib{entry.name}.so"),
            entry.name)


def _clean_marmot_properties(raw: str) -> str:
    """Normalise a Marmot property string, blocking junk before GEOS sees it.

    Marmot attributes must be a clean ``;``-separated list of numbers — GEOS
    rejects strings with whitespace, commas, ``{`` or ``}``
    (``xmlWrapper::validateString``).  The model docs print the values as
    ``E;nu;…  _(defaults: yieldStress=…)__`` and that annotation is a common
    copy-paste accident: strip it (anything from the first ``(`` on, plus
    markdown ``_``) here, then fail with a plain-language reason when a token
    still is not a number.
    """
    text = re.sub(r"\s*\(.*", "", raw).replace("_", "").strip()
    if not text:
        return ""
    tokens = [t.strip() for t in text.split(";") if t.strip()]
    bad = [t for t in tokens
           if not re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?", t)]
    if bad:
        raise StageBlocked(
            BLOCKED_CONFIG,
            f"Marmot properties are not a ';'-separated list of numbers "
            f"(offending: {', '.join(repr(b) for b in bad[:3])}). Copy only "
            "the values from the docs — drop the ' (defaults: …)' note, "
            "e.g. '25000000000;0.25;25000000;0.0;0.0;1.0e-3;2700'.")
    return ";".join(tokens)


def _prepare_external_deck(config: Config, params: dict, case_dir: Path,
                           xml: Path, backend_name: str, *,
                           docker: bool) -> Path:
    """Rewrite the deck for *backend_name* and return the deck to run."""
    opts: dict = {}
    missing_inputs = ""
    notes: list[str] = []
    if backend_name == CONST.MARMOT:
        opts["marmot_model"] = params.get("marmot_model") or "LinearElastic"
        opts["marmot_properties"] = _clean_marmot_properties(
            params.get("marmot_properties") or "")
    else:
        # A deck that already declares <MFront> needs no behaviour: check that
        # first so nothing is compiled (and cached) needlessly.
        if CONST.declares_model(case_dir, xml, backend_name):
            notes.append("the deck already declares <MFront>: nothing to prepare")
        else:
            library, behaviour = _mfront_inputs(config, params, case_dir,
                                                docker, notes)
            mfront_props = (params.get("mfront_properties") or "").strip()
            if not mfront_props:
                preset = _behaviour_property_preset(behaviour)
                if preset:
                    mfront_props = preset
                    notes.append(f"filled the {behaviour} property preset")
            gap = _behaviour_property_gap(config, behaviour, mfront_props)
            if gap:
                raise StageBlocked(
                    BLOCKED_CONFIG,
                    f"MFront behaviour '{behaviour}' is missing required "
                    "material properties: " + ", ".join(gap) + ". The "
                    "behaviour declares them itself; add them to "
                    "'Material properties' on the case form (or the Materials "
                    "page).")
            opts.update(mfront_library=library, mfront_behaviour=behaviour,
                        mfront_properties=mfront_props)
            # not fatal on its own: the check below only fires when a rewrite
            # was actually required
            if not (library and behaviour):
                if library and not behaviour:
                    missing_inputs = (
                        "This case picked an MFront library but no behaviour "
                        "name. Set 'Behaviour name' to the behaviour that "
                        "library implements (e.g. HoekBrownC2), or leave both "
                        "blank to use the panel's built-in linear-elastic "
                        "behaviour.")
                else:
                    detail = notes[-1] if notes else (
                        "no library or behaviour was given and the built-in "
                        "one could not be prepared")
                    missing_inputs = (
                        f"MFront is not ready for this case: {detail}. Compile "
                        "a behaviour on the Materials page, or make sure the "
                        "materials toolchain is available (the dfn-materials "
                        "image, or a native MFront install). See "
                        "logs/constitutive.log.")

    result = WCONV.convert_case(case_dir, xml, backend_name,
                                wire_output=not _NO_FIX,
                                fix_global_ids=not _NO_FIX, **opts)
    logs = Path(case_dir) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / "constitutive.log", "a", encoding="utf-8") as fh:
        fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {backend_name} "
                 f"from {xml.relative_to(case_dir)} -> "
                 f"{result.deck.relative_to(case_dir)}\n")
        for line in notes + result.report:
            fh.write(f"  {line}\n")
    if not result.changed:
        if result.already:
            # The deck already declares <Marmot>/<MFront>: nothing to rewrite,
            # run it as uploaded (the report says which file already had it).
            return result.deck
        if missing_inputs:
            raise StageBlocked(BLOCKED_CONFIG, missing_inputs)
        if result.needs_inputs:
            raise StageBlocked(
                BLOCKED_CONFIG,
                f"{backend_name} is not ready for this case: "
                + "; ".join(result.needs_inputs)
                + ". Give the model its full property list (the panel maps "
                "only a deck's E;nu onto a linear-elastic Marmot model), or "
                "compile a behaviour on the Materials page. See "
                "logs/constitutive.log.")
        if result.skipped:
            # the deck has solids, but not ones this backend can stand in for
            models = "; ".join(f"{name} (<{tag}>)" for name, tag in result.skipped)
            raise StageBlocked(
                BLOCKED_UNSUPPORTED,
                f"Not supported: the {backend_name} backend can only replace "
                f"elastic solids (and their porous wrappers), but this deck's "
                f"solid model is {models}. Choose 'Built-in GEOS', or upload a "
                "deck whose solid is elastic (e.g. ElasticIsotropic, or "
                "PorousElasticIsotropic in a poromechanics deck).")
        reason = "; ".join(result.report) or "no reason recorded"
        raise StageBlocked(
            BLOCKED_UNSUPPORTED,
            f"The {backend_name} backend was selected, but the deck "
            f"'{xml.relative_to(case_dir)}' has no solid model to replace "
            f"({reason}). See logs/constitutive.log.")
    return result.deck


def _regions_external(params: dict) -> bool:
    """True when any per-region assignment selects an external backend."""
    regions = params.get("regions") or {}
    return any((spec.get("backend") or "").lower() in (CONST.MARMOT, CONST.MFRONT)
               for spec in regions.values())


def _assigned_models(params: dict) -> set[tuple[str, str]]:
    """``(family, model)`` for every external per-region assignment.

    The Marmot model matters: an elastic one is fine on an elastic-coupling
    solver, a plastic one is not.
    """
    regions = params.get("regions") or {}
    out: set[tuple[str, str]] = set()
    for spec in regions.values():
        backend = (spec.get("backend") or "").lower()
        if backend == CONST.MARMOT:
            out.add(("marmot", spec.get("model") or "LinearElastic"))
        elif backend == CONST.MFRONT:
            out.add(("mfront", spec.get("mfront_behaviour") or ""))
    return out


def model_label(params: dict) -> str:
    """A short, human label for the constitutive setup a run will use.

    ``Built-in GEOS`` · ``Marmot · LinearElastic`` ·
    ``MFront · IsotropicLinearElasticity`` · ``Mixed (marmot + mfront)``.
    """
    regions = params.get("regions") or {}
    external = [(name, (spec.get("backend") or "").lower())
                for name, spec in regions.items()
                if (spec.get("backend") or "").lower() in (CONST.MARMOT,
                                                           CONST.MFRONT)]
    if external:
        kinds = sorted({k for _n, k in external})
        return f"Mixed ({' + '.join(kinds)})"
    backend = (params.get("constitutive") or CONST.BUILTIN).strip().lower()
    if backend == CONST.MARMOT:
        return "Marmot · " + (params.get("marmot_model") or "LinearElastic")
    if backend == CONST.MFRONT:
        behaviour = (params.get("mfront_behaviour") or "").strip() or \
            "built-in linear-elastic"
        return "MFront · " + behaviour
    return "Built-in GEOS"


def _deck_from_cmd(argv: list[str]) -> str:
    """The ``-i <deck>`` argument of a GEOS command, as a bare file name."""
    for i, a in enumerate(argv):
        if a == "-i" and i + 1 < len(argv):
            return Path(argv[i + 1]).name
    return Path(argv[-1]).name if argv else ""


def _write_regions_report(case_dir: Path, deck: Path, backend_name: str,
                          notes: list[str], report: list[str]) -> None:
    """Write the rewrite log and the per-region review for the deck to run."""
    logs = Path(case_dir) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / "constitutive.log", "a", encoding="utf-8") as fh:
        fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] per-region "
                 f"({backend_name}) -> {deck.name}\n")
        for line in notes + report:
            fh.write(f"  {line}\n")
    try:
        model = RG.analyze_deck(deck)
    except Exception:  # noqa: BLE001 - the report must never break a run
        return
    (logs / "constitutive_review.md").write_text(RG.review_markdown(model),
                                                 encoding="utf-8")


def _prepare_regions_deck(config: Config, params: dict, case_dir: Path,
                          xml: Path, *, docker: bool) -> Path:
    """Rewrite the deck with the case's per-region assignments.

    Each solid is rewritten to the backend its assignment names, so one deck can
    mix built-in, Marmot and MFront models.  Every MFront assignment's behaviour
    library is staged next to the deck (a case may use several); an assignment
    with no library falls back to the panel's built-in behaviour catalog.
    """
    assignments = {name: dict(spec)
                   for name, spec in (params.get("regions") or {}).items()}
    notes: list[str] = []
    for name, spec in assignments.items():
        if (spec.get("backend") or "").lower() != CONST.MFRONT:
            continue
        raw = (spec.get("library") or "").strip()
        if raw:
            spec["library"] = _mfront_library(
                {"mfront_library": raw}, case_dir, docker,
                as_name=Path(raw).name)
            # A library alone is enough when its name says which behaviour it
            # holds (libHoekBrownC2.so -> HoekBrownC2), exactly as the
            # whole-deck MFront path does.  The generic libBehaviour.so says
            # nothing, so the name is still required for it.
            if not (spec.get("behaviour") or "").strip():
                inferred = _behaviour_from_library(raw)
                if inferred:
                    spec["behaviour"] = inferred
                    notes.append(f"{name}: behaviour '{inferred}' inferred "
                                 f"from {Path(raw).name}")
        else:
            # no library given: prepare the built-in behaviour (compiled on demand)
            library, behaviour = _mfront_inputs(
                config, {"mfront_behaviour": spec.get("behaviour"),
                         "mfront_properties": spec.get("properties")},
                case_dir, docker, notes)
            if library and behaviour:
                spec["library"] = library
                spec["behaviour"] = behaviour
        # a behaviour the panel knows a preset for (Hoek–Brown C2) needs its own
        # properties, not just E;nu -- fill them when the user gave none
        if not (spec.get("properties") or "").strip():
            preset = _behaviour_property_preset(spec.get("behaviour") or "")
            if preset:
                spec["properties"] = preset
                notes.append(f"{name}: filled the {spec['behaviour']} "
                             "property preset")
        gap = _behaviour_property_gap(config, spec.get("behaviour") or "",
                                      spec.get("properties") or "")
        if gap:
            raise StageBlocked(
                BLOCKED_CONFIG,
                f"{name} (MFront {spec.get('behaviour')}) is missing required "
                "material properties: " + ", ".join(gap) + ". The behaviour "
                "declares them itself; add them to the Properties field in the "
                "'Assign constitutive model per region' table.")
        continue

    result = WCONV.convert_case(case_dir, xml, CONST.BUILTIN,
                                assignments=assignments,
                                wire_output=not _NO_FIX,
                                fix_global_ids=not _NO_FIX)
    _write_regions_report(case_dir, result.deck, "per-region", notes,
                          result.report)
    if not result.changed:
        if result.needs_inputs:
            raise StageBlocked(
                BLOCKED_CONFIG,
                "The per-region constitutive setup is not ready: "
                + "; ".join(result.needs_inputs)
                + ". Fill in the missing library/behaviour/properties in the "
                "'Assign constitutive model per region' table on the case page "
                "(or compile a behaviour on the Materials page). See "
                "logs/constitutive.log.")
        if result.skipped:
            models = "; ".join(f"{name} (<{tag}>)" for name, tag in result.skipped)
            raise StageBlocked(
                BLOCKED_UNSUPPORTED,
                f"Not supported: the external backends can only replace elastic "
                f"solids (and their porous wrappers), but these solids are "
                f"{models}. Assign them 'built-in GEOS' instead.")
        # nothing changed: every solid already runs on its assigned backend
        return result.deck
    if result.needs_inputs:
        raise StageBlocked(
            BLOCKED_CONFIG,
            "The per-region constitutive setup is not ready: "
            + "; ".join(result.needs_inputs) + ". See logs/constitutive.log.")
    return result.deck


def _write_launch_script(case_dir: Path, xml: Path, geos: str,
                         image: str, backend: str) -> None:
    """Write ``run_geos.sh`` next to the deck so the run is reproducible.

    A user can re-run the exact command (native or docker) and open the outputs
    in ParaView; the script also prints the expected ``.pvd`` time series.
    """
    case_dir = Path(case_dir)
    rel = xml.relative_to(case_dir).as_posix() if xml.parent.is_relative_to(
        case_dir) else xml.name
    if backend == "docker":
        cmd = (f'docker run --rm -v "$(cd "$(dirname "$0")" && pwd):/app" '
               f'-w /app --user "$(id -u):$(id -g)" -e HOME=/tmp {image} '
               f'{geos} -i /app/{rel}')
    else:
        cmd = f'{geos} -i {rel}'
    (case_dir / "run_geos.sh").write_text(
        "#!/usr/bin/env bash\n"
        "# Re-run this case with GEOS (written by the dfn-GEOS Workbench).\n"
        "# ParaView: open the newest *.pvd in this folder.\n"
        "set -euo pipefail\n"
        'cd "$(dirname "$0")"\n'
        f"{cmd}\n"
        'echo "ParaView time series: $(ls -1 *.pvd 2>/dev/null | tail -1)"\n',
        encoding="utf-8")


def _guard_compat(xml: Path, family: str, model_id: str = "") -> None:
    """Reject an incompatible (deck × family × model) up front, with the reason.

    Uses the same compatibility engine the UI badges use, so the panel and the
    run can never disagree.  ``limited`` verdicts are allowed (they run with a
    labelled caveat); ``incompatible`` stops the stage with the reason.  The
    model is needed because the verdict can be model-specific (e.g. an elastic
    Marmot model is fine where a plastic one is not).
    """
    try:
        from workbench import (catalog as WCAT, compat as WCOMPAT,
                               registries as WREG)
        cat = WCAT.load_catalog(xml)
        model = None
        if family == CONST.MARMOT:
            mid = model_id or "LinearElastic"
            model = next((d for d in WREG.marmot_registry() if d.id == mid),
                         None)
        verdict = WCOMPAT.evaluate(cat, family, model)
    except Exception:  # noqa: BLE001 - never let the guard crash a valid run
        return
    if verdict.verdict == "incompatible" and \
            WCOMPAT.is_guarded(verdict.reason):
        # The downstream rewrite cannot detect these (the deck looks replaceable
        # but the solver's pass-through rejects the external model), so stop it
        # here with the engine's reason.  Other incompatibilities are already
        # reported by the rewrite step with their own message.
        raise StageBlocked(BLOCKED_UNSUPPORTED, verdict.message)


_VTK_MESH_RE = re.compile(
    r'(<VTKMesh\b[^>]*?\bfile\s*=\s*")([^"]+)(")', re.S | re.I)


def _convert_deck_inp_meshes(xml: Path, case_dir: Path) -> None:
    """Make ``<VTKMesh file="*.inp">`` decks runnable on their own input.

    A user who uploads an XML deck for "Run GEOS only" may point its matrix at
    an AVS/UCD ``.inp`` mesh (LaGriT's format).  GEOS cannot read that format,
    so the panel translates the referenced mesh to ``.vtu`` beside it and
    rewrites the reference in the deck (and its ``<Included>`` files).  The
    run then really works on the uploaded mesh instead of a generated box.
    """
    xml = Path(xml)
    case_dir = Path(case_dir)
    seen: set[Path] = set()
    stack = [xml]
    while stack:
        path = stack.pop()
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in seen or not path.is_file():
            continue
        seen.add(resolved)
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for ref in _INCLUDE_RE.findall(text):
            if ref.lower().endswith(".xml"):
                stack.append(path.parent / ref)
        changed = False

        def repl(match: re.Match) -> str:
            nonlocal changed
            ref = match.group(2).strip()
            if not ref.lower().endswith(".inp"):
                return match.group(0)
            src = path.parent / ref
            if not src.is_file():
                src = case_dir / ref
            if not src.is_file():
                return match.group(0)
            try:
                from conversion.mesh_extent import ucd_to_vtu  # noqa: PLC0415
                dst = src.with_suffix(".vtu")
                ucd_to_vtu(src, dst)
            except (OSError, ValueError) as exc:
                raise StageBlocked(
                    BLOCKED_CONFIG,
                    f"The deck's <VTKMesh> points at {ref!r}, which cannot be "
                    f"used as the matrix: {exc} Point the deck at a volumetric "
                    "mesh (.vtu/.vtk or a volumetric .inp) instead.") from exc
            try:
                new_ref = dst.relative_to(path.parent).as_posix()
            except ValueError:
                new_ref = Path(os.path.relpath(dst, path.parent)).as_posix()
            changed = True
            return match.group(1) + new_ref + match.group(3)

        new_text = _VTK_MESH_RE.sub(repl, text)
        if changed and new_text != text:
            path.write_text(new_text, encoding="utf-8")


def stage_geos_run(config: Config, case: dict, case_dir: Path):
    """Run GEOS on the generated or uploaded input deck.

    When the case selects an external constitutive backend (Marmot/MFront) the
    deck is rewritten first (:mod:`panel.constitutive`) and the run is forced
    into the materials-enabled GEOS image, which is the only one that knows the
    ``<Marmot>``/``<MFront>`` models.  A case with a per-region assignment map
    (``params['regions']``) uses the per-region rewrite instead, so one deck can
    mix built-in, Marmot and MFront models.
    """
    params = case.get("params") or {}
    backend_name = (params.get("constitutive") or CONST.BUILTIN).strip().lower()
    regions = params.get("regions") or {}
    per_region = bool(regions) and _regions_external(params)
    external = CONST.needs_rewrite(backend_name) or per_region

    geos = (config["geos_exe"] or "").strip()
    backend, image = config.resolve_backend("geos")
    if external:
        if not config.geos_mat_ready():
            raise StageBlocked(BLOCKED_CONFIG,
                f"This case selects the {backend_name} constitutive backend, "
                "but no GEOS build with the external models was found. Build "
                "the dfn-geos-mat image (setup_windows.ps1/setup_materials_"
                "windows.ps1 -WithGeosMat) and, if it carries a different tag, "
                "set Settings -> 'GEOS image for Marmot/MFront cases'.")
        backend, image = "docker", config.geos_mat_image()
    if backend == "docker":
        if not image:
            raise StageBlocked(BLOCKED_CONFIG,
                "GEOS is set to run in Docker, but no image is configured. "
                "Build one once with 'setup_windows.ps1 -WithGeos' (or "
                "'docker build' on Linux), then set Settings -> 'GEOS docker "
                "image' to dfn-geos:1.1 -- or switch 'GEOS backend' to auto.")
        # The executable path inside the image; a host-style path (Windows
        # drive letter, or one that does not exist in the container) would be
        # wrong here, so use the default location unless an absolute POSIX
        # path was given explicitly.
        if not geos or not geos.startswith("/"):
            geos = GEOS_IN_CONTAINER
    if not geos:
        raise StageBlocked(BLOCKED_CONFIG,
            "GEOS is not configured, so the deck cannot be run. Either set "
            "Settings -> 'GEOS backend' = docker (an image such as "
            "dfn-geos:1.1 will be used automatically when it exists), or give "
            "the full path to the geosx executable.")
    xml = _resolve_deck(case, case_dir)
    if xml is None:
        raise StageBlocked(BLOCKED_FILES,
            "No GEOS input deck found in this case. Run the conversion "
                           "stage first (or upload an XML deck)")
    if external:
        if per_region:
            # A per-region map can mix families *and* models; check every
            # external (family, model) it selects, so an unsupported combination
            # (e.g. a plastic model on an elastic-coupling solver) is refused
            # before the run, not after a 10-minute non-convergence.
            for fam, mid in sorted(_assigned_models(params)):
                _guard_compat(xml, fam, mid)
        else:
            _guard_compat(xml, backend_name, params.get("marmot_model") or "")
        if per_region:
            xml = _prepare_regions_deck(config, params, case_dir, xml,
                                        docker=(backend == "docker"))
        else:
            xml = _prepare_external_deck(config, params, case_dir, xml,
                                         backend_name, docker=(backend == "docker"))
    else:
        # Built-in GEOS: the constitutive block is untouched, but the deck is
        # still prepared so every successful run writes VTK ParaView can read,
        # any stale <VTKMesh useGlobalIds="1"> is repaired, and any
        # parameter edits saved in the review are applied.
        res = WCONV.convert_case(case_dir, xml, CONST.BUILTIN,
                                 assignments=params.get("regions") or None,
                                 wire_output=not _NO_FIX,
                                 fix_global_ids=not _NO_FIX)
        xml = res.deck
        if res.report:
            logs = Path(case_dir) / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            with open(logs / "constitutive.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] builtin "
                         f"prep {xml.name}\n")
                for line in res.report:
                    fh.write(f"  {line}\n")
    _convert_deck_inp_meshes(xml, case_dir)
    missing = _missing_input_files(xml, case_dir)
    if missing:
        raise StageBlocked(BLOCKED_FILES,
            f"The deck '{xml.relative_to(case_dir)}' needs files that are not "
            "in this case: " + ", ".join(missing) + ". Upload them as well "
            "(loose files, keep them in the same folder as the XML). GEOS "
            "resolves these paths relative to the deck, so a single XML only "
            "works when it is self-contained (e.g. geos_dfn_edfm.xml, which "
            "builds its own mesh and needs no tables).")
    nproc = str(case.get("params", {}).get("geos_nproc", 1))
    try:
        _write_launch_script(case_dir, xml,
                             geos if backend != "docker" else geos,
                             image, backend)
    except Exception:  # noqa: BLE001 - a launch script must never break a run
        pass
    if nproc and nproc != "1":
        return ["mpiexec", "-np", nproc, geos, "-i", str(xml)], \
            _base_env(config), xml.parent, False
    return [geos, "-i", str(xml)], _base_env(config), xml.parent, False


def collect_artifacts(stage: str, case_dir: Path, config: Config, rc: int) -> dict:
    """After a job finishes, register new artifacts in the DB (by convention)."""
    details: dict = {}
    if rc != 0:
        return details
    if stage == STAGE_DFN_MESH:
        out = case_dir / "output"
        for name in ("full_mesh.inp", "full_mesh.uge", "full_mesh_vol_area.uge",
                     "materialid.dat", "params.txt", "poly_info.dat"):
            p = out / name
            if p.exists():
                details[name] = p.stat().st_size
        if (out / "dfm_mesh" / "dfm_tet_mesh.inp").exists():
            details["dfm_mesh/dfm_tet_mesh.inp"] = \
                (out / "dfm_mesh" / "dfm_tet_mesh.inp").stat().st_size
    elif stage == STAGE_CONVERT:
        for sub in ("geos_case", "geos_case_edfm"):
            d = case_dir / sub
            if d.is_dir():
                details[sub] = sorted(p.name for p in d.iterdir())
    elif stage == STAGE_GEOS_RUN:
        plots = []
        for pat in ("**/*.pvd", "**/*.pvtu", "**/*.vtu", "**/*.vtp",
                    "**/*.vtk"):
            plots.extend(sorted(case_dir.glob(pat)))
        seen, keep = set(), []
        for p in plots:
            if p in seen:
                continue
            seen.add(p)
            rel = p.relative_to(case_dir)
            # the extent-probe output is a diagnostic mesh, not a simulation
            # result: keep it out of the Results table / time-series choice
            if rel.name == "mesh_probe.pvd" or "mesh_probe" in rel.parts:
                continue
            keep.append(str(rel))
        details["plots"] = keep[:40]
        if (case_dir / "run_geos.sh").is_file():
            details["launch_script"] = "run_geos.sh"
        pvds = [p for p in keep if p.endswith(".pvd")]

        def _mtime(rel: str) -> float:
            try:
                return (case_dir / rel).stat().st_mtime
            except OSError:
                return 0.0

        if pvds:
            # the time series THIS run wrote is the most recently modified one
            # (several models may have run in the same case dir)
            newest = max(pvds, key=_mtime)
            details["time_series"] = newest
            details["paraview"] = sorted(pvds, key=_mtime, reverse=True)[:10]
    return details


STAGES = {
    STAGE_DFN_MESH: stage_dfn_mesh,
    STAGE_CONVERT: stage_convert,
    STAGE_GEOS_RUN: stage_geos_run,
}
