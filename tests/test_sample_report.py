#!/usr/bin/env python3
"""Readiness-report reconciliation: static verdict vs observed run.

Run:  python3 tests/test_sample_report.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import sample_report as SR  # noqa: E402


class TestReconcile(unittest.TestCase):
    def test_no_run_keeps_the_prediction(self):
        self.assertEqual(SR.reconcile("compatible", "ok", ""), ("compatible", "ok"))
        self.assertEqual(SR.reconcile("limited", "limited.properties", ""),
                         ("limited", "limited.properties"))

    def test_pass_keeps_the_prediction(self):
        self.assertEqual(SR.reconcile("compatible", "ok", "pass"), ("compatible", "ok"))
        self.assertEqual(SR.reconcile("limited", "limited.wrapper", "pass"),
                         ("limited", "limited.wrapper"))

    def test_observed_failure_overrides_a_compatible_verdict(self):
        v, r = SR.reconcile("compatible", "ok", "fail", "solver")
        self.assertEqual(v, "incompatible")
        self.assertEqual(r, "incompatible.runtime.solver")

    def test_timeout_and_default_stage(self):
        self.assertEqual(SR.reconcile("limited", "x", "timeout"),
                         ("incompatible", "incompatible.runtime.timeout"))
        self.assertEqual(SR.reconcile("compatible", "ok", "fail"),
                         ("incompatible", "incompatible.runtime.solver"))

    def test_blocked_run_is_reported_as_runtime_blocked(self):
        self.assertEqual(SR.reconcile("compatible", "ok", "blocked-unsupported"),
                         ("incompatible", "incompatible.runtime.blocked"))

    def test_static_incompatible_is_never_downgraded(self):
        v, r = SR.reconcile("incompatible", "incompatible.fluid-only", "pass")
        self.assertEqual((v, r), ("incompatible", "incompatible.fluid-only"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
