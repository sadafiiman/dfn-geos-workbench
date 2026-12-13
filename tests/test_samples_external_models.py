#!/usr/bin/env python3
"""Sample external-model decks (samples/external-models/) stay runnable.

These two files are the panel's upload-and-run demos: one binds a Marmot model,
one an MFront behaviour.  The tests pin the two properties that make them work
from the panel, plus their link to the acceptance decks:

* the panel recognises them as standalone GEOS decks (``is_runnable_deck``),
* they need no files besides themselves (``_missing_input_files``) — the MFront
  library is named by its absolute path inside ``dfn-geos-mat:1.0``,
* they are copies of ``geos-tests/stage2/decks`` (so the numbers quoted in
  ``samples/external-models/README.md`` stay the verified ones).

The ``kirsch/`` decks are one real GEOS example (mesh, BCs, solver) in three
constitutive versions; the tests pin that only ``<Constitutive>`` differs.

Run from the workbench root:  python3 tests/test_samples_external_models.py
"""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel.ingest import is_runnable_deck  # noqa: E402
from panel.jobs import _missing_input_files  # noqa: E402

SAMPLES = ROOT / "samples" / "external-models"
DECKS = ROOT / "geos-tests" / "stage2" / "decks"
MARMOT_DECK = SAMPLES / "marmot_linear_elastic.xml"
MFRONT_DECK = SAMPLES / "hoek_brown_triaxial.xml"
HB_LIBRARY = "/opt/materials/hoek_brown/libHoekBrownC2.so"


def _constitutive(deck: Path, tag: str) -> ET.Element:
    root = ET.parse(deck).getroot()
    block = root.find("Constitutive")
    assert block is not None, f"{deck.name} has no <Constitutive> block"
    element = block.find(tag)
    assert element is not None, f"{deck.name} has no <{tag}> model"
    return element


class MarmotDeckTests(unittest.TestCase):
    def test_panel_accepts_it_as_a_standalone_deck(self):
        self.assertTrue(is_runnable_deck(MARMOT_DECK))

    def test_it_needs_no_other_file(self):
        self.assertEqual(_missing_input_files(MARMOT_DECK, SAMPLES), [])

    def test_it_binds_a_marmot_model_with_flat_properties(self):
        model = _constitutive(MARMOT_DECK, "Marmot")
        self.assertEqual(model.get("model"), "LinearElastic")
        props = [float(v) for v in model.get("materialProperties").split(";")]
        self.assertEqual(props, [1.0e10, 0.2])   # {E [Pa], nu}

    def test_it_is_the_verified_t6_deck(self):
        self.assertEqual(MARMOT_DECK.read_text(),
                         (DECKS / "t6_marmot_elastic.xml").read_text())


class MfrontDeckTests(unittest.TestCase):
    def test_panel_accepts_it_as_a_standalone_deck(self):
        self.assertTrue(is_runnable_deck(MFRONT_DECK))

    def test_it_needs_no_other_file(self):
        self.assertEqual(_missing_input_files(MFRONT_DECK, SAMPLES), [])

    def test_it_binds_the_baked_in_hoek_brown_library(self):
        model = _constitutive(MFRONT_DECK, "MFront")
        self.assertEqual(model.get("behaviour"), "HoekBrownC2")
        self.assertEqual(model.get("library"), HB_LIBRARY)
        self.assertIn("UniaxialCompressiveStrengthF:30.0",
                      model.get("materialProperties"))

    def test_it_is_the_verified_t2_deck_with_an_absolute_library(self):
        canonical = (DECKS / "t2_hoekbrown.xml").read_text()
        expected = canonical.replace('library="./libHoekBrownC2.so"',
                                     f'library="{HB_LIBRARY}"')
        self.assertEqual(MFRONT_DECK.read_text(), expected)


KIRSCH = SAMPLES / "kirsch"


def _field_spec_names(base: Path) -> list[str]:
    root = ET.parse(base).getroot()
    return [e.get("name") for e in root.iter("FieldSpecification")]


class KirschDeckTests(unittest.TestCase):
    """The GEOS Kirsch benchmark in three constitutive versions.

    One real GEOS example deck (mesh + BCs + solver), so the only thing that
    differs between the variants is the model in ``<Constitutive>``.
    """

    VARIANTS = ("builtin", "marmot", "mfront")

    def test_every_variant_has_a_runnable_deck_and_its_include(self):
        for v in self.VARIANTS:
            deck = KIRSCH / v / "kirsch.xml"
            self.assertTrue(deck.is_file(), v)
            self.assertTrue((KIRSCH / v / "base.xml").is_file(), v)
            self.assertTrue(is_runnable_deck(deck), v)
            self.assertEqual(_missing_input_files(deck, deck.parent), [], v)

    def test_the_three_decks_are_the_same_problem(self):
        texts = [(KIRSCH / v / "kirsch.xml").read_text() for v in self.VARIANTS]
        for text in texts[1:]:
            self.assertEqual(text, texts[0])

    def test_the_bcs_are_identical_across_variants(self):
        expected = _field_spec_names(KIRSCH / "builtin" / "base.xml")
        self.assertIn("WellLoad", (KIRSCH / "builtin" / "base.xml").read_text())
        for v in self.VARIANTS[1:]:
            self.assertEqual(_field_spec_names(KIRSCH / v / "base.xml"), expected, v)

    def test_builtin_keeps_the_geos_elastic_model(self):
        model = _constitutive(KIRSCH / "builtin" / "base.xml",
                              "ElasticIsotropic")
        self.assertEqual(model.get("defaultBulkModulus"), "5.0e8")
        self.assertEqual(model.get("defaultShearModulus"), "3.0e8")

    def test_marmot_variant_only_swaps_the_model(self):
        model = _constitutive(KIRSCH / "marmot" / "base.xml", "Marmot")
        self.assertEqual(model.get("model"), "LinearElastic")
        # K = 5e8 Pa, G = 3e8 Pa  ->  E = 7.5e8 Pa, nu = 0.25
        self.assertEqual([float(v) for v in
                          model.get("materialProperties").split(";")],
                         [7.5e8, 0.25])

    def test_mfront_variant_uses_the_baked_in_library_in_mpa(self):
        base = KIRSCH / "mfront" / "base.xml"
        model = _constitutive(base, "MFront")
        self.assertEqual(model.get("behaviour"), "HoekBrownC2")
        self.assertEqual(model.get("library"), HB_LIBRARY)
        self.assertIn("YoungModulus:1.0e4", model.get("materialProperties"))
        # MPa deck: the in-situ stresses and the hole traction are O(10), not
        # O(1e7).  Pa here would silently break convergence.
        text = base.read_text()
        self.assertIn('scale="-11.25"', text)
        self.assertIn('scale="-2.0"', text)
        for pa in ("-11.25e6", "-9.0e6", "-15.0e6", "-2.0e6"):
            self.assertNotIn(pa, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
