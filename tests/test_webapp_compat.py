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


class TestCasePageHelpers(unittest.TestCase):
    """The status banner (latest job wins) and the per-model results table."""

    def _job(self, jid, stage, status, details=None, created=1.0):
        return {"id": jid, "stage": stage, "status": status,
                "details": details or {}, "created_at": created}

    def test_no_jobs_no_banner(self):
        self.assertEqual(webapp.case_status_html([]), "")

    def test_latest_success_clears_an_old_failure(self):
        jobs = [self._job(2, "run_geos", "done"),
                self._job(1, "run_geos", "failed", {"hint": "boom"})]
        self.assertEqual(webapp.case_status_html(jobs), "")

    def test_latest_blocked_shows_the_reason(self):
        jobs = [self._job(3, "run_geos", "needs-files",
                          {"message": "missing tables"})]
        html = webapp.case_status_html(jobs)
        self.assertIn("missing tables", html)
        self.assertIn("needs-files", html)

    def test_latest_failed_shows_the_hint(self):
        jobs = [self._job(4, "run_geos", "failed",
                          {"hint": "reduce the time step"})]
        html = webapp.case_status_html(jobs)
        self.assertIn("reduce the time step", html)

    def test_results_lists_successful_runs_per_model(self):
        jobs = [self._job(5, "run_geos", "done", {
            "model": "Marmot · LinearElastic", "deck": "d__marmot.xml",
            "plots": ["a__marmot.pvd", "a__marmot/000000/x.vtu"],
            "time_series": "a__marmot.pvd"}),
            self._job(4, "run_geos", "failed", {"model": "Built-in GEOS"})]
        html = webapp.case_results_html(7, jobs, "deck.xml")
        self.assertIn("Marmot · LinearElastic", html)
        self.assertIn("a__marmot.pvd", html)
        self.assertIn("Download results (.zip)", html)
        self.assertNotIn("Built-in GEOS", html)   # failed runs are not results

    def test_results_ready_state_without_runs(self):
        html = webapp.case_results_html(7, [], "deck.xml")
        self.assertIn("ready to run", html)
        self.assertIn("Inputs (.zip)", html)

    def test_results_empty_without_a_deck(self):
        html = webapp.case_results_html(7, [], None)
        self.assertIn("No deck yet", html)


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

    def test_embedded_fracture_deck_marks_mfront_incompatible(self):
        ef = ("<Problem><Solvers>"
              "<SolidMechanicsEmbeddedFractures name='m'/>"
              "</Solvers><Constitutive>"
              "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
              "defaultPoissonRatio='0.2'/></Constitutive></Problem>")
        case = {"name": "ef", "params": {"deck": "deck.xml"}}
        cid, deck = self._case_with_deck("ef", ef)
        html = webapp.compat_card(case, deck,
                                  webapp.unified_registry(self.panel.config))
        self.assertIn("incompatible.mfront-embedded-fracture", html)

    def test_region_backend_pairs_disable_mfront_when_incompatible(self):
        class _V:
            verdict = "incompatible"
            reason = "incompatible.mfront-embedded-fracture"
        pairs = webapp._region_backend_pairs(_V())
        by_value = {p[0]: p for p in pairs}
        self.assertEqual(by_value["mfront"][2], True)          # disabled
        self.assertIn("incompatible.mfront-embedded-fracture",
                      by_value["mfront"][1])
        # and enabled when there is no verdict / a passing one
        self.assertEqual(len(webapp._region_backend_pairs(None)[2]), 2)


_EF_DECK = ("<Problem><Solvers>"
            "<SolidMechanicsEmbeddedFractures name='m'/>"
            "</Solvers><Constitutive>"
            "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
            "defaultPoissonRatio='0.2'/></Constitutive></Problem>")


class TestRegionProblems(unittest.TestCase):
    """Per-solid problems are detected when the assignments are saved."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="wb-prob-"))
        self.panel = webapp.Panel(self.home)
        self.registry = webapp.unified_registry(self.panel.config)

    def _deck(self, text):
        d = self.home / "deck.xml"
        d.write_text(text)
        return d

    def test_plastic_marmot_on_an_embedded_fracture_deck_is_a_problem(self):
        deck = self._deck(_EF_DECK)
        problems = webapp._region_problems(
            deck, {"rock": {"backend": "marmot", "model": "VONMISES"}},
            self.registry)
        self.assertIn("rock", problems)
        self.assertIn("incompatible.marmot-embedded-fracture",
                      problems["rock"])

    def test_mfront_on_an_embedded_fracture_deck_is_a_problem(self):
        deck = self._deck(_EF_DECK)
        problems = webapp._region_problems(
            deck, {"rock": {"backend": "mfront", "library": "", "behaviour": ""}},
            self.registry)
        self.assertIn("rock", problems)
        self.assertIn("incompatible.mfront-embedded-fracture",
                      problems["rock"])

    def test_a_fine_assignment_has_no_problems(self):
        deck = self._deck(_EF_DECK)
        self.assertEqual(webapp._region_problems(
            deck, {"rock": {"backend": "builtin"}}, self.registry), {})
        self.assertEqual(webapp._region_problems(
            deck, {"rock": {"backend": "marmot", "model": "LinearElastic"}},
            self.registry), {})

    def test_marmot_needing_a_property_list_is_not_a_problem(self):
        deck = self._deck("<Problem><Constitutive>"
                          "<ElasticIsotropic name='rock'/></Constitutive>"
                          "</Problem>")
        self.assertEqual(webapp._region_problems(
            deck, {"rock": {"backend": "marmot", "model": "B4"}},
            self.registry), {})

    def test_no_deck_or_no_assignments_is_clean(self):
        self.assertEqual(webapp._region_problems(None, {"a": {}},
                                                 self.registry), {})
        self.assertEqual(webapp._region_problems(
            self._deck(_EF_DECK), {}, self.registry), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
