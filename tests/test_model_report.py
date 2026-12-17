#!/usr/bin/env python3
"""Per-model report generator: slug + model-keyed run lookup.

Run:  python3 tests/test_model_report.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import model_report as MR  # noqa: E402


class TestSlug(unittest.TestCase):
    def test_slug_is_filesystem_safe(self):
        self.assertEqual(MR._slug("Built-in GEOS"), "Built-in_GEOS")
        self.assertEqual(MR._slug("RANKINESOFTENINGPLASTICITY"),
                         "RANKINESOFTENINGPLASTICITY")
        self.assertEqual(MR._slug("a/b c"), "a_b_c")
        self.assertEqual(MR._slug(""), "model")


class TestRunLookup(unittest.TestCase):
    def setUp(self):
        self.obs = {
            ("deck.xml", "marmot", "LinearElastic"): "pass",
            ("deck.xml", "marmot", "VONMISES"): "fail",
            ("deck.xml", "mfront", "IsotropicLinearElasticity"): "blocked-unsupported",
        }

    def test_matches_the_exact_model_not_just_the_family(self):
        self.assertEqual(MR._run_of(self.obs, "deck.xml", "marmot",
                                    "LinearElastic"), "✅")
        self.assertEqual(MR._run_of(self.obs, "deck.xml", "marmot",
                                    "VONMISES"), "❌")

    def test_unknown_model_is_not_run(self):
        self.assertEqual(MR._run_of(self.obs, "deck.xml", "marmot", "B4"), "·")
        self.assertEqual(MR._run_of(self.obs, "other.xml", "marmot",
                                    "LinearElastic"), "·")

    def test_blocked_and_timeout_marks(self):
        self.assertEqual(MR._run_of(self.obs, "deck.xml", "mfront",
                                    "IsotropicLinearElasticity"), "🚫")
        obs = {("d", "mfront", "IsotropicLinearElasticity"): "timeout"}
        self.assertEqual(MR._run_of(obs, "d", "mfront",
                                    "IsotropicLinearElasticity"), "⏱")


if __name__ == "__main__":
    unittest.main(verbosity=2)
