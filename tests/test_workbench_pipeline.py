#!/usr/bin/env python3
"""Tests for workbench.pipeline (prepare / resolve_deck / assess).

Run:  python3 tests/test_workbench_pipeline.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import pipeline, registries as R  # noqa: E402

SOLID = """<?xml version="1.0" ?>
<Problem>
  <Solvers><SolidMechanicsLagrangianFEM name="s" targetRegions="{ R }"/></Solvers>
  <ElementRegions><CellElementRegion name="R" cellBlocks="{ cb }"
    materialList="{ rock }"/></ElementRegions>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultYoungModulus="1.0e10"
      defaultPoissonRatio="0.25" defaultDensity="2700"/>
  </Constitutive>
</Problem>
"""

FLUID = ("<Problem><Solvers><CompositionalMultiphaseFVM name='f'/></Solvers>"
         "<Constitutive><CompositionalMultiphaseFluid name='fluid'/>"
         "</Constitutive></Problem>")


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-pipe-"))

    def _deck(self, text):
        p = self.tmp / "deck.xml"
        p.write_text(text)
        return p

    def test_builtin_prepare_wires_output(self):
        deck = self._deck(SOLID)
        prep = pipeline.prepare(self.tmp, deck, "builtin")
        self.assertTrue(prep.runnable)
        self.assertIn("VTK", deck.read_text())
        self.assertIn("verdict", prep.to_dict())

    def test_external_incompatible_is_not_runnable(self):
        deck = self._deck(FLUID)
        prep = pipeline.prepare(self.tmp, deck, "marmot")
        self.assertFalse(prep.runnable)
        self.assertEqual(prep.verdict.verdict, "incompatible")

    def test_marmot_prepare_rewrites(self):
        deck = self._deck(SOLID)
        reg = R.marmot_registry()
        prep = pipeline.prepare(self.tmp, deck, "marmot",
                                model="LinearElastic", registry=reg)
        self.assertTrue(prep.runnable)
        self.assertIn("Marmot", prep.run_deck.read_text())

    def test_unknown_model_blocks(self):
        deck = self._deck(SOLID)
        prep = pipeline.prepare(self.tmp, deck, "marmot", model="Nope",
                                registry=[])
        self.assertFalse(prep.runnable)

    def test_resolve_deck(self):
        self._deck(SOLID)
        self.assertIsNotNone(pipeline.resolve_deck(self.tmp))
        self.assertIsNone(pipeline.resolve_deck(self.tmp / "empty"))

    def test_assess_missing(self):
        res = pipeline.assess(self.tmp / "nope")
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
