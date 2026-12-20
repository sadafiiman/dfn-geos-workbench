#!/usr/bin/env python3
"""Tests for scripts/check_case_mesh.py — "was it my mesh or the panel's?".

Two synthetic cases stand in for the two ways a GEOS deck can get its mesh:
a panel-generated ``<InternalMesh>`` (the EDFM path) and a ``<VTKMesh file=...>``
that reads a mesh from disk (which may be the user's upload, or a converted one).

Run from the workbench root:  python3 tests/test_check_case_mesh.py
"""
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import check_case_mesh as CCM  # noqa: E402

VTU = ('<?xml version="1.0"?>\n<VTKFile type="UnstructuredGrid">\n'
       '  <UnstructuredGrid>\n'
       '    <Piece NumberOfPoints="100" NumberOfCells="250">\n'
       '      <PointData></PointData>\n'
       '    </Piece>\n  </UnstructuredGrid>\n</VTKFile>\n')


def make_case(root: Path, name: str, deck: str, deck_rel: str,
              extra: dict[str, bytes] | None = None) -> Path:
    """A minimal case: run_geos.sh pointing at `deck_rel`, that deck, a log."""
    case = root / "cases" / name
    (case / Path(deck_rel).parent).mkdir(parents=True, exist_ok=True)
    (case / deck_rel).write_text(deck)
    (case / "run_geos.sh").write_text(
        "#!/usr/bin/env bash\ncd \"$(dirname \"$0\")\"\n"
        "docker run --rm -v x:/app -w /app dfn-geos:1.1 "
        f"/opt/geos/bin/geosx -i /app/{deck_rel}\n")
    (case / "logs").mkdir(exist_ok=True)
    (case / "logs" / "job_1.log").write_text("mesh built\n")
    for rel, blob in (extra or {}).items():
        p = case / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
    return case


EDFM_DECK = """<Problem>
  <Mesh>
    <InternalMesh name="matrix" elementTypes="{ C3D8 }"
      xCoords="{ -3.0, 3.0 }" yCoords="{ -3.0, 3.0 }" zCoords="{ -3.0, 3.0 }"
      nx="{ 20 }" ny="{ 10 }" nz="{ 4 }" cellBlockNames="{ cb1 }"/>
  </Mesh>
  <ElementRegions>
    <CellElementRegion name="RockMatrix" cellBlocks="{ cb1 }" materialList="{ rock }"/>
    <SurfaceElementRegion name="Fracture" subRegionType="embeddedElement" materialList="{ frac }"/>
  </ElementRegions>
</Problem>
"""

VTKMESH_DECK = """<Problem>
  <Mesh>
    <VTKMesh name="mesh" file="mine.vtu" useGlobalIds="1"/>
  </Mesh>
</Problem>
"""


class MeshHeaderTests(unittest.TestCase):
    def test_vtu_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.vtu"
            p.write_text(VTU)
            self.assertEqual(CCM.mesh_header(p), "100 points / 250 cells")

    def test_ucd_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.inp"
            p.write_text("       910       1585          9          6          0\n")
            self.assertIn("910 nodes / 1,585 elements",
                          CCM.mesh_header(p))


class InternalMeshTests(unittest.TestCase):
    """The EDFM path: the deck carries its own Cartesian grid."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        make_case(self.home, "demo", EDFM_DECK,
                  "geos_case_edfm/geos_dfn_edfm.xml",
                  {"pit_input.vtu": VTU.encode()})
        self.r = CCM.check(self.home, "demo")

    def tearDown(self):
        self.tmp.cleanup()

    def test_declaration_reports_dims_extents_and_cell_count(self):
        m = self.r["mesh"]
        self.assertEqual(m["kind"], "InternalMesh")
        self.assertIn("20x10x4", m["detail"])
        self.assertIn("800 cells", m["detail"])
        self.assertEqual(m["surface_regions"], ["Fracture"])

    def test_uploaded_mesh_is_listed_and_not_referenced(self):
        inputs = {i["file"]: i for i in self.r["inputs"]}
        self.assertIn("pit_input.vtu", inputs)
        self.assertEqual(inputs["pit_input.vtu"]["referenced_by"], [])
        self.assertEqual(inputs["pit_input.vtu"]["header"],
                         "100 points / 250 cells")

    def test_verdict_says_panel_generated(self):
        self.assertIn("PANEL-GENERATED", self.r["verdict"])
        self.assertIn("NOT used", self.r["verdict"])

    def test_no_time_series_index_is_reported_as_empty(self):
        self.assertEqual(self.r["pvd"], [])

    def test_variant_output_folders_are_not_mistaken_for_inputs(self):
        # the panel tags variants (dfn_edfm__regions-7415, geos_case__mfront,
        # output__builtin__regions); those are results, not uploads
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            make_case(home, "var", EDFM_DECK, "geos_case_edfm/geos_dfn_edfm.xml",
                      {"pit_input.vtu": VTU.encode(),
                       "dfn_edfm__regions-7415/000000/matrix/Level0/"
                       "RockMatrix/rank_0.vtu": VTU.encode(),
                       "geos_case__mfront/main.vtu": VTU.encode(),
                       "output__builtin__regions/full_mesh.inp":
                           b"       910       1585          9          6   0\n"})
            r = CCM.check(home, "var")
            self.assertEqual([i["file"] for i in r["inputs"]],
                             ["pit_input.vtu"])          # only the real upload
            self.assertIn("dfn_edfm__regions-7415", r["produced"])
            self.assertIn("geos_case__mfront", r["produced"])
            self.assertIn("output__builtin__regions", r["produced"])
            self.assertIn("PANEL-GENERATED", r["verdict"])


class VTKMeshTests(unittest.TestCase):
    """A deck that reads a mesh file: the user's upload, or a converted one."""

    def test_the_users_own_upload_is_recognised(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            make_case(home, "mine", VTKMESH_DECK, "case/deck.xml",
                      {"mine.vtu": VTU.encode()})
            r = CCM.check(home, "mine")
            self.assertEqual(r["mesh"]["kind"], "VTKMesh")
            self.assertTrue(r["verdict"].startswith("YOUR UPLOAD"),
                            r["verdict"])

    def test_a_converted_mesh_is_called_out_as_not_the_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            deck = VTKMESH_DECK.replace('file="mine.vtu"',
                                        'file="geos_case/main.vtu"')
            make_case(home, "conv", deck, "geos_case/geos_dfn_fractures.xml",
                      {"pit_input.vtu": VTU.encode(),
                       "geos_case/main.vtu": VTU.encode()})
            r = CCM.check(home, "conv")
            self.assertIn("panel produced/converted", r["verdict"])
            self.assertIn("pit_input.vtu", r["verdict"])


class TimeSeriesTests(unittest.TestCase):
    """The checker points at the file ParaView should open."""

    def test_a_pvd_is_found_and_preferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            make_case(home, "ts", EDFM_DECK, "geos_case_edfm/geos_dfn_edfm.xml",
                      {"dfn_edfm.pvd":
                       b'<?xml version="1.0"?>\n<VTKFile type="Collection"/>'})
            r = CCM.check(home, "ts")
            self.assertEqual([p.name for p in r["pvd"]], ["dfn_edfm.pvd"])
            # a .pvd is an index, not a mesh: it must not be called an upload
            self.assertEqual([i["file"] for i in r["inputs"]], [])

    def test_newest_pvd_comes_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            case = make_case(home, "two", EDFM_DECK,
                             "geos_case_edfm/geos_dfn_edfm.xml")
            old = case / "old.pvd"
            new = case / "new.pvd"
            old.write_bytes(b"<VTKFile/>")
            time.sleep(0.01)
            new.write_bytes(b"<VTKFile/>")
            self.assertEqual([p.name for p in CCM.time_series(case)],
                             ["new.pvd", "old.pvd"])


class DeckSelectionTests(unittest.TestCase):
    def test_run_geos_script_decides_which_deck_ran(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            case = make_case(home, "pick", EDFM_DECK,
                             "geos_case_edfm/geos_dfn_edfm.xml")
            # a decoy deck, newer, that the script does not run
            (case / "other.xml").write_text("<Problem/>")
            self.assertEqual(CCM.deck_of_run(case).name, "geos_dfn_edfm.xml")

    def test_fallback_picks_a_deck_that_declares_a_mesh(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            case = make_case(home, "nosh", EDFM_DECK, "case/deck.xml")
            (case / "run_geos.sh").unlink()
            (case / "nothing.xml").write_text("<Problem/>")
            self.assertEqual(CCM.deck_of_run(case).name, "deck.xml")


if __name__ == "__main__":
    unittest.main(verbosity=2)
