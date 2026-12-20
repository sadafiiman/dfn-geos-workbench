"""The dfn-GEOS Workbench web panel — standard library only.

Run with:  python run_panel.py [--port 8765]

Features
--------
* Cases: create dfnWorks/GEOS projects with parameters (domain, fracture
  families or user fractures, mesh resolution, seed...).
* Pipelines: one-click jobs — dfnWorks generation+meshing (native or via the
  official docker image), dfnWorks→GEOS conversion, GEOS run.
* File management: upload inputs, browse/download/preview every file of a
  case, artifacts registered automatically after each job.
* Live job logs with auto-refresh.
* Settings: paths to dfnWorks, LaGriT, GEOS, execution backends.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import Config
from .db import Database
from . import render as R
from . import dfn_input
from . import ingest
from . import materials as MAT
from . import constitutive as CONST
from . import preview as PV
from . import regions as RG
from . import chat
from . import chat_ui as CUI
from .jobs import (BLOCKED_STATUSES, STAGE_CONVERT, STAGE_DFN_MESH,
                   STAGE_GEOS_RUN, JobRunner, _resolve_deck)
from .pipeline import DEFAULT_FAMILIES
from workbench import (catalog as WCAT, compat as WCOMPAT, registries as WREG)

PKG_DIR = Path(__file__).resolve().parent
WORKBENCH = PKG_DIR.parent
MAX_UPLOAD = 512 * 1024 * 1024
TEXT_EXTS = {".txt", ".dat", ".xml", ".inp", ".uge", ".md", ".json", ".log",
             ".py", ".csv", ".mlgi", ".lgi", ".yaml", ".yml", ".sty", ".h5s"}

# These are text, but they are not readable data — they describe 3-D meshes
# and time series that only a mesh viewer (ParaView/VisIt) can draw.
MESH_EXTS = {".pvd", ".vtm", ".vtu", ".vtp", ".vtk", ".pvtu", ".pvtk"}

_STAGE_LABELS = {
    STAGE_DFN_MESH: ("1 · dfnWorks mesh", "dfnGen → LaGriT → full_mesh"),
    STAGE_CONVERT: ("2 · Convert → GEOS", "VTK multi-block + XML decks"),
    STAGE_GEOS_RUN: ("3 · Run GEOS", "single-phase fracture flow"),
}

# ---------------------------------------------------------------- DFN editor --
# "Size" changes meaning with the radius distribution (see _family_row_html).
_FAMILY_DIST_HELP = (
    "Size depends on the distribution: <b>constant</b> → size itself · "
    "<b>log_normal</b> → log mean (SD = log std) · <b>tpl</b> → alpha · "
    "<b>exp</b> → exp mean. Min/Max bound the sampled sizes. Probabilities "
    "are relative weights (they don't need to sum to 1 — dfnGen rescales "
    "them); the fracture count comes from “Number of fractures” (nPoly). "
    "<b>Kappa</b> is the Fisher orientation concentration — leave blank for "
    "dfnWorks' default of 20 (one value per family is required).")

_BLANK_FAMILY = {"shape": "rect", "distribution": "constant",
                 "constant": 2.0, "aspect": 1.0, "probability": 1.0,
                 "trend": 0.0, "plunge": 0.0, "beta_distribution": 0,
                 "beta": 0.0}


from .ingest import (GENERATED_BOX, matrix_mesh_choice,
                     upload_meshes)   # route-B helpers
_BOX_FIELDS = ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax")


def matrix_mesh_card(case_id: int, params: dict, case_dir: Path) -> str:
    """Let a case run on the *uploaded* mesh instead of the generated box.

    A case with exactly one uploaded mesh uses it automatically (the choice can
    be overridden with ``matrix_mesh = "none"``); the extent is measured by the
    panel, or by GEOS when the file is one only VTK can read.
    """
    candidates = upload_meshes(case_dir)
    stored = str(params.get("matrix_mesh") or "").strip()
    choice = matrix_mesh_choice(params, case_dir)
    auto = choice if (choice and not stored) else ""
    box = [str(v) for v in (params.get("matrix_box") or [])][:6]
    box += [""] * (6 - len(box))
    box_set = bool(choice) and all(str(v).strip() for v in box)

    opts = [f'<option value="{GENERATED_BOX}"'
            f'{" selected" if stored == GENERATED_BOX else ""}>'
            f"generated box (the default)</option>"]
    if choice and choice not in candidates:
        opts.append(f'<option value="{R.esc(choice)}" selected>'
                    f'{R.esc(choice)}</option>')
    for c in candidates:
        opts.append(f'<option value="{R.esc(c)}"'
                    f'{" selected" if c == choice else ""}>{R.esc(c)}'
                    f'{" (used automatically)" if c == auto else ""}</option>')
    inputs = "".join(
        f'<label class="box-field">{R.esc(name)}'
        f'<input name="{name}" value="{R.esc(box[i])}" size="10"></label>'
        for i, name in enumerate(_BOX_FIELDS))

    measure = ""
    if not box_set:
        target = choice or (candidates[0] if candidates else "")
        measure = (f'<form method="post" action="/case/{case_id}/matrix-extent"'
                   f' class="inline-measure"><input type="hidden"'
                   f' name="matrix_mesh" value="{R.esc(target)}">'
                   f'<button class="btn">📐 Read the extent</button></form>')

    banner = ""
    if candidates and not choice:
        banner = (f'<div class="card warn-card"><b>GEOS will run a generated '
                  f'box (a cube).</b> A mesh is uploaded here but not used as '
                  f'the matrix — choose it below (its extent is measured for '
                  f'you) so the result is your model.</div>')
    elif choice and not box_set:
        banner = (f'<div class="card warn-card">⚠ <code>{R.esc(choice)}</code> '
                  f'is the matrix but its extent is unknown, so <i>Convert → '
                  f'GEOS</i> would stop. {measure}</div>')
    elif choice and auto:
        banner = (f'<div class="card warn-card"><b>{R.esc(choice)}</b> is used '
                  f'automatically (the only mesh uploaded here)'
                  f'{"" if box_set else " — read its extent to finish"}.</div>')
    return banner + f"""
    <details class="card" {"open" if candidates or stored else ""}>
      <summary><b>Matrix mesh — run GEOS on a mesh you uploaded</b>
        {f"· <code>{R.esc(choice)}</code>" if choice else "· generated box"}</summary>
      <p class="muted">The default matrix is a generated Cartesian box, which is
      why a run can come back as a cube. Pick an uploaded mesh and the deck is
      built on <b>your</b> mesh, with the fracture network placed inside its
      extent.</p>
      <form method="post" action="/case/{case_id}/matrix" class="stack">
        <label>Matrix mesh
          <select name="matrix_mesh">{"".join(opts)}</select></label>
        <div class="box-grid">{inputs}</div>
        <p class="muted">The mesh's extent
          (<code>xmin xmax ymin ymax zmin zmax</code>) — press
          <i>Read the extent</i> and the panel measures it: directly when it can
          read the file, otherwise by letting GEOS read it and write an ASCII
          copy.</p>
        <button class="btn primary">Save</button>
      </form>
      <div class="btn-row">{measure}</div>
    </details>
    """


def _matrix_message(case_id: int, heading: str, detail: str,
                    extra: str = "") -> str:
    """A small page for a mesh/measurement problem (no silent failure)."""
    return f"""
    <div class="card"><h2>{R.esc(heading)}</h2>
      <p>{detail}</p>{extra}
      <p><a class="btn" href="/case/{case_id}">← back to the case</a></p></div>
    """


def default_params() -> dict:
    """The parameter set a brand-new case gets; also used by the editor's
    “↺ Reset to defaults” button so both stay in sync."""
    return {
        "domain": [6.0, 6.0, 6.0],
        "h": 0.35,
        "seed": 42,
        "ncpu": 4,
        "mesh_dfm": True,
        "n_poly": 24,
        "boundary_faces": [1, 1, 0, 0, 0, 0],
        "ignore_boundary_faces": True,
        "families": [dict(f) for f in DEFAULT_FAMILIES],
        "fractures": [],
    }


def _g(value, default: str = "") -> str:
    """Render a number for an <input value=...> (%g), or the default."""
    if value is None or value == "":
        return default
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _num_field(form: dict, key: str, label: str, errors: list,
               cast=float, default=None):
    raw = (form.get(key) or "").strip()
    if raw == "":
        return default
    try:
        return cast(raw)
    except ValueError:
        errors.append(f"{label}: “{R.esc(raw)}” is not a number")
        return default


def _parse_vec3(raw: str, default, label: str, errors: list) -> list:
    raw = (raw or "").strip().strip("{}")
    if not raw:
        return list(default)
    parts = [p for p in re.split(r"[,;\s]+", raw) if p]
    if len(parts) != 3:
        errors.append(f"{label}: need 3 numbers x,y,z (got “{R.esc(raw)}”)")
        return list(default)
    try:
        return [float(p) for p in parts]
    except ValueError:
        errors.append(f"{label}: “{R.esc(raw)}” is not a list of numbers")
        return list(default)


def _family_from_form(form: dict, i: int, errors: list) -> dict | None:
    """One fracture-family row (fields ``fam<i>_*``) -> family dict."""
    label = f"Family {i + 1}"
    dist = form.get(f"fam{i}_dist") or "constant"
    if dist not in ("constant", "log_normal", "tpl", "exp"):
        dist = "constant"
    fam: dict = {"shape": form.get(f"fam{i}_shape") or "rect",
                 "distribution": dist}
    size = _num_field(form, f"fam{i}_size", f"{label} size", errors)
    if size is not None:
        if dist == "constant":
            fam["constant"] = size
        elif dist == "log_normal":
            fam["log_mean"] = size
        elif dist == "tpl":
            fam["alpha"] = size
        else:
            fam["exp_mean"] = size
    if dist == "log_normal":
        sd = _num_field(form, f"fam{i}_sd", f"{label} log std", errors)
        if sd is not None:
            fam["log_std"] = sd
    mn = _num_field(form, f"fam{i}_min", f"{label} min", errors)
    mx = _num_field(form, f"fam{i}_max", f"{label} max", errors)
    if dist != "constant":
        if mn is not None:
            fam["min_radius"] = mn
        if mx is not None:
            fam["max_radius"] = mx
    for key, dkey in (("aspect", "aspect"), ("prob", "probability"),
                      ("trend", "trend"), ("plunge", "plunge")):
        v = _num_field(form, f"fam{i}_{key}", f"{label} {key}", errors)
        if v is not None:
            fam[dkey] = v
    kappa = _num_field(form, f"fam{i}_kappa", f"{label} kappa", errors)
    if kappa is not None:
        fam["kappa"] = kappa
    if form.get(f"fam{i}_bd"):
        fam["beta_distribution"] = 1
        beta = _num_field(form, f"fam{i}_beta", f"{label} beta", errors,
                          default=0.0)
        fam["beta"] = beta if beta is not None else 0.0
    else:
        fam["beta_distribution"] = 0
        fam["beta"] = 0.0
    return fam


def _uf_from_form(form: dict, i: int, errors: list) -> dict | None:
    """One user-fracture row (fields ``uf<i>_*``) -> fracture dict, or None
    when the row was left untouched."""
    label = f"Fracture {i + 1}"
    raw_r = (form.get(f"uf{i}_radii") or "").strip()
    raw_c = (form.get(f"uf{i}_ctr") or "").strip()
    raw_n = (form.get(f"uf{i}_nrm") or "").strip()
    if not (raw_r or raw_c or raw_n):
        return None
    uf: dict = {"shape": form.get(f"uf{i}_shape") or "rect"}
    try:
        uf["radii"] = float(raw_r) if raw_r else 0.5
    except ValueError:
        errors.append(f"{label}: radius “{R.esc(raw_r)}” is not a number")
        uf["radii"] = 0.5
    aspect = (form.get(f"uf{i}_aspect") or "").strip()
    if aspect:
        try:
            uf["aspect_ratio"] = float(aspect)
        except ValueError:
            errors.append(f"{label}: aspect “{R.esc(aspect)}” is not a number")
    uf["translation"] = _parse_vec3(raw_c, [0.0, 0.0, 0.0],
                                    f"{label} center", errors)
    uf["normal"] = _parse_vec3(raw_n, [0.0, 0.0, 1.0],
                               f"{label} normal", errors)
    perm = (form.get(f"uf{i}_perm") or "").strip()
    if perm:
        try:
            uf["permeability"] = float(perm)
        except ValueError:
            errors.append(f"{label}: permeability “{R.esc(perm)}” is not a "
                          "number")
    return uf


def _params_from_form(form: dict, base: dict) -> tuple[dict, list[str]]:
    """Merge an *Edit DFN* form over the saved case parameters."""
    errors: list[str] = []
    p = dict(base or {})
    p.pop("dfn_unmapped", None)
    p.pop("dfn_notes", None)
    p.pop("dfn_source", None)

    dom = [_num_field(form, k, lbl, errors)
           for k, lbl in (("dx", "Domain X"), ("dy", "Domain Y"),
                          ("dz", "Domain Z"))]
    if all(v is not None for v in dom):
        p["domain"] = [float(v) for v in dom]
    h = _num_field(form, "h", "Mesh h", errors)
    if h is not None:
        p["h"] = h
    seed = _num_field(form, "seed", "Seed", errors, int)
    if seed is not None:
        p["seed"] = seed
    ncpu = _num_field(form, "ncpu", "Threads", errors, int)
    if ncpu is not None:
        p["ncpu"] = max(1, ncpu)
    n_poly_raw = _num_field(form, "n_poly", "Number of fractures", errors, int)
    # blank = the driver default of 24; explicit values must be valid later
    n_poly = int(n_poly_raw) if n_poly_raw is not None else 24

    bf_raw = (form.get("boundary_faces") or "").strip().strip("{}")
    if bf_raw:
        parts = [x for x in re.split(r"[,\s]+", bf_raw) if x]
        try:
            bfaces = [int(float(x)) for x in parts]
        except ValueError:
            bfaces = []
        if len(bfaces) == 6:
            p["boundary_faces"] = bfaces
        else:
            errors.append("Boundary faces: need six 0/1 values, e.g. "
                          "1,1,0,0,0,0")
    p["ignore_boundary_faces"] = bool(form.get("ignore_boundary_faces"))
    p["mesh_dfm"] = bool(form.get("mesh_dfm"))

    try:
        fam_count = min(int(form.get("fam_count") or 0), 200)
    except ValueError:
        fam_count = 0
    p["families"] = [f for i in range(fam_count)
                     if not form.get(f"fam{i}_del")
                     and (f := _family_from_form(form, i, errors)) is not None]
    try:
        uf_count = min(int(form.get("uf_count") or 0), 500)
    except ValueError:
        uf_count = 0
    p["fractures"] = [f for i in range(uf_count)
                      if not form.get(f"uf{i}_del")
                      and (f := _uf_from_form(form, i, errors)) is not None]

    # nPoly only matters when the driver uses stochastic families (families
    # present, or the default families when there are no user fractures).
    # dfnGen rejects nPoly = 0, so require >= 1 there.
    stochastic = bool(p["families"]) or not p["fractures"]
    if stochastic and n_poly < 1:
        errors.append("Number of fractures (nPoly): must be at least 1 "
                      "(leave blank for the default of 24)")
    else:
        p["n_poly"] = n_poly
    return p, errors


def _family_row_html(i: int, fam: dict) -> str:
    dist = fam.get("distribution", "constant")

    def val(*keys):
        for k in keys:
            v = fam.get(k)
            if v not in (None, ""):
                return _g(v)
        return ""

    size = {"constant": val("constant"), "log_normal": val("log_mean"),
            "tpl": val("alpha"), "exp": val("exp_mean")}.get(dist, "")
    opts = "".join(
        f'<option value="{d}"{" selected" if d == dist else ""}>{lbl}</option>'
        for d, lbl in (("constant", "constant"), ("log_normal", "log_normal"),
                       ("tpl", "tpl (power-law)"), ("exp", "exponential")))
    shapes = "".join(
        f'<option value="{s}"{" selected" if s == fam.get("shape", "rect") else ""}>{s}</option>'
        for s in ("rect", "ell"))
    return f"""<tr>
      <td><select name="fam{i}_shape">{shapes}</select></td>
      <td><select name="fam{i}_dist">{opts}</select></td>
      <td><input name="fam{i}_size" value="{size}"></td>
      <td><input name="fam{i}_sd" value="{_g(fam.get('log_std'))}"></td>
      <td><input name="fam{i}_min" value="{_g(fam.get('min_radius'))}"></td>
      <td><input name="fam{i}_max" value="{_g(fam.get('max_radius'))}"></td>
      <td><input name="fam{i}_aspect" value="{_g(fam.get('aspect'))}"></td>
      <td><input name="fam{i}_prob" value="{_g(fam.get('probability'))}"></td>
      <td><input name="fam{i}_trend" value="{_g(fam.get('trend'))}"></td>
      <td><input name="fam{i}_plunge" value="{_g(fam.get('plunge'))}"></td>
      <td><input name="fam{i}_kappa" value="{_g(fam.get('kappa'))}"
           placeholder="20"
           title="Fisher kappa — orientation concentration (blank = default 20)"></td>
      <td><input type="checkbox" name="fam{i}_bd"
           {"checked" if fam.get("beta_distribution") else ""}></td>
      <td><input name="fam{i}_beta" value="{_g(fam.get('beta'))}"></td>
      <td><input type="checkbox" name="fam{i}_del" title="remove row"></td>
    </tr>"""


def _uf_row_html(i: int, uf: dict) -> str:
    def vec(key, default):
        v = uf.get(key)
        if not v:
            return default
        return ",".join(_g(x) for x in v)

    shapes = "".join(
        f'<option value="{s}"{" selected" if s == uf.get("shape", "rect") else ""}>{s}</option>'
        for s in ("rect", "ell", "poly"))
    return f"""<tr>
      <td><select name="uf{i}_shape">{shapes}</select></td>
      <td><input name="uf{i}_radii" value="{_g(uf.get('radii'))}"></td>
      <td><input name="uf{i}_aspect" value="{_g(uf.get('aspect_ratio'))}"></td>
      <td><input name="uf{i}_ctr" value="{vec('translation', '')}"></td>
      <td><input name="uf{i}_nrm" value="{vec('normal', '')}"></td>
      <td><input name="uf{i}_perm" value="{_g(uf.get('permeability'))}"></td>
      <td><input type="checkbox" name="uf{i}_del" title="remove row"></td>
    </tr>"""


def _materials_backend(c: Config) -> "MAT.Backend":
    """The active material backend: native tools, or the docker image."""
    return MAT.resolve_backend(c["materials_backend"],
                               c["materials_docker_image"],
                               c["mfront_exe"], c["mgis_python"])


def _schema_path() -> Path | None:
    """The installed GEOS ``schema.xsd`` (built-in model registry source)."""
    for cand in (WORKBENCH.parent / "GEOS" / "src" / "coreComponents" /
                 "schema" / "schema.xsd",
                 WORKBENCH / "geos-extension" / "schema.xsd",
                 Path("/opt/geos/share/schema.xsd")):
        if cand.is_file():
            return cand
    return None


_registry_cache: dict = {}


def unified_registry(c: Config) -> list:
    """Every model the panel can offer (built-in, Marmot, MFront)."""
    key = (str(_schema_path()), c["marmot_dir"], c["materials_backend"])
    if key in _registry_cache:
        return _registry_cache[key]
    from . import mfront_catalog as CAT
    reg = WREG.unified_registry(
        xsd_path=_schema_path(),
        marmot_prefix=MAT.detect_marmot(c["marmot_dir"]) or None,
        mfront_libs=[Path(p).parent for _n, p in MAT.list_prefix_libraries()[:1]]
        if MAT.list_prefix_libraries() else None,
        mfront_catalog=CAT.CATALOG)
    _registry_cache[key] = reg
    return reg


_COMPAT_BADGE = {"compatible": "badge badge-done",
                 "limited": "badge badge-running",
                 "incompatible": "badge badge-failed"}


def compat_card(case: dict, deck: Path | None,
                registry: list | None = None) -> str:
    """Up-front (sample × family) verdicts for the deck, as badges."""
    if not deck or not Path(deck).is_file():
        return ""
    try:
        cat = WCAT.load_catalog(Path(deck))
    except Exception as exc:  # noqa: BLE001 - never break the page
        return (f'<div class="card"><h3>Compatibility</h3>'
                f'<p class="warn">could not analyse the deck: {R.esc(exc)}</p>'
                '</div>')
    rows = []
    for fam, label in (("builtin", "Built-in GEOS"), ("marmot", "Marmot"),
                       ("mfront", "MFront")):
        model = None
        if fam == "marmot" and registry:
            mid = (case.get("params") or {}).get("marmot_model")
            model = next((d for d in registry if d.id == mid), None)
        v = WCOMPAT.evaluate(cat, fam, model)
        badge = _COMPAT_BADGE.get(v.verdict, "badge")
        rows.append(
            f'<tr><td>{R.esc(label)}</td>'
            f'<td><span class="{badge}">{R.esc(v.verdict)}</span></td>'
            f'<td class="muted">{R.esc(v.reason)} — {R.esc(v.message)}</td></tr>')
    mesh = cat.mesh.get("type") or "?"
    info = (f"{len(cat.regions)} region(s), {len(cat.solid_models)} solid "
            f"model(s) ({', '.join(cat.solid_models) or 'none'}), "
            f"mesh {R.esc(mesh)}, physics {R.esc(', '.join(cat.physics) or '?')}")
    return (f'<div class="card"><div class="card-head"><h3>Compatibility</h3>'
            f'<span class="muted">{R.esc(Path(deck).name)}</span></div>'
            f'<p class="muted">{info}</p>'
            f'<table><thead><tr><th>Family</th><th>Verdict</th>'
            f'<th>Reason</th></tr></thead><tbody>{"".join(rows)}</tbody>'
            f'</table></div>')


def _hoek_brown_properties(exclude_elastic: bool = False) -> str:
    """The OGS Hoek–Brown C2 reference property set as ``Name:value;...`` (Pa).

    With ``exclude_elastic`` the ``YoungModulus``/``PoissonRatio`` entries are
    dropped, so the deck's own stiffness is used and only the Hoek–Brown-specific
    properties come from the preset.  Stress values are converted MPa -> Pa.
    """
    from . import materials as MAT
    return MAT.hoek_brown_properties_string(exclude_elastic)


def _region_problems(deck, assignments: dict, registry=None) -> dict:
    """Per-solid problems in the assignments the user is about to save/run.

    Runs the same compatibility engine the badges and the run stage use, once
    per assigned solid, so a broken assignment is visible on the case page the
    moment it is saved -- not only when the GEOS stage blocks.

    Returns ``{solid_name: message}``, empty when everything is fine.
    """
    if not deck or not Path(deck).is_file() or not assignments:
        return {}
    try:
        cat = WCAT.load_catalog(deck)
    except Exception:  # noqa: BLE001 - never break the page
        return {}
    by_id = {d.id: d for d in (registry or [])}
    problems: dict[str, str] = {}
    for name, spec in (assignments or {}).items():
        backend = (spec.get("backend") or "").strip().lower()
        if backend not in (CONST.MARMOT, CONST.MFRONT):
            continue
        if backend == CONST.MARMOT:
            model = by_id.get(spec.get("model") or "LinearElastic")
            verdict = WCOMPAT.evaluate(cat, backend, model)
        else:
            verdict = WCOMPAT.evaluate(cat, backend)
        if verdict.verdict != "incompatible":
            continue
        if verdict.reason == "incompatible.marmot-params":
            continue          # a property list the user may still supply
        problems[name] = f"{verdict.reason} — {verdict.message}"
    return problems


def _region_backend_pairs(mfront_verdict) -> list:
    """The per-region backend <select> options (``(value, label[, disabled])``).

    MFront is shown disabled with the reason when the deck's solver cannot host
    an MFront behaviour, so the choice is never offered and then fails mid-run.
    """
    pairs = [(CONST.BUILTIN, "built-in GEOS"),
             (CONST.MARMOT, "Marmot"),
             (CONST.MFRONT, "MFront")]
    if mfront_verdict is not None and mfront_verdict.verdict == "incompatible":
        pairs[2] = (CONST.MFRONT,
                    "MFront — not available for this deck "
                    f"({mfront_verdict.reason})", True)
    return pairs


def _snippet_request(form: dict) -> dict:
    """Validate the "GEOS deck section" form (MFront behaviour, or Marmot).

    Returns the payload :meth:`page_materials` renders — ``{"xml": …,
    "mtest": …, "behaviour": …}`` — or ``{"error": html}`` when the form is
    incomplete or inconsistent.  ``kind`` selects the generator: MFront takes
    a behaviour name, a shared-library path and a JSON *object* of properties
    (plus an MTest deck to verify it); Marmot takes a model name and a flat
    JSON *list* of numbers, in the order the model expects them.
    """
    kind = (form.get("kind") or "mfront").strip().lower()
    material_name = (form.get("material_name") or "").strip()
    raw = (form.get("properties") or "").strip()

    if kind == "marmot":
        model = (form.get("model") or "").strip()
        if not model:
            return {"error": "<b>Marmot model name is required.</b>"}
        if not re.fullmatch(r"[A-Za-z_]\w*", model):
            return {"error": f"<b>“{R.esc(model)}”</b> is not a valid Marmot "
                             "model name (letters, digits, _, starting with a "
                             "letter)."}
        props = None
        if raw:
            try:
                props = json.loads(raw)
            except ValueError as exc:
                return {"error": f"<b>Material properties:</b> not valid JSON "
                                 f"({R.esc(exc)})."}
            if not isinstance(props, list) or not all(
                    isinstance(v, (int, float)) and not isinstance(v, bool)
                    for v in props):
                return {"error": "<b>Material properties:</b> a Marmot model "
                                 "takes a flat JSON list of numbers, in the "
                                 "order the model expects them, e.g. "
                                 "<code>[2.0e10, 0.25]</code>."}
        xml = MAT.marmot_solid_snippet(model, props,
                                       material_name=material_name)
        return {"xml": xml, "mtest": "", "behaviour": f"Marmot · {model}"}

    behaviour = (form.get("behaviour") or "").strip()
    library = (form.get("library") or "").strip()
    if not behaviour or not library:
        return {"error": "<b>Behaviour name and library path are required.</b>"}
    if not re.fullmatch(r"[A-Za-z_]\w*", behaviour):
        return {"error": f"<b>“{R.esc(behaviour)}”</b> is not a valid MFront "
                         "behaviour name (letters, digits, _, starting with a "
                         "letter)."}
    props = None
    if raw:
        try:
            props = {str(k): str(v) for k, v in json.loads(raw).items()}
        except ValueError as exc:
            return {"error": f"<b>Material properties:</b> not valid JSON "
                             f"({R.esc(exc)})."}
        except AttributeError:
            return {"error": "<b>Material properties:</b> an MFront behaviour "
                             "takes a JSON object of property names, e.g. "
                             "<code>{\"YoungModulus\": 2.0e10}</code>."}
    xml = MAT.geos_solid_snippet(behaviour, library, props,
                                 material_name=material_name)
    mtest = MAT.mtest_deck(behaviour, library, props or {}) if props else ""
    return {"xml": xml, "mtest": mtest, "behaviour": behaviour}


def _materials_status_html(c: Config) -> str:
    """One-line toolchain status for the Settings page."""
    backend = _materials_backend(c)
    env = MAT.detect_environment_in(backend, c["mfront_exe"],
                                    c["mgis_python"], c["marmot_dir"])
    where = (f"docker image <code>{R.esc(backend.image)}</code>"
             if backend.is_docker else "native install")
    if env["mfront_version"]:
        status = (f"✅ MFront <code>{R.esc(env['mfront_version'])}</code> "
                  f"({where})")
        if env["mgis_version"]:
            status += (f" · MGIS bindings <code>{R.esc(env['mgis_version'])}"
                       "</code>")
        else:
            status += (" · <span class=\"warn\">MGIS python bindings not "
                       "found</span>")
        if env["marmot_dir"]:
            status += " · Marmot found"
        return (status + " — manage behaviours on the "
                "<a href=\"/materials\">Materials page</a>")
    build = ("<code>docker build -f docker/materials.Dockerfile "
             "-t dfn-materials:1.0 .</code>")
    if backend.is_docker:
        return (f"<span class=\"warn\">⚠ docker image "
                f"{R.esc(backend.image or '(none found)')} is not usable"
                "</span> — build it with " + build + ", then see the "
                "<a href=\"/materials\">Materials</a> page. Windows uses this "
                "route (Docker Desktop); Ubuntu can also install natively "
                "(<code>setup_materials_ubuntu.sh</code>).")
    return ("<span class=\"warn\">⚠ MFront not found</span> — install it "
            "natively (<code>setup_materials_ubuntu.sh</code>) or build the "
            "docker image (" + build + "): <a href=\"/materials\">Materials</a> "
            "· <code>docs/MATERIAL_LIBRARIES.md</code>")


def _list_compiled_libraries(root: Path) -> list[tuple[str, str]]:
    """Compiled behaviour libraries under the materials directory as
    ``(guessed behaviour name, path)`` — ``lib<Behaviour>.so`` is the
    MFront naming convention."""
    out = []
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.suffix in (".so", ".dll", ".dylib") \
                and "src" not in p.parts:
            stem = p.stem
            name = stem[3:] if stem.lower().startswith("lib") else stem
            out.append((name, str(p)))
    return out


def _discovered_behaviours(c: Config, exclude=()) -> list[tuple[str, str]]:
    """Behaviour libraries the active backend can load (minus *exclude*).

    ``exclude`` is a list of ``(name, path)`` already listed (the compiled
    ones), so the dropdown does not repeat them.
    """
    skip = {path for _n, path in (exclude or [])}
    try:
        found = MAT.list_prefix_libraries_in(_materials_backend(c), limit=200)
    except Exception:  # noqa: BLE001 - a probe failure must not break a page
        return []
    return [(n, p) for n, p in found if p not in skip]


def _marmot_property_help() -> str:
    """A collapsible reference: the property order of the auto-mapped models,
    and the registered models that need an explicit list."""
    rows = []
    for model, spec in WREG.MARMOT_MODELS.items():
        props = spec.get("props", [])
        units = spec.get("units", [""] * len(props))
        defaults = spec.get("defaults") or [None] * len(props)
        cells = ", ".join(
            f"{n}{' [' + u + ']' if u else ''}{' = ' + d if d else ''}"
            for n, u, d in zip(props, units, defaults))
        rows.append(f"<tr><td><code>{R.esc(model)}</code></td>"
                    f"<td class='muted'>{R.esc(cells)}</td></tr>")
    extra = "".join(
        f"<tr><td><code>{R.esc(m)}</code></td><td class='muted'>registered — "
        f"{R.esc(hint)}; give the full list</td></tr>"
        for m, hint in WREG.MARMOT_REGISTERED_NO_SPEC.items())
    return ("<details class='muted'><summary><b>Marmot property order</b> — leave "
            "“Material properties” blank to map the deck's <code>E;nu;density</code> "
            "and use the shown default for the rest (flagged in the report)."
            "</summary><table><thead><tr><th>model</th>"
            "<th>properties (in order)</th></tr></thead><tbody>"
            + "".join(rows) + extra + "</tbody></table></details>")


def _env_rows_html(env: dict) -> str:
    def ok(cell):     return f"<span class='badge badge-done'>{cell}</span>"
    def warn(cell):   return f"<span class='warn'>⚠ {cell}</span>"

    docker = env.get("backend") == "docker"
    image = env.get("image") or ""
    build_cmd = ("docker build -f docker/materials.Dockerfile "
                 "-t dfn-materials:1.0 .")

    mode = (f"{ok('docker')} image <code>{R.esc(image)}</code>"
            if docker else f"{ok('native')} tools installed on this host")

    if env["mfront_version"]:
        if docker:
            mfront = (f"{ok('found')} v{R.esc(env['mfront_version'])} "
                      "(inside the image)")
        else:
            mfront = (f"{ok('found')} <code>{R.esc(env['mfront_exe'])}</code> "
                      f"(v{R.esc(env['mfront_version'])})")
    else:
        mfront = warn("not found") + (
            f" — build the image: <code>{build_cmd}</code>" if docker else
            " — install TFEL/MFront (<code>setup_materials_ubuntu.sh</code>, "
            "docs/MATERIAL_LIBRARIES.md)")

    if docker:
        mtest = "provided by the image (used for the verification decks)"
    elif env["mtest_exe"]:
        mtest = f"<code>{R.esc(env['mtest_exe'])}</code>"
    else:
        mtest = "— (installed with TFEL; needed to run verification decks)"

    if env["mgis_version"]:
        mgis = f"{ok('found')} <code>{R.esc(env['mgis_version'])}</code>"
        if env["expected_mgis"] and env["pairing_ok"] is False:
            mgis += (f" <span class='warn'>⚠ expected MGIS "
                     f"{R.esc(env['expected_mgis'])} for this TFEL "
                     "version</span>")
    elif not docker:
        mgis = warn("not importable") + (
            " — build MGIS with <code>-Denable-python-bindings=ON</code>")
    elif "geos" in image.lower() and "materials" not in image.lower():
        # dfn-geos-mat builds TFEL and MGIS with -Denable-python-bindings=OFF
        # (GEOS only needs the C++ library), so it never has this row — telling
        # the user to "rebuild it" would send them in a circle.
        mgis = warn("not importable") + (
            f" — <code>{R.esc(image)}</code> is the GEOS solver image: it is "
            "built without the MGIS python bindings (GEOS needs only the C++ "
            "library). Set <em>Material docker image</em> to "
            "<code>dfn-materials:1.0</code> for this page")
    else:
        mgis = warn("not importable") + (
            f" — rebuild the image: <code>{R.esc(build_cmd)}</code>")

    if env["marmot_dir"]:
        marmot = f"{ok('found')} <code>{R.esc(env['marmot_dir'])}</code>"
    else:
        marmot = warn("not found") + (
            f" — optional: build the image with "
            f"<code>--build-arg WITH_MARMOT=1</code>" if docker else
            " — conda package or source build (docs/MATERIAL_LIBRARIES.md)")

    return f"""
            <tr><td>Mode</td><td>{mode}</td></tr>
            <tr><td>TFEL / MFront</td><td>{mfront}</td></tr>
            <tr><td>MTest</td><td>{mtest}</td></tr>
            <tr><td>MGIS (python bindings)</td><td>{mgis}</td></tr>
            <tr><td>Marmot</td><td>{marmot}</td></tr>"""


def case_status_html(jobs: list) -> str:
    """A single banner for the *latest* job only.

    A blocked/failed run shows its plain-language reason at the top; once a
    later job succeeds, the stale alert disappears (jobs arrive newest-first).
    """
    if not jobs:
        return ""
    job = jobs[0]
    status = job["status"]
    details = job.get("details") or {}
    stage = R.esc(str(job.get("stage", "")))
    if status in BLOCKED_STATUSES:
        return (f'<div class="card {status}"><h3>'
                f'<span class="{R.STATUS_BADGE[status]}">{R.esc(status)}</span> '
                f'{R.esc(R.BLOCKED_LABEL.get(status, "needs attention"))}</h3>'
                f'<p>{R.esc(details.get("message", ""))}</p>'
                f'<p class="muted">stage: {stage} · '
                f'<a href="/job/{job["id"]}">job #{job["id"]} →</a></p></div>')
    if status == "failed":
        msg = (details.get("hint") or details.get("error")
               or "The stage failed — open the job log for the full output.")
        return (f'<div class="card error"><h3>'
                f'<span class="{R.STATUS_BADGE["failed"]}">failed</span> '
                f'{stage}</h3><p>{R.esc(msg)}</p>'
                f'<p class="muted"><a href="/job/{job["id"]}">'
                f'job #{job["id"]} · full log →</a></p></div>')
    if status in ("running", "queued"):
        return (f'<div class="card" data-job-active><h3>⏳ {R.esc(status)} — {stage}</h3>'
                f'<p class="muted">job #{job["id"]} · '
                f'<a href="/job/{job["id"]}">watch the log →</a></p></div>')
    return ""            # latest job succeeded: no alert


def case_results_html(case_id: int, jobs: list, deck) -> str:
    """The results, one row per successful GEOS run (so per model)."""
    runs = [j for j in jobs
            if j.get("stage") == STAGE_GEOS_RUN and j.get("status") == "done"]
    if runs:
        rows = []
        for j in runs:
            d = j.get("details") or {}
            model = d.get("model") or "—"
            deckname = d.get("deck") or ""
            plots = d.get("plots") or []
            pvd = d.get("time_series") or next(
                (p for p in plots if p.endswith(".pvd")), "")
            if pvd:
                qp = urllib.parse.quote(pvd)
                link = (f'<a href="/case/{case_id}/file?path={qp}&raw=1" '
                        f'title="download this file (ParaView also needs the '
                        f'.vtu files next to it)">{R.esc(pvd)}</a> '
                        f'<a class="muted" href="/case/{case_id}/file?path='
                        f'{qp}">(view)</a>')
            else:
                link = '<span class="muted">no .pvd</span>'
            launch = d.get("launch_script") or ""
            extra = f' · <a href="/case/{case_id}/file?path=' \
                    f'{urllib.parse.quote(launch)}&raw=1">run_geos.sh</a>' \
                    if launch else ""
            rows.append(
                f'<tr><td><b>{R.esc(model)}</b>'
                f'<div class="muted">{R.esc(deckname)}</div></td>'
                f'<td>{link}</td><td>{len(plots)}</td>'
                f'<td class="muted">{R.fmt_ts(j.get("created_at"))}</td>'
                f'<td><a href="/job/{j["id"]}">log</a>{extra}</td></tr>')
        return ('<div class="card"><div class="card-head"><h3>Results</h3>'
                f'<a class="btn primary" href="/case/{case_id}/download.zip">'
                '⬇ Download results (.zip)</a></div>'
                '<p class="muted">One ParaView time series per model run — '
                'open the <code>.pvd</code> named after the family and '
                '<b>model</b> (e.g. <code>*__marmot-LinearElastic</code>, '
                '<code>*__marmot-VONMISES</code>, '
                '<code>*__mfront-&lt;behaviour&gt;</code>); a built-in run keeps '
                'the deck\'s own name.</p>'
                '<table><thead><tr><th>Model</th><th>ParaView (.pvd)</th>'
                '<th>outputs</th><th>when</th><th></th></tr></thead><tbody>'
                + "".join(rows) + '</tbody></table></div>')
    if deck:
        return ('<div class="card"><div class="card-head"><h3>Results</h3>'
                f'<a class="btn" href="/case/{case_id}/download/dfnworks">'
                '⬇ Inputs (.zip)</a></div>'
                '<p>No GEOS results yet — the case is ready to run.</p>'
                f'<p class="muted">Deck <code>{R.esc(Path(deck).name)}</code>· '
                'use <b>3 · Run GEOS</b> above; the per-model results appear '
                'here.</p></div>')
    return ('<div class="card"><div class="card-head"><h3>Results</h3></div>'
            '<p>No deck yet. Run <b>1 · dfnWorks mesh</b>, then <b>2 · Convert'
            '</b> — or upload a GEOS XML deck / dfnWorks outputs.</p></div>')


class Panel:
    """Application state shared by request handlers."""

    def __init__(self, home: Path | None = None):
        self.config = Config(home)
        self.config.detect_dfnworks()
        self.config.detect_lagrit()
        self.cases_root = Path(self.config.home) / "cases"
        self.cases_root.mkdir(parents=True, exist_ok=True)
        self.materials_root = MAT.materials_root(Path(self.config.home))
        self.materials_root.mkdir(parents=True, exist_ok=True)
        self.db = Database(Path(self.config.home) / "panel.db")
        self.runner = JobRunner(self.config, self.db, self.cases_root)
        # AI chat: one cancellation flag per conversation while it answers.
        self.chat_streams: dict[int, threading.Event] = {}
        self._chat_brief_cache: tuple[float, str] = (0.0, "")

    # ------------------------------------------------------------- helpers --
    def case_dir(self, case) -> Path:
        return self.cases_root / case["name"]

    def safe_relpath(self, case, rel: str) -> Path | None:
        base = self.case_dir(case).resolve()
        target = (base / rel).resolve()
        if target == base or base in target.parents:
            return target
        return None

    # ---------------------------------------------------------- AI assistant --
    def chat_api_key(self) -> str:
        return (self.config["openrouter_api_key"] or "").strip()

    def chat_default_model(self) -> str:
        return ((self.config["openrouter_default_model"] or "").strip()
                or chat.DEFAULT_MODEL)

    def chat_agents(self) -> list[dict]:
        """Built-in assistants first, then the user-defined ones."""
        agents = []
        for aid in ("engineer", "general"):
            spec = chat.agent_def(aid)
            spec["builtin"] = True
            agents.append(spec)
        custom = self.db.list_agents()
        for row in custom:
            spec = chat.agent_def(f"custom:{int(row['id'])}", custom)
            spec["builtin"] = False
            agents.append(spec)
        return agents

    def chat_models(self, fetch: bool = True) -> list[dict]:
        """The OpenRouter catalog for the model picker.

        ``fetch=False`` (what a *page render* uses) never touches the network:
        it returns the catalog only if it is already cached, and the browser
        fills the picker from ``/api/chat/models`` instead.  ``fetch=True`` may
        talk to OpenRouter and returns ``[]`` on any failure.
        """
        key = self.chat_api_key()
        if not key:
            return []
        if not fetch:
            return chat.cached_models()
        try:
            return chat.OpenRouter(key).models()
        except chat.ChatError:
            return []

    def chat_brief(self, ttl: float = 300.0) -> str:
        """Read-only project snapshot for the Engineer agent (cached)."""
        stamp, text = self._chat_brief_cache
        now = time.monotonic()
        if text and now - stamp < ttl:
            return text
        families: dict[str, list[str]] = {}
        try:
            for d in unified_registry(self.config):
                families.setdefault(d.family, []).append(d.id)
        except Exception:  # noqa: BLE001 -- a briefing is best-effort
            families = {}
        env: dict = {}
        try:
            backend = _materials_backend(self.config)
            env = MAT.detect_environment_in(
                backend, self.config["mfront_exe"], self.config["mgis_python"],
                self.config["marmot_dir"])
        except Exception:  # noqa: BLE001
            env = {}
        text = chat.project_brief(Path(self.config.home), families, env)
        self._chat_brief_cache = (now, text)
        return text


class Handler(BaseHTTPRequestHandler):
    server: "PanelServer"

    @property
    def panel(self) -> Panel:
        return self.server.panel

    # ------------------------------------------------------------- plumbing --
    def log_message(self, fmt, *args):  # quiet access log
        pass

    def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8",
              extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _html(self, code: int, title: str, body: str, active: str = "",
              main_class: str = ""):
        self._send(code, R.layout(title, body, active, main_class).encode())

    def _redirect(self, location: str):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_UPLOAD:
            raise ValueError("upload too large")
        return self.rfile.read(length)

    def _form(self) -> dict:
        body = self._body().decode("utf-8", "replace")
        return {k: v[0] for k, v in
                urllib.parse.parse_qs(body, keep_blank_values=True).items()}

    def _files(self) -> list[tuple[str, str, bytes]]:
        """Parse multipart/form-data -> [(field, filename, data)]."""
        ctype = self.headers.get("Content-Type", "")
        m = re.search(r'boundary="?([^";]+)"?', ctype)
        if not m:
            return []
        boundary = m.group(1).encode()
        body = self._body()
        out = []
        for part in body.split(b"--" + boundary):
            part = part.strip(b"\r\n")
            if not part or part == b"--":
                continue
            if b"\r\n\r\n" not in part:
                continue
            head, data = part.split(b"\r\n\r\n", 1)
            headers = head.decode("utf-8", "replace")
            nm = re.search(r'name="([^"]*)"', headers)
            fn = re.search(r'filename="([^"]*)"', headers)
            name = nm.group(1) if nm else ""
            filename = fn.group(1) if fn else ""
            out.append((name, os.path.basename(filename), data))
        return out

    # -------------------------------------------------------------- routing --
    def handle_one_request(self):
        # A browser that reloads, closes the tab or is interrupted by a local
        # proxy/firewall aborts the connection mid-request or mid-response
        # (Windows: WinError 10053/10054).  That is the client's business, not
        # a panel error, so it must not print a traceback.
        try:
            super().handle_one_request()
        except ConnectionError:
            self.close_connection = True

    def do_GET(self):
        try:
            self._route_get()
        except ConnectionError:      # client gone: no point writing an error
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            self._html(500, "Error", f"<div class='card error'><h2>Error</h2>"
                                     f"<pre>{R.esc(exc)}</pre></div>")

    def do_POST(self):
        try:
            self._route_post()
        except ConnectionError:      # client gone: no point writing an error
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            self._html(500, "Error", f"<div class='card error'><h2>Error</h2>"
                                     f"<pre>{R.esc(exc)}</pre></div>")

    def _route_get(self):
        path = urllib.parse.urlparse(self.path).path
        query = dict(urllib.parse.parse_qsl(
            urllib.parse.urlparse(self.path).query))
        panel = self.panel

        if path in ("/", ""):
            return self.page_dashboard()
        if path == "/quick":
            return self.page_quick()
        if path == "/layers":
            return self.page_layers()
        if path == "/static/style.css":
            return self._static("static/style.css", "text/css")
        if path == "/static/app.js":
            return self._static("static/app.js",
                                "application/javascript")
        if path == "/case/new":
            return self.page_case_form(None)
        m = re.fullmatch(r"/case/(\d+)", path)
        if m:
            return self.page_case(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/file", path)
        if m:
            return self.file_view(int(m.group(1)), query)
        m = re.fullmatch(r"/case/(\d+)/edit", path)
        if m:
            return self.page_case_edit(int(m.group(1)), None)
        m = re.fullmatch(r"/case/(\d+)/download\.zip", path)
        if m:
            return self.download_zip(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/download/full_mesh", path)
        if m:
            return self.download_full_mesh(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/download/dfnworks", path)
        if m:
            return self.download_dfnworks(int(m.group(1)))
        m = re.fullmatch(r"/job/(\d+)", path)
        if m:
            return self.page_job(int(m.group(1)))
        if path == "/materials":
            return self.page_materials()
        if path == "/settings":
            return self.page_settings()
        if path == "/docs":
            return self.page_docs()
        if path == "/api/materials/env":   # toolchain snapshot as JSON
            return self.api_materials_env()
        if path == "/api/registry":        # every model the panel can offer
            return self.api_registry()
        if path == "/api/catalog":         # deck catalog + compat verdicts
            return self.api_catalog(int(query.get("case", 0)))
        if path == "/api/job":  # /api/job?id=3
            return self.api_job(int(query.get("id", 0)))
        if path == "/api/cases":
            return self.api_cases()
        # ---- AI assistant (OpenRouter chat) --------------------------------
        if path == "/chat":
            return self.page_chat(None)
        m = re.fullmatch(r"/chat/(\d+)", path)
        if m:
            return self.page_chat(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/files", path)
        if m:
            return self.page_chat_files(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/file", path)
        if m:
            return self.chat_file(int(m.group(1)), query)
        if path == "/agents":
            return self.page_agents()
        if path == "/api/chat/models":
            return self.api_chat_models()
        if path == "/api/chat/credits":
            return self.api_chat_credits()
        m = re.fullmatch(r"/api/chat/(\d+)/messages", path)
        if m:
            return self.api_chat_messages(int(m.group(1)))
        if path == "/static/chat.css":
            return self._static("static/chat.css", "text/css")
        if path == "/static/chat.js":
            return self._static("static/chat.js", "application/javascript")
        self._html(404, "Not found", "<div class='card'><h2>404</h2></div>")

    def _route_post(self):
        path = urllib.parse.urlparse(self.path).path
        panel = self.panel
        if path == "/case/new":
            return self.action_case_new()
        if path == "/quick":
            return self.action_quick()
        if path == "/layers":
            return self.action_layers()
        m = re.fullmatch(r"/case/(\d+)/run", path)
        if m:
            form = self._form()
            case_id = int(m.group(1))
            stage = form.get("stage", "")
            if stage in (STAGE_DFN_MESH, STAGE_CONVERT, STAGE_GEOS_RUN):
                panel.runner.submit(case_id, stage)
            return self._redirect(f"/case/{case_id}")
        m = re.fullmatch(r"/case/(\d+)/params", path)
        if m:
            return self.action_case_params(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/regions", path)
        if m:
            return self.action_case_regions(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/matrix-extent", path)
        if m:
            return self.action_matrix_extent(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/matrix", path)
        if m:
            case_id = int(m.group(1))
            case = panel.db.get_case(case_id)
            if case:
                form = self._form()
                params = dict(case.get("params") or {})
                mesh = (form.get("matrix_mesh") or "").strip()
                if mesh:
                    params["matrix_mesh"] = mesh
                else:
                    params.pop("matrix_mesh", None)
                    params.pop("matrix_box", None)
                raw = [(form.get(k) or "").strip() for k in _BOX_FIELDS]
                if any(raw):
                    try:
                        params["matrix_box"] = [float(v) for v in raw]
                    except ValueError:
                        params.pop("matrix_box", None)   # card asks for all six
                else:
                    params.pop("matrix_box", None)
                panel.db.update_case(case_id, params=params)
            return self._redirect(f"/case/{case_id}")
        m = re.fullmatch(r"/case/(\d+)/upload", path)
        if m:
            return self.action_upload(int(m.group(1)))
        m = re.fullmatch(r"/case/(\d+)/delete", path)
        if m:
            case_id = int(m.group(1))
            case = panel.db.get_case(case_id)
            if case:
                shutil.rmtree(panel.case_dir(case), ignore_errors=True)
                panel.db.delete_case(case_id)
            return self._redirect("/")
        m = re.fullmatch(r"/case/(\d+)/file/delete", path)
        if m:
            form = self._form()
            case = panel.db.get_case(int(m.group(1)))
            target = panel.safe_relpath(case, form.get("path", ""))
            if case and target and target.is_file():
                target.unlink()
            return self._redirect(f"/case/{m.group(1)}")
        m = re.fullmatch(r"/job/(\d+)/cancel", path)
        if m:
            panel.runner.cancel(int(m.group(1)))
            return self._redirect(self.headers.get("Referer") or "/")
        if path == "/materials/compile":
            return self.action_material_compile()
        if path == "/materials/fetch-hoekbrown":
            return self.action_fetch_hoekbrown()
        if path == "/materials/verify":
            return self.action_material_verify()
        if path == "/materials/snippet":
            return self.action_material_snippet()
        if path == "/materials/introspect":
            return self.action_material_introspect()
        if path == "/settings":
            form = self._form()
            kind = form.get("form", "main")
            if kind == "ai":       # the AI-assistant card (separate form)
                if form.get("clear_key"):
                    panel.config["openrouter_api_key"] = ""
                else:
                    key = form.get("openrouter_api_key", "").strip()
                    if key:        # blank keeps the stored key
                        panel.config["openrouter_api_key"] = key
                        chat._models_cache.clear()
                panel.config["openrouter_default_model"] = \
                    form.get("openrouter_default_model", "").strip()
            else:                  # the main settings form
                for key in ("dfnworks_path", "lagrit_exe", "geos_exe",
                            "python_exe", "dfnworks_backend",
                            "dfnworks_docker_image",
                            "geos_backend", "geos_docker_image",
                            "geos_mat_docker_image",
                            "materials_backend", "materials_docker_image",
                            "mfront_exe", "mgis_python", "marmot_dir"):
                    panel.config[key] = form.get(key, "").strip()
                panel.config["use_compat_pythonpath"] = \
                    1 if form.get("use_compat_pythonpath") else 0
            panel.config.save()
            MAT.invalidate_cache()
            return self._redirect("/settings")
        # ---- AI assistant --------------------------------------------------
        if path == "/chat/new":
            return self.action_chat_new()
        m = re.fullmatch(r"/chat/(\d+)/send", path)
        if m:
            return self.action_chat_send(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/stop", path)
        if m:
            return self.action_chat_stop(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/delete", path)
        if m:
            return self.action_chat_delete(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/settings", path)
        if m:
            return self.action_chat_settings(int(m.group(1)))
        m = re.fullmatch(r"/chat/(\d+)/file/delete", path)
        if m:
            return self.action_chat_file_delete(int(m.group(1)))
        if path == "/agents/new":
            return self.action_agent_new()
        m = re.fullmatch(r"/agents/(\d+)/edit", path)
        if m:
            return self.action_agent_edit(int(m.group(1)))
        m = re.fullmatch(r"/agents/(\d+)/delete", path)
        if m:
            return self.action_agent_delete(int(m.group(1)))
        self._html(404, "Not found", "<div class='card'><h2>404</h2></div>")

    def _static(self, rel: str, ctype: str):
        p = PKG_DIR / rel
        if not p.exists():
            self._send(404, b"not found", "text/plain")
            return
        self._send(200, p.read_bytes(), ctype,
                   {"Cache-Control": "max-age=60"})

    # ---------------------------------------------------------------- pages --
    def page_dashboard(self):
        panel = self.panel
        cases = panel.db.list_cases()
        jobs = panel.db.list_jobs(limit=8)
        rows = "".join(f"""<tr>
          <td><a href="/case/{c['id']}">{R.esc(c['name'])}</a></td>
          <td>{R.esc((c['description'] or '')[:80])}</td>
          <td>{R.fmt_ts(c['created_at'])}</td>
          <td>{len(panel.db.list_jobs(c['id']))}</td>
          <td class="actions"><form method="post" action="/case/{c['id']}/delete"
            onsubmit="return confirm('Delete case and all files?')">
            <button class="link-btn">delete</button></form></td>
        </tr>""" for c in cases)
        job_rows = "".join(R.job_row(j) for j in jobs)
        dw = panel.config["dfnworks_path"] or "(not configured)"
        lg = panel.config["lagrit_exe"] or "(not configured)"
        g_backend, g_image = panel.config.resolve_backend("geos")
        if g_backend == "docker" and g_image:
            geos = f"docker · {g_image}"
        elif g_backend == "native" and panel.config["geos_exe"]:
            geos = panel.config["geos_exe"]
        else:
            geos = "(not configured)"
        mat_env = MAT.detect_environment(panel.config["mfront_exe"],
                                         panel.config["mgis_python"],
                                         panel.config["marmot_dir"])
        mfront = (f"v{mat_env['mfront_version']}" if mat_env["mfront_version"]
                  else "(not installed)")
        body = f"""
        <div class="cards">
          <div class="card"><h3>dfnWorks</h3><code>{R.esc(dw)}</code></div>
          <div class="card"><h3>LaGriT</h3><code>{R.esc(lg)}</code></div>
          <div class="card"><h3>GEOS</h3><code>{R.esc(geos)}</code></div>
          <div class="card"><h3>MFront</h3>
            <code>{R.esc(mfront)}</code>
            <p class="muted"><a href="/materials">Material libraries →</a></p></div>
        </div>
        <div class="card quick-cta">
          <div>
            <h2>Quick process</h2>
            <p class="muted">Upload one GEOS XML deck, a ZIP of dfnWorks
            files/outputs, or loose files and get the GEOS case back as a
            single ZIP — no configuration needed.</p>
          </div>
          <a class="btn primary" href="/quick">Upload &amp; process →</a>
        </div>
        <div class="row">
          <div class="card grow">
            <div class="card-head"><h2>Cases</h2>
              <a class="btn" href="/case/new">＋ New case</a>
              <a class="btn" href="/layers">Layered model</a></div>
            <table><thead><tr><th>Name</th><th>Description</th>
              <th>Created</th><th>Jobs</th><th></th></tr></thead>
              <tbody>{rows or '<tr><td colspan=5 class="empty">No cases yet — create one.</td></tr>'}</tbody></table>
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h2>Recent jobs</h2></div>
          <table><thead><tr><th>#</th><th>Stage</th><th>Status</th>
            <th>Backend</th><th>Created</th><th>Duration</th><th></th></tr></thead>
            <tbody>{job_rows or '<tr><td colspan=7 class="empty">No jobs yet.</td></tr>'}</tbody></table>
        </div>"""
        self._html(200, "Dashboard", body)

    def page_case_form(self, _err=None):
        body = f"""
        <div class="card narrow">
        <h2>New case</h2>
        <form method="post" action="/case/new" class="stack">
          <label>Name<input name="name" required pattern="[A-Za-z0-9_\\-]+"
            title="letters, digits, _ and -"></label>
          <label>Description<input name="description"></label>
          <fieldset><legend>Domain & mesh</legend>
            <div class="grid3">
              <label>Domain X (m)<input name="dx" type="number" step="any" value="6"></label>
              <label>Domain Y (m)<input name="dy" type="number" step="any" value="6"></label>
              <label>Domain Z (m)<input name="dz" type="number" step="any" value="6"></label>
            </div>
            <div class="grid3">
              <label>Mesh h (m)<input name="h" type="number" step="any" value="0.35"></label>
              <label>Seed<input name="seed" type="number" value="42"></label>
              <label>Threads<input name="ncpu" type="number" value="4"></label>
            </div>
            <label class="chk"><input type="checkbox" name="mesh_dfm" checked>
              Also build conforming fracture–matrix DFM mesh (needed for the
              conformal GEOS path; requires LaGriT with Exodus)</label>
          </fieldset>
          <fieldset><legend>Fractures (optional — defaults to two intersecting
            rectangular fractures)</legend>
            <label>Stochastic families (JSON, optional)
              <textarea name="families" rows="4"
                placeholder='[{{"distribution":"constant","constant":2.0,"trend":0,"plunge":0,"probability":1.0}}]'></textarea></label>
            <label>User fractures (JSON, optional)
              <textarea name="fractures" rows="4"
                placeholder='[{{"radii":0.6,"translation":[-0.5,0,0],"normal":[0,0,1]}}]'></textarea></label>
          </fieldset>
          <button class="btn primary">Create case</button>
        </form></div>"""
        self._html(200, "New case", body)

    def page_case(self, case_id: int):
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._html(404, "Not found", "<div class='card'>No such case</div>")
        cdir = panel.case_dir(case)

        # file browser
        files = []
        if cdir.is_dir():
            for p in sorted(cdir.rglob("*")):
                if p.is_file() and "logs" not in p.relative_to(cdir).parts[:1] \
                        and p.name != "panel.db":
                    rel = p.relative_to(cdir).as_posix()
                    files.append((rel, p.stat().st_size))
                if len(files) > 400:
                    break
        rows = "".join(
            f"""<tr><td><a href="/case/{case_id}/file?path={urllib.parse.quote(rel)}&raw=0">{R.esc(rel)}</a></td>
            <td>{R.fmt_size(sz)}</td>
            <td class="actions">
              <a href="/case/{case_id}/file?path={urllib.parse.quote(rel)}&raw=1">raw</a>
              <form method="post" action="/case/{case_id}/file/delete"
                onsubmit="return confirm('Delete file?')">
                <input type="hidden" name="path" value="{R.esc(rel)}">
                <button class="link-btn">del</button></form></td></tr>"""
            for rel, sz in files)

        jobs = panel.db.list_jobs(case_id)
        job_rows = "".join(R.job_row(j) for j in jobs)
        # one alert for the *latest* job only: a later success clears it
        notice = case_status_html(jobs)

        stage_buttons = "".join(
            R.stage_button(case_id, stage, label, sub)
            for stage, (label, sub) in _STAGE_LABELS.items())

        params = case["params"]
        backend_name = (params.get("constitutive") or CONST.BUILTIN).strip().lower()
        marmot_model = params.get("marmot_model") or "LinearElastic"
        marmot_props = params.get("marmot_properties") or ""
        mfront_lib = params.get("mfront_library") or ""
        mfront_behaviour = (params.get("mfront_behaviour") or "").strip()
        mfront_props = params.get("mfront_properties") or ""

        marmot_detail = (f"Marmot model <code>{R.esc(marmot_model)}</code>"
                         + (f", properties <code>{R.esc(marmot_props)}</code>"
                            if marmot_props else
                            ", properties mapped from the deck's elastic moduli"))
        if mfront_behaviour:
            mfront_detail = ("MFront behaviour <code>%s</code>"
                             % R.esc(mfront_behaviour))
        elif mfront_lib:
            mfront_detail = "MFront (behaviour name not set)"
        else:
            mfront_detail = ("MFront — the panel's built-in linear-elastic "
                             "behaviour, prepared automatically")
        if mfront_lib:
            mfront_detail += " from <code>%s</code>" % R.esc(Path(mfront_lib).name)
        if not mfront_props:
            mfront_detail += ", properties mapped from the deck's elastic moduli"
        builtin_detail = "Built-in GEOS models — the deck runs as uploaded."

        def _cfg_row(name: str, detail: str, backend: str) -> str:
            active = ("<span class='badge badge-done'>active</span> "
                      if backend == backend_name else "")
            return f"<tr><td>{active}<b>{name}</b></td><td>{detail}</td></tr>"

        image = panel.config.geos_mat_image()
        image_html = (f"<code>{R.esc(image)}</code>" if image else
                      "<span class=\"warn\">no dfn-geos-mat image found</span>")
        constitutive_html = (
            "<div class='card'><div class='card-head'><h3>Constitutive model"
            "</h3><span class='muted'>each family keeps its own settings"
            "</span></div><table><tbody>"
            + _cfg_row("Built-in GEOS", builtin_detail, CONST.BUILTIN)
            + _cfg_row("Marmot", marmot_detail, CONST.MARMOT)
            + _cfg_row("MFront", mfront_detail, CONST.MFRONT)
            + "</tbody></table>"
            + "<p class='muted'>The <b>active</b> family replaces the deck's "
              "solid in a <code>*__marmot.xml</code> / <code>*__mfront.xml</code> "
              f"variant and runs in {image_html}. Switching family does not "
              "clear the other's settings; per-region assignments override this. "
              "The rewrite report is in <code>logs/constitutive.log</code>.</p>"
              "</div>")
        # per-region review: which model each layer/zone uses, with values
        deck = _resolve_deck(case, cdir)
        results_html = case_results_html(case_id, jobs, deck)
        review_html = RG.review_html(RG.analyze_deck(deck)) if deck else ""
        try:
            compat_html = compat_card(case, deck, unified_registry(panel.config))
        except Exception:  # noqa: BLE001 - the card must never break the page
            compat_html = ""
        regions_html = (self._regions_form_html(
            case_id, RG.analyze_deck(deck), params.get("regions") or {},
            mfront_verdict=(self._family_verdict(deck, CONST.MFRONT)),
            marmot_elastic_only=(self._deck_elastic_only(deck)),
            problems=_region_problems(deck, params.get("regions") or {},
                                      unified_registry(panel.config)))
            if deck else "")
        net_html = PV.case_preview_html(cdir, params) or \
            PV.params_preview_html(params)
        params_json = R.esc(json.dumps(params, indent=2))
        matrix_card = matrix_mesh_card(case_id, params, cdir)
        body = f"""
        <div class="card-head">
          <h2>{R.esc(case['name'])}</h2>
          <span class="muted">{R.esc(case['description'] or '')}</span>
          <span class="btn-row">
            <a class="btn" href="/case/{case_id}/edit">✎ Edit DFN</a>
            <a class="btn" href="/case/{case_id}/download/full_mesh"
               title="The final dfnWorks surface mesh (full_mesh.inp)">⬇ Full mesh (.inp)</a>
            <a class="btn" href="/case/{case_id}/download/dfnworks"
               title="All dfnWorks stage outputs (mesh, uge, polys, dfm)">⬇ dfnWorks output (.zip)</a>
            <a class="btn primary" href="/case/{case_id}/download.zip">⬇ Results (.zip)</a>
          </span>
        </div>
        {notice}
        <div class="card"><div class="card-head"><h2>Pipeline</h2>
          <span class="muted">run in order — each job logged below</span></div>
          <div class="stages">{stage_buttons}</div></div>
        {matrix_card}
        {regions_html}
        <div class="card"><div class="card-head"><h2>Jobs</h2></div>
          <table><thead><tr><th>#</th><th>Stage</th><th>Status</th><th>Backend</th>
          <th>Created</th><th>Duration</th><th></th></tr></thead>
          <tbody>{job_rows or '<tr><td colspan=7 class="empty">No jobs yet.</td></tr>'}</tbody></table></div>
        {results_html}
        {constitutive_html}
        {compat_html}
        {review_html}
        <details class="card"><summary><b>Parameters (JSON)</b></summary>
          <pre>{params_json}</pre></details>
        <details class="card"><summary><b>Upload input files</b></summary>
          <form method="post" action="/case/{case_id}/upload"
                enctype="multipart/form-data" class="stack">
            <label>Sub-directory (optional, e.g. <code>geos_case</code>)
              <input name="subdir" value=""></label>
            <input type="file" name="files" multiple>
            <button class="btn">Upload</button>
          </form>
          <p class="muted">A dfnGen input deck (<code>*.dat</code>) pre-fills
          the <a href="/case/{case_id}/edit">DFN editor</a>; a GEOS XML deck
          becomes the default for stage 3.</p></details>
        <details class="card"><summary><b>Files ({len(files)})</b></summary>
          <table class="files"><thead><tr><th>Path</th><th>Size</th><th></th></tr></thead>
          <tbody>{rows or '<tr><td colspan=3 class="empty">Empty case.</td></tr>'}</tbody></table></details>
        <div class="card"><div class="card-head"><h2>Fracture network preview</h2></div>
          {net_html}</div>
        """
        self._html(200, case["name"], body, active="")

    def _family_verdict(self, deck, family: str):
        """``compat.evaluate(deck, family)`` or ``None`` when it cannot load."""
        try:
            return WCOMPAT.evaluate(WCAT.load_catalog(deck), family)
        except Exception:  # noqa: BLE001 - a badge must never break the page
            return None

    def _deck_elastic_only(self, deck) -> bool:
        """True when the deck's solver couples through the elastic stiffness."""
        try:
            return WCOMPAT.solver_requires_elastic(WCAT.load_catalog(deck))
        except Exception:  # noqa: BLE001
            return False

    def _regions_form_html(self, case_id: int, model, saved: dict,
                           mfront_verdict=None,
                           marmot_elastic_only: bool = False,
                           problems: dict | None = None) -> str:
        """The editable per-region assignment table: one row per solid.

        Every assignable solid (a replaceable built-in model, or an existing
        Marmot/MFront entry) gets a backend choice and, for the external
        backends, its model/behaviour and property values — the place the user
        confirms or changes what each layer runs with before the GEOS stage.
        """
        entries = RG.all_entries(model)
        if not entries:
            return ""
        panel = self.panel
        assignable = {e.name for e in RG.solid_entries(model)}
        by_tag = {d.id: d for d in unified_registry(panel.config)
                  if d.family == CONST.BUILTIN}
        libs = _list_compiled_libraries(panel.materials_root)
        # When the deck's solver cannot host an MFront behaviour (e.g. the
        # embedded-fracture solver), the option is shown disabled with the short
        # reason instead of being offered and then failing mid-run.
        mfront_blocked = (mfront_verdict is not None
                          and mfront_verdict.verdict == "incompatible")
        backend_pairs = _region_backend_pairs(mfront_verdict)
        # Marmot models come from the unified registry; the ones the panel
        # cannot auto-map (registered but no property spec) are shown disabled.
        # On a solver that couples through the elastic stiffness (embedded
        # fractures) a model with an inelastic regime is disabled too: it would
        # only fail once it yields.
        def _marmot_pair(d):
            if d.source != "marmot":
                return (d.id, (d.label or d.id) +
                        " — needs its own property list (not available)", True)
            if marmot_elastic_only and getattr(d, "inelastic", False):
                return (d.id, (d.label or d.id) +
                        " — not available for this deck "
                        "(incompatible.marmot-embedded-fracture)", True)
            return (d.id, d.label or d.id, False)

        marmot_pairs = [_marmot_pair(d) for d in unified_registry(panel.config)
                        if d.family == CONST.MARMOT]
        if not marmot_pairs:
            marmot_pairs = [(m, m, False) for m in MAT.MARMOT_MODELS]
        lib_pairs = [("", "built-in linear-elastic (automatic)", "", ""),
                     (MAT.HOEK_BROWN_LIBRARY_IN_IMAGE,
                      "Hoek–Brown C2 (in the solver image)",
                      MAT.HOEK_BROWN["behaviour"],
                      _hoek_brown_properties(exclude_elastic=True))] + \
                    [(path, f"{name} — {Path(path).name} (compiled)", name, "")
                     for name, path in libs] + \
                    [(path, f"{name} — {Path(path).name}", name, "")
                     for name, path in _discovered_behaviours(panel.config, libs)]

        def opts(pairs, current):
            out = []
            for entry in pairs:
                v, label = entry[0], entry[1]
                dis = entry[2] if len(entry) > 2 else False
                sel = " selected" if (v == current and not dis) else ""
                disa = " disabled" if dis else ""
                out.append(f'<option value="{R.esc(v)}"{sel}{disa}>'
                           f'{R.esc(label)}</option>')
            return "".join(out)

        def lib_opts(pairs, current):
            """Library options carrying the behaviour (and any property preset)
            they implement, so the form can fill those in when one is picked."""
            out = []
            for value, label, behaviour, props in pairs:
                sel = " selected" if value == current else ""
                out.append(f'<option value="{R.esc(value)}"{sel} '
                           f'data-behaviour="{R.esc(behaviour or "")}" '
                           f'data-properties="{R.esc(props or "")}">'
                           f'{R.esc(label)}</option>')
            return "".join(out)

        rows = []
        for entry in entries:
            spec = saved.get(entry.name) or RG.default_assignment(entry)
            backend = spec.get("backend") or entry.backend
            used = RG.regions_using(model, entry.name)
            used_label = f"{len(used)} region(s)"
            if used:
                used_label += ": " + ", ".join(used[:3]) + \
                    ("…" if len(used) > 3 else "")
            n = R.esc(entry.name)
            if entry.name in assignable:
                backend_cell = (f'<select name="backend__{n}" '
                                f'class="backend-sel">'
                                f'{opts(backend_pairs, backend)}</select>')
                model_cell = (
                    f'<span data-when="marmot"><select name="model__{n}">'
                    f'{opts(marmot_pairs, spec.get("model") or "LinearElastic")}'
                    f'</select></span>'
                    f'<span data-when="mfront"><select name="library__{n}" '
                    f'class="lib-sel">'
                    f'{lib_opts(lib_pairs, spec.get("library") or "")}</select>'
                    f'<input name="behaviour__{n}" class="behaviour-in" '
                    f'value="{R.esc(spec.get("behaviour") or "")}" '
                    f'placeholder="behaviour name"></span>'
                    f'<span data-when="builtin" class="muted">parameters →'
                    f'</span>')
                prop_cell = (f'<input name="properties__{n}" '
                             f'class="properties-in" '
                             f'value="{R.esc(spec.get("properties") or "")}" '
                             f'data-when="marmot mfront" '
                             f'placeholder="automatic from the deck">')
            else:
                backend_cell = '<span class="muted">built-in only</span>'
                model_cell = prop_cell = '<span class="muted">—</span>'
            # editable builtin parameters (registry names, then the deck's own)
            desc = by_tag.get(entry.tag)
            saved_params = spec.get("params") or dict(entry.param_pairs())
            inputs, seen = [], set()
            for p in (desc.parameters if desc else []):
                seen.add(p.name)
                unit = f' title="{R.esc(p.unit)}"' if p.unit else ""
                inputs.append(
                    f'<label class="p">{R.esc(p.name)}'
                    f'<input name="bparam__{n}__{R.esc(p.name)}" '
                    f'value="{R.esc(saved_params.get(p.name, p.default))}"'
                    f'{unit}></label>')
            for k, v in entry.param_pairs():
                if k in seen:
                    continue
                inputs.append(
                    f'<label class="p">{R.esc(k)}'
                    f'<input name="bparam__{n}__{R.esc(k)}" '
                    f'value="{R.esc(saved_params.get(k, v))}"></label>')
            params_cell = ('<div class="params">' + "".join(inputs) + '</div>'
                           if inputs else '<span class="muted">—</span>')
            problem = (problems or {}).get(entry.name)
            warn_html = (f'<div class="warn" title="{R.esc(problem)}">'
                         f'⚠ {R.esc(problem[:160])}</div>' if problem else "")
            rows.append(f"""<tr>
              <td><code>{n}</code><div class="muted">{R.esc(entry.tag)}</div>
                {warn_html}</td>
              <td class="muted">{R.esc(used_label)}</td>
              <td>{backend_cell}</td>
              <td>{model_cell}</td>
              <td>{prop_cell}</td>
              <td>{params_cell}</td>
            </tr>""")

        mfront_note_html = ""
        if mfront_blocked:
            mfront_note_html = (
                '<p class="warn">MFront is disabled for this deck: '
                f'{R.esc(mfront_verdict.message)}</p>')
        if problems:
            names = ", ".join(f"<code>{R.esc(k)}</code>" for k in problems)
            mfront_note_html += (
                f'<p class="warn">These assignments will not run: {names}. '
                "See the reason under each solid below — the GEOS stage will "
                "refuse them.</p>")
        return f"""<div class="card"><div class="card-head">
          <h3>Assign constitutive model per region</h3>
          <span class="muted">edit each layer's model and its parameters — the
          GEOS stage applies them</span></div>
        {mfront_note_html}
        <form method="post" action="/case/{case_id}/regions" class="stack">
          <table class="assign"><thead><tr><th>Solid</th><th>Used by</th>
            <th>Backend</th><th>Model / behaviour</th><th>Properties</th>
            <th>Parameters (editable)</th>
          </tr></thead><tbody>{"".join(rows)}</tbody></table>
          <div class="btn-row">
            <button class="btn primary">Save assignments &amp; parameters</button>
            <button class="btn" type="button"
                    onclick="assignAll('builtin')">All built-in</button>
            <button class="btn" type="button"
                    onclick="assignAll('marmot')">All Marmot</button>
            <button class="btn" type="button"{' disabled' if mfront_blocked else ''}
                    onclick="assignAll('mfront')">All MFront</button>
          </div>
          <p class="muted">Saved choices are applied when the GEOS stage runs:
          each solid is rewritten to the backend it names (a
          <code>__regions.xml</code> variant) and its parameters are written
          into the <code>&lt;Constitutive&gt;</code> entry, so one deck can mix
          built-in, Marmot and MFront models with your values.</p>
        </form>
        {_marmot_property_help()}
        <script>
        (function () {{
          function sync(sel) {{
            var row = sel.closest('tr'), want = sel.value;
            row.querySelectorAll('[data-when]').forEach(function (el) {{
              el.hidden = el.getAttribute('data-when').split(' ').indexOf(want) < 0;
            }});
          }}
          document.querySelectorAll('.assign .backend-sel').forEach(function (sel) {{
            sel.addEventListener('change', function () {{ sync(sel); }}); sync(sel);
          }});
          // picking a library fills in the behaviour it implements (and any
          // property preset it ships), so the user need not retype them; fill
          // empty fields on load too, so the form shows what the run will use
          document.querySelectorAll('.assign .lib-sel').forEach(function (sel) {{
            function fill(force) {{
              var row = sel.closest('tr');
              var opt = sel.options[sel.selectedIndex];
              if (!row || !opt) return;
              var beh = row.querySelector('.behaviour-in');
              var props = row.querySelector('.properties-in');
              var b = opt.getAttribute('data-behaviour') || '';
              var p = opt.getAttribute('data-properties') || '';
              if (beh && b && (force || !beh.value)) beh.value = b;
              if (props && p && (force || !props.value)) props.value = p;
            }}
            sel.addEventListener('change', function () {{ fill(true); }});
            fill(false);
          }});
          window.assignAll = function (v) {{
            document.querySelectorAll('.assign .backend-sel').forEach(function (sel) {{
              sel.value = v; sync(sel);
            }});
          }};
        }})();
        </script></div>"""

    def page_job(self, job_id: int):
        panel = self.panel
        job = panel.db.get_job(job_id)
        if not job:
            return self._html(404, "Not found", "<div class='card'>No such job</div>")
        case = panel.db.get_case(job["case_id"])
        log = ""
        if job["log_path"] and Path(job["log_path"]).exists():
            log = Path(job["log_path"]).read_text(errors="replace")[-200000:]
        details = job.get("details") or {}
        hint_html = ""
        if details.get("hint"):
            hint_html = (f'<div class="card error"><h3>What this means</h3>'
                         f'<p>{R.esc(details["hint"])}</p></div>')
        elif job["status"] in BLOCKED_STATUSES:
            hint_html = (f'<div class="card {job["status"]}"><h3>'
                         f'{R.esc(R.BLOCKED_LABEL.get(job["status"], "blocked"))}'
                         f'</h3><p>{R.esc(details.get("message", ""))}</p></div>')
        body = f"""
        <div class="card-head"><h2>Job #{job['id']} · {R.esc(job['stage'])}
          <span class="{R.STATUS_BADGE.get(job['status'],'badge')}">{R.esc(job['status'])}</span></h2>
          <a class="btn" href="/case/{case['id']}">← back to {R.esc(case['name'])}</a></div>
        {hint_html}
        <div class="card"><div class="card-head"><h3>Log</h3>
            <button class="btn copy-btn" data-copy-target="#logbox"
              title="Copy the whole log to the clipboard">⧉ Copy log</button></div>
          <pre class="log" id="logbox"
          data-job="{job['id']}" data-done="{0 if job['status'] in ('queued','running') else 1}">{R.esc(log) or '(no output yet)'}</pre></div>
        <div class="card"><h3>Details</h3><pre>{R.esc(json.dumps(job['details'], indent=2))}</pre></div>
        """
        self._html(200, f"Job #{job_id}", body)

    def page_quick(self):
        panel = self.panel
        geos_ok = panel.config.geos_ready()
        if not geos_ok:
            geos_note = "no (stage 3 will be skipped — set it up in Settings)"
        else:
            backend, image = panel.config.resolve_backend("geos")
            if backend == "docker":
                geos_note = ("yes (docker image <code>%s</code>)"
                             % R.esc(image))
            else:
                geos_note = ("yes (native binary <code>%s</code>)"
                             % R.esc(panel.config["geos_exe"]))
        # external constitutive models: the full unified registry (every Marmot
        # model and every MFront behaviour we can find) + the compiled
        # libraries the Materials page produced and the OGS Hoek-Brown preset.
        reg = unified_registry(panel.config)
        marmot_descs = [d for d in reg if d.family == CONST.MARMOT]
        _supported = [d for d in marmot_descs if d.source == "marmot"]
        _discovered = [d for d in marmot_descs if d.source != "marmot"]

        def _mopt(d, extra=""):
            label = d.id + (f" — {d.label}" if d.label and d.label != d.id
                            else "") + extra
            if d.source != "marmot":      # registered but no property spec
                return (f'<option value="{R.esc(d.id)}" disabled>'
                        f'{R.esc(label)} (needs its own property list — '
                        f'not available)</option>')
            return f'<option value="{R.esc(d.id)}">{R.esc(label)}</option>'

        marmot_options = ""
        if _supported:
            marmot_options += ('<optgroup label="Supported (small-strain)">'
                               + "".join(_mopt(d) for d in _supported)
                               + '</optgroup>')
        if _discovered:
            marmot_options += (
                f'<optgroup label="Registered in the solver '
                f'({len(_discovered)}) — needs a full property list">'
                + "".join(_mopt(d) for d in _discovered) + '</optgroup>')
        compiled = _list_compiled_libraries(panel.materials_root)
        marmot_help = _marmot_property_help()
        discovered = _discovered_behaviours(panel.config, compiled)
        seen_paths: set[str] = set()
        lib_pairs: list[tuple[str, str, str]] = []      # (path, name, label)
        for name, path in compiled:
            seen_paths.add(path)
            lib_pairs.append((path, name, f"{name} — {Path(path).name} (compiled)"))
        for name, path in discovered:
            if path in seen_paths:
                continue
            seen_paths.add(path)
            lib_pairs.append((path, name, f"{name} — {Path(path).name}"))
        lib_options = "".join(
            f'<option value="{R.esc(path)}" data-behaviour="{R.esc(name)}">'
            f'{R.esc(label)}</option>' for path, name, label in lib_pairs)
        # every MFront behaviour name (registry) as a datalist for the field
        mfront_names = "".join(
            f'<option value="{R.esc(d.id)}"></option>'
            for d in reg if d.family == CONST.MFRONT)
        mat_ready = panel.config.geos_mat_ready()
        mat_image = panel.config.geos_mat_image()
        if mat_ready:
            mat_note = f"docker image <code>{R.esc(mat_image)}</code>"
        else:
            mat_note = ("<span class=\"warn\">no dfn-geos-mat image found — "
                        "Marmot/MFront cases cannot run until one is built "
                        "(setup_materials_windows.ps1 -WithGeosMat)</span>")
        hb_props = _hoek_brown_properties()
        body = f"""
        <div class="card narrow">
        <h2>Quick process</h2>
        <p class="muted">Drop a <b>ZIP</b> of your dfnWorks files, a single
        <b>GEOS XML deck</b>, or individual files and press <b>Process</b>.
        The panel inspects the contents and runs the right stage(s)
        automatically, then lets you download the results as one ZIP.</p>
        <form method="post" action="/quick" enctype="multipart/form-data" class="stack">
          <label>Name (optional — derived from the file name otherwise)
            <input name="name" placeholder="my_network"></label>
          <label>ZIP, one XML deck, or loose files
            <input type="file" name="files" multiple required></label>
          <label>What to do
            <select name="action">
              <option value="auto" selected>Auto-detect (recommended)</option>
              <option value="full">Run full pipeline (dfnWorks → convert → GEOS)</option>
              <option value="convert">Convert only (dfnWorks outputs → GEOS case)</option>
              <option value="geos">Run GEOS only (one XML deck, + mesh if it needs one)</option>
            </select></label>
          <label>Constitutive model
            <select name="constitutive" id="constitutive">
              <option value="builtin" selected>Built-in GEOS — run the deck as uploaded</option>
              <option value="marmot">Marmot — convert the deck and run it</option>
              <option value="mfront">MFront — convert the deck and run it</option>
            </select></label>
          <p class="muted"><b>That is everything you have to choose.</b> For
             Marmot and MFront the panel rewrites the deck's
             <code>&lt;Constitutive&gt;</code> block (the solid model is
             replaced, its name kept), compiles a behaviour if one is needed,
             and runs the case in the GEOS build that has the external models —
             {mat_note}. Your uploaded deck is never modified: a
             <code>__marmot</code>/<code>__mfront</code> variant is written next
             to it. The fields below are optional overrides.</p>
          <fieldset id="marmot-fields" hidden class="stack sub">
            <legend>Marmot — optional</legend>
            <label>Model <span class="muted">({len(marmot_descs)} available)</span>
              <select name="marmot_model">
                {marmot_options}
              </select></label>
            <label>Material properties — leave blank to use the deck's moduli
              <input name="marmot_properties"
                     placeholder="automatic from the deck (E;nu)"></label>
            {marmot_help}
          </fieldset>
          <fieldset id="mfront-fields" hidden class="stack sub">
            <legend>MFront — optional</legend>
            <label>Behaviour library
              <span class="muted">({len(lib_pairs) + 2} options)</span>
              <select name="mfront_library" id="mfront-library">
                <option value="" data-behaviour="" selected>built-in linear-elastic (automatic)</option>
                <option value="{R.esc(MAT.HOEK_BROWN_LIBRARY_IN_IMAGE)}" data-behaviour="{R.esc(MAT.HOEK_BROWN['behaviour'])}">Hoek–Brown C2 (in the solver image)</option>
                {lib_options}
              </select></label>
            <label>Behaviour name — filled in by the library you pick
              <input name="mfront_behaviour" list="behaviour-list"
                     placeholder="automatic"></label>
            <datalist id="behaviour-list">{mfront_names}</datalist>
            <label>Material properties — leave blank to use the deck's moduli
              <input name="mfront_properties"
                     placeholder="automatic (YoungModulus;PoissonRatio)"></label>
            <button class="btn" type="button" id="hb-preset">Advanced: fill the
              OGS Hoek–Brown set</button>
          </fieldset>
          <p class="muted">A single XML is enough when the deck is
             self-contained — the EDFM deck (<code>geos_dfn_edfm.xml</code>)
             builds its own matrix mesh, so it needs no other files. Decks that
             point at a mesh (<code>.vtm</code>/<code>.vtu</code>) or at data
             tables (<code>.txt</code>) need those files uploaded with them.</p>
          <p class="muted">Recognised: <code>full_mesh.inp</code>,
             <code>params.txt</code>, <code>polys/</code>,
             <code>dfm_mesh/dfm_tet_mesh.inp</code>, <code>dfn_driver.py</code>,
             GEOS <code>*.xml</code>/<code>*.vtm</code>/<code>*.vtu</code>.
             GEOS solver: <b>{geos_note}</b>.</p>
          <button class="btn primary">Process</button>
        </form>
        <p class="muted">Prefer manual control? Use <a href="/case/new">New case</a>
        and run the three stages yourself.</p>
        </div>
        <script>
        (function () {{
          var sel = document.getElementById('constitutive');
          var groups = {{ marmot: document.getElementById('marmot-fields'),
                         mfront: document.getElementById('mfront-fields') }};
          function sync() {{
            for (var k in groups) groups[k].hidden = (sel.value !== k);
          }}
          sel.addEventListener('change', sync); sync();
          var hb = document.getElementById('hb-preset');
          var libSel = document.getElementById('mfront-library');
          var behField = document.querySelector('[name=mfront_behaviour]');
          // picking a library carries the behaviour it implements (the option
          // says which); the built-in entry clears the field again
          if (libSel && behField) {{
            libSel.addEventListener('change', function () {{
              var opt = libSel.options[libSel.selectedIndex];
              behField.value = opt.getAttribute('data-behaviour') || '';
            }});
          }}
          if (hb) hb.addEventListener('click', function () {{
            sel.value = 'mfront'; sync();
            document.querySelector('[name=mfront_behaviour]').value =
              {json.dumps(MAT.HOEK_BROWN["behaviour"])};
            document.querySelector('[name=mfront_properties]').value =
              {json.dumps(hb_props)};
            document.querySelector('[name=mfront_library]').value =
              {json.dumps(MAT.HOEK_BROWN_LIBRARY_IN_IMAGE)};
          }});
        }})();
        </script>"""
        self._html(200, "Quick process", body, active="quick")

    def action_quick(self):
        """Upload → create case → auto-run detected pipeline."""
        import time as _time

        from . import ingest
        panel = self.panel
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            return self._redirect("/quick")
        boundary_m = re.search(r'boundary="?([^";]+)"?', ctype)
        if not boundary_m:
            return self._redirect("/quick")
        boundary = boundary_m.group(1).encode()
        body = self._body()

        # split parts
        files = []
        text_fields = {"name": "", "action": "auto", "constitutive": "builtin",
                       "marmot_model": "LinearElastic", "marmot_properties": "",
                       "mfront_library": "", "mfront_behaviour": "",
                       "mfront_properties": ""}
        for part in body.split(b"--" + boundary):
            part = part.strip(b"\r\n")
            if not part or part == b"--" or b"\r\n\r\n" not in part:
                continue
            head, data = part.split(b"\r\n\r\n", 1)
            headers = head.decode("utf-8", "replace")
            fn = re.search(r'filename="([^"]*)"', headers)
            if fn and fn.group(1):
                files.append((os.path.basename(
                    fn.group(1).replace("\\", "/")), data))
                continue
            for key in text_fields:
                if f'name="{key}"' in headers:
                    value = data.decode("utf-8", "replace").strip()
                    if value or key in ("marmot_properties", "mfront_properties"):
                        text_fields[key] = value
                    break
        name_field = text_fields["name"]
        action_field = text_fields["action"] or "auto"
        constitutive_field = text_fields["constitutive"] or "builtin"
        if constitutive_field not in CONST.BACKENDS:
            constitutive_field = "builtin"
        if not files:
            return self._redirect("/quick")

        # case name: field, zip stem, or timestamp
        raw_name = name_field or os.path.splitext(files[0][0])[0] or \
            f"case_{int(_time.time())}"
        name = re.sub(r"[^A-Za-z0-9_\-]", "_", raw_name)[:60] or \
            f"case_{int(_time.time())}"
        existing = {c["name"] for c in panel.db.list_cases()}
        base, n = name, 2
        while name in existing:
            name = f"{base}-{n}"
            n += 1

        case_id = panel.db.create_case(name, "created by Quick process",
                                       {"source": "quick",
                                        "action": action_field})
        case_dir = panel.case_dir(panel.db.get_case(case_id))
        case_dir.mkdir(parents=True, exist_ok=True)

        # extract zips / place files
        written: list[str] = []
        loose = []
        for filename, data in files:
            if filename.lower().endswith(".zip"):
                try:
                    written += ingest.safe_extract_zip(data, case_dir)
                except Exception as exc:  # noqa: BLE001
                    (case_dir / "extract_error.txt").write_text(str(exc))
            else:
                loose.append(("files", filename, data))
        if loose:
            written += ingest.place_loose_files(loose, case_dir)

        for rel in written:
            p = case_dir / rel
            panel.db.add_artifact(case_id, "input", rel,
                                  p.stat().st_size if p.is_file() else 0)

        # decide pipeline
        geos_ok = panel.config.geos_ready()
        info = ingest.detect_action(written, geos_ok, case_dir)
        action = action_field if action_field != "auto" else info["action"]
        # an external constitutive model needs a solver that has it built in
        if CONST.needs_rewrite(constitutive_field):
            if panel.config.geos_mat_ready():
                geos_ok = True
            else:
                constitutive_field = "builtin"     # never start a doomed run
        chain_map = {
            "full": ["dfn_mesh", "convert_to_geos"]
                    + (["run_geos"] if geos_ok else []),
            "convert": ["convert_to_geos"],
            "geos": ["run_geos"],
        }
        chain = chain_map.get(action, info["chain"])
        params = {"source": "quick", "action": action, "detected": info,
                  "files": written[:50],
                  "constitutive": constitutive_field}
        for key in ("marmot_model", "marmot_properties", "mfront_library",
                    "mfront_behaviour", "mfront_properties"):
            if text_fields.get(key):
                params[key] = text_fields[key]
        if info.get("deck"):
            params["deck"] = info["deck"]
        # persist first: the job thread reads the case row as soon as it starts
        panel.db.update_case(case_id, params=params)
        if chain:
            panel.runner.submit(case_id, chain[0],
                                details={"quick": True,
                                         "detected": info,
                                         "action": action},
                                chain=chain[1:])
        self._redirect(f"/case/{case_id}")

    def page_layers(self, error: str = ""):
        """The layered-model form: a deck with one region per layer."""
        error_html = f'<p class="warn">{error}</p>' if error else ""
        body = f"""
        <div class="card narrow">
        <h2>Layered model</h2>
        <p class="muted">Build a solid-mechanics deck with <b>one element region
        per layer</b>, each with its own solid — the starting point for assigning
        a different constitutive model (built-in, Marmot or MFront) to every
        layer. Layers run downwards from the top.</p>
        {error_html}
        <form method="post" action="/layers" class="stack">
          <label>Name<input name="name" required pattern="[A-Za-z0-9_\\-]+"
            title="letters, digits, _ and -" placeholder="layered_column"></label>
          <label>Layers — thicknesses in metres, optionally named
            <input name="layers" value="4,4,4,4,4"
              placeholder="4,4,4,4,4   or   cap:2, reservoir:8, base:10"></label>
          <fieldset><legend>Geometry & material (per layer)</legend>
            <div class="grid3">
              <label>Surface z (m)<input name="top" type="number" step="any"
                value="0"></label>
              <label>X extent (m)<input name="x" type="number" step="any"
                value="2"></label>
              <label>Y extent (m)<input name="y" type="number" step="any"
                value="2"></label>
            </div>
            <div class="grid3">
              <label>Young's modulus (Pa)<input name="young" type="number"
                step="any" value="1e10"></label>
              <label>Poisson's ratio<input name="poisson" type="number"
                step="any" value="0.25"></label>
              <label>Density (kg/m³)<input name="density" type="number"
                step="any" value="2700"></label>
            </div>
          </fieldset>
          <p class="muted">Every layer starts as an elastic solid; open the case
          afterwards to give each layer its own model in the
          <b>Assign constitutive model per region</b> table.</p>
          <button class="btn primary">Create layered case</button>
        </form>
        </div>"""
        self._html(200, "Layered model", body, active="layers")

    def action_layers(self):
        """Generate a layered deck and create a case from it."""
        from conversion import layers as LAYERS
        panel = self.panel
        form = self._form()
        name = (form.get("name") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", name):
            return self.page_layers("Give the case a name (letters, digits, "
                                    "_ and -).")
        try:
            layers = LAYERS.parse_layers(form.get("layers", ""))
            deck = LAYERS.layered_deck(
                layers=layers,
                top=float(form.get("top") or 0.0),
                x=(-abs(float(form.get("x") or 2.0)) / 2.0,
                   abs(float(form.get("x") or 2.0)) / 2.0),
                y=(-abs(float(form.get("y") or 2.0)) / 2.0,
                   abs(float(form.get("y") or 2.0)) / 2.0),
                title=name, density=float(form.get("density") or 2700.0),
                young=float(form.get("young") or 1.0e10),
                poisson=float(form.get("poisson") or 0.25))
        except ValueError as exc:
            return self.page_layers(f"Could not build the layers: {R.esc(exc)}")
        existing = {c["name"] for c in panel.db.list_cases()}
        base, n = name, 2
        while name in existing:
            name = f"{base}-{n}"
            n += 1
        case_id = panel.db.create_case(
            name, "layered model", {"source": "layers", "deck": "layered.xml",
                                    "layers": [l.name for l in layers]})
        case_dir = panel.case_dir(panel.db.get_case(case_id))
        case_dir.mkdir(parents=True, exist_ok=True)
        deck_path = case_dir / "layered.xml"
        deck_path.write_text(deck, encoding="utf-8")
        panel.db.add_artifact(case_id, "input", "layered.xml",
                              deck_path.stat().st_size)
        self._redirect(f"/case/{case_id}")

    def download_zip(self, case_id: int):
        """Bundle the case outputs into a downloadable ZIP."""
        import io as _io
        import zipfile as _zipfile
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._html(404, "Not found", "<div class='card'>No such case</div>")
        case_dir = panel.case_dir(case)
        skip_dirs = set()
        buf = _io.BytesIO()
        with _zipfile.ZipFile(buf, "w", _zipfile.ZIP_DEFLATED,
                              compresslevel=6) as zf:
            for p in sorted(case_dir.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(case_dir)
                parts = rel.parts
                if parts and parts[0] in ("logs",) and len(parts) > 1:
                    continue
                if p.name in (".dfnworksrc",) or p.suffix == ".lg":
                    continue
                if parts and parts[0] in skip_dirs:
                    continue
                zf.write(p, arcname=str(rel))
        data = buf.getvalue()
        self._send(200, data, "application/zip", {
            "Content-Disposition":
                f'attachment; filename="{case["name"]}_results.zip"'})

    def _friendly_missing(self, case_id: int, title: str, hint: str) -> None:
        body = f"""
        <div class="card-head"><h2>{R.esc(title)}</h2>
          <a class="btn" href="/case/{case_id}">← back to case</a></div>
        <div class="card"><p>{hint}</p></div>"""
        self._html(404, title, body)

    def download_full_mesh(self, case_id: int):
        """Download just the final dfnWorks surface mesh (full_mesh.inp)."""
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._html(404, "Not found",
                              "<div class='card'>No such case</div>")
        target = ingest.find_full_mesh(panel.case_dir(case))
        if not target:
            return self._friendly_missing(
                case_id, "No full mesh yet",
                "This case has no <code>full_mesh.inp</code> yet. Run the "
                "<b>1 · dfnWorks mesh</b> stage (or upload dfnWorks outputs), "
                "then this button downloads the final surface mesh on its own.")
        self._send(200, target.read_bytes(), "application/octet-stream", {
            "Content-Disposition":
                f'attachment; filename="{case["name"]}_full_mesh.inp"'})

    def download_dfnworks(self, case_id: int):
        """Download all dfnWorks stage outputs (the output/ folder) as a ZIP."""
        import io as _io
        import zipfile as _zipfile
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._html(404, "Not found",
                              "<div class='card'>No such case</div>")
        files = ingest.dfnworks_output_files(panel.case_dir(case))
        if not files:
            return self._friendly_missing(
                case_id, "No dfnWorks outputs yet",
                "Nothing from dfnWorks was found in this case. Run the "
                "<b>1 · dfnWorks mesh</b> stage first — then this button "
                "bundles the whole <code>output/</code> folder (mesh "
                "<code>.inp/.uge</code>, <code>polys/</code>, "
                "<code>params.txt</code>, the DFM mesh, …) as one ZIP, "
                "separate from the full results.")
        buf = _io.BytesIO()
        with _zipfile.ZipFile(buf, "w", _zipfile.ZIP_DEFLATED,
                              compresslevel=6) as zf:
            for path, arc in files:
                zf.write(path, arcname=arc)
        self._send(200, buf.getvalue(), "application/zip", {
            "Content-Disposition":
                f'attachment; filename="{case["name"]}_dfnworks_output.zip"'})

    # ------------------------------------------------------------- DFN edit --
    def page_case_edit(self, case_id: int, draft: dict | None = None,
                       error: str = "", notice: str = "") -> None:
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._html(404, "Not found",
                              "<div class='card'>No such case</div>")
        params = draft if draft is not None else dict(case.get("params") or {})
        families = list(params.get("families") or [])
        fractures = list(params.get("fractures") or [])
        if draft is None and not families and not fractures:
            # nothing defined yet — show the driver's default layout to edit
            families = [dict(f) for f in DEFAULT_FAMILIES]
        fam_rows = "".join(_family_row_html(i, f)
                           for i, f in enumerate(families))
        uf_rows = "".join(_uf_row_html(i, f)
                          for i, f in enumerate(fractures))
        domain = [float(v) for v in (params.get("domain") or [6.0] * 3)]
        bf = params.get("boundary_faces") or [1, 1, 0, 0, 0, 0]
        bf_val = ",".join(str(int(v)) for v in bf)
        n_poly = int(params.get("n_poly") or 0)
        unmapped = params.get("dfn_unmapped") or {}
        notes = params.get("dfn_notes") or []
        notes_html = "".join(f"<p class='muted'>ℹ {R.esc(n)}</p>" for n in notes)
        unmapped_html = ""
        if unmapped:
            rows = "".join(f"<tr><td><code>{R.esc(k)}</code></td>"
                           f"<td><code>{R.esc(v)}</code></td></tr>"
                           for k, v in unmapped.items())
            src = params.get("dfn_source")
            src_note = f" (from <code>{R.esc(src)}</code>)" if src else ""
            unmapped_html = f"""
            <div class="card"><h3>Other dfnGen keys read from the uploaded
              deck{src_note}</h3>
              <p class="muted">These are kept verbatim for reference; the panel
              does not edit them.</p>
              <table><thead><tr><th>Key</th><th>Value</th></tr></thead>
              <tbody>{rows}</tbody></table></div>"""
        net_html = PV.params_preview_html(params)
        err_html = f"<div class='card error'>{error}</div>" if error else ""
        ok_html = f"<div class='card ok-card'>{notice}</div>" if notice else ""
        body = f"""
        <div class="card-head"><h2>Edit DFN — {R.esc(case['name'])}</h2>
          <span class="btn-row"><a class="btn" href="/case/{case_id}">← back
            to case</a></span></div>
        {err_html}{ok_html}
        <form method="post" action="/case/{case_id}/params" class="stack">
          <input type="hidden" name="fam_count" value="{len(families)}">
          <input type="hidden" name="uf_count" value="{len(fractures)}">
          <fieldset><legend>Domain & mesh</legend>
            <div class="grid3">
              <label>Domain X (m)<input name="dx" type="number" step="any"
                value="{_g(domain[0])}"></label>
              <label>Domain Y (m)<input name="dy" type="number" step="any"
                value="{_g(domain[1])}"></label>
              <label>Domain Z (m)<input name="dz" type="number" step="any"
                value="{_g(domain[2])}"></label>
            </div>
            <div class="grid3">
              <label>Mesh h (m)<input name="h" type="number" step="any"
                value="{_g(params.get('h', 0.35))}"></label>
              <label>Seed<input name="seed" type="number"
                value="{int(params.get('seed', 42))}"></label>
              <label>Threads<input name="ncpu" type="number"
                value="{int(params.get('ncpu', 4))}"></label>
            </div>
            <label class="chk"><input type="checkbox" name="mesh_dfm"
              {"checked" if params.get("mesh_dfm", True) else ""}>
              Also build the conforming fracture–matrix DFM mesh (needed for
              the conformal GEOS path)</label>
          </fieldset>
          <fieldset><legend>Fracture count & boundaries</legend>
            <div class="grid3">
              <label>Number of fractures (nPoly)
                <input name="n_poly" type="number" min="1"
                  value="{n_poly}"></label>
              <label>Boundary faces (x−, x+, y−, y+, z−, z+)
                <input name="boundary_faces" value="{bf_val}"></label>
              <label class="chk"><input type="checkbox"
                name="ignore_boundary_faces"
                {"checked" if params.get("ignore_boundary_faces") else ""}>
                Keep every cluster of intersecting fractures even if it
                touches none of the flagged boundary faces (dfnGen
                <code>ignoreBoundaryFaces</code>; recommended for small
                networks)</label>
            </div>
            <p class="muted"><b>nPoly</b> = the total number of fractures
            dfnGen accepts before it stops (user fractures included; leave
            blank for the default of 24). This is the direct way to control
            <i>how many</i> fractures the network has.</p>
          </fieldset>
          <fieldset><legend>Stochastic families</legend>
            <div class="tbl-scroll"><table class="edit-grid">
              <thead><tr><th>Shape</th><th>Distribution</th><th>Size</th>
                <th title="log std (log_normal only)">Log SD</th><th>Min</th>
                <th>Max</th><th>Aspect</th><th>Prob</th><th>Trend°</th>
                <th>Plunge°</th><th title="Fisher kappa">Kappa</th>
                <th title="constant beta rotation">β const</th><th title="beta angle">β°</th>
                <th title="remove row">✕</th></tr></thead>
              <tbody>{fam_rows}</tbody></table></div>
            <p class="muted">{_FAMILY_DIST_HELP}</p>
            <span><button class="btn" name="add_family" value="1">＋ Add
              family</button></span>
          </fieldset>
          <fieldset><legend>User-defined fractures (exact placement)</legend>
            <div class="tbl-scroll"><table class="edit-grid">
              <thead><tr><th>Shape</th><th>Radius<br>(half size, m)</th>
                <th>Aspect</th><th>Center x,y,z (m)</th>
                <th>Normal x,y,z</th><th>Permeability</th>
                <th title="remove row">✕</th></tr></thead>
              <tbody>{uf_rows}</tbody></table></div>
            <p class="muted">These fractures are inserted exactly as given
            (dfnGen/FRAM still rejects intersections shorter than
            <code>h</code> — keep margins larger than the mesh resolution).</p>
            <span><button class="btn" name="add_fracture" value="1">＋ Add
              fracture</button></span>
          </fieldset>
          <fieldset><legend>Network preview (from these parameters)</legend>
            {net_html}
          </fieldset>
          <div class="btn-row">
            <button class="btn primary" name="action" value="save">💾 Save</button>
            <button class="btn" name="action" value="save_run">💾 Save &
              run mesh</button>
            <button class="btn" name="action" value="reset"
              onclick="return confirm('Reset the DFN configuration to defaults? Current settings (including imported .dat values) will be replaced.')">↺
              Reset to defaults</button>
          </div>
        </form>
        {unmapped_html}{notes_html}
        """
        self._html(200, f"Edit DFN · {case['name']}", body)

    def action_case_regions(self, case_id: int):
        """Persist the per-region constitutive assignments the user confirmed."""
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._redirect("/")
        deck = _resolve_deck(case, panel.case_dir(case))
        if deck is not None:
            model = RG.analyze_deck(deck)
            params = dict(case.get("params") or {})
            params["regions"] = RG.assignments_from_form(self._form(), model)
            panel.db.update_case(case_id, params=params)
        return self._redirect(f"/case/{case_id}")

    def action_case_params(self, case_id: int):
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._redirect("/")
        form = self._form()
        if form.get("action") == "reset":
            panel.db.update_case(case_id, params=default_params())
            return self.page_case_edit(
                case_id, None,
                notice="<b>Reset to default DFN configuration.</b> Domain, "
                       "mesh, families and the fracture count are back to "
                       "the standard setup.")
        params, errors = _params_from_form(form, case.get("params") or {})
        err_html = "<br>".join(errors)
        if "add_family" in form:
            draft = dict(params)
            draft["families"] = list(params.get("families") or []) + \
                [dict(_BLANK_FAMILY)]
            return self.page_case_edit(case_id, draft, error=err_html)
        if "add_fracture" in form:
            draft = dict(params)
            draft["fractures"] = list(params.get("fractures") or []) + \
                [{}]
            return self.page_case_edit(case_id, draft, error=err_html)
        if errors:
            return self.page_case_edit(case_id, params, error=err_html)
        panel.db.update_case(case_id, params=params)
        if form.get("action") == "save_run":
            panel.runner.submit(case_id, STAGE_DFN_MESH)
            return self._redirect(f"/case/{case_id}")
        return self.page_case_edit(
            case_id, None,
            notice="<b>Saved.</b> The dfnWorks driver is regenerated from "
                   "these parameters when the mesh stage runs.")

    def page_settings(self):
        panel = self.panel
        c = panel.config
        fields = [
            ("dfnworks_path", "dfnWorks repository", c["dfnworks_path"]),
            ("lagrit_exe", "LaGriT executable", c["lagrit_exe"]),
            ("geos_exe", "GEOS executable (native backend only; blank = docker)",
             c["geos_exe"]),
            ("python_exe", "Python for dfnWorks (blank = panel python)",
             c["python_exe"]),
            ("dfnworks_backend", "dfnWorks backend (auto|native|docker)",
             c["dfnworks_backend"]),
            ("dfnworks_docker_image", "dfnWorks docker image",
             c["dfnworks_docker_image"]),
            ("geos_backend", "GEOS backend (auto|native|docker)", c["geos_backend"]),
            ("geos_docker_image",
             "GEOS docker image (blank = auto-detect dfn-geos:1.1)",
             c["geos_docker_image"]),
            ("geos_mat_docker_image",
             "GEOS image for Marmot/MFront cases (blank = auto-detect "
             "dfn-geos-mat:1.0)",
             c["geos_mat_docker_image"]),
            ("materials_backend",
             "Material libraries backend (auto|native|docker)",
             c["materials_backend"]),
            ("materials_docker_image",
             "Material docker image (blank = auto-detect dfn-materials:1.0)",
             c["materials_docker_image"]),
            ("mfront_exe",
             "MFront executable (blank = autodetect on PATH)",
             c["mfront_exe"]),
            ("mgis_python",
             "Python with MGIS bindings (blank = autodetect python3)",
             c["mgis_python"]),
            ("marmot_dir",
             "Marmot install prefix (blank = autodetect)",
             c["marmot_dir"]),
        ]
        inputs = "".join(
            f"<label>{R.esc(label)}"
            f"<input name=\"{name}\" value=\"{R.esc(value)}\"></label>"
            for name, label, value in fields)
        backend, image = c.resolve_backend("geos")
        detected = c.detect_geos_image()
        if backend == "docker" and image:
            solver = (f"✅ docker image <code>{R.esc(image)}</code> "
                      "(binary <code>/opt/geos/bin/geosx</code> inside it)")
            if not c["geos_docker_image"]:
                solver += (" — detected locally; you can leave the image field "
                           "blank.")
        elif backend == "native" and c["geos_exe"]:
            solver = f"✅ native binary <code>{R.esc(c['geos_exe'])}</code>"
        else:
            solver = ("<span class=\"warn\">⚠ not configured — stage 3 (Run GEOS) "
                      "will refuse.</span>")
            if detected:
                solver += (f" A GEOS image (<code>{R.esc(detected)}</code>) "
                           "exists; set 'GEOS backend' to docker to use it.")
        mat_image = c.geos_mat_image()
        if mat_image:
            mat_solver = (f"✅ docker image <code>{R.esc(mat_image)}</code> "
                          "(used for Marmot/MFront cases)")
        else:
            mat_solver = ("<span class=\"warn\">⚠ no <code>dfn-geos-mat</code> "
                          "image found — cases that select the Marmot or MFront "
                          "constitutive backend will refuse to run. Build it "
                          "with <code>setup_materials_windows.ps1 -WithGeosMat"
                          "</code> (or <code>docker/build_geos_mat_image.sh"
                          "</code>).</span>")
        key = (c["openrouter_api_key"] or "").strip()
        key_placeholder = ("••••••••  (a key is stored — paste a new one to "
                           "replace)" if key else "sk-or-v1-…")
        model_field = CUI.model_picker(
            c["openrouter_default_model"], chat.DEFAULT_MODEL,
            panel.chat_models(fetch=False),
            name="openrouter_default_model", field_id="default-model",
            placeholder="Search all models — try “glm”, “qwen” or “free”")
        body = f"""
        <div class="card narrow"><h2>Settings</h2>
        <form method="post" action="/settings" class="stack">
          <input type="hidden" name="form" value="main">
          {inputs}
          <label class="chk"><input type="checkbox" name="use_compat_pythonpath"
            {"checked" if c["use_compat_pythonpath"] else ""}>
            Prepend workbench <code>compat/</code> + <code>vendor/</code> to
            PYTHONPATH so pydfnworks runs without pandas/pyvtk/h5py/fpdf
            (recommended; disable if your env has full dependencies)</label>
          <button class="btn primary">Save</button>
        </form>
        <p class="muted"><strong>GEOS solver:</strong> {solver}</p>
        <p class="muted"><strong>Marmot/MFront solver:</strong> {mat_solver}</p>
        <p class="muted"><strong>Material libraries:</strong> {_materials_status_html(c)}</p>
        <p class="muted">Settings are stored in <code>{R.esc(c.path)}</code>.</p></div>
        <div class="card narrow"><h2>AI assistant (OpenRouter)</h2>
        <form method="post" action="/settings" class="stack">
          <input type="hidden" name="form" value="ai">
          <label>OpenRouter API key
            <input type="password" name="openrouter_api_key" value=""
                   autocomplete="off"
                   placeholder="{R.esc(key_placeholder)}"></label>
          <label>Default model
            {model_field}</label>
          <label class="chk"><input type="checkbox" name="clear_key">
            remove the stored key</label>
          <button class="btn primary">Save</button>
        </form>
        <p class="muted"><span id="credit-badge" class="credit">credits: …</span>
          · the key is kept in <code>config.json</code> (git-ignored) and is
          never sent anywhere except <code>openrouter.ai</code>.
          <a href="/chat">Open the assistant</a> ·
          <a href="/agents">Manage assistants</a></p>
        <p class="muted">The chat has two modes: a <b>Workbench Engineer</b>
          onboarded on this project and its dependency chain, and a role-free
          <b>general assistant</b>. Neither can change the source tree — they
          explain, plan, and hand you files to download.</p></div>
        """
        self._html(200, "Settings", body, active="settings")

    def page_docs(self):
        body = f"""
        <div class="card"><h2>Workflow guide</h2>
        <ol>
          <li><b>Create a case</b> — defines the domain, mesh resolution
              (<code>h</code>) and the fracture network (user-defined or
              stochastic families).</li>
          <li><b>Edit the DFN (✎ Edit DFN)</b> — any time before meshing:
              change the model dimensions, the <b>number of fractures</b>
              (nPoly), or the family/user-fracture tables. Upload a dfnGen
              <code>.dat</code> deck on the case page to pre-fill the editor
              from an existing model. The page shows an SVG preview of the
              network (XY/XZ/YZ) from the current parameters, and the real
              generated polygons after a mesh run.</li>
          <li><b>Run “dfnWorks mesh”</b> — runs dfnGen + LaGriT
              (<code>full_mesh.inp/uge</code>, and optionally the conforming
              DFM mesh with fracture facets).</li>
          <li><b>Download the dfnWorks results</b> — from the case header:
              <i>⬇ Full mesh (.inp)</i> for just the surface mesh,
              <i>⬇ dfnWorks output (.zip)</i> for every dfnWorks artifact
              (the whole <code>output/</code> folder), and
              <i>⬇ Results (.zip)</i> for the whole case.</li>
          <li><b>Run “Convert → GEOS”</b> — produces a VTK multi-block case
              (<code>main.vtu</code> matrix + <code>fracture.vtu</code> face
              block with <code>collocated_nodes</code>) and two ready-to-run
              GEOS decks:
              <ul>
                <li><code>geos_dfn_fractures.xml</code> — conformal fracture
                    flow (Option B),</li>
                <li><code>geos_dfn_edfm.xml</code> — EDFM reconstruction
                    (Option C).</li>
              </ul></li>
          <li><b>Run “Run GEOS”</b> — executes GEOS on the converted case
              (configure the GEOS executable in Settings).</li>
        </ol>
        <p>See <code>report/feasibility_report.md</code> in the workbench for
        the full Task-1 feasibility study.</p>
        <p><b>Material libraries</b> — the <a href="/materials">Materials
        page</a> manages external constitutive models (MFront/MGIS, Marmot):
        it detects the toolchain, compiles <code>.mfront</code> behaviours
        into shared libraries, verifies them with MTest (including the
        OpenGeoSys Hoek–Brown model) and generates the GEOS XML section for
        them. See <code>docs/MATERIAL_LIBRARIES.md</code> and
        <code>report/constitutive_libraries_report.md</code>.</p>
        <p><b>Per-region constitutive models</b> — GEOS assigns constitutive
        models <i>per element region</i>, so a layered or zoned mesh can run a
        different model in every layer — built-in, Marmot and MFront mixed in
        one deck. On a case page the <b>Constitutive review</b> table lists each
        region, the model it uses and its parameter values; the
        <b>Assign constitutive model per region</b> table lets you confirm or
        change the backend and inputs per solid, and saving stores them on the
        case. When the GEOS stage runs, each solid is rewritten to the backend
        it names (a <code>__regions.xml</code> variant — your upload is never
        modified), every MFront behaviour library is staged next to the deck,
        and the per-region report is written to
        <code>logs/constitutive_review.md</code>. Use the
        <a href="/layers">Layered model</a> page to generate a deck with one
        region per layer to start from.</p>
        <p><b>AI assistant</b> — the <a href="/chat">Assistant page</a> is an
        OpenRouter chat with two modes: a <i>Workbench Engineer</i> onboarded on
        this project and its dependency chain (it helps write and wire MFront /
        Marmot constitutive models, including a Hoek–Brown behaviour and a
        von-Mises-type model, and maps GEOS parameters), and a role-free
        <i>general</i> assistant. Add an OpenRouter key in
        <a href="/settings">Settings</a>; the page then shows the credit balance
        and the live model list. You can attach files to a message and download
        the files the assistant hands back, and every conversation is kept in
        the panel's history. <b>An assistant can never change this project's
        source code</b> — it explains, plans and gives you files to apply by
        hand. See <code>docs/AI_ASSISTANT.md</code>.</p></div>
        """
        self._html(200, "Guide", body, active="docs")

    # ------------------------------------------------------------- materials --
    def page_materials(self, compile_result: dict | None = None,
                       verify_result: dict | None = None,
                       snippet: dict | None = None,
                       introspect_result: dict | None = None,
                       notice: str = "", error: str = "") -> None:
        panel = self.panel
        c = panel.config
        backend = _materials_backend(c)
        env = MAT.detect_environment_in(backend, c["mfront_exe"],
                                        c["mgis_python"], c["marmot_dir"])
        hb_src = MAT.hoek_brown_present(panel.materials_root)
        hb_lib, hb_lib_ok = MAT.hoek_brown_library_in(backend,
                                                      panel.materials_root)
        libs = _list_compiled_libraries(panel.materials_root)
        lib_opts = "".join(
            f'<option value="{R.esc(p)}">{R.esc(n)}</option>'
            for n, p in libs)
        err_html = f"<div class='card error'>{error}</div>" if error else ""
        ok_html = f"<div class='card ok-card'>{notice}</div>" if notice else ""

        compile_html = self._materials_compile_card(compile_result)
        verify_html = self._materials_verify_card(verify_result)
        snippet_html = self._materials_snippet_card(snippet)

        prefix_libs = MAT.list_prefix_libraries_in(backend)
        if prefix_libs:
            prefix_libs_html = f"""
          <table><thead><tr><th>Behaviour</th><th>Library</th><th></th></tr></thead>
          <tbody>{''.join(
              f'<tr><td><code>{R.esc(n)}</code></td>'
              f'<td class="muted"><code>{R.esc(p)}</code></td>'
              f'<td class="actions"><form method="post" action="/materials/introspect">'
              f'<input type="hidden" name="behaviour" value="{R.esc(n)}">'
              f'<input type="hidden" name="library" value="{R.esc(p)}">'
              f'<button class="link-btn">inspect</button></form></td></tr>'
              for n, p in prefix_libs[:60])}</tbody></table>
          {f'<p class="muted">… {len(prefix_libs) - 60} more (only the first 60 are listed).</p>' if len(prefix_libs) > 60 else ''}"""
        else:
            prefix_libs_html = ('<p class="muted">None found — install '
                                'TFEL/MGIS/MFrontGallery or compile a behaviour '
                                'above.</p>')

        hb_buttons = ""
        if hb_src:
            hb_buttons = f"""
            <form method="post" action="/materials/compile" class="btn-row">
              <input type="hidden" name="preset" value="hoek_brown">
              <button class="btn primary">⚙ Compile HoekBrownC2</button>
            </form>"""
        else:
            hb_buttons = """
            <form method="post" action="/materials/fetch-hoekbrown">
              <button class="btn primary">⬇ Fetch HoekBrownC2.mfront from OpenGeoSys</button>
            </form>"""
        if hb_lib_ok:
            extra = ""
            if backend.is_docker and not hb_src:
                extra = (" <span class=\"muted\">(using the library baked into "
                         f"<code>{R.esc(backend.image)}</code>)</span>")
            hb_buttons += f"""
            <form method="post" action="/materials/verify" class="btn-row">
              <input type="hidden" name="preset" value="hoek_brown">
              <button class="btn">▶ Verify with MTest (OGS benchmark load)</button>
            </form>{extra}"""
        if hb_src:
            hb_status = (f"<code>{R.esc(hb_src.relative_to(panel.materials_root))}"
                         "</code>")
        elif hb_lib_ok and backend.is_docker:
            # The image ships the compiled behaviour; the host copy is only
            # needed to show/recompile it, so this is a state, not a problem.
            hb_status = ("<span class='muted'>not fetched on this host — "
                         "verification uses the library baked into "
                         f"<code>{R.esc(backend.image)}</code></span>")
        else:
            hb_status = "<span class='warn'>source not fetched yet</span>"

        body = f"""
        <div class="card-head"><h2>Material libraries</h2>
          <span class="muted">external constitutive models for GEOS —
          MFront/MGIS · Marmot (Task-2 extension)</span>
          <span class="btn-row"><a class="btn" href="/docs">← guide</a></span></div>
        {err_html}{ok_html}
        <div class="card"><h3>Toolchain</h3>
          <table><thead><tr><th>Component</th><th>Status</th></tr></thead>
          <tbody>{_env_rows_html(env)}</tbody></table>
          <p class="muted">Two ways to provide this toolchain — the panel
          picks one automatically (<i>Mode</i> row above): install it
          natively on the host (<code>bash setup_materials_ubuntu.sh</code>,
          Ubuntu/WSL2) or build the docker image
          (<code>docker build -f docker/materials.Dockerfile -t
          dfn-materials:1.0 .</code>) — <b>Windows always uses the image</b>
          (Docker Desktop), like dfnWorks and GEOS here. Details,
          troubleshooting and the version-pairing table:
          <code>docs/MATERIAL_LIBRARIES.md</code>. Behaviour sources and
          compiled libraries live in
          <code>{R.esc(panel.materials_root)}</code> on the host, mounted at
          <code>/work</code> inside the image.</p>
        </div>
        <div class="card"><h3>Hoek–Brown model (OpenGeoSys benchmark)</h3>
          <p class="muted">Non-associated Hoek–Brown plasticity with a C²
          smooth yield surface ({R.esc(MAT.HOEK_BROWN['license'])}). The
          single <code>.mfront</code> source compiles independently of
          OpenGeoSys — only MFront is needed. <a
          href="{R.esc(MAT.HOEK_BROWN['reference'])}" target="_blank"
          rel="noopener">Benchmark reference</a>.</p>
          <p>Source: {hb_status}</p>
          {hb_buttons}
        </div>
        <div class="card"><h3>Compile your own behaviour</h3>
          <form method="post" action="/materials/compile"
                enctype="multipart/form-data" class="stack">
            <label>Upload a <code>.mfront</code> source
              <input type="file" name="source" accept=".mfront"></label>
            <label>… or paste the source
              <textarea name="source_text" rows="8"
                placeholder="@Behaviour MyModel;&#10;@DSL Implicit; ..."></textarea></label>
            <button class="btn primary">⚙ Compile (mfront --obuild --interface=generic)</button>
          </form>
          <p class="muted">Compilation runs your source through
          <code>mfront</code> and the C++ compiler — only submit sources you
          trust. Compiled libraries land under
          <code>materials/compiled/&lt;Behaviour&gt;/</code>.</p>
        </div>
        {compile_html}{verify_html}
        <div class="card"><h3>Behaviours in the install prefix</h3>
          <p class="muted">Libraries found in the TFEL/MGIS install prefix
          (e.g. everything built from MFrontGallery). “Inspect” loads one
          through MGIS and lists its interface.</p>
          {prefix_libs_html}
        </div>
        {self._materials_introspect_card(introspect_result)}
        <div class="card"><h3>GEOS deck section for an external model</h3>
          <p class="muted">Generates the <code>&lt;Constitutive&gt;</code>
          entry that binds an external model into a GEOS deck — an
          <code>&lt;MFront&gt;</code> behaviour, or a
          <code>&lt;Marmot&gt;</code> model. Requires a GEOS build with the
          external-material interface (<code>dfn-geos-mat</code>, Task-2
          Stage 2 — see the report); the MTest deck verifies the MFront
          behaviour itself today.</p>
          <form method="post" action="/materials/snippet" class="stack">
            <input type="hidden" name="kind" value="mfront">
            <label>Behaviour name
              <input name="behaviour" list="known_behaviours" required
                     placeholder="HoekBrownC2"></label>
            <datalist id="known_behaviours">{lib_opts}</datalist>
            <label>Behaviour library (path of the shared library)
              <input name="library" list="known_libraries"
                     placeholder="libHoekBrownC2.so"></label>
            <datalist id="known_libraries">{lib_opts}</datalist>
            <label>GEOS material name
              <input name="material_name" placeholder="rock_hoek_brown"></label>
            <label>Material properties (JSON, stress in Pa)
              <textarea name="properties" rows="6"
                placeholder='{{"YoungModulus": 1.0e10, ...}}'></textarea></label>
            <button class="btn primary">Generate &lt;MFront&gt; section + MTest deck</button>
          </form>
          <form method="post" action="/materials/snippet" class="stack">
            <input type="hidden" name="kind" value="marmot">
            <label>Marmot model name
              <input name="model" required placeholder="LinearElastic"></label>
            <label>GEOS material name
              <input name="material_name" placeholder="marmot_rock"></label>
            <label>Material properties (JSON list, in the order the model
              expects them)
              <textarea name="properties" rows="3"
                placeholder="[2.0e10, 0.25]"></textarea></label>
            <button class="btn primary">Generate &lt;Marmot&gt; section</button>
          </form>
        </div>
        {snippet_html}
        """
        self._html(200, "Materials", body, active="materials")

    def _materials_compile_card(self, res: dict | None) -> str:
        if not res:
            return ""
        badge = ("<span class='badge badge-done'>ok</span>" if res["ok"]
                 else "<span class='badge badge-failed'>failed</span>")
        libs = ""
        if res["libraries"]:
            rows = "".join(f"<li><code>{R.esc(p)}</code></li>"
                           for p in res["libraries"])
            libs = f"<p><b>Library:</b></p><ul>{rows}</ul>"
        intro = ""
        data = res.get("introspect") or {}
        if "error" not in data and data:
            rows = "".join(
                f"<tr><td>{R.esc(k)}</td><td><code>{R.esc(', '.join(v) if isinstance(v, list) else v)}</code></td></tr>"
                for k, v in data.items() if v)
            intro = f"""<p><b>MGIS interface of the behaviour:</b></p>
            <table><tbody>{rows}</tbody></table>"""
        elif data.get("error"):
            intro = (f"<p class='muted'>MGIS introspection unavailable "
                     f"({R.esc(data['error'])[:200]}).</p>")
        mtest = ""
        if res.get("mtest_text"):
            mtest = f"""<p><b>MTest verification deck</b>
            (<code>{R.esc(res.get('mtest_path', ''))}</code>):</p>
            <details><summary>show MTest deck</summary>
              <button class="btn copy-btn" data-copy-target="#mtestpre">⧉ Copy</button>
              <pre class="log" id="mtestpre">{R.esc(res['mtest_text'])}</pre></details>"""
        log = f"""<p><b>mfront log</b></p>
            <details><summary>show compiler log</summary>
              <button class="btn copy-btn" data-copy-target="#cmpre">⧉ Copy</button>
              <pre class="log" id="cmpre">{R.esc(res['log']) or '(empty)'}</pre></details>"""
        return f"""
        <div class="card"><h3>Compilation result — {R.esc(res.get('behaviour', ''))}
          {badge}</h3>
          {libs}{intro}{mtest}{log}
        </div>"""

    def _materials_verify_card(self, res: dict | None) -> str:
        if not res:
            return ""
        badge = ("<span class='badge badge-done'>passed</span>" if res["ok"]
                 else "<span class='badge badge-failed'>failed</span>")
        tail = (res["log"] or "")[-20000:]
        return f"""
        <div class="card"><h3>MTest verification {badge}</h3>
          <p class="muted"><code>{R.esc(res['cmd'])}</code></p>
          <pre class="log">{R.esc(tail) or '(no output)'}</pre>
        </div>"""

    def _materials_introspect_card(self, res: dict | None) -> str:
        if not res:
            return ""
        if res.get("error"):
            return f"""
        <div class="card error"><h3>MGIS introspection failed</h3>
          <pre>{R.esc(res['error'])}</pre>
          <p class="muted">Is MGIS installed with python bindings, and does
          <code>mgis_python</code> in Settings point at the right
          interpreter?</p></div>"""
        rows = "".join(
            f"<tr><td>{R.esc(k)}</td><td><code>"
            f"{R.esc(', '.join(v) if isinstance(v, list) else v)}</code></td></tr>"
            for k, v in res.items() if v)
        return f"""
        <div class="card"><h3>MGIS interface — {R.esc(res.get('behaviour', ''))}</h3>
          <table><tbody>{rows}</tbody></table></div>"""

    def _materials_snippet_card(self, snip: dict | None) -> str:
        if not snip:
            return ""
        return f"""
        <div class="card"><h3>Generated GEOS section — {R.esc(snip['behaviour'])}</h3>
          <p><b>GEOS <code>&lt;Constitutive&gt;</code> entry:</b></p>
          <button class="btn copy-btn" data-copy-target="#snipxml">⧉ Copy</button>
          <pre class="log" id="snipxml">{R.esc(snip['xml'])}</pre>
          {f"<p><b>MTest deck:</b></p><pre class='log'>{R.esc(snip['mtest'])}</pre>" if snip.get('mtest') else ''}
        </div>"""

    def action_fetch_hoekbrown(self):
        panel = self.panel
        try:
            dest = MAT.fetch_hoek_brown(panel.materials_root)
        except Exception as exc:  # noqa: BLE001 — network/HTTP errors
            return self.page_materials(
                error=f"Could not fetch the Hoek–Brown source: {R.esc(exc)}<br>"
                      "Download "
                      f"<code>{R.esc(MAT.HOEK_BROWN['source_url'])}</code> "
                      "manually and upload it on this page instead.")
        return self.page_materials(
            notice=f"<b>Hoek–Brown source fetched</b> → "
                   f"<code>{R.esc(dest.name)}</code>. Press "
                   "<b>⚙ Compile</b> to build the behaviour library.")

    def action_material_compile(self):
        panel = self.panel
        c = panel.config
        backend = _materials_backend(c)
        env = MAT.detect_environment_in(backend, c["mfront_exe"],
                                        c["mgis_python"], c["marmot_dir"])
        if backend.is_docker and not backend.image:
            return self.page_materials(
                error="<b>No material docker image.</b> Build it once: "
                      "<code>docker build -f docker/materials.Dockerfile "
                      "-t dfn-materials:1.0 .</code> — or install the tools "
                      "natively (<code>setup_materials_ubuntu.sh</code>).")
        if not env["mfront_version"] and not backend.is_docker:
            return self.page_materials(
                error="<b>MFront not found.</b> Install TFEL/MFront first — "
                      "<code>bash setup_materials_ubuntu.sh</code>, or build "
                      "the docker image (<code>docker build -f "
                      "docker/materials.Dockerfile -t dfn-materials:1.0 ."
                      "</code>), then check Settings.")
        # form parsing — the upload form is multipart, the Hoek–Brown
        # preset buttons are plain (urlencoded) forms; accept both
        ctype = self.headers.get("Content-Type", "")
        upload, source_text, preset = None, "", ""
        if "multipart/form-data" in ctype:
            m = re.search(r'boundary="?([^";]+)"?', ctype)
            if not m:
                return self.page_materials(
                    error="malformed multipart form (no boundary)")
            boundary = m.group(1).encode()
            for part in self._body().split(b"--" + boundary):
                part = part.strip(b"\r\n")
                if not part or part == b"--" or b"\r\n\r\n" not in part:
                    continue
                head, data = part.split(b"\r\n\r\n", 1)
                headers = head.decode("utf-8", "replace")
                if 'name="preset"' in headers:
                    preset = data.decode("utf-8", "replace").strip()
                elif 'name="source_text"' in headers:
                    source_text = data.decode("utf-8", "replace")
                else:
                    fn = re.search(r'filename="([^"]*)"', headers)
                    if fn and fn.group(1) and data:
                        upload = (os.path.basename(
                            fn.group(1).replace("\\", "/")), data)
        else:
            form = self._form()
            preset = (form.get("preset") or "").strip()
            source_text = form.get("source_text") or ""
        sources_dir = panel.materials_root / "sources"
        sources_dir.mkdir(parents=True, exist_ok=True)
        try:
            if preset == "hoek_brown":
                src = MAT.hoek_brown_present(panel.materials_root)
                if not src:
                    return self.page_materials(
                        error="<b>Hoek–Brown source not fetched yet.</b> "
                              "Press “⬇ Fetch” first.")
            elif upload:
                name = upload[0]
                if not name.endswith(".mfront"):
                    name += ".mfront"
                src = sources_dir / name
                src.write_bytes(upload[1])
            elif source_text.strip():
                try:
                    behaviour = MAT.behaviour_name(source_text)
                except ValueError as exc:
                    return self.page_materials(error=R.esc(str(exc)))
                src = sources_dir / f"{behaviour}.mfront"
                src.write_text(source_text, encoding="utf-8")
            else:
                return self.page_materials(
                    error="<b>Nothing to compile.</b> Upload or paste a "
                          "<code>.mfront</code> source.")
        except OSError as exc:
            return self.page_materials(error=f"could not save the source: {R.esc(exc)}")

        issues = MAT.check_source(src.read_text(errors="replace"))
        if issues:
            return self.page_materials(
                error="<b>Source check failed:</b><br>" +
                      "<br>".join(R.esc(i) for i in issues))
        out_dir = panel.materials_root / "compiled" / \
            MAT.behaviour_name(src.read_text(errors="replace"))
        res = MAT.compile_behaviour_in(backend, src, out_dir,
                                       panel.materials_root)
        res["introspect"] = {}
        res["mtest_text"] = ""
        res["mtest_path"] = ""
        # introspect the library where the active backend can see it: the
        # container path in docker mode, the host path natively
        library = res.get("container_library") or (
            res["libraries"][0] if res["libraries"] else "")
        if res["ok"] and library:
            res["introspect"] = MAT.mgis_introspect_in(
                backend, library, res["behaviour"], panel.materials_root)
            if res["behaviour"] == MAT.HOEK_BROWN["behaviour"]:
                # the deck is executed by the same backend, so it must
                # reference the library with a backend-visible path
                res["mtest_text"] = MAT.hoek_brown_mtest(library)
                deck = out_dir / "verify_hydrostatic.mtest"
                deck.write_text(res["mtest_text"], encoding="utf-8")
                res["mtest_path"] = str(deck)
        return self.page_materials(compile_result=res)

    def action_material_verify(self):
        panel = self.panel
        c = panel.config
        backend = _materials_backend(c)
        env = MAT.detect_environment_in(backend, c["mfront_exe"],
                                        c["mgis_python"], c["marmot_dir"])
        form = self._form()
        if form.get("preset") != "hoek_brown":
            return self.page_materials(error="unknown verification preset")
        if backend.is_docker:
            if not backend.image:
                return self.page_materials(
                    error="<b>No material docker image.</b> Build it with "
                          "<code>docker build -f docker/materials.Dockerfile "
                          "-t dfn-materials:1.0 .</code>")
        elif not env["mtest_exe"]:
            return self.page_materials(
                error="<b>MTest not found</b> — it is installed together "
                      "with TFEL. Reinstall TFEL, or switch Settings → "
                      "Material libraries to the docker image.")
        library, available = MAT.hoek_brown_library_in(backend,
                                                       panel.materials_root)
        if not available:
            return self.page_materials(
                error="<b>No compiled Hoek–Brown library.</b> Compile the "
                      "behaviour first (or build the image, which ships one).")
        hb_dir = MAT.hoek_brown_source_dir(panel.materials_root)
        hb_dir.mkdir(parents=True, exist_ok=True)
        deck = hb_dir / "verify_hydrostatic.mtest"
        deck.write_text(MAT.hoek_brown_mtest(library), encoding="utf-8")
        return self.page_materials(verify_result=MAT.run_mtest_in(
            backend, deck, cwd=hb_dir, root=panel.materials_root))

    def action_material_snippet(self):
        payload = _snippet_request(self._form())
        if "error" in payload:
            return self.page_materials(error=payload["error"])
        return self.page_materials(snippet=payload)

    def action_material_introspect(self):
        """Load a behaviour library through MGIS and show its interface."""
        panel = self.panel
        c = panel.config
        backend = _materials_backend(c)
        form = self._form()
        behaviour = (form.get("behaviour") or "").strip()
        library = (form.get("library") or "").strip()
        if not behaviour or not library:
            return self.page_materials(
                error="<b>Behaviour and library are required</b> for "
                      "introspection.")
        # non-docker libraries must be real host files; docker libraries are
        # paths inside the image (e.g. /opt/materials/lib/libX.so)
        if not backend.is_docker and (
                not library.endswith((".so", ".dll", ".dylib"))
                or not Path(library).is_file()):
            return self.page_materials(
                error=f"<b>{R.esc(library)}</b> is not an existing shared "
                      "library.")
        res = MAT.mgis_introspect_in(backend, library, behaviour,
                                     panel.materials_root)
        res.setdefault("behaviour", behaviour)
        return self.page_materials(introspect_result=res)

    def api_materials_env(self):
        c = self.panel.config
        backend = _materials_backend(c)
        env = MAT.detect_environment_in(backend, c["mfront_exe"],
                                        c["mgis_python"], c["marmot_dir"])
        env["hoek_brown_source"] = str(
            MAT.hoek_brown_present(Path(self.panel.config.home)) or "")
        lib, available = MAT.hoek_brown_library_in(backend,
                                                   self.panel.materials_root)
        env["hoek_brown_library"] = lib
        env["hoek_brown_available"] = available
        self._send(200, json.dumps(env).encode(), "application/json")

    def api_registry(self):
        """Every model the panel can offer, as unified descriptors (JSON)."""
        reg = unified_registry(self.panel.config)
        self._send(200, json.dumps(
            {"models": [d.to_dict() for d in reg]}).encode(),
            "application/json")

    def api_catalog(self, case_id: int):
        """The case deck's catalog + (sample × family) compatibility verdicts."""
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._send(404, b'{"error":"no such case"}',
                              "application/json")
        deck = _resolve_deck(case, panel.case_dir(case))
        if not deck:
            return self._send(404, b'{"error":"no runnable deck"}',
                              "application/json")
        cat = WCAT.load_catalog(deck)
        reg = unified_registry(panel.config)
        model = None
        mid = (case.get("params") or {}).get("marmot_model")
        if mid:
            model = next((d for d in reg if d.id == mid), None)
        verdicts = {fam: WCOMPAT.evaluate(cat, fam, model).to_dict()
                    for fam in ("builtin", "marmot", "mfront")}
        self._send(200, json.dumps(
            {"catalog": cat.to_dict(), "compat": verdicts}).encode(),
            "application/json")

    # ------------------------------------------------------- AI assistant --
    def page_chat(self, chat_id: int | None):
        panel = self.panel
        if chat_id is None:
            latest = panel.db.list_chats(limit=1)
            if latest:
                return self._redirect(f"/chat/{int(latest[0]['id'])}")
            cid = panel.db.create_chat("New chat", agent="engineer",
                                       model=panel.chat_default_model())
            return self._redirect(f"/chat/{cid}")
        row = panel.db.get_chat(chat_id)
        if not row:
            return self._redirect("/chat")
        agents = panel.chat_agents()
        agent_now = chat.agent_def(row.get("agent") or "engineer",
                                   panel.db.list_agents())
        model_now = row.get("model") or panel.chat_default_model()
        messages = panel.db.list_messages(chat_id)
        files = panel.db.list_chat_files(chat_id)
        key = panel.chat_api_key()
        log = "".join(CUI.message_html(m, chat_id, agent_now["name"])
                      for m in messages)
        if not log:
            log = CUI.intro_html([a for a in agents if a["builtin"]])
        key_note = "" if key else (
            '<p class="warn chat-note">⚠ No OpenRouter API key yet — '
            '<a href="/settings">add one in Settings</a>, then ask again.</p>')
        body = f"""
        <aside class="chat-side">
          <form method="post" action="/chat/new" class="chat-new">
            <input type="hidden" name="agent" id="new-agent"
                   value="{R.esc(agent_now['id'])}">
            <input type="hidden" name="model" id="new-model"
                   value="{R.esc(model_now)}">
            <button class="btn primary">＋ New chat</button>
          </form>
          <div class="chat-list">{CUI.sidebar_html(panel.db.list_chats(), chat_id)}</div>
          <div class="chat-side-foot">
            <span id="credit-badge" class="credit">credits: …</span>
            <a href="/agents">Manage assistants</a>
          </div>
        </aside>
        <section class="chat-pane">
          <header class="chat-head">
            <form method="post" action="/chat/{chat_id}/settings"
                  class="chat-head-form">
              <input class="chat-title" name="title" title="Conversation title"
                     value="{R.esc(row.get('title'))}">
              {CUI.agent_select(agents, agent_now['id'])}
              {CUI.model_picker(model_now, panel.chat_default_model(), panel.chat_models(fetch=False))}
              <button class="btn">Save</button>
            </form>
            <div class="chat-head-links">
              <span class="muted">{len(messages)} messages</span>
              <a href="/chat/{chat_id}/files">Files ({len(files)})</a>
              <form method="post" action="/chat/{chat_id}/delete"
                    onsubmit="return confirm('Delete this conversation?')">
                <button class="link-btn">delete</button></form>
            </div>
          </header>
          {key_note}
          <div class="chat-log" id="chat-log" data-chat="{chat_id}"
               data-agent="{R.esc(agent_now['id'])}"
               data-model="{R.esc(model_now)}">{log}</div>
          <form class="chat-compose" id="chat-form" method="post"
                action="/chat/{chat_id}/send" enctype="multipart/form-data">
            <input type="hidden" name="nostream" value="1">
            <input type="hidden" name="agent" id="send-agent"
                   value="{R.esc(agent_now['id'])}">
            <input type="hidden" name="model" id="send-model"
                   value="{R.esc(model_now)}">
            <div class="compose-atts" id="compose-atts"></div>
            <div class="compose-row">
              <label class="attach" title="Attach files">📎
                <input type="file" id="compose-files" name="files" multiple
                       hidden></label>
              <textarea id="compose-text" name="message" rows="1"
                placeholder="Ask the workbench…  (Enter sends · Shift+Enter for a new line)"></textarea>
              <button class="btn primary" id="send-btn" type="submit">Send</button>
              <button class="btn" id="stop-btn" type="button" hidden>■ Stop</button>
            </div>
          </form>
        </section>"""
        self._html(200, "Assistant", body, active="chat",
                   main_class="chat-main")

    def page_chat_files(self, chat_id: int):
        row = self.panel.db.get_chat(chat_id)
        if not row:
            return self._redirect("/chat")
        files = self.panel.db.list_chat_files(chat_id)
        self._html(200, "Chat files", CUI.files_page(row, files), active="chat")

    def page_agents(self):
        agents = [a for a in self.panel.chat_agents() if a["builtin"]]
        self._html(200, "Assistants",
                   CUI.agents_page(agents, self.panel.db.list_agents()),
                   active="chat")

    def chat_file(self, chat_id: int, query: dict):
        """Download one file from a conversation's sandbox."""
        panel = self.panel
        row = panel.db.get_chat(chat_id)
        target = chat.safe_chat_path(Path(panel.config.home), chat_id,
                                     query.get("path", ""))
        if not row or target is None or not target.is_file():
            return self._html(404, "Not found",
                              "<div class='card'>No such file</div>")
        self._send(200, target.read_bytes(), "application/octet-stream",
                   {"Content-Disposition":
                    f'attachment; filename="{target.name}"'})

    def api_chat_models(self):
        """The OpenRouter catalog (JSON), optionally filtered: ``?q=glm``."""
        panel = self.panel
        key = bool(panel.chat_api_key())
        catalog = panel.chat_models()
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query).get("q", [""])[0]
        matched = chat.filter_models(catalog, query)
        self._send(200, json.dumps({
            "key_set": key,
            "query": query,
            "count": len(catalog),
            "matched": len(matched),
            "models": matched,
        }).encode(), "application/json")

    def api_chat_credits(self):
        panel = self.panel
        key = panel.chat_api_key()
        if not key:
            return self._send(200, json.dumps({"key_set": False}).encode(),
                              "application/json")
        try:
            info = chat.OpenRouter(key).key_info()
            info["key_set"] = True
        except chat.ChatError as exc:
            info = {"key_set": True, "error": str(exc)}
        self._send(200, json.dumps(info).encode(), "application/json")

    def api_chat_messages(self, chat_id: int):
        panel = self.panel
        row = panel.db.get_chat(chat_id)
        if not row:
            return self._send(404, b'{"error":"no such chat"}',
                              "application/json")
        agent = chat.agent_def(row.get("agent") or "engineer",
                               panel.db.list_agents())
        out = []
        for msg in panel.db.list_messages(chat_id):
            entry = dict(msg)
            entry["html"] = CUI.message_html(msg, chat_id, agent["name"])
            out.append(entry)
        self._send(200, json.dumps({"messages": out}).encode(),
                   "application/json")

    def _chat_parts(self) -> tuple[dict, list[tuple[str, bytes]]]:
        """The send request -> (text fields, [(filename, bytes)]).

        The composer posts ``multipart/form-data`` (so files ride along); a
        plain ``application/x-www-form-urlencoded`` post is accepted too, which
        keeps the endpoint usable from ``curl`` and without JavaScript.
        """
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            return self._form(), []
        fields: dict[str, str] = {}
        uploads: list[tuple[str, bytes]] = []
        for name, filename, data in self._files():
            if filename:
                uploads.append((filename, data))
            else:
                fields[name] = data.decode("utf-8", "replace")
        return fields, uploads

    def action_chat_new(self):
        panel = self.panel
        form = self._form()
        agents = {a["id"] for a in panel.chat_agents()}
        agent = form.get("agent") or "engineer"
        if agent not in agents:
            agent = "engineer"
        model = (form.get("model") or "").strip() or panel.chat_default_model()
        cid = panel.db.create_chat("New chat", agent=agent, model=model)
        self._redirect(f"/chat/{cid}")

    def action_chat_settings(self, chat_id: int):
        panel = self.panel
        if not panel.db.get_chat(chat_id):
            return self._redirect("/chat")
        form = self._form()
        fields: dict = {}
        title = (form.get("title") or "").strip()
        if title:
            fields["title"] = title[:80]
        agent = (form.get("agent") or "").strip()
        if agent and any(a["id"] == agent for a in panel.chat_agents()):
            fields["agent"] = agent
        model = (form.get("model") or "").strip()
        if model:
            fields["model"] = model
        if fields:
            panel.db.update_chat(chat_id, **fields)
        self._redirect(f"/chat/{chat_id}")

    def action_chat_delete(self, chat_id: int):
        panel = self.panel
        if panel.db.get_chat(chat_id):
            shutil.rmtree(chat.chat_dir(Path(panel.config.home), chat_id),
                          ignore_errors=True)
            panel.db.delete_chat(chat_id)
        self._redirect("/chat")

    def action_chat_file_delete(self, chat_id: int):
        panel = self.panel
        form = self._form()
        rel = form.get("path", "")
        target = chat.safe_chat_path(Path(panel.config.home), chat_id, rel)
        if target and target.is_file():
            target.unlink()
        panel.db.remove_chat_file(chat_id, rel)
        self._redirect(f"/chat/{chat_id}/files")

    def action_chat_stop(self, chat_id: int):
        event = self.panel.chat_streams.get(int(chat_id))
        if event is not None:
            event.set()
        self._send(200, b'{"stopped": true}', "application/json")

    def action_agent_new(self):
        form = self._form()
        name = (form.get("name") or "").strip()
        if name:
            self.panel.db.add_agent(name[:60],
                                    (form.get("instructions") or "").strip(),
                                    readonly=bool(form.get("readonly")))
        self._redirect("/agents")

    def action_agent_edit(self, agent_id: int):
        form = self._form()
        name = (form.get("name") or "").strip()
        if name:
            self.panel.db.update_agent(
                agent_id, name=name[:60],
                instructions=(form.get("instructions") or "").strip(),
                readonly=bool(form.get("readonly")))
        self._redirect("/agents")

    def action_agent_delete(self, agent_id: int):
        self.panel.db.delete_agent(agent_id)
        self._redirect("/agents")

    def action_chat_send(self, chat_id: int):
        """Store the user turn and answer it (streamed SSE by default)."""
        panel = self.panel
        row = panel.db.get_chat(chat_id)
        if not row:
            return self._redirect("/chat")
        fields, uploads = self._chat_parts()
        message = fields.get("message", "")
        nostream = "nostream" in fields
        agents = panel.chat_agents()
        agent_ref = fields.get("agent", "")
        if not any(a["id"] == agent_ref for a in agents):
            agent_ref = row.get("agent") or "engineer"
        agent = chat.agent_def(agent_ref, panel.db.list_agents())
        model = (fields.get("model") or "").strip() or row.get("model") \
            or panel.chat_default_model()

        home = Path(panel.config.home)
        atts = []
        for filename, data in uploads:
            saved = chat.save_upload(home, chat_id, filename, data)
            if not saved:
                continue
            panel.db.add_chat_file(chat_id, "user", saved["name"],
                                   saved["rel_path"], saved["size"])
            atts.append(saved)

        user_msg_id = panel.db.add_message(chat_id, "user", message,
                                          attachments=atts)
        if (row.get("title") or "New chat") == "New chat" and message.strip():
            panel.db.update_chat(
                chat_id, title=message.strip().splitlines()[0][:70])
        panel.db.update_chat(chat_id, agent=agent["id"], model=model)

        history = [m for m in panel.db.list_messages(chat_id)
                   if m["id"] != user_msg_id]
        asst_id = panel.db.add_message(chat_id, "assistant", "", model=model)
        events = self._chat_events(panel, chat_id, agent, model, history,
                                  chat.chat_dir(home, chat_id), message, atts,
                                  asst_id)
        if nostream:            # no JavaScript: drain, then show the result
            for _event, _data in events:
                pass
            return self._redirect(f"/chat/{chat_id}")
        return self._stream_events(events, chat_id)

    def _chat_events(self, panel, chat_id: int, agent: dict, model: str,
                     history: list[dict], files_root: Path, user_text: str,
                     atts: list[dict], asst_id: int):
        """Yield ``(event, payload)`` for one answer, persisting as it goes."""
        def rendered() -> str:
            msg = panel.db.get_message(asst_id) or {}
            msg["id"] = asst_id
            return CUI.message_html(msg, chat_id, agent["name"])

        yield ("meta", {"chat_id": chat_id, "assistant_id": asst_id,
                        "agent": agent["id"], "agent_name": agent["name"],
                        "model": model})
        key = panel.chat_api_key()
        if not key:
            panel.db.update_message(
                asst_id, content="_No OpenRouter API key is configured yet — "
                "open **Settings → AI assistant**, paste one, then ask again._")
            yield ("done", {"html": rendered(), "assistant_id": asst_id})
            return

        brief = panel.chat_brief() if agent["read_only"] else ""
        try:
            messages = chat.build_messages(agent, brief, history, files_root,
                                           user_text, atts)
        except Exception as exc:  # noqa: BLE001 -- never crash the stream
            panel.db.update_message(asst_id, content=f"> ⚠️ {exc}")
            yield ("error", {"message": str(exc), "html": rendered()})
            return

        client = chat.OpenRouter(key)
        cancel = threading.Event()
        panel.chat_streams[chat_id] = cancel
        buf: list[str] = []
        usage: dict = {}
        error = ""
        cancelled = False
        last_save = time.monotonic()
        try:
            for event in client.stream(model, messages, cancel=cancel):
                kind = event.get("type")
                if kind == "delta":
                    buf.append(event.get("text") or "")
                    yield ("delta", {"text": event.get("text") or ""})
                    if time.monotonic() - last_save > 1.5:
                        panel.db.update_message(asst_id,
                                                content="".join(buf))
                        last_save = time.monotonic()
                elif kind == "usage":
                    usage = event.get("usage") or {}
                elif kind == "error":
                    error = event.get("message") or "OpenRouter error"
                    break
                elif kind == "done":
                    break
        except chat.Cancelled:
            cancelled = True
        except chat.ChatError as exc:
            error = str(exc)
        finally:
            panel.chat_streams.pop(chat_id, None)

        text = "".join(buf)
        if cancelled:
            text = (text + "\n\n_(stopped)_").strip()
        if error:
            note = f"> ⚠️ {error}"
            text = f"{text}\n\n{note}".strip() if text else note
        saved = chat.save_artifacts(Path(panel.config.home), chat_id,
                                    chat.extract_artifacts(text))
        for art in saved:
            panel.db.add_chat_file(chat_id, "agent", art["name"],
                                   art["rel_path"], art["size"])
        panel.db.update_message(asst_id, content=text, artifacts=saved,
                                usage=usage, model=model)
        panel.db.touch_chat(chat_id)
        if error and not buf:
            yield ("error", {"message": error, "html": rendered()})
        yield ("done", {"html": rendered(), "assistant_id": asst_id})

    def _stream_events(self, events, chat_id: int):
        """Write ``(event, payload)`` tuples as a server-sent-event stream."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        # an opening comment flushes proxies that buffer small chunks.  If even
        # this fails the client is already gone; fall through so the loop's
        # handler can set the cancel flag and persist what it can.
        try:
            self.wfile.write(b": stream open\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionError, OSError):
            pass
        for event, data in events:
            payload = f"event: {event}\ndata: {json.dumps(data)}\n\n"
            try:
                self.wfile.write(payload.encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionError, OSError):
                # the browser went away: stop paying for tokens, but let the
                # generator finish so the partial answer is still persisted.
                event_flag = self.panel.chat_streams.get(chat_id)
                if event_flag is not None:
                    event_flag.set()
                for _e, _d in events:
                    pass
                return

    # --------------------------------------------------------------- actions --
    def action_case_new(self):
        panel = self.panel
        form = self._form()
        name = form.get("name", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", name):
            return self.page_case_form()
        params = default_params()
        params["domain"] = [float(form.get("dx", 6) or 6),
                            float(form.get("dy", 6) or 6),
                            float(form.get("dz", 6) or 6)]
        params["h"] = float(form.get("h", 0.35) or 0.35)
        params["seed"] = int(form.get("seed", 42) or 42)
        params["ncpu"] = int(form.get("ncpu", 4) or 4)
        params["mesh_dfm"] = bool(form.get("mesh_dfm"))
        for key in ("families", "fractures"):
            raw = (form.get(key) or "").strip()
            if raw:
                try:
                    params[key] = json.loads(raw)
                except ValueError:
                    pass
        case_id = panel.db.create_case(name, form.get("description", ""),
                                       params)
        panel.case_dir(panel.db.get_case(case_id)).mkdir(parents=True,
                                                         exist_ok=True)
        self._redirect(f"/case/{case_id}")

    def action_matrix_extent(self, case_id: int):
        """Measure the case's matrix mesh and store its extent.

        Direct when the panel can read the file (ASCII/binary VTK, legacy
        ``.vtk``); otherwise GEOS is asked to read it and write an ASCII copy -
        VTK's appended/base64 layout is not decodable with the standard library,
        and VTK/ParaView/GEOS are exactly the tools that can.
        """
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._redirect("/")
        case_dir = panel.case_dir(case)
        form = self._form()
        mesh = (form.get("matrix_mesh") or "").strip()
        if not mesh:
            cands = upload_meshes(case_dir)
            mesh = cands[0] if len(cands) == 1 else ""
        if not mesh:
            return self._html(200, "Pick a mesh", _matrix_message(
                case_id, "Pick a mesh first",
                "Upload a mesh to this case (VTU, VTK, INP) and choose it in "
                "the list, then press the button again."))
        src = case_dir / mesh
        if not src.is_file():
            return self._html(200, "Missing mesh", _matrix_message(
                case_id, "That mesh is not in the case",
                f"<code>{R.esc(mesh)}</code> was not found under the case "
                "directory."))
        box, _how = self._measure_mesh(panel, case, case_dir, src)
        if not box:
            log = case_dir / "logs" / "mesh_extent.log"
            tail = (log.read_text(errors="replace").splitlines()[-14:]
                    if log.is_file() else [])
            return self._html(200, "Could not measure", _matrix_message(
                case_id, "Could not measure the mesh",
                f"The panel cannot read <code>{R.esc(mesh)}</code> directly and "
                "the GEOS probe did not finish. Enter the extent by hand "
                "(ParaView → open the mesh → <i>Information</i> → Bounds), or "
                "check the log below.",
                f"<pre>{R.esc(chr(10).join(tail))}</pre>" if tail else ""))
        params = dict(case.get("params") or {})
        params["matrix_mesh"] = mesh
        params["matrix_box"] = [float(v) for v in box]
        panel.db.update_case(case_id, params=params)
        self._redirect(f"/case/{case_id}")

    def _measure_mesh(self, panel, case, case_dir: Path, src: Path):
        """The mesh's extent, read here or measured by a one-step GEOS probe."""
        from conversion.mesh_extent import (box_of_mesh, write_probe_deck,
                                           bounds_from_probe_output)
        box = box_of_mesh(src)
        if box:
            return box, "read from the file"
        probe = case_dir / "mesh_probe"
        probe.mkdir(parents=True, exist_ok=True)
        staged = probe / src.name
        if src.resolve() != staged.resolve():
            shutil.copy2(src, staged)
        write_probe_deck(probe, staged.name)
        log = case_dir / "logs" / "mesh_extent.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        from .jobs import STAGE_GEOS_RUN, stage_geos_run
        probe_case = {"params": {"deck": "mesh_probe/mesh_probe.xml"}}
        try:
            cmd, env, cwd, _docker = stage_geos_run(panel.config, probe_case,
                                                    case_dir)
        except Exception as exc:              # noqa: BLE001 - shown to the user
            log.write_text(f"{exc}\n", encoding="utf-8")
            return None, str(exc)
        # the stage function returns a *native* argv; the runner wraps it for
        # docker (the path inside the image does not exist on the host)
        backend, _image = panel.config.resolve_backend("geos")
        if (backend == "docker"
                or not Path(str(cmd[0])).exists()):
            cmd, env = panel.runner._dockerize(list(cmd), env, case_dir,
                                               STAGE_GEOS_RUN, probe_case)
        with log.open("w", encoding="utf-8") as fh:
            fh.write("$ " + " ".join(str(c) for c in cmd) + "\n")
            fh.flush()
            try:
                subprocess.run(cmd, cwd=str(cwd), env=env, stdout=fh,
                               stderr=subprocess.STDOUT, timeout=3600)
            except (OSError, subprocess.SubprocessError) as exc:
                fh.write(f"\n{exc}\n")
        b = bounds_from_probe_output(probe)
        if not b:
            return None, "the probe produced no readable output"
        return ([b["x"][0], b["x"][1], b["y"][0], b["y"][1],
                 b["z"][0], b["z"][1]], "measured by GEOS")

    def action_upload(self, case_id: int):
        panel = self.panel
        case = panel.db.get_case(case_id)
        if not case:
            return self._redirect("/")
        import re as _re
        head = self.headers.get("Content-Type", "")
        m = _re.search(r'boundary="?([^";]+)"?', head)
        if not m:
            return self._redirect(f"/case/{case_id}")
        boundary = m.group(1).encode()
        body = self._body()
        saved = 0
        uploaded: list[str] = []
        subdir = ""
        files: list[tuple[str, bytes]] = []
        for part in body.split(b"--" + boundary):
            part = part.strip(b"\r\n")
            if not part or part == b"--":
                continue
            if b"\r\n\r\n" not in part:
                continue
            head_part, data = part.split(b"\r\n\r\n", 1)
            headers = head_part.decode("utf-8", "replace")
            if 'name="subdir"' in headers:
                subdir = data.decode("utf-8", "replace").strip()
                continue
            fn = _re.search(r'filename="([^"]*)"', headers)
            if not fn or not fn.group(1):
                continue
            files.append((os.path.basename(fn.group(1).replace("\\", "/")), data))

        # the sub-directory applies to EVERY file of this request (so a deck and
        # its includes land together); ".." segments are dropped.
        sub = "/".join(p for p in subdir.replace("\\", "/").split("/")
                       if p and p != "..")
        target_dir = panel.case_dir(case) / sub if sub else panel.case_dir(case)
        for filename, data in files:
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / filename).write_bytes(data)
            rel = f"{sub}/{filename}" if sub else filename
            panel.db.add_artifact(case_id, "input", rel, len(data))
            uploaded.append(rel)
            saved += 1
        # a dfnGen input deck (*.dat) pre-fills the DFN editor
        if uploaded:
            case_dir = panel.case_dir(case)
            for rel in uploaded:
                p = case_dir / rel
                if p.suffix.lower() != ".dat" or not p.is_file():
                    continue
                try:
                    parsed = dfn_input.parse_dfn_dat(p.read_text(errors="replace"))
                except Exception:  # noqa: BLE001 — never block an upload
                    continue
                if not dfn_input.looks_like_dfn_dat(parsed):
                    continue
                params = dict(case.get("params") or {})
                params.update(parsed["params"])
                if parsed["families"]:
                    params["families"] = parsed["families"]
                params["dfn_unmapped"] = parsed["unmapped"]
                params["dfn_notes"] = parsed["notes"]
                params["dfn_source"] = rel
                panel.db.update_case(case_id, params=params)
                return self._redirect(f"/case/{case_id}/edit")
            # a GEOS XML deck uploaded by hand becomes the stage-3 default
            deck = ingest.pick_deck(uploaded, case_dir)
            if deck and ingest.is_runnable_deck(case_dir / deck):
                params = dict(case.get("params") or {})
                params["deck"] = deck
                panel.db.update_case(case_id, params=params)
        self._redirect(f"/case/{case_id}")

    _pending_subdir = ""

    def file_view(self, case_id: int, query: dict):
        panel = self.panel
        case = panel.db.get_case(case_id)
        target = panel.safe_relpath(case, query.get("path", ""))
        if not target or not target.is_file():
            return self._html(404, "Not found", "<div class='card'>No such file</div>")
        if query.get("raw") == "1" or (target.suffix.lower() not in TEXT_EXTS
                                       and target.suffix.lower() not in MESH_EXTS):
            ctype = "application/octet-stream"
            data = target.read_bytes()
            self._send(200, data, ctype, {
                "Content-Disposition":
                    f'attachment; filename="{target.name}"'})
            return
        text = target.read_text(errors="replace")
        if len(text) > 400_000:
            text = text[:400_000] + "\n... (truncated preview)"
        if target.suffix.lower() in MESH_EXTS:
            hint = ""
            if target.suffix.lower() == ".pvd":
                hint = ("This is a <b>time-series index</b> — it only lists the "
                        "time steps. It contains no geometry: to see the mesh "
                        "and the results, open it with ParaView (File → Open → "
                        "Apply), keeping the neighbouring folder next to it.")
            elif target.suffix.lower() == ".vtm":
                hint = ("This is a <b>multi-block mesh</b> (blocks → "
                        "individual <code>.vtu</code> files). Open it with "
                        "ParaView to see the geometry.")
            else:
                hint = ("This is a <b>3-D mesh/result file</b>. The text below "
                        "is the raw data — open the file with ParaView "
                        "(or VisIt) to see it.")
            body = f"""
        <div class="card-head"><h2><code>{R.esc(query.get('path'))}</code></h2>
          <a class="btn" href="/case/{case_id}">← back</a></div>
        <div class="card">
          <p><b>Not a picture.</b> {hint}</p>
          <p>ParaView (free): <a href="https://www.paraview.org/download/"
             target="_blank" rel="noopener">paraview.org/download</a> —
             install, then <i>File → Open</i> this file and click <i>Apply</i>.
             Colour by <code>pressure</code>; use the time slider to animate.
             More: <code>docs/USER_GUIDE.md</code> §10.</p>
          <p><a class="btn" href="/case/{case_id}/file?raw=1&amp;path=
             {R.esc(query.get('path'))}">⬇ download this file</a></p>
          <details><summary>show raw contents (first 200 lines)</summary>
            <button class="btn copy-btn" data-copy-target="#rawpre">⧉ Copy</button>
            <pre class="log" id="rawpre">{R.esc(chr(10).join(text.splitlines()[:200]))}</pre>
          </details>
        </div>"""
            return self._html(200, target.name, body)
        body = f"""
        <div class="card-head"><h2><code>{R.esc(query.get('path'))}</code></h2>
          <a class="btn" href="/case/{case_id}">← back</a></div>
        <div class="card"><div class="card-head"><h3>Contents</h3>
          <button class="btn copy-btn" data-copy-target="#filetext"
            title="Copy the file contents to the clipboard">⧉ Copy file</button></div>
          <pre class="log" id="filetext">{R.esc(text)}</pre></div>"""
        self._html(200, target.name, body)

    # ----------------------------------------------------------------- APIs --
    def api_job(self, job_id: int):
        import json as _json
        job = self.panel.db.get_job(job_id)
        if not job:
            return self._send(404, b'{"error":"no such job"}',
                              "application/json")
        log = ""
        if job["log_path"] and Path(job["log_path"]).exists():
            log = Path(job["log_path"]).read_text(errors="replace")[-200000:]
        self._send(200, _json.dumps({"job": {k: job[k] for k in
                                             ("id", "status", "stage",
                                              "returncode", "details")},
                                     "log": log}).encode(),
                   "application/json")

    def api_cases(self):
        import json as _json
        self._send(200, _json.dumps(self.panel.db.list_cases()).encode(),
                   "application/json")


class PanelServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, panel: Panel):
        super().__init__(addr, Handler)
        self.panel = panel


def serve(port: int = 8765, home: Path | None = None) -> None:
    panel = Panel(home)
    try:
        httpd = PanelServer(("0.0.0.0", port), panel)
    except OSError as exc:
        print(f"cannot listen on port {port}: {exc}", flush=True)
        print(f"another program is already using it — try:", flush=True)
        print(f"    python run_panel.py --port {port + 1}", flush=True)
        raise SystemExit(1)
    print(f"dfn-GEOS Workbench panel → http://localhost:{port}")
    print(f"  settings: {panel.config.path}")
    print(f"  cases:    {panel.cases_root}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
