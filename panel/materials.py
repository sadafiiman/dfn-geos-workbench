"""External constitutive material libraries — MFront/TFEL, MGIS, Marmot.

Stage-1 support of the material-library extension described in
``report/constitutive_libraries_report.md`` (Task 2):

* detect the local toolchain (``mfront`` executable, MGIS python bindings,
  Marmot installation) and report versions;
* compile ``.mfront`` behaviour sources into shared libraries through the
  MFront *generic* interface — the interface MGIS consumers (GEOS, OGS,
  FEniCS, ...) load at runtime;
* introspect a compiled behaviour library through the MGIS python bindings;
* generate MTest verification decks and the GEOS XML section that a
  Stage-2 GEOS build (with the MGIS-backed solid model) consumes.

The panel itself stays standard-library only: detection shells out to
``mfront`` / a python one-liner, and every generated artefact is plain text.
Compiling and running behaviours always happens in dedicated sub-processes.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent

# MGIS release ↔ TFEL release (from the MGIS README "Versions, branches").
# Used both for install guidance and to warn about mismatched stacks.
TFEL_MGIS_PAIRING = {
    "5.2": "3.2", "5.1": "3.1", "5.0": "3.0",
    "4.2": "2.2", "4.1": "2.1", "4.0": "2.0",
    "3.4": "1.2", "3.3": "1.1", "3.2": "1.0",
}

# The Hoek–Brown behaviour developed for OpenGeoSys (BSD-3-Clause), the
# priority model of the Task-2 extension.  Compiled independently of OGS:
# the source is a single self-contained .mfront file.
# Marmot materials the panel offers in the Quick-process form, with a short
# property hint.  The names are the ones Marmot registers *natively* (the
# adapter also aliases "LinearElastic", but the plastic/viscoelastic names are
# only present in their native uppercase spelling, so use those -- they work in
# every Marmot-enabled image, old or freshly built).  Only the linear-elastic
# model takes exactly (E, nu), so only it can be mapped automatically from a
# deck; the others need their full property list typed in.
MARMOT_MODELS = {
    "LinearElastic": "elastic — maps the deck's E;nu automatically",
    "VONMISES": "J2 plasticity — E;nu;yieldStress;HLin;deltaYieldStress;delta;density",
    "RANKINESOFTENINGPLASTICITY": "tension softening — E;nu;…;density (see the docs)",
    "LINEARVISCOELASTICWIECHERT": "viscoelastic — E;nu;…;density (see the docs)",
}

# Marmot models whose (E, nu) a deck's elastic moduli can fill in.  Every other
# model needs its own, explicit property list (see the panel's guard in
# constitutive._build_external).
MARMOT_ELASTIC_MODELS = frozenset({"LinearElastic", "LINEARELASTIC"})

# The OGS Hoek-Brown behaviour is baked into dfn-geos-mat (the setup builders
# compile it there), so it needs no Materials-page step.  The path constant
# lives next to CONTAINER_PREFIX, further down.

HOEK_BROWN = {
    "behaviour": "HoekBrownC2",
    "source_url": ("https://raw.githubusercontent.com/ufz/ogs/master/"
                   "MaterialLib/SolidModels/MFront/HoekBrownC2.mfront"),
    "source_name": "HoekBrownC2.mfront",
    "license": "BSD-3-Clause (OpenGeoSys Community)",
    "reference": ("https://www.opengeosys.org/docs/benchmarks/"
                  "small-deformations/hoekbrownyieldcriterion/"),
    # Material set of the OGS benchmark (stress unit: MPa).
    "properties": {
        "YoungModulus": "10000.",
        "PoissonRatio": "0.2",
        "UniaxialCompressiveStrengthF": "30.",
        "CurveFittingParameterF": "4.3",
        "ExponentF": "0.502",
        "EstimatedParameterF": "0.02",
        "InitialJ2": "1e-8",
        "J2TOL": "1e-6",
        "TransitionAngle": "28",
        "UniaxialCompressiveStrengthG": "30.",
        "CurveFittingParameterG": "0.05",
        "ExponentG": "0.5",
        "EstimatedParameterG": "1.0",
    },
    "temperature": "293.15",
    "strain": "5e-3",          # final strain of the OGS benchmark loading
    "max_substeps": 10,        # OGS: "fails without substepping (residual ping-pong)"
}

# Hoek–Brown C2 properties whose value is a *stress*: the OGS benchmark set is
# in MPa, but GEOS/MFront is SI, so these are converted to Pa.  Verified on the
# gravityInducedStress initialization deck: with sigma_ci = 30 Pa the material is
# cohesionless and MFront aborts with "failed to integrate the increment"; with
# 3.0e7 Pa the run finishes.
_HOEK_BROWN_STRESS_PROPS = frozenset({
    "YoungModulus", "UniaxialCompressiveStrengthF", "UniaxialCompressiveStrengthG",
})
_HOEK_BROWN_MPa = 1.0e6


def hoek_brown_properties_string(exclude_elastic: bool = False) -> str:
    """The OGS Hoek–Brown C2 reference set as ``Name:value;...`` in SI (Pa).

    Stress-valued properties are scaled from the benchmark's MPa to Pa.  With
    ``exclude_elastic`` the ``YoungModulus``/``PoissonRatio`` entries are dropped
    so a deck's own stiffness is used and only the criterion parameters come
    from the preset.
    """
    skip = {"YoungModulus", "PoissonRatio"} if exclude_elastic else set()
    out: list[str] = []
    for name, value in (HOEK_BROWN.get("properties") or {}).items():
        if name in skip:
            continue
        if name in _HOEK_BROWN_STRESS_PROPS:
            try:
                value = f"{float(value) * _HOEK_BROWN_MPa:.12g}"
            except (TypeError, ValueError):
                pass
        out.append(f"{name}:{value}")
    return ";".join(out)

# Material libraries compiled/fetched by the panel live here (like cases/).
def materials_root(home: Path) -> Path:
    return Path(home) / "materials"


# ------------------------------------------------------------------ detection --
_env_cache: dict[tuple, tuple[float, dict]] = {}
_ENV_TTL = 20.0          # seconds; `mfront --version` costs ~0.1 s but the
                         # python probe can take longer on cold caches


def invalidate_env_cache() -> None:
    """Drop the cached toolchain snapshot (called after Settings change)."""
    _env_cache.clear()


def _candidate_prefixes() -> list[Path]:
    """Install prefixes where the TFEL stack is typically found."""
    prefixes = []
    for env in ("TFELHOME", "MFRONT_PREFIX", "MGIS_PREFIX"):
        val = os.environ.get(env)
        if val:
            prefixes.append(Path(val))
    prefixes += [Path.home() / ".local", Path("/usr/local"), Path("/opt/tfel")]
    return prefixes


def _bin_dirs() -> list[Path]:
    """Directories searched for the TFEL executables: PATH, then prefixes.

    The panel may run in an environment that never sourced
    ``<prefix>/share/tfel/env/env.sh``; scanning the standard prefixes keeps
    autodetection working in that case (Settings can always override).
    """
    dirs: list[Path] = []
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d.strip():
            dirs.append(Path(d))
    for prefix in _candidate_prefixes():
        bg = prefix / "bin"
        if bg.is_dir():
            dirs.append(bg)
    out = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def _versioned_tool(dirs: list[Path], stem: str) -> str:
    """Newest version-suffixed binary (``mfront-5.1.0``) in ``dirs``."""
    for d in dirs:
        cands = [p for p in sorted(d.glob(f"{stem}-*"))
                 if p.is_file() and os.access(str(p), os.X_OK)]
        if cands:
            return str(cands[-1])
    return ""


def find_mfront(configured: str = "") -> str:
    """Locate the mfront executable ('' when absent).

    Handles both plain ``mfront`` and the version-suffixed binaries produced
    by ``TFEL_APPEND_VERSION=ON`` (e.g. ``mfront-5.1.0``).
    """
    if configured and Path(configured).is_file():
        return str(Path(configured).resolve())
    exe = shutil.which("mfront")
    if exe:
        return exe
    dirs = _bin_dirs()
    for tool in filter(None, (shutil.which("mtest"),
                              shutil.which("tfel-config"))):
        if Path(tool).parent not in dirs:
            dirs.insert(0, Path(tool).parent)
    return _versioned_tool(dirs, "mfront")


def mfront_version(exe: str) -> str:
    """'5.1.0' style version string, or '' when it cannot be parsed."""
    if not exe:
        return ""
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True,
                              text=True, timeout=15, env=_tfel_env())
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"(\d+\.\d+\.\d+)", proc.stdout + proc.stderr)
    return m.group(1) if m else ""


def find_mtest(mfront_exe: str = "") -> str:
    """Locate the mtest executable (installed together with TFEL)."""
    exe = shutil.which("mtest")
    if exe:
        return exe
    if mfront_exe:                      # versioned sibling of mfront
        d = Path(mfront_exe).parent
        m = re.match(r"mfront-(.+)$", Path(mfront_exe).name)
        if m:
            p = d / f"mtest-{m.group(1)}"
            if p.is_file():
                return str(p)
    return _versioned_tool(_bin_dirs(), "mtest")


def _python_version(py: str) -> str:
    """'3.14' for the given interpreter ('' when it cannot be queried)."""
    try:
        proc = subprocess.run(
            [py, "-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
            capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout.strip()


def _site_packages_hints(py: str) -> list[str]:
    """Plausible ``site-packages`` directories of a TFEL/MGIS install.

    TFEL and MGIS install their python modules under
    ``<prefix>/lib/pythonX.Y/site-packages``; the panel itself may run in a
    virtualenv without that path, so the probes below put these directories
    on PYTHONPATH before importing ``mgis``.
    """
    ver = _python_version(py)
    if not ver:
        return []
    prefixes = []
    for env in ("TFELHOME", "MFRONT_PREFIX", "MGIS_PREFIX"):
        val = os.environ.get(env)
        if val:
            prefixes.append(Path(val))
    prefixes += [Path.home() / ".local", Path("/usr/local"), Path("/usr")]
    out = []
    for prefix in prefixes:
        cands = [prefix / "lib" / f"python{ver}" / "site-packages",
                 prefix / "lib64" / f"python{ver}" / "site-packages",
                 # Windows layouts (a native TFEL/MGIS install puts its
                 # python modules under <prefix>\Lib\)
                 prefix / "Lib" / f"python{ver}" / "site-packages",
                 prefix / "Lib" / "site-packages"]
        for cand in cands:
            if cand.is_dir():
                out.append(str(cand))
    return out


def _mgis_env(py: str) -> dict:
    """Environment for importing/cloning the MGIS python bindings.

    Starts from :func:`_tfel_env` (the prefix's ``lib`` on
    ``LD_LIBRARY_PATH`` — the MGIS extension links
    ``libMFrontGenericInterface.so`` with no RPATH) and adds the install
    prefix's ``site-packages`` to PYTHONPATH.
    """
    env = _tfel_env()
    hints = _site_packages_hints(py)
    if hints:
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(hints + ([existing] if existing else []))
    return env


def _lib_dirs() -> list[str]:
    """``<prefix>/lib`` / ``lib64`` directories of the known prefixes."""
    out = []
    for prefix in _candidate_prefixes():
        for sub in ("lib", "lib64"):
            d = prefix / sub
            if d.is_dir():
                out.append(str(d))
    return out


def _tfel_env() -> dict:
    """Environment for running the TFEL tools (``mfront``, ``mtest``).

    TFEL installs its libraries without an RPATH, so ``LD_LIBRARY_PATH``
    must point at the prefix's ``lib`` directory (Unix).  Windows resolves
    DLLs through ``PATH`` instead, so the prefix's ``bin``/``lib`` are also
    prepended to ``PATH`` — harmless on Linux, required on Windows native
    installs.  The panel may never have sourced ``env.sh``, so all of this
    is applied here (Settings / ``TFELHOME`` can point elsewhere).
    """
    env = dict(os.environ)
    hints = _lib_dirs()
    if hints:
        existing = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = os.pathsep.join(
            hints + ([existing] if existing else []))
    binds = [str(prefix / "bin") for prefix in _candidate_prefixes()
             if (prefix / "bin").is_dir()]
    if binds:
        existing = env.get("PATH", "")
        env["PATH"] = os.pathsep.join(binds + ([existing] if existing else []))
    return env


def detect_python_mgis(python_exe: str = "") -> str:
    """MGIS python-bindings version ('' when not importable).

    ``python_exe`` may point at any interpreter — MGIS bindings are usually
    installed into the python TFEL was built against, not necessarily the
    panel's venv.  The probe inherits the environment plus the install
    prefix's ``site-packages`` (see :func:`_site_packages_hints`).
    """
    py = python_exe or shutil.which("python3") or shutil.which("python") or ""
    if not py:
        return ""
    probe = (
        "import json,sys\n"
        "try:\n"
        "    import mgis\n"
        "    v = getattr(mgis, '__version__', None) or "
        "getattr(mgis, 'version', '')\n"
        "    print(json.dumps({'ok': True, 'version': str(v),\n"
        "                        'path': getattr(mgis, '__file__', '')}))\n"
        "except Exception as exc:\n"
        "    print(json.dumps({'ok': False, 'error': str(exc)}))\n"
    )
    try:
        proc = subprocess.run([py, "-c", probe], capture_output=True,
                              text=True, timeout=30, env=_mgis_env(py))
    except (OSError, subprocess.SubprocessError):
        return ""
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return ""
    return str(data.get("version") or "present") if data.get("ok") else ""


def detect_marmot(marmot_dir: str = "") -> str:
    """Marmot install prefix ('' when absent).

    Checks the configured directory, then ``MARMOT_INSTALL_DIR``, then the
    usual prefixes.  A prefix counts when it contains the Marmot headers or
    the shared library (``libMarmotCore`` / ``MarmotCore.dll``).
    """
    candidates = []
    if marmot_dir:
        candidates.append(Path(marmot_dir))
    env = os.environ.get("MARMOT_INSTALL_DIR")
    if env:
        candidates.append(Path(env))
    candidates += [Path.home() / ".local", Path("/usr/local"),
                   Path.home() / "miniconda3" / "envs" / "marmot-env",
                   Path.home() / "anaconda3" / "envs" / "marmot-env"]
    for cand in candidates:
        if (cand / "include" / "Marmot").is_dir():
            return str(cand)
        for sub in ("lib", "lib64", "bin"):
            d = cand / sub
            if not d.is_dir():
                continue
            # Unix: libMarmotCore.so · Windows: MarmotCore.dll
            if any(d.glob("libMarmot*")) or any(d.glob("Marmot*.dll")):
                return str(cand)
    return ""


def detect_environment(mfront_exe: str = "", mgis_python: str = "",
                       marmot_dir: str = "", ttl: float = _ENV_TTL) -> dict:
    """One snapshot of the material toolchain, cached briefly."""
    key = (mfront_exe, mgis_python, marmot_dir)
    now = time.monotonic()
    hit = _env_cache.get(key)
    if hit and now - hit[0] < ttl:
        return dict(hit[1])

    mfront = find_mfront(mfront_exe)
    version = mfront_version(mfront)
    mgis = detect_python_mgis(mgis_python)
    marmot = detect_marmot(marmot_dir)
    parts = version.split(".")
    mgis_wanted = TFEL_MGIS_PAIRING.get(
        f"{parts[0]}.{parts[1]}" if len(parts) > 1 else version, "")
    if mgis and mgis != "present" and mgis_wanted:
        pairing_ok = mgis.startswith(mgis_wanted)
    elif mgis:
        pairing_ok = None        # installed, version unknown — cannot compare
    else:
        pairing_ok = False
    env = {
        "mfront_exe": mfront,
        "mfront_version": version,
        "mtest_exe": find_mtest(mfront),
        "mgis_version": mgis,
        "mgis_python": mgis_python or "",
        "marmot_dir": marmot,
        "expected_mgis": mgis_wanted,
        "pairing_ok": pairing_ok,
    }
    _env_cache[key] = (now, env)
    return dict(env)


# ------------------------------------------------------------------ backend --
# The tools run either on the host (native install, Linux/macOS/WSL) or inside
# a docker image (`dfn-materials:1.0`, built from docker/materials.Dockerfile).
# The image route is how Windows works: Docker Desktop with Linux containers,
# exactly like dfnWorks and GEOS in this repository.
CONTAINER_WORKDIR = "/work"                  # the panel mounts materials/ here
CONTAINER_PREFIX = "/opt/materials"          # the toolchain prefix in the image
CONTAINER_GALLERY_LIB = f"{CONTAINER_PREFIX}/lib"
# The OGS Hoek-Brown behaviour the setup builders compile into dfn-geos-mat, so
# the Quick-process form can offer it without a Materials-page step.
HOEK_BROWN_LIBRARY_IN_IMAGE = f"{CONTAINER_PREFIX}/hoek_brown/libHoekBrownC2.so"
MATERIALS_IMAGE_PREFERENCE = ("dfn-materials:1.0", "dfn-materials:latest")
_MATERIALS_IMAGE_TTL = 20.0
_materials_cache: dict[str, tuple[float, str]] = {}


def docker_available() -> bool:
    return shutil.which("docker") is not None


def detect_materials_image(ttl: float = _MATERIALS_IMAGE_TTL) -> str:
    """Name of a locally available dfn-materials image ('' when none)."""
    now = time.monotonic()
    hit = _materials_cache.get("image")
    if hit and now - hit[0] < ttl:
        return hit[1]
    image = ""
    if docker_available():
        try:
            proc = subprocess.run(
                ["docker", "image", "ls", "--format",
                 "{{.Repository}}:{{.Tag}}"],
                capture_output=True, text=True, timeout=15)
            tags = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            for want in MATERIALS_IMAGE_PREFERENCE:
                if want in tags:
                    image = want
                    break
            else:
                image = next((t for t in tags
                              if t.startswith("dfn-materials:")), "")
        except (OSError, subprocess.SubprocessError):
            image = ""
    _materials_cache["image"] = (now, image)
    return image


def invalidate_cache() -> None:
    """Drop cached probes (image list, container introspection)."""
    _materials_cache.clear()
    invalidate_env_cache()


class Backend:
    """Where the material tools run: the host, or a docker image."""

    def __init__(self, kind: str, exe: str = "", image: str = "",
                 python: str = ""):
        self.kind = kind            # "native" | "docker"
        self.exe = exe              # native mfront executable
        self.image = image          # docker image name
        self.python = python        # native python with MGIS bindings

    @property
    def is_docker(self) -> bool:
        return self.kind == "docker"

    @property
    def available(self) -> bool:
        return bool(self.image) if self.is_docker else bool(self.exe)

    def describe(self) -> str:
        if self.is_docker:
            return f"docker image {self.image or '(none)'}"
        return self.exe or "(not found)"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Backend({self.kind!r}, exe={self.exe!r}, image={self.image!r})"


def resolve_backend(configured: str, image: str = "", mfront_exe: str = "",
                    mgis_python: str = "") -> Backend:
    """Resolve the ``auto | native | docker`` setting to a Backend.

    ``auto`` prefers a native install and falls back to a local
    ``dfn-materials`` image — so one panel build serves Ubuntu (native or
    image) and Windows (image) without a second setting.
    """
    kind = (configured or "auto").strip().lower()
    native = find_mfront(mfront_exe)
    if kind == "native":
        return Backend("native", native, python=mgis_python)
    local_image = (image or "").strip() or detect_materials_image()
    if kind == "docker":
        return Backend("docker", image=local_image, python=mgis_python)
    if native:
        return Backend("native", native, python=mgis_python)
    if local_image:
        return Backend("docker", image=local_image, python=mgis_python)
    return Backend("native", native, python=mgis_python)


def _rel_to_root(path, root) -> str:
    """Path of ``path`` relative to ``root`` in POSIX form.

    Works for host paths of the running OS only (both arguments come from the
    same OS): on Windows CI the same call handles `C:\\...` paths.  Falls back
    to ``os.path.relpath`` for paths that are not literally under the root
    (e.g. differing drive letters).
    """
    try:
        rel = Path(path).relative_to(Path(root))
    except ValueError:
        rel = Path(os.path.relpath(str(path), str(root)))
    return rel.as_posix().lstrip("./")


def to_container(path, root) -> str:
    """Container path of a host path under the mounted materials root."""
    rel = _rel_to_root(path, root)
    return CONTAINER_WORKDIR if rel in ("", ".") else f"{CONTAINER_WORKDIR}/{rel}"


def to_host(container_path: str, root) -> Path:
    """Host path of a container path under the mounted materials root."""
    rel = container_path[len(CONTAINER_WORKDIR):].lstrip("/") \
        if container_path.startswith(CONTAINER_WORKDIR) else container_path
    return Path(root) / rel


def _docker_user_args() -> list[str]:
    """Run the container as the host user on Unix so outputs stay user-owned."""
    if getattr(os, "getuid", lambda: 0)() != 0 and hasattr(os, "getgid"):
        return ["--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp"]
    return []


def docker_argv(backend: Backend, mounts: list[tuple], workdir: str,
                inner: list[str], tty: bool = False) -> list[str]:
    """Build a ``docker run`` invocation (mounts are ``(host, container)``)."""
    argv = ["docker", "run", "--rm"]
    if tty:
        argv.append("-it")
    for host, cpath in mounts:
        argv += ["-v", f"{host}:{cpath}"]
    argv += ["-w", workdir]
    argv += _docker_user_args()
    argv += [backend.image] + inner


    return argv


def docker_shell(backend: Backend, mounts: list[tuple], command: str,
                 workdir: str = CONTAINER_WORKDIR) -> list[str]:
    """`docker run ... bash -lc <command>` (login shell: profile env applies)."""
    return docker_argv(backend, mounts, workdir,
                       ["bash", "-lc", command])

_BEHAVIOUR_RE = re.compile(r"^\s*@Behaviour\s+([A-Za-z_]\w*)\s*;", re.M)
_DSL_RE = re.compile(r"^\s*@(?:DSL|Model|MaterialProperty|Behaviour)\b", re.M)
_MATERIAL_PROP_RE = re.compile(
    r"^\s*@MaterialProperty\s+(\w+)\s+([A-Za-z_]\w*)\s*;", re.M)
_PROP_ALIAS_RE = re.compile(
    r"^\s*([A-Za-z_]\w*)\.(?:setGlossaryName|setEntryName)"
    r"\s*\(\s*[\"']([^\"']+)[\"']\s*\)\s*;", re.M)
_REQUIRE_STIFFNESS_RE = re.compile(r"^\s*@RequireStiffnessTensor", re.M)


def behaviour_properties(source_text: str) -> list[tuple[str, str]]:
    """The properties a behaviour *declares*, as ``(deck_name, kind)``.

    ``deck_name`` is the name a deck must use in ``materialProperties`` — the
    glossary/entry name when the source sets one, else the MFront variable name.
    ``kind`` is ``stress`` for a property with physical units (Pa) and ``real``
    for a dimensionless one, straight from the ``@MaterialProperty`` type.

    This is the behaviour describing *itself*, so the panel never has to guess
    which properties a model needs or what they mean — which is how the
    Hoek–Brown unit bug (an OGS preset read as Pa) slipped in.
    """
    alias = {var: public for var, public in _PROP_ALIAS_RE.findall(source_text)}
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for kind, var in _MATERIAL_PROP_RE.findall(source_text):
        name = alias.get(var, var)
        if name in seen:
            continue
        seen.add(name)
        out.append((name, "stress" if kind.lower() == "stress" else "real"))
    if _REQUIRE_STIFFNESS_RE.search(source_text):
        # the FE code supplies the stiffness, which the adapter passes through
        # as YoungModulus / PoissonRatio
        for name, kind in (("YoungModulus", "stress"), ("PoissonRatio", "real")):
            if name not in seen:
                seen.add(name)
                out.append((name, kind))
    return out


def behaviour_required_properties(behaviour: str, home) -> list[tuple[str, str]] | None:
    """The properties *behaviour* declares, or ``None`` if the panel can't know.

    Looks in the built-in behaviour catalog, then in a source the panel fetched
    or compiled under ``materials/``.  ``None`` means the behaviour's own
    declaration is not available, so nothing can be checked — the caller must
    not invent a requirement.
    """
    from . import mfront_catalog as CAT
    entry = CAT.get(behaviour)
    if entry is not None:
        return behaviour_properties(entry.source)
    root = materials_root(home)
    candidates = [root / "sources" / f"{behaviour}.mfront"]
    hb = root / "hoek_brown"
    if hb.is_dir():
        candidates.extend(sorted(hb.glob("*.mfront")))
    for cand in candidates:
        if not cand.is_file():
            continue
        try:
            text = cand.read_text(errors="ignore")
            if behaviour_name(text) == behaviour:
                return behaviour_properties(text)
        except (OSError, ValueError):
            continue
    return None


def behaviour_name(source_text: str) -> str:
    """The behaviour name declared with ``@Behaviour`` in a .mfront source."""
    m = _BEHAVIOUR_RE.search(source_text)
    if not m:
        raise ValueError(
            "no '@Behaviour <name>;' declaration found — is this an MFront "
            "behaviour source file?")
    return m.group(1)


def check_source(source_text: str) -> list[str]:
    """Cheap pre-flight checks before shelling out to mfront."""
    issues = []
    if not _BEHAVIOUR_RE.search(source_text):
        issues.append("no '@Behaviour <name>;' declaration found")
    if not _DSL_RE.search(source_text):
        issues.append("no '@DSL' / behaviour keywords found — the file does "
                      "not look like an MFront source")
    return issues


def compile_behaviour(mfront_exe: str, source: Path, out_dir: Path,
                      timeout: float = 1800.0) -> dict:
    """Compile a .mfront behaviour into a shared library (generic interface).

    Runs ``mfront --obuild --interface=generic <source>`` with ``out_dir``
    as working directory (MFront writes the generated sources and the
    library there) and returns ``{ok, log, behaviour, libraries}``.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    source = Path(source)
    result = {"ok": False, "log": "", "behaviour": "", "libraries": []}
    try:
        result["behaviour"] = behaviour_name(source.read_text(errors="replace"))
    except (OSError, ValueError) as exc:
        result["log"] = str(exc)
        return result
    argv = [mfront_exe, "--obuild", "--interface=generic", str(source)]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, cwd=str(out_dir),
                              env=_tfel_env())
        result["log"] = (proc.stdout + proc.stderr)[-200000:]
        result["ok"] = proc.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        result["log"] = f"failed to run {mfront_exe}: {exc}"
        return result
    if result["ok"]:
        result["libraries"] = find_libraries(out_dir, result["behaviour"])
        result["ok"] = bool(result["libraries"])
        if not result["ok"]:
            result["log"] += ("\n(panel) mfront reported success but no "
                              "shared library was produced in "
                              f"{out_dir}")
    return result


def find_behaviour_library(dirs, behaviour: str) -> str:
    """First library implementing ``behaviour`` found under ``dirs``.

    MFront's ``--obuild`` writes ``src/libBehaviour.so`` (the default
    library name) unless the behaviour sets ``@Library``; callers pass the
    candidate directories (source dir, ``compiled/<Behaviour>/``) and get
    the best match, preferring a name match on the behaviour.
    """
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        libs = find_libraries(d, behaviour)
        if libs:
            return libs[0]
    return ""


def find_libraries(out_dir: Path, behaviour: str) -> list[str]:
    """Shared libraries produced by a behaviour compilation, preferring the
    ones named after the behaviour (``lib<Behaviour>.so``)."""
    exts = (".so", ".dll", ".dylib")
    found = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file() and p.suffix in exts:
            found.append(p)
    named = [p for p in found
             if behaviour.lower() in p.stem.lower().replace("-", "").replace("_", "")]
    return [str(p) for p in (named or found)]


def run_mtest(mtest_exe: str, deck: Path, cwd: Path | None = None,
              timeout: float = 600.0) -> dict:
    """Run an MTest deck; returns ``{ok, cmd, log}``.

    ``LD_LIBRARY_PATH`` is set for the prefix's ``lib`` (see
    :func:`_tfel_env`) so the behaviour and TFEL libraries resolve.
    """
    deck = Path(deck)
    argv = [mtest_exe, str(deck)]
    cwd = Path(cwd) if cwd else deck.parent
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, cwd=str(cwd),
                              env=_tfel_env())
        ok = proc.returncode == 0
        log = proc.stdout + proc.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        ok, log = False, f"failed to run {mtest_exe}: {exc}"
    return {"ok": ok, "cmd": " ".join(argv), "log": log[-200000:]}


# -------------------------------------------------------------- introspection --
_MGIS_PROBE = (
    "import json\n"
    "from mgis import behaviour as mgis_b\n"
    "import sys\n"
    "lib, beh = sys.argv[1], sys.argv[2]\n"
    "out = {}\n"
    "try:\n"
    "    # the python API requires an explicit modelling hypothesis\n"
    "    hypothesis = getattr(mgis_b.Hypothesis, 'TRIDIMENSIONAL', None)\n"
    "    if hypothesis is None:\n"
    "        hypothesis = next(iter(mgis_b.Hypothesis))\n"
    "    b = mgis_b.load(lib, beh, hypothesis)\n"
    "    def names(xs):\n"
    "        try:\n"
    "            return [x.name for x in xs]\n"
    "        except Exception:\n"
    "            return [str(x) for x in xs]\n"
    "    out['behaviour'] = getattr(b, 'behaviour', beh)\n"
    "    out['hypothesis'] = str(getattr(b, 'hypothesis', ''))\n"
    "    out['gradients'] = names(getattr(b, 'gradients', []))\n"
    "    out['material_properties'] = names(getattr(b, 'material_properties', []))\n"
    "    out['external_state_variables'] = names(getattr(b, 'external_state_variables', []))\n"
    "    out['internal_state_variables'] = names(getattr(b, 'internal_state_variables', []))\n"
    "    print(json.dumps(out))\n"
    "except Exception as exc:\n"
    "    print(json.dumps({'error': str(exc)}))\n"
)


# Shared TFEL/MGIS/Marmot libraries are not behaviours — filter them out of
# the prefix listing so only real behaviour libraries remain.  Both Unix
# (`libTFELMath.so`) and Windows (`TFELMath.dll`) naming is covered.
_NON_BEHAVIOUR = ("libTFEL", "TFEL", "libMGIS", "MGIS", "libMarmot", "Marmot",
                  "libmfront", "mfront", "libBehaviour")


def list_prefix_libraries(limit: int = 300) -> list[tuple[str, str]]:
    """Behaviour libraries installed in the known prefixes (MFrontGallery,
    locally installed behaviours), as ``(guessed name, path)``.

    ``lib<Behaviour>.so`` follows MFront's naming; libraries belonging to
    TFEL/MGIS/Marmot themselves are filtered out.
    """
    out: dict[str, str] = {}
    for prefix in _candidate_prefixes():
        for sub in ("lib", "lib64", "bin"):
            d = prefix / sub
            if not d.is_dir():
                continue
            for pattern in ("lib*.so", "lib*.dylib", "*.dll"):
                for p in sorted(d.glob(pattern)):
                    if any(p.name.startswith(x) for x in _NON_BEHAVIOUR):
                        continue
                    name = p.stem[3:] if p.stem.lower().startswith("lib") \
                        else p.stem
                    out.setdefault(name, str(p))
    return sorted(out.items())[:limit]


def mgis_introspect(python_exe: str, library: str, behaviour: str) -> dict:
    """Load a behaviour library through MGIS and describe its interface."""
    py = python_exe or shutil.which("python3") or shutil.which("python") or ""
    if not py:
        return {"error": "no python interpreter available"}
    try:
        proc = subprocess.run(
            [py, "-c", _MGIS_PROBE, str(library), behaviour],
            capture_output=True, text=True, timeout=120, env=_mgis_env(py))
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": f"failed to run {py}: {exc}"}
    try:
        line = proc.stdout.strip().splitlines()[-1]
        data = json.loads(line)
    except (ValueError, IndexError):
        return {"error": (proc.stderr or proc.stdout or "no output")[-2000:]}
    return data


# ---------------------------------------------------------------- generators --
def mtest_deck(behaviour: str, library: str, properties: dict,
               temperature: str = "293.15", tmax: str = "1.",
               strain: str = "5e-3", steps: int = 100,
               imposed: tuple = ("EXX",), max_substeps: int | None = None) -> str:
    """An MTest deck driving a generic-interface behaviour.

    ``imposed`` lists the normal strain components ramped to ``strain``
    (the others are held at zero); ``max_substeps`` emits
    ``@MaximumNumberOfSubSteps`` when the model needs sub-stepping (the
    Hoek–Brown behaviour does).
    """
    props = "\n".join(
        f"@MaterialProperty<constant> '{name}' {value};"
        for name, value in properties.items())
    sub = f"@MaximumNumberOfSubSteps {max_substeps};\n" if max_substeps else ""
    strains = "\n".join(
        f"@ImposedStrain '{c}' {{0 : 0, 'tmax' : {value}}};"
        for c in ("EXX", "EYY", "EZZ")
        for value in ["'em'" if c in imposed else "0"])
    return f"""{sub}@Behaviour<generic> '{library}' '{behaviour}';

{props}

@ExternalStateVariable 'Temperature' {temperature};

@Real 'tmax' {tmax};
@Real 'em' {strain};
{strains}

@NonLinearConstraint<Stress> 'SXY';
@NonLinearConstraint<Stress> 'SXZ';
@NonLinearConstraint<Stress> 'SYZ';

@Times{{0., 'tmax' in {steps}}};
"""


def hoek_brown_mtest(library: str) -> str:
    """Verification deck for the OpenGeoSys Hoek–Brown behaviour.

    Reproduces the OGS benchmark's hydrostatic test
    (`Tests/Data/Mechanics/HoekBrown/HoekBrown_hydrostatic.mtest`): all
    three normal strains ramp to 5e-3 over 100 steps, with the OGS material
    set (MPa). This is the load path OGS validates; the uniaxial variant of
    the same material set does *not* converge with TFEL 5.1 (stress path
    dependent), which is why the shipped verification uses the hydrostatic
    path.
    """
    return mtest_deck(HOEK_BROWN["behaviour"], library,
                      HOEK_BROWN["properties"],
                      temperature=HOEK_BROWN["temperature"],
                      strain=HOEK_BROWN["strain"],
                      imposed=("EXX", "EYY", "EZZ"),
                      max_substeps=HOEK_BROWN["max_substeps"])


def geos_solid_snippet(behaviour: str, library: str,
                       properties: dict | None = None,
                       material_name: str = "") -> str:
    """The GEOS `<Constitutive>` section for an MFront-backed solid model.

    Requires a GEOS build providing the external-material (MGIS) solid model —
    the Stage-2 deliverable (``geos-extension/``, ``ENABLE_MFRONT=ON``; the
    element/attribute names match ``MFrontSolidModel`` one-for-one).  This is
    the contract verified by ``geos-tests/stage2`` (T1/T2/T2b).
    """
    name = material_name or f"mfront_{behaviour}"
    props = ""
    if properties:
        # GEOS reads constitutive parameters as XML attributes; the adapter
        # takes the arbitrary behaviour properties as one semicolon-separated
        # list "Name:value;Name:value;..." (see MFrontSolidModel.cpp).
        joined = ";".join(f"{k}:{v}" for k, v in properties.items())
        props = f'\n          materialProperties="{joined}"'
    return f"""  <!-- External constitutive model (MFront/MGIS). Requires the GEOS
       build with the MFront external-model interface
       (ENABLE_MFRONT=ON, the dfn-geos-mat image). Behaviour libraries are
       loaded from `library` at runtime. -->
  <MFront name="{name}"
          library="{library}"
          behaviour="{behaviour}"{props}/>"""


def marmot_solid_snippet(model: str, properties, material_name: str = "") -> str:
    """The GEOS `<Constitutive>` entry for a Marmot material.

    Requires the GEOS build with the Marmot external-model interface
    (`ENABLE_MARMOT=ON`, the dfn-geos-mat image built with Marmot).  Marmot
    takes a flat numeric property array, so the values are ";"-separated in
    the order the material expects (GEOS' XML input-string validator rejects
    "," in an attribute).
    """
    name = material_name or f"marmot_{model}"
    props = ""
    if properties:
        joined = ";".join(str(v) for v in properties)
        props = f'\n          materialProperties="{joined}"'
    return f"""  <!-- External constitutive model (Marmot). Requires the GEOS build
       with ENABLE_MARMOT (dfn-geos-mat image built with Marmot). -->
  <Marmot name="{name}"
          model="{model}"{props}/>"""


def inject_solid_model(deck_text: str, snippet: str) -> str:
    """Insert a generated solid-model snippet into a GEOS deck.

    The snippet is parsed as XML and appended to the deck's
    ``<Constitutive>`` block (created at the end of ``<Problem>`` when the
    deck has none).  XML comments in the deck are preserved.
    """
    import xml.etree.ElementTree as ET

    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(deck_text, parser=parser)
    constitutive = root.find("Constitutive")
    if constitutive is None:
        constitutive = ET.SubElement(root, "Constitutive")
    frag = ET.fromstring(snippet)
    constitutive.append(frag)
    return ET.tostring(root, encoding="unicode")


# --------------------------------------------------------------- hoek brown --
# ------------------------------------------------------- backend operations --
# Everything below dispatches on the Backend: native tools run directly, the
# docker route runs the same commands inside the dfn-materials image with the
# panel's materials/ directory mounted at /work (host and container see the
# same files, so compile results are usable by both).

# Marmot lives in the TFEL prefix in the dfn-materials image, but in its own
# /opt/marmot prefix in the dfn-geos-mat image; either counts, by headers or by
# the shared library.
MARMOT_PREFIXES = (CONTAINER_PREFIX, "/opt/marmot")
_MARMOT_PROBE = " || ".join(
    f"test -d {p}/include/Marmot || test -e {p}/lib/libMarmotCore.so"
    for p in MARMOT_PREFIXES)

_DOCKER_PROBE = (
    "mfront --version 2>&1 | grep -oE '[0-9]+\\.[0-9]+\\.[0-9]+' | head -1 "
    "| sed 's/^/mfront_version=/' ; "
    "python3 -c 'import mgis' >/dev/null 2>&1 && echo mgis=present "
    "|| echo mgis=missing ; "
    f"test -f {CONTAINER_PREFIX}/hoek_brown/libHoekBrownC2.so "
    "&& echo hoekbrown=present || echo hoekbrown=missing ; "
    f"( {_MARMOT_PROBE} ) "
    "&& echo marmot=present || echo marmot=absent"
)


def _expected_mgis(version: str) -> tuple[str, bool | None]:
    parts = (version or "").split(".")
    wanted = TFEL_MGIS_PAIRING.get(
        f"{parts[0]}.{parts[1]}" if len(parts) > 1 else version, "")
    return wanted, None


def detect_environment_in(backend: Backend, mfront_exe: str = "",
                          mgis_python: str = "", marmot_dir: str = "",
                          ttl: float = _ENV_TTL) -> dict:
    """Toolchain snapshot for the active backend (native or docker)."""
    if not backend.is_docker:
        env = detect_environment(mfront_exe, mgis_python, marmot_dir, ttl=ttl)
        env["backend"] = "native"
        env["image"] = ""
        return env

    key = "env:" + backend.image
    now = time.monotonic()
    hit = _materials_cache.get(key)
    if hit and now - hit[0] < ttl:
        return dict(hit[1])

    env = {"mfront_exe": f"docker image {backend.image or '(none)'}",
           "mfront_version": "", "mtest_exe": "mtest (in the image)",
           "mgis_version": "", "mgis_python": "", "marmot_dir": "",
           "expected_mgis": "", "pairing_ok": None,
           "backend": "docker", "image": backend.image, "hoek_brown": ""}
    if backend.image:
        try:
            proc = subprocess.run(
                docker_shell(backend, [], _DOCKER_PROBE),
                capture_output=True, text=True, timeout=180)
            for line in proc.stdout.splitlines():
                if "=" not in line:
                    continue
                k, _, v = line.strip().partition("=")
                if k == "mfront_version":
                    env["mfront_version"] = v
                elif k == "mgis":
                    env["mgis_version"] = "present" if v == "present" else ""
                elif k == "hoekbrown":
                    env["hoek_brown"] = v
                elif k == "marmot":
                    env["marmot_dir"] = "(in the image)" if v == "present" else ""
        except (OSError, subprocess.SubprocessError) as exc:
            env["error"] = str(exc)
    env["expected_mgis"], env["pairing_ok"] = _expected_mgis(
        env["mfront_version"])
    _materials_cache[key] = (now, env)
    return dict(env)


def mfront_version_in(backend: Backend) -> str:
    if not backend.is_docker:
        return mfront_version(backend.exe)
    if not backend.image:
        return ""
    try:
        proc = subprocess.run(["docker", "run", "--rm", backend.image,
                               "mfront", "--version"],
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"(\d+\.\d+\.\d+)", proc.stdout + proc.stderr)
    return m.group(1) if m else ""


def compile_behaviour_in(backend: Backend, source, out_dir, root,
                         timeout: float = 1800.0) -> dict:
    """Compile a .mfront source with the active backend.

    Docker mode mounts ``root`` (the materials directory) at /work, so the
    produced library appears on the host under ``out_dir`` — the same
    ``find_libraries`` result as the native route, plus
    ``container_library`` for later in-container introspection.
    """
    if not backend.is_docker:
        return compile_behaviour(backend.exe, source, out_dir, timeout=timeout)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {"ok": False, "log": "", "behaviour": "",
              "libraries": [], "container_library": ""}
    try:
        result["behaviour"] = behaviour_name(
            Path(source).read_text(errors="replace"))
    except (OSError, ValueError) as exc:
        result["log"] = str(exc)
        return result
    if not backend.image:
        result["log"] = ("no dfn-materials image found — build it with "
                         "docker build -f docker/materials.Dockerfile "
                         "-t dfn-materials:1.0 .")
        return result
    csrc = to_container(source, root)
    argv = docker_shell(backend, [(str(root), CONTAINER_WORKDIR)],
                        f"mfront --obuild --interface=generic {shlex.quote(csrc)}",
                        workdir=to_container(out_dir, root))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout)
        result["log"] = (proc.stdout + proc.stderr)[-200000:]
        result["ok"] = proc.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        result["log"] = f"failed to run docker: {exc}"
        return result
    if result["ok"]:
        result["libraries"] = find_libraries(out_dir, result["behaviour"])
        result["ok"] = bool(result["libraries"])
        if result["libraries"]:
            result["container_library"] = to_container(result["libraries"][0],
                                                       root)
        else:
            result["log"] += ("\n(panel) mfront reported success but no "
                              f"shared library appeared in {out_dir}")
    return result


def run_mtest_in(backend: Backend, deck, cwd=None, root=None,
                 timeout: float = 600.0) -> dict:
    """Run an MTest deck with the active backend (deck paths stay portable)."""
    deck = Path(deck)
    cwd = Path(cwd) if cwd else deck.parent
    if not backend.is_docker:
        return run_mtest(find_mtest(backend.exe), deck, cwd=cwd,
                         timeout=timeout)

    if not root:
        return {"ok": False, "cmd": "mtest (docker)",
                "log": "internal error: docker mtest needs the materials root"}
    argv = docker_shell(backend, [(str(root), CONTAINER_WORKDIR)],
                        f"mtest {shlex.quote(deck.name)}",
                        workdir=to_container(cwd, root))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout)
        ok = proc.returncode == 0
        log = proc.stdout + proc.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        ok, log = False, f"failed to run docker: {exc}"
    return {"ok": ok, "cmd": " ".join(argv), "log": log[-200000:]}


def to_container_library(library: str, root) -> str:
    """Container path of a behaviour library for docker-mode operations.

    A host path under the mounted materials root is translated; a path that
    already lives inside the image (``/work/...``, ``/opt/materials/...``) is
    returned unchanged.
    """
    if library.startswith(CONTAINER_WORKDIR + "/") \
            or library.startswith(CONTAINER_PREFIX + "/"):
        return library
    try:
        Path(library).resolve().relative_to(Path(root).resolve())
    except ValueError:
        return library
    return to_container(library, root)


def _mgis_probe_file(root) -> Path:
    """Write the MGIS probe script into the mounted materials dir."""
    probe = Path(root) / "mgis_probe.py"
    if not probe.is_file():
        probe.write_text(
            "#!/usr/bin/env python3\n"
            '"""MGIS interface probe (written by the dfn-GEOS panel)."""\n'
            + _MGIS_PROBE, encoding="utf-8")
    return probe


def mgis_introspect_in(backend: Backend, library: str, behaviour: str,
                       root=None) -> dict:
    """Load a behaviour library through MGIS (native or in the image)."""
    if not backend.is_docker:
        return mgis_introspect(backend.python, library, behaviour)
    if not root:
        return {"error": "internal error: docker introspection needs the "
                         "materials root"}
    probe = _mgis_probe_file(root)
    cprobe = to_container(probe, root)
    clib = to_container_library(library, root)
    argv = docker_shell(backend, [(str(root), CONTAINER_WORKDIR)],
                        " ".join(["python3", shlex.quote(cprobe),
                                  shlex.quote(clib), shlex.quote(behaviour)]))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=180)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"error": f"failed to run docker: {exc}"}
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (proc.stderr or proc.stdout or "no output")[-2000:]}
    return data


def list_prefix_libraries_in(backend: Backend, limit: int = 300,
                             ttl: float = _MATERIALS_IMAGE_TTL) -> list:
    """Behaviour libraries available to the active backend.

    Native: scanned from the install prefixes (host paths).
    Docker: listed from the image's prefix (container paths — introspection
    then runs inside the same image).
    """
    if not backend.is_docker:
        return list_prefix_libraries(limit)

    key = "libs:" + backend.image
    now = time.monotonic()
    hit = _materials_cache.get(key)
    if hit and now - hit[0] < ttl:
        return json.loads(hit[1])[:limit]
    libs: dict[str, str] = {}
    if backend.image:
        try:
            proc = subprocess.run(
                docker_shell(backend, [],
                             f"ls -1 {CONTAINER_GALLERY_LIB}/lib*.so "
                             "2>/dev/null || true"),
                capture_output=True, text=True, timeout=180)
            for line in proc.stdout.splitlines():
                p = line.strip()
                if not p or not p.startswith(CONTAINER_GALLERY_LIB):
                    continue
                stem = Path(p).stem
                if any(stem.startswith(x) for x in _NON_BEHAVIOUR):
                    continue
                name = stem[3:] if stem.lower().startswith("lib") else stem
                libs.setdefault(name, p)
        except (OSError, subprocess.SubprocessError):
            libs = {}
    _materials_cache[key] = (now, json.dumps(sorted(libs.items())))
    return sorted(libs.items())[:limit]


def hoek_brown_library_in(backend: Backend, root) -> tuple[str, bool]:
    """Library path for the Hoek–Brown verification deck, and whether it exists.

    Native: a library under the materials directory. Docker: anything the
    panel compiled under /work, else the copy baked into the image (the
    image's build-time smoke test guarantees its presence).
    """
    if not backend.is_docker:
        lib = find_behaviour_library(
            [Path(root) / "hoek_brown",
             Path(root) / "compiled" / HOEK_BROWN["behaviour"]],
            HOEK_BROWN["behaviour"])
        return lib, bool(lib)

    work_candidates = [
        f"{CONTAINER_WORKDIR}/hoek_brown/libHoekBrownC2.so",
        f"{CONTAINER_WORKDIR}/compiled/HoekBrownC2/src/libBehaviour.so",
    ]
    for cand in work_candidates:
        if to_host(cand, root).is_file():
            return cand, True
    return f"{CONTAINER_PREFIX}/hoek_brown/libHoekBrownC2.so", bool(backend.image)


def hoek_brown_source_dir(home: Path) -> Path:
    return materials_root(home) / "hoek_brown"


def hoek_brown_present(home: Path) -> Path | None:
    src = hoek_brown_source_dir(home) / HOEK_BROWN["source_name"]
    return src if src.is_file() else None


def fetch_hoek_brown(home: Path, timeout: float = 60.0) -> Path:
    """Download the OpenGeoSys Hoek–Brown MFront source (BSD-3-Clause)."""
    dest_dir = hoek_brown_source_dir(home)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / HOEK_BROWN["source_name"]
    req = urllib.request.Request(
        HOEK_BROWN["source_url"],
        headers={"User-Agent": "dfn-geos-workbench/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    if b"@Behaviour" not in data:
        raise ValueError("downloaded file does not look like an MFront source")
    dest.write_bytes(data)
    (dest_dir / "README.txt").write_text(
        f"source: {HOEK_BROWN['source_url']}\n"
        f"license: {HOEK_BROWN['license']}\n"
        f"reference: {HOEK_BROWN['reference']}\n",
        encoding="utf-8")
    return dest
