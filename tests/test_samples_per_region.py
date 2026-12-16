#!/usr/bin/env python3
"""Sample per-region decks (samples/per-region/) stay runnable and in sync.

These are the panel's per-region demo files: a five-layer column, one deck
built-in and one already mixed (Marmot + built-in).  The tests pin the two
properties that make them work from the panel, and that they are exactly what
``conversion.layers`` / ``panel.constitutive`` produce (so the numbers in the
README stay the ones the code makes).

Run from the workbench root:  python3 tests/test_samples_per_region.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from conversion.layers import layered_deck, parse_layers  # noqa: E402
from panel import constitutive as C  # noqa: E402
from panel import regions as RG  # noqa: E402
from panel.ingest import is_runnable_deck  # noqa: E402
from panel.jobs import _missing_input_files  # noqa: E402

SAMPLES = ROOT / "samples" / "per-region"
BUILTIN = SAMPLES / "layered_5x4m.xml"
MIXED = SAMPLES / "layered_5x4m_mixed.xml"

# The mix the README describes: layers 1,3,4,5 Marmot, layer 2 built-in.
MIX = {
    "rock1": {"backend": "marmot", "model": "LinearElastic"},
    "rock2": {"backend": "builtin"},
    "rock3": {"backend": "marmot", "model": "LinearElastic"},
    "rock4": {"backend": "marmot", "model": "LinearElastic"},
    "rock5": {"backend": "marmot", "model": "LinearElastic"},
}


class PerRegionSampleTests(unittest.TestCase):
    def test_both_decks_are_runnable_and_self_contained(self):
        for deck in (BUILTIN, MIXED):
            with self.subTest(deck=deck.name):
                self.assertTrue(is_runnable_deck(deck), deck)
                self.assertEqual(_missing_input_files(deck, deck.parent), [])

    def test_the_builtin_deck_is_the_generator_output(self):
        expected = layered_deck(layers=parse_layers("4,4,4,4,4"), top=0.0,
                                title="layered_5x4m")
        self.assertEqual(BUILTIN.read_text(), expected)

    def test_the_mixed_deck_is_the_rewriter_output(self):
        res = C.rewrite_deck_mixed(BUILTIN.read_text(), MIX)
        self.assertTrue(res.changed)
        self.assertEqual(MIXED.read_text(), res.text)

    def test_the_review_sees_five_regions(self):
        model = RG.analyze_deck(BUILTIN)
        self.assertEqual([r.name for r in model.regions],
                         ["Layer1", "Layer2", "Layer3", "Layer4", "Layer5"])
        self.assertTrue(model.ready())
        # every layer starts built-in
        self.assertEqual({e.backend for e in RG.solid_entries(model)},
                         {RG.BUILTIN})

    def test_the_mixed_deck_reads_back_as_a_mix(self):
        model = RG.analyze_deck(MIXED)
        backends = {e.name: e.backend for e in RG.solid_entries(model)}
        self.assertEqual(backends, {"rock1": RG.MARMOT, "rock2": RG.BUILTIN,
                                    "rock3": RG.MARMOT, "rock4": RG.MARMOT,
                                    "rock5": RG.MARMOT})
        self.assertTrue(model.ready())

    def test_the_layers_are_five_four_metre_layers_to_twenty_metres(self):
        model = RG.analyze_deck(BUILTIN)
        self.assertEqual(len(model.regions), 5)
        # one cell block per layer, twenty metres deep in total
        text = BUILTIN.read_text()
        self.assertIn('zCoords="{ -20, -16, -12, -8, -4, 0 }"', text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
