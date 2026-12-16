#!/usr/bin/env python3
"""Upload detection tests (single XML decks, ZIPs, dfnWorks outputs).

Run from the workbench root:  python3 tests/test_ingest.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import ingest  # noqa: E402
from panel.config import Config  # noqa: E402

EDFM_DECK = """<?xml version="1.0" ?>
<Problem>
  <Mesh>
    <InternalMesh name="matrix" elementTypes="{ C3D8 }" xCoords="{ -3, 3 }"
                  yCoords="{ -3, 3 }" zCoords="{ -3, 3 }"
                  nx="{ 20 }" ny="{ 20 }" nz="{ 20 }"
                  cellBlockNames="{ cb1 }"/>
  </Mesh>
</Problem>
"""

FRAGMENT = """<?xml version="1.0" ?>
<Problem>
  <Included><File name="elastic_base.xml"/></Included>
</Problem>
"""

# GEOS' own solidMechanics example: the deck includes a fragment named
# "base.xml" — an ordinary name, so the *_base suffix rule does not apply.
KIRSCH_DECK = """<?xml version="1.0" ?>
<Problem>
  <Included>
    <File name="./base.xml"/>
  </Included>
  <Mesh>
    <InternalWellbore name="mesh1" elementTypes="{ C3D8 }"
                      radius="{ 0.1, 5.0 }" theta="{ 0, 180 }"
                      zCoords="{ -1, 1 }" nr="{ 40 }" nt="{ 40 }" nz="{ 2 }"
                      trajectory="{ { 0.0, 0.0, -1.0 }, { 0.0, 0.0, 1.0 } }"
                      useCartesianOuterBoundary="0"
                      cellBlockNames="{ cb1 }"/>
  </Mesh>
</Problem>
"""


class DeckFixtures(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class TestSingleDeck(DeckFixtures):
    def test_single_self_contained_xml_is_a_geos_case(self):
        (self.root / "geos_dfn_edfm.xml").write_text(EDFM_DECK)
        info = ingest.detect_action(["geos_dfn_edfm.xml"], True, self.root)
        self.assertEqual(info["action"], "geos")
        self.assertEqual(info["chain"], ["run_geos"])
        self.assertEqual(info["deck"], "geos_dfn_edfm.xml")

    def test_arbitrary_user_deck_is_picked(self):
        (self.root / "my_case.xml").write_text(EDFM_DECK)
        info = ingest.detect_action(["my_case.xml"], True, self.root)
        self.assertEqual(info["action"], "geos")
        self.assertEqual(info["deck"], "my_case.xml")

    def test_deck_with_mesh_files_still_geos(self):
        (self.root / "case.xml").write_text(EDFM_DECK)
        (self.root / "case.vtm").write_bytes(b"<VTKFile/>")
        info = ingest.detect_action(["case.xml", "case.vtm"], True, self.root)
        self.assertEqual(info["action"], "geos")

    def test_fragments_are_not_chosen(self):
        (self.root / "elastic_base.xml").write_text(FRAGMENT)
        (self.root / "good.xml").write_text(EDFM_DECK)
        deck = ingest.pick_deck(["elastic_base.xml", "good.xml"], self.root)
        self.assertEqual(deck, "good.xml")

    def test_an_included_deck_is_not_chosen_even_without_a_base_suffix(self):
        # The regression the panel hit with GEOS' Kirsch example: it picked
        # base.xml (alphabetically first, and not named *_base), and GEOS
        # aborted with "No MeshBodies found in this problem".
        (self.root / "base.xml").write_text(FRAGMENT)
        (self.root / "kirsch.xml").write_text(KIRSCH_DECK)
        self.assertEqual(
            ingest.pick_deck(["base.xml", "kirsch.xml"], self.root),
            "kirsch.xml")

    def test_nested_include_is_resolved_relative_to_its_deck(self):
        (self.root / "decks").mkdir()
        (self.root / "decks" / "base.xml").write_text(FRAGMENT)
        (self.root / "decks" / "main.xml").write_text(KIRSCH_DECK)
        self.assertEqual(
            ingest.pick_deck(["decks/base.xml", "decks/main.xml"], self.root),
            "decks/main.xml")

    def test_only_fragments_means_no_deck_is_stored(self):
        (self.root / "elastic_base.xml").write_text(FRAGMENT)
        self.assertEqual(ingest.pick_deck(["elastic_base.xml"], self.root), "")
        info = ingest.detect_action(["elastic_base.xml"], True, self.root)
        self.assertEqual(info["deck"], "")
        self.assertIn("fragment", info["reason"])

    def test_generated_edfm_deck_preferred(self):
        (self.root / "other.xml").write_text(EDFM_DECK)
        (self.root / "geos_case_edfm").mkdir()
        (self.root / "geos_case_edfm" / "geos_dfn_edfm.xml").write_text(EDFM_DECK)
        deck = ingest.pick_deck(
            ["other.xml", "geos_case_edfm/geos_dfn_edfm.xml"], self.root)
        self.assertEqual(deck, "geos_case_edfm/geos_dfn_edfm.xml")


class TestOtherUploads(DeckFixtures):
    def test_dfnworks_outputs_win_over_xml(self):
        for name in ("full_mesh.inp", "params.txt", "extra.xml"):
            (self.root / name).write_text("x")
        info = ingest.detect_action(
            ["full_mesh.inp", "params.txt", "extra.xml"], True, self.root)
        self.assertEqual(info["action"], "convert")

    def test_full_pipeline_skips_geos_when_unconfigured(self):
        (self.root / "dfn_driver.py").write_text("print('hi')")
        info = ingest.detect_action(["dfn_driver.py"], False, self.root)
        self.assertEqual(info["action"], "full")
        self.assertEqual(info["chain"], ["dfn_mesh", "convert_to_geos"])

    def test_zip_with_single_deck_extracts_and_detects(self):
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("deck/my_deck.xml", EDFM_DECK)
        written = ingest.safe_extract_zip(buf.getvalue(), self.root)
        self.assertEqual(written, ["my_deck.xml"])
        info = ingest.detect_action(written, True, self.root)
        self.assertEqual(info["action"], "geos")
        self.assertEqual(info["deck"], "my_deck.xml")


class TestDeckFileReferences(DeckFixtures):
    """A deck is only runnable when the files it points at are present."""

    TABLE_DECK = """<?xml version="1.0" ?>
<Problem>
  <Mesh>
    <InternalMesh name="m" elementTypes="{ C3D8 }" xCoords="{ 0, 1 }"
                  yCoords="{ 0, 1 }" zCoords="{ 0, 1 }"
                  nx="{ 1 }" ny="{ 1 }" nz="{ 1 }" cellBlockNames="{ cb1 }"/>
  </Mesh>
  <Constitutive>
    <BlackOilFluid name="fluid" phaseNames="{ oil, gas, water }"
      tableFiles="{ pvto.txt, pvtg.txt }"/>
  </Constitutive>
</Problem>
"""

    def _missing(self, name: str) -> list[str]:
        from panel.jobs import _missing_input_files
        return _missing_input_files(self.root / name, self.root)

    def test_table_files_are_checked(self):
        (self.root / "deck.xml").write_text(self.TABLE_DECK)
        self.assertEqual(self._missing("deck.xml"), ["pvtg.txt", "pvto.txt"])
        (self.root / "pvto.txt").write_text("x")
        (self.root / "pvtg.txt").write_text("x")
        self.assertEqual(self._missing("deck.xml"), [])

    def test_mesh_file_is_checked(self):
        (self.root / "deck.xml").write_text(
            '<?xml version="1.0" ?>\n<Problem><Mesh>'
            '<VTKMesh name="m" file="case.vtm"/>'
            "</Mesh></Problem>\n")
        self.assertEqual(self._missing("deck.xml"), ["case.vtm"])
        (self.root / "case.vtm").write_text("<VTKFile/>")
        self.assertEqual(self._missing("deck.xml"), [])

    def test_included_decks_are_checked(self):
        (self.root / "main.xml").write_text(
            '<Problem>\n<Included><File name="base.xml"/></Included>\n</Problem>')
        self.assertEqual(self._missing("main.xml"), ["base.xml"])

    def test_a_fragments_table_files_are_checked(self):
        # the deck to run is small; the table files live in the included base
        (self.root / "base.xml").write_text(
            '<Problem><Functions>'
            '<TableFunction name="f" coordinateFiles="{ t/xlin.geos, t/ylin.geos }"'
            ' voxelFile="t/pressure.geos"/>'
            '</Functions></Problem>')
        (self.root / "main.xml").write_text(
            '<Problem>\n<Included><File name="base.xml"/></Included>\n</Problem>')
        self.assertEqual(self._missing("main.xml"),
                         ["t/pressure.geos", "t/xlin.geos", "t/ylin.geos"])
        (self.root / "t").mkdir()
        for name in ("xlin.geos", "ylin.geos", "pressure.geos"):
            (self.root / "t" / name).write_text("x")
        self.assertEqual(self._missing("main.xml"), [])

    def test_an_include_cycle_terminates(self):
        (self.root / "a.xml").write_text(
            '<Problem><Included><File name="b.xml"/></Included></Problem>')
        (self.root / "b.xml").write_text(
            '<Problem><Included><File name="a.xml"/></Included></Problem>')
        self.assertEqual(self._missing("a.xml"), [])   # no loop, no false miss

    def test_self_contained_deck_needs_nothing(self):
        (self.root / "deck.xml").write_text(self.TABLE_DECK.replace(
            '     tableFiles="{ pvto.txt, pvtg.txt }"', ""))
        self.assertEqual(self._missing("deck.xml"), [])


class TestGeosConfiguration(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _config(self, **values):
        c = Config(self.home)
        c._data.update(values)
        return c

    def test_auto_prefers_a_locally_built_image(self):
        c = self._config(geos_backend="auto", geos_exe="",
                         geos_docker_image="")
        c.detect_geos_image = lambda: "dfn-geos:1.1"
        self.assertEqual(c.resolve_backend("geos"), ("docker", "dfn-geos:1.1"))
        self.assertTrue(c.geos_ready())

    def test_docker_backend_without_image_uses_detected(self):
        c = self._config(geos_backend="docker", geos_docker_image="")
        c.detect_geos_image = lambda: "dfn-geos:1.1"
        self.assertEqual(c.resolve_backend("geos"), ("docker", "dfn-geos:1.1"))

    def test_explicit_image_wins(self):
        c = self._config(geos_backend="auto", geos_docker_image="my/geos:v2")
        c.detect_geos_image = lambda: "dfn-geos:1.1"
        self.assertEqual(c.resolve_backend("geos"), ("docker", "my/geos:v2"))

    def test_native_binary_wins_in_auto(self):
        c = self._config(geos_backend="auto", geos_exe="/opt/geos/bin/geosx")
        c.detect_geos_image = lambda: "dfn-geos:1.1"
        self.assertEqual(c.resolve_backend("geos")[0], "native")
        self.assertTrue(c.geos_ready())

    def test_nothing_configured_is_not_ready(self):
        c = self._config(geos_backend="auto", geos_exe="",
                         geos_docker_image="")
        c.detect_geos_image = lambda: ""
        self.assertFalse(c.geos_ready())


class FullMeshAndDfnZipTests(unittest.TestCase):
    """Locators behind the case-page download buttons."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.case_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_full_mesh(self):
        self.assertIsNone(ingest.find_full_mesh(self.case_dir))
        self.assertEqual(ingest.dfnworks_output_files(self.case_dir), [])

    def test_preferred_output_location(self):
        out = self.case_dir / "output"
        out.mkdir(parents=True)
        (out / "full_mesh.inp").write_text("mesh")
        deep = self.case_dir / "elsewhere"
        deep.mkdir()
        (deep / "full_mesh.inp").write_text("decoy")
        self.assertEqual(ingest.find_full_mesh(self.case_dir),
                         out / "full_mesh.inp")

    def test_shallowest_fallback(self):
        deep = self.case_dir / "a" / "b"
        deep.mkdir(parents=True)
        (deep / "full_mesh.inp").write_text("deep")
        shallow = self.case_dir / "full_mesh.inp"
        shallow.write_text("shallow")
        self.assertEqual(ingest.find_full_mesh(self.case_dir), shallow)

    def test_output_folder_becomes_zip_entries(self):
        out = self.case_dir / "output"
        (out / "polys").mkdir(parents=True)
        (out / "full_mesh.inp").write_text("m")
        (out / "full_mesh.lg").write_text("scratch")   # excluded
        (out / "polys" / "poly_1.inp").write_text("p")
        files = ingest.dfnworks_output_files(self.case_dir)
        arcs = [arc for _p, arc in files]
        self.assertEqual(arcs, ["output/full_mesh.inp", "output/polys/poly_1.inp"])
        self.assertTrue(all(not a.endswith(".lg") for a in arcs))

    def test_uploaded_job_dir_fallback(self):
        # quick-process layout: outputs extracted at the case root, no output/
        (self.case_dir / "params.txt").write_text("1\n0.35\n0\n0\n6\n6\n6\n")
        (self.case_dir / "full_mesh.inp").write_text("m")
        files = ingest.dfnworks_output_files(self.case_dir)
        arcs = [arc for _p, arc in files]
        self.assertIn("full_mesh.inp", arcs)
        self.assertIn("params.txt", arcs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
