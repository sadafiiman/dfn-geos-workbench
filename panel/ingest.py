"""Upload ingestion: safe ZIP extraction and input auto-detection.

Used by the panel's "Quick process" page so a user can drop a ZIP (or a few
files) and have the correct pipeline stage(s) run automatically.

Recognised content
------------------
* dfnWorks **outputs**      -> ``full_mesh.inp``, ``params.txt``, ``poly_info.dat``,
  ``materialid.dat``, ``polys/``, optional ``dfm_mesh/dfm_tet_mesh.inp`` + facets
* dfnWorks **driver/inputs** -> ``dfn_driver.py``, ``input_generator.dat``,
  ``case_params.json``
* **GEOS case**             -> ``*.xml`` alone (self-contained decks such as the
  EDFM one the panel generates) or with ``*.vtm`` / ``*.vtu`` / ``*.vtp``

Typical actions produced
------------------------
``convert``  : dfnWorks outputs are present  -> run the converter
``dfn_mesh`` : only inputs/driver present    -> run dfnWorks, then convert
``geos``     : a GEOS XML deck is present    -> run GEOS on that exact deck
``full``     : nothing recognisable          -> dfnWorks -> convert -> GEOS
"""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath

DFN_OUTPUT_HINTS = ("full_mesh.inp", "params.txt", "poly_info.dat",
                    "materialid.dat", "intersection_list.dat")
DFN_DRIVER_HINTS = ("dfn_driver.py", "input_generator.dat",
                    "case_params.json", "input_generator_clean.dat")
MESH_SUFFIXES = (".vtm", ".vtu", ".vtp", ".vti", ".exo", ".e", ".msh")


def is_runnable_deck(path: Path) -> bool:
    """True for a standalone GEOS deck (not a fragment included by another)."""
    stem = path.stem.lower()
    if stem.endswith("_base") or stem.endswith("-base"):
        return False
    try:
        head = path.read_text(errors="ignore")[:8000]
    except OSError:
        return False
    return re.search(r"<Problem[\s>]", head) is not None


_INCLUDE_FILE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')


def included_deck_names(root: Path) -> set[Path]:
    """Resolved paths of the XML decks that another deck ``<Included>``.

    A GEOS example is often ``something.xml`` + ``base.xml``; the include has no
    naming convention to go by, so the only reliable test for "this file is a
    fragment" is that some other deck points at it.  Used to keep
    :func:`pick_deck` (upload) and the run stage from executing the fragment.
    """
    found: set[Path] = set()
    root = Path(root)
    if not root.is_dir():
        return found
    for xml in root.rglob("*.xml"):
        try:
            text = xml.read_text(errors="ignore")
        except OSError:
            continue
        for ref in _INCLUDE_FILE_RE.findall(text):
            ref = ref.strip()
            if not ref.lower().endswith(".xml"):
                continue
            target = (xml.parent / ref)
            if target.is_file():
                found.add(target.resolve())
    return found


def runnable_decks(files: list[str], root: Path) -> list[str]:
    """Relative paths of standalone GEOS decks, ``<Included>`` fragments out.

    A GEOS example is routinely a main deck plus a fragment (``kirsch.xml`` +
    ``base.xml``), and the fragment's name need not announce itself: GEOS' own
    examples call it ``base.xml``, which no ``*_base`` suffix rule catches.  The
    only reliable exclusion is "another deck includes it".
    """
    root = Path(root)
    fragments = included_deck_names(root)
    return [rel for rel in files
            if rel.lower().endswith(".xml")
            and is_runnable_deck(root / rel)
            and (root / rel).resolve() not in fragments]


def pick_deck(files: list[str], root: Path) -> str:
    """Choose the most likely runnable GEOS deck among relative paths."""
    if not any(f.lower().endswith(".xml") for f in files):
        return ""

    def rank(rel: str) -> tuple:
        name = Path(rel).name.lower()
        return (0 if name.startswith("geos_dfn_") else 1,
                0 if name.endswith("_edfm.xml") else 1,
                len(Path(rel).parts), rel)

    for rel in sorted(runnable_decks(files, root), key=rank):
        return rel
    # Only fragments were uploaded (``*_base.xml`` or decks included by one):
    # better to store no deck and let the run stage explain it than to execute
    # a ``base.xml`` that has no <Mesh>.
    return ""


def safe_extract_zip(zip_bytes: bytes, dest: Path) -> list[str]:
    """Extract a ZIP into ``dest``, ignoring unsafe paths. Returns rel paths.

    A single common top-level folder is stripped (the usual "zip -r folder"
    layout) so that contents land directly in the destination.
    """
    written: list[str] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        names = [[p for p in PurePosixPath(i.filename).parts
                  if p not in ("", ".", "..")] for i in infos]
        # strip a shared leading directory
        strip = 0
        if names and all(len(n) > 1 for n in names):
            first = names[0][0]
            if all(n[0] == first for n in names):
                strip = 1
        for info, parts in zip(infos, names):
            parts = parts[strip:]
            if not parts:
                continue
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            written.append("/".join(parts))
    return written


def place_loose_files(files, dest: Path) -> list[str]:
    """Save uploaded loose files, routing dfnWorks outputs into ``output/``."""
    written = []
    for _field, filename, data in files:
        if not filename:
            continue
        name = Path(filename).name
        sub = "output" if name in DFN_OUTPUT_HINTS or name.endswith(".dat") \
            else ""
        target = dest / sub / name if sub else dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append("/".join(p for p in (sub, name) if p))
    return written


def detect_action(files: list[str], geos_configured: bool,
                  case_dir: Path | None = None) -> dict:
    """Inspect extracted/uploaded relative paths and choose a pipeline."""
    low = [f.lower() for f in files]
    has_dfm = any(f.endswith("dfm_tet_mesh.inp") for f in low)
    has_dfn_out = any(Path(f).name in DFN_OUTPUT_HINTS for f in low)
    has_driver = any(Path(f).name in DFN_DRIVER_HINTS for f in low)
    has_deck = any(f.endswith(".xml") for f in low) and (
        case_dir is None or bool(runnable_decks(files, Path(case_dir))))
    has_mesh = any(f.endswith(MESH_SUFFIXES) for f in low)

    if has_dfm or has_dfn_out:
        action, why = "convert", ("found dfnWorks mesh outputs"
                                  + (" (conforming DFM mesh)" if has_dfm
                                     else " (DFN surface mesh)"))
    elif has_deck:
        action, why = "geos", ("found a GEOS input deck"
                               + ("" if has_mesh else
                                  " (self-contained: no mesh files needed)"))
    elif has_driver:
        action, why = "full", "found dfnWorks input/driver files"
    elif any(f.endswith(".xml") for f in low):
        action, why = "geos", ("found GEOS XML but no runnable deck "
                               "(only <Included> fragments?)")
    elif has_mesh:
        action, why = "full", ("found a mesh file (running the full pipeline "
                               "on that mesh)")
    else:
        action, why = "full", "no recognisable inputs (running the full pipeline)"

    chain = _chain_for(action, geos_configured)
    deck = pick_deck(files, Path(case_dir)) if case_dir else ""
    return {"action": action, "reason": why, "chain": chain, "deck": deck,
            "has_dfm": has_dfm, "has_dfn_outputs": has_dfn_out,
            "has_geos_xml": any(f.endswith(".xml") for f in low)}


def _chain_for(action: str, geos_configured: bool) -> list[str]:
    if action == "full":
        chain = ["dfn_mesh", "convert_to_geos"]
        if geos_configured:
            chain.append("run_geos")
        return chain
    if action == "convert":
        return ["convert_to_geos"]
    if action == "geos":
        return ["run_geos"]
    return []


def resolve_dfn_outputs(case_dir: Path) -> tuple[Path | None, Path | None]:
    """Locate (dfm_dir, job_dir) anywhere under a case directory.

    Returns the directory containing ``dfm_tet_mesh.inp`` (if present) and the
    dfnWorks job directory (containing ``params.txt`` / ``polys/``).
    """
    dfm_dir = None
    for p in sorted(case_dir.rglob("dfm_tet_mesh.inp")):
        dfm_dir = p.parent
        break
    job_dir = None
    for p in sorted(case_dir.rglob("params.txt")):
        if (p.parent / "polys").is_dir() or \
                (p.parent / "full_mesh.inp").exists():
            job_dir = p.parent
            break
    if job_dir is None:
        for p in sorted(case_dir.rglob("full_mesh.inp")):
            job_dir = p.parent
            break
    return dfm_dir, job_dir


def find_full_mesh(case_dir: Path) -> Path | None:
    """The final dfnWorks surface mesh: ``output/full_mesh.inp`` if present,
    else the shallowest ``full_mesh.inp`` anywhere in the case."""
    case_dir = Path(case_dir)
    preferred = case_dir / "output" / "full_mesh.inp"
    if preferred.is_file():
        return preferred
    hits = sorted((p for p in case_dir.rglob("full_mesh.inp") if p.is_file()),
                  key=lambda p: (len(p.relative_to(case_dir).parts),
                                 str(p)))
    return hits[0] if hits else None


def dfnworks_output_files(case_dir: Path) -> list[tuple[Path, str]]:
    """Every dfnWorks run artifact as (absolute path, archive name) pairs.

    Prefers the whole ``output/`` folder; for uploaded/extracted layouts it
    falls back to the located dfnWorks job directory (plus a DFM mesh
    directory that lives outside it).  LaGriT scratch files (``*.lg``) are
    excluded.
    """
    case_dir = Path(case_dir)
    roots: list[tuple[Path, str]] = []
    out_dir = case_dir / "output"
    if out_dir.is_dir():
        roots.append((out_dir, "output"))
        covered: Path | None = out_dir
    else:
        dfm_dir, job_dir = resolve_dfn_outputs(case_dir)
        if job_dir is not None:
            roots.append((job_dir, "" if job_dir == case_dir else "output"))
            covered = job_dir
        else:
            covered = None
        if dfm_dir is not None and dfm_dir != covered \
                and covered not in dfm_dir.parents:
            roots.append((dfm_dir, "output/dfm_mesh"))

    files: dict[str, Path] = {}
    for base, prefix in roots:
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.suffix == ".lg":
                continue
            rel = p.relative_to(base).as_posix()
            arc = rel if prefix == "" else f"{prefix}/{rel}"
            files.setdefault(arc, p)
    return sorted(((p, arc) for arc, p in files.items()), key=lambda t: t[1])


# meshes a case may run GEOS on instead of its generated box (route B): these
# are the files a VTK-aware solver reads
UPLOAD_MESH_EXTS = {".vtu", ".vtm", ".vtk", ".pvtu", ".inp", ".exo", ".msh"}
# stored in a case's params as matrix_mesh when the user *chose* the generated
# box even though a mesh is uploaded; absent means "use the single upload"
GENERATED_BOX = "none"


# a measured extent is cached beside the case (a job thread cannot write the
# panel database, and asking the user to press a button per case is worse)
MATRIX_BOX_FILE = "matrix_box.json"


def matrix_box_of(params: dict, case_dir: Path) -> list[float]:
    """The mesh extent: the case's own value first, else the measured cache."""
    box = (params or {}).get("matrix_box") or []
    if len(box) == 6:
        try:
            return [float(v) for v in box]
        except (TypeError, ValueError):
            pass
    path = Path(case_dir) / MATRIX_BOX_FILE
    if path.is_file():
        try:
            import json as _json
            box = _json.loads(path.read_text()).get("matrix_box") or []
            if len(box) == 6:
                return [float(v) for v in box]
        except (OSError, ValueError, AttributeError):
            pass
    return []


def write_matrix_box(case_dir: Path, box: list[float]) -> None:
    """Cache a measured extent for later stages (and for the case page)."""
    import json as _json
    try:
        (Path(case_dir) / MATRIX_BOX_FILE).write_text(
            _json.dumps({"matrix_box": [float(v) for v in box]}, indent=2))
    except OSError:
        pass


def matrix_mesh_choice(params: dict, case_dir: Path) -> str:
    """The mesh a case will run on: an explicit choice, else the single upload."""
    stored = str((params or {}).get("matrix_mesh") or "").strip()
    if stored == GENERATED_BOX:
        return ""
    if stored:
        return stored
    cands = upload_meshes(case_dir)
    return cands[0] if len(cands) == 1 else ""
_MESH_STAGE_DIRS = ("output", "logs", "geos_case", "dfn_edfm")
# mesh_probe/ holds the panel's own copy of the mesh while it measures the
# extent, so it must never count as a second upload (that would defeat the
# "exactly one mesh -> use it" rule)
_PANEL_DIRS = ("mesh_probe",)


def _is_geos_result_mesh(case_dir: Path, p: Path) -> bool:
    """True when a mesh-looking file is really a GEOS output timeseries.

    GEOS writes its VTK output as ``<plotRoot>.pvd`` plus ``<plotRoot>/00000N.../
    *.vtu|.vtm``.  Those are results, not an uploaded matrix mesh: counting
    them made a run-geos-only sample claim "a mesh is uploaded here but not
    used as the matrix".
    """
    rel = p.relative_to(case_dir)
    for i in range(1, len(rel.parts)):
        anc = case_dir.joinpath(*rel.parts[:i])
        if (case_dir / f"{anc.name}.pvd").is_file() or \
                (anc / f"{anc.name}.pvd").is_file() or \
                any(anc.glob("*.pvd")):
            return True
    if any(part.isdigit() and len(part) >= 4 for part in rel.parts[:-1]):
        return True
    return False


def upload_meshes(case_dir: Path) -> list[str]:
    """Mesh files the *user* put in a case, relative paths, stage outputs out."""
    case_dir = Path(case_dir)
    out: list[str] = []
    if not case_dir.is_dir():
        return out
    for p in sorted(case_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in UPLOAD_MESH_EXTS:
            continue
        rel = p.relative_to(case_dir).as_posix()
        top = rel.split("/")[0]
        if top in _MESH_STAGE_DIRS[:2] + _PANEL_DIRS \
                or top.startswith(("geos_case", "dfn_edfm")):
            continue
        if _is_geos_result_mesh(case_dir, p):
            continue
        out.append(rel)
    return out
