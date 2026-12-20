#!/usr/bin/env python3
"""Answer one question about a case: did it run on *my* uploaded mesh, or on a
mesh the panel built itself?

For a case it prints

* the mesh files that look like inputs, and every file under the case that
  mentions each one (stage logs, GEOS decks, ``run_geos.sh``);
* **the mesh the run actually declared** — the ``<InternalMesh .../>`` of the
  deck that ``run_geos.sh`` runs (dims/extents -> cell count), its
  ``<SurfaceElementRegion>`` blocks, or its ``<VTKMesh file="...">`` resolved to a
  real file with its node/cell count;
* a one-line verdict.

Text only: it reads files, never executes or writes anything.

    python3 scripts/check_case_mesh.py --case pit_bvd_GVol      # by name
    python3 scripts/check_case_mesh.py --case 45                # id in panel.db
    python3 scripts/check_case_mesh.py --case 45 --home /path/to/workbench
    python3 scripts/check_case_mesh.py                          # newest case
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

# Directories the stages create: a mesh found inside one of these was produced
# by the pipeline, not uploaded by the user.  The panel tags *variants* so runs
# of one case do not overwrite each other (``dfn_edfm__regions-7415``,
# ``geos_case__mfront``, ``output__builtin__regions``, ...), hence a prefix
# match rather than an exact name.
STAGE_PREFIXES = ("output", "geos_case", "dfn_edfm", "dfn_post", "logs",
                  "work", "chats", "runs")


def is_stage_dir(name: str) -> bool:
    """True for a top-level directory the stages own (including variants)."""
    return name.lower().startswith(STAGE_PREFIXES)
MESH_EXTS = {".vtu", ".vtm", ".vtp", ".pvtu", ".vtk", ".inp", ".uge", ".exo",
             ".msh", ".h5", ".g", ".geo"}
TEXT_HINTS = (".xml", ".log", ".sh", ".txt", ".cmd", ".ps1")


def _read(path: Path, limit: int = 4_000_000) -> str:
    try:
        return path.read_bytes()[:limit].decode("utf-8", "replace")
    except OSError:
        return ""


def resolve_case(home: Path, case: str | None) -> tuple[int | None, str]:
    """Case argument -> (id or None, name).  Accepts an id or a name."""
    db = home / "panel.db"
    if not db.is_file():
        if not case:
            raise SystemExit(f"no panel.db in {home} and no --case given")
        return None, case
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        if case and case.strip().isdigit():
            row = con.execute("SELECT id, name FROM cases WHERE id=?",
                              (int(case),)).fetchone()
            if not row:
                raise SystemExit(f"case id {case} not in {db}")
            return row[0], row[1]
        if case:
            row = con.execute("SELECT id, name FROM cases WHERE name=?",
                              (case,)).fetchone()
            return (row if row else (None, case))
        row = con.execute("SELECT id, name FROM cases ORDER BY id DESC"
                          " LIMIT 1").fetchone()
        if not row:
            raise SystemExit(f"no cases in {db}")
        return row[0], row[1]
    finally:
        con.close()


def mesh_header(path: Path) -> str:
    """``N nodes / M cells`` for the formats we can read, else ''."""
    textual = path.suffix.lower() in (".vtu", ".vtm", ".vtp", ".vtk", ".pvtu")
    if textual:
        head = _read(path, 4000)
        piece = re.search(r"<Piece[^>]*>", head)
        if piece:
            n = re.search(r'NumberOfPoints="(\d+)"', piece.group(0))
            c = re.search(r'NumberOfCells="(\d+)"', piece.group(0))
            if n and c:
                return f"{int(n.group(1)):,} points / {int(c.group(1)):,} cells"
        return ""
    first = _read(path, 4096).splitlines()[:1]
    if first:
        parts = first[0].split()
        if len(parts) >= 2 and all(p.isdigit() for p in parts[:2]):
            return f"{int(parts[0]):,} nodes / {int(parts[1]):,} elements (AVS/UCD)"
    return ""


def _vtu_of_vtm(path: Path) -> Path | None:
    """Follow a .vtm to a block file (prefers the 'main' block)."""
    text = _read(path, 20000)
    blocks = re.findall(r'<DataSet\s+name="([^"]+)"\s+file="([^"]+)"', text)
    if not blocks:
        return None
    pick = next((f for n, f in blocks if n == "main"), blocks[0][1])
    target = (path.parent / pick).resolve()
    return target if target.is_file() else None


def deck_of_run(case_dir: Path) -> Path | None:
    """The deck ``run_geos.sh`` runs (the panel writes it), else the newest one."""
    sh = case_dir / "run_geos.sh"
    if sh.is_file():
        m = re.search(r"-i\s+(\S+\.xml)", _read(sh, 20000))
        if m:
            rel = m.group(1)
            if rel.startswith("/app/"):
                rel = rel[len("/app/"):]
            cand = (case_dir / rel).resolve()
            if cand.is_file():
                return cand
    # fallback: the newest XML that declares a mesh, ignoring stage logs
    decks = [p for p in case_dir.rglob("*.xml")
             if "logs" not in p.parts and p.stat().st_size < 4_000_000]
    decked = [p for p in decks
              if "<InternalMesh" in _read(p, 200000)
              or "<VTKMesh" in _read(p, 200000)]
    pool = decked or decks
    return max(pool, key=lambda p: p.stat().st_mtime) if pool else None


def mesh_declaration(deck: Path) -> dict:
    """What mesh the deck asks for: InternalMesh dims/extents or VTKMesh file."""
    text = _read(deck)
    out: dict = {"deck": deck, "kind": "", "detail": "", "file": None,
                 "header": "", "surface_regions": []}
    for m in re.finditer(r"<SurfaceElementRegion\b[^>]*>", text, re.S):
        nm = re.search(r'name="([^"]+)"', m.group(0))
        if nm:
            out["surface_regions"].append(nm.group(1))
    internal = re.search(r"<InternalMesh\b[^>]*/>", text, re.S)
    if internal:
        block = internal.group(0)
        dims = [re.search(rf'{k}="\{{\s*(\d+)\s*\}}\"', block) for k in
                ("nx", "ny", "nz")]
        coords = {k: re.search(rf'{k}="\{{\s*([^}}]+)\}}"', block)
                  for k in ("xCoords", "yCoords", "zCoords")}
        cells = 1
        for d in dims:
            cells *= int(d.group(1)) if d else 1
        extents = ", ".join(f"{k}={v.group(1).strip()}"
                            for k, v in coords.items() if v)
        dims_txt = "x".join(d.group(1) if d else "?" for d in dims)
        out.update(kind="InternalMesh", header=f"{cells:,} cells",
                   detail=f"panel-generated Cartesian grid {dims_txt} "
                          f"({extents}), {cells:,} cells")
        return out
    vtkm = re.search(r"<VTKMesh\b[^>]*>", text, re.S)
    if vtkm:
        fm = re.search(r'file="([^"]+)"', vtkm.group(0))
        detail = "VTKMesh (reads an existing VTK mesh file)"
        out["ref_name"] = Path(fm.group(1)).name if fm else ""
        if fm:
            target = (deck.parent / fm.group(1)).resolve()
            if target.suffix.lower() == ".vtm":
                nxt = _vtu_of_vtm(target)
                if nxt:
                    detail += f" {target.name} -> {nxt.name}"
                    target = nxt
            out.update(kind="VTKMesh", file=target if target.is_file() else None,
                       header=mesh_header(target) if target.is_file() else
                       "(file not found)",
                       detail=f"{detail}: {fm.group(1)}")
        else:
            out["detail"] = detail
        return out
    out["detail"] = "no <InternalMesh> or <VTKMesh> found in the deck"
    return out


def survey(case_dir: Path) -> dict:
    """Input candidates + which files mention them."""
    inputs: list[Path] = []
    produced: dict[str, int] = {}
    for p in sorted(case_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in MESH_EXTS:
            continue
        rel = p.relative_to(case_dir)
        if is_stage_dir(rel.parts[0]):
            produced[rel.parts[0]] = produced.get(rel.parts[0], 0) + 1
            continue
        inputs.append(p)
    haystacks = [p for p in case_dir.rglob("*")
                 if p.is_file() and p.suffix.lower() in TEXT_HINTS
                 and p.stat().st_size < 8_000_000]
    found = []
    for p in inputs:
        refs = [str(h.relative_to(case_dir)) for h in haystacks
                if p.name in _read(h)]
        found.append({"file": str(p.relative_to(case_dir)),
                      "header": mesh_header(p), "referenced_by": refs})
    return {"inputs": found, "produced": produced}


def time_series(case_dir: Path) -> list[Path]:
    """Every ``.pvd`` (the ParaView time-series index) in the case, newest first."""
    return sorted((p for p in case_dir.rglob("*.pvd") if p.is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)


def check(home: Path, case: str | None = None) -> dict:
    cid, name = resolve_case(home, case)
    case_dir = home / "cases" / name
    if not case_dir.is_dir():
        raise SystemExit(f"case {name!r}: no directory {case_dir}")
    info = survey(case_dir)
    deck = deck_of_run(case_dir)
    mesh = mesh_declaration(deck) if deck else {"kind": "", "detail": "no deck"}
    # a deck may reference its mesh by a path that does not resolve from where
    # the deck itself sits; fall back to the same file name elsewhere in the case
    if mesh.get("kind") == "VTKMesh" and mesh.get("file") is None \
            and mesh.get("ref_name"):
        for cand in sorted(case_dir.rglob(mesh["ref_name"])):
            if cand.is_file() and cand.suffix.lower() in MESH_EXTS:
                mesh["file"] = cand.resolve()
                mesh["header"] = mesh_header(cand)
                mesh["detail"] += f"  -> resolved to {cand.relative_to(case_dir)}"
                break
    verdict = _verdict(info, mesh)
    return {"id": cid, "name": name, "dir": case_dir, "deck": deck,
            "mesh": mesh, "inputs": info["inputs"], "produced": info["produced"],
            "pvd": time_series(case_dir), "verdict": verdict}


def _verdict(info: dict, mesh: dict) -> str:
    names = [i["file"] for i in info["inputs"]]
    if mesh.get("kind") == "InternalMesh":
        used = mesh["detail"]
        if not names:
            return f"PANEL-GENERATED mesh ({used}); no uploaded mesh in the case"
        return (f"PANEL-GENERATED mesh ({used}). The uploaded mesh file(s) "
                f"{names} were NOT used by the run")
    f = mesh.get("file")
    if f is not None:
        rel = f.name
        hit = next((n for n in names if Path(n).name == rel), None)
        if hit:
            return f"YOUR UPLOAD is the mesh the deck reads ({hit})"
        return (f"the deck reads a mesh the panel produced/converted ({rel}), "
                f"not the uploaded file(s) {names or '[]'}")
    return "could not tell from the deck - inspect it manually"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", default=None,
                    help="case id (from panel.db) or case name (default: newest)")
    ap.add_argument("--home", default=str(Path(__file__).resolve().parent.parent),
                    help="workbench root holding panel.db and cases/")
    args = ap.parse_args(argv)
    r = check(Path(args.home).expanduser().resolve(), args.case)

    print(f"case {r['id'] if r['id'] is not None else '?'}: {r['name']}")
    print(f"  directory: {r['dir']}")
    print(f"  deck that ran: {r['deck'].relative_to(r['dir']) if r['deck'] else '-'}")
    print(f"  mesh the deck asks for: {r['mesh'].get('detail')}"
          + (f"  [{r['mesh'].get('header')}]" if r['mesh'].get("header") else ""))
    if r["mesh"].get("surface_regions"):
        print(f"  embedded surface regions: {r['mesh']['surface_regions']}")
    print("\n  mesh files that look like inputs (not produced by a stage):")
    if not r["inputs"]:
        print("    (none found)")
    for i in r["inputs"]:
        print(f"    {i['file']}"
              + (f"  [{i['header']}]" if i['header'] else ""))
        print(f"      mentioned in: {i['referenced_by'] or 'nothing'}")
    if r.get("produced"):
        tops = ", ".join(f"{d}/ ({n} mesh files)"
                         for d, n in sorted(r["produced"].items()))
        print(f"\n  stage output folders (not inputs): {tops}")
    if r["pvd"]:
        print(f"\n  ParaView -> open the time series: "
              f"{r['pvd'][0].relative_to(r['dir'])}"
              + (f"   (+{len(r['pvd']) - 1} older .pvd)" if len(r["pvd"]) > 1 else ""))
    else:
        steps = sorted((p for p in r["dir"].rglob("*.vtm") if p.is_file()),
                       key=lambda p: str(p))
        print("\n  ParaView -> no .pvd index here; open a step, e.g. "
              + (str(steps[-1].relative_to(r["dir"])) if steps else "(no .vtm either)"))
    print(f"\n  VERDICT: {r['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
