#!/usr/bin/env python3
"""Contract + property/fuzz tests for the workbench core.

* ModelDescriptor schema (every registry entry validates);
* validator/reporter request-response shapes;
* property test: random parameter maps never crash the validator;
* reporter renders synthetic runs.

Run:  python3 tests/test_workbench_contract.py
"""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import (descriptors as D, registries as R, validator,  # noqa: E402
                       reporter, catalog as C, loader)

XSD = ROOT.parent / "GEOS" / "src" / "coreComponents" / "schema" / "schema.xsd"


class TestDescriptorContract(unittest.TestCase):
    def test_every_registry_entry_validates(self):
        reg = []
        if XSD.is_file():
            reg += R.builtin_registry(XSD)
        reg += R.marmot_registry()
        try:
            from panel import mfront_catalog as CAT
            reg += R.mfront_registry(behaviours=CAT.CATALOG)
        except Exception:
            pass
        self.assertTrue(reg)
        for d in reg:
            self.assertEqual(D.validate_descriptor(d.to_dict()), [],
                             f"{d.id} failed schema")

    def test_schema_rejects_bad(self):
        self.assertTrue(D.validate_descriptor("nope"))
        self.assertTrue(D.validate_descriptor({"id": "x", "family": "z",
                                               "parameters": []}))


class TestValidatorContract(unittest.TestCase):
    def test_report_shape(self):
        rep = validator.ValidationReport()
        d = rep.to_dict()
        self.assertEqual(set(d), {"ok", "errors", "issues"})

    def test_fuzz_parameters_never_crash(self):
        reg = [D.ModelDescriptor(
            id="M", family="marmot",
            parameters=[D.Param(name="young", min=0, max=1e12),
                        D.Param(name="poisson", min=-1, max=0.5)])]
        rng = random.Random(1234)
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive><ElasticIsotropic name='rock' "
                "defaultYoungModulus='1e9' defaultPoissonRatio='0.2'/>"
                "</Constitutive></Problem>")
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        p = tmp / "d.xml"
        p.write_text(text)
        cat = C.build(loader.load(p), sample="d.xml", base=tmp)
        for _ in range(200):
            vals = []
            for _ in range(rng.randint(0, 4)):
                vals.append(f"{rng.choice(['young','poisson','x'])}:"
                            f"{rng.choice(['0','1','1e9','-5','abc','nan'])}")
            rep = validator.validate(cat, "marmot", registry=reg,
                                     assignments={"rock": {
                                         "backend": "marmot", "model": "M",
                                         "properties": ";".join(vals)}})
            self.assertIsInstance(rep.to_dict(), dict)


class TestReporterContract(unittest.TestCase):
    def _runs(self):
        return [
            {"sample": "a/x.xml", "model_family": "builtin", "status": "pass",
             "rc": 0, "seconds": 1.0, "outputs": ["a.pvd"]},
            {"sample": "a/x.xml", "model_family": "marmot",
             "status": "blocked-unsupported", "rc": -3, "seconds": 0.0},
            {"sample": "a/x.xml", "model_family": "mfront", "status": "fail",
             "rc": 1, "seconds": 2.0, "stage": "solver",
             "error_excerpt": "Nonconverged"},
        ]

    def test_summarize(self):
        s = reporter.summarize(self._runs())
        self.assertEqual(s["runs"], 3)
        self.assertEqual(s["per_family"]["builtin"]["pass"], 1)

    def test_markdown_and_csv_html(self):
        md = reporter.render_markdown(self._runs(), {}, None)
        self.assertIn("Per-family pass rates", md)
        self.assertIn("Compatibility matrix", md)
        self.assertIn("sample", reporter.render_csv(self._runs()))
        self.assertIn("<html>", reporter.render_html(self._runs(), None))

    def test_unmatched_non_passes(self):
        runs = self._runs()
        # blocked-* and timeout are allowed; a bare 'fail' is a defect
        d = reporter.unmatched_non_passes(runs, None)
        self.assertEqual([r["status"] for r in d], ["fail"])

    def test_compare(self):
        out = reporter.compare(self._runs(), self._runs())
        self.assertIn("Baseline vs final", out)

    def test_load_runs_and_census(self):
        import json
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "m.jsonl").write_text(
            json.dumps({"sample": "a", "model_family": "builtin",
                        "status": "pass"}) + "\n" + "garbage\n")
        (tmp / "c.json").write_text(json.dumps(
            {"decks": [{"sample": "a", "physics": ["solid-mechanics"]}]}))
        runs = reporter.load_runs(tmp / "m.jsonl")
        self.assertEqual(len(runs), 1)
        census = reporter.load_census(tmp / "c.json")
        self.assertIn("a", census)

    def test_markdown_lists_defects(self):
        runs = self._runs()
        tax = {"summary": {"by_category": {"solver-failure": 1}},
               "runs": [{"sample": "a/x.xml", "model_family": "mfront",
                         "category": "unknown"}]}
        md = reporter.render_markdown(runs, {}, tax)
        self.assertIn("Unexplained non-passes", md)
        self.assertIn("Root-cause categories", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
