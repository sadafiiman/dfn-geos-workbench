#!/usr/bin/env python3
"""Panel compatibility-card + registry API + QuickProcess wiring.

Run:  python3 tests/test_webapp_compat.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import webapp  # noqa: E402

LAYERED = (ROOT / "samples" / "per-region" / "layered_5x4m.xml").read_text()


class TestRegistryApi(unittest.TestCase):
    def test_unified_registry_non_empty(self):
        home = Path(tempfile.mkdtemp(prefix="wb-ui-"))
        panel = webapp.Panel(home)
        reg = webapp.unified_registry(panel.config)
        ids = {d.id for d in reg}
        self.assertIn("ElasticIsotropic", ids)     # built-in
        self.assertIn("LinearElastic", ids)        # marmot
        self.assertTrue(any(d.family == "mfront" for d in reg))


class TestCompatCard(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="wb-ui2-"))
        self.panel = webapp.Panel(self.home)

    def _case_with_deck(self, name, text):
        cid = self.panel.db.create_case(name, "t", {"deck": "deck.xml"})
        cdir = self.panel.case_dir(self.panel.db.get_case(cid))
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "deck.xml").write_text(text)
        return cid, cdir / "deck.xml"

    def test_layer_card_shows_verdicts(self):
        case = {"name": "c", "params": {"deck": "deck.xml"}}
        cid, deck = self._case_with_deck("c", LAYERED)
        html = webapp.compat_card(case, deck,
                                  webapp.unified_registry(self.panel.config))
        self.assertIn("Compatibility", html)
        self.assertIn("compatible", html)
        self.assertIn("Built-in GEOS", html)

    def test_fluid_deck_marks_external_incompatible(self):
        fluid = ("<Problem><Solvers><CompositionalMultiphaseFVM name='f'/>"
                 "</Solvers></Problem>")
        case = {"name": "f", "params": {"deck": "deck.xml"}}
        cid, deck = self._case_with_deck("f", fluid)
        html = webapp.compat_card(case, deck, [])
        self.assertIn("incompatible.fluid-only", html)

    def test_missing_deck_is_empty(self):
        self.assertEqual(webapp.compat_card({"params": {}}, None), "")

    def test_bad_xml_does_not_raise(self):
        case = {"name": "b", "params": {}}
        cid, deck = self._case_with_deck("b", "<Problem><Mesh></Problem>")
        html = webapp.compat_card(case, deck, [])
        self.assertIsInstance(html, str)


if __name__ == "__main__":
    unittest.main(verbosity=2)
