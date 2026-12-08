#!/usr/bin/env python3
"""Sample-report tooling tests: the stdlib PDF writer and the flagship setup.

Run from the workbench root:  python3 tests/test_samples_pdf.py
"""
import re
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "samples"))

from pdf_writer import PDF, text_width  # noqa: E402


def save(pdf: PDF) -> Path:
    """Save to a fresh temp file and return the path."""
    out = Path(tempfile.mkdtemp(prefix="pdf-test-")) / "x.pdf"
    pdf.save(out)
    return out


def pages_of(data) -> list[str]:
    """Decompressed content stream of every page (tests see real ops)."""
    raw = Path(data).read_bytes() if isinstance(data, (str, Path)) else data
    streams = re.findall(rb"stream\n(.*?)\nendstream", raw, re.S)
    return [zlib.decompress(s).decode("latin-1") for s in streams]


class PdfWriterTest(unittest.TestCase):
    def test_valid_file_structure(self):
        pdf = PDF(title="t")
        pdf.h1("Head")
        pdf.para("body")
        out = save(pdf)
        data = out.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", data[-40:])
        self.assertIn(b"/Title (t)", data)

    def test_heading_and_text_ops(self):
        pdf = PDF(title="t")
        pdf.h1("Section one")
        pdf.h2("Sub")
        pdf.h3("Sub-sub")
        pdf.para("hello world")
        text = "\n".join(pages_of(save(pdf)))
        self.assertIn("(Section one)", text)
        self.assertIn("(Sub)", text)
        self.assertIn("(hello world)", text)

    def test_balanced_text_and_graphics(self):
        pdf = PDF(title="t")
        pdf.h1("X")
        pdf.table(["a", "b"], [["1", "2"], ["3", "4"]])
        pdf.mono("line one\nline two")
        for page in pages_of(save(pdf)):
            self.assertEqual(page.count("BT"), page.count("ET"))
            self.assertEqual(page.count("q"), page.count("Q"))

    def test_page_break_splits(self):
        pdf = PDF(title="t")
        pdf.mono("\n".join(f"line {i}" for i in range(200)))
        self.assertGreaterEqual(len(pdf.pages), 2)
        first = pages_of(save(pdf))[0]
        self.assertIn("(line 0)", first)

    def test_table_body_row_renders_per_column(self):
        pdf = PDF(title="t")
        pdf.table(["Stage", "Status"], [["dfn mesh", "PASS"]])
        text = "\n".join(pages_of(save(pdf)))
        self.assertIn("(dfn mesh)", text)
        self.assertIn("(PASS)", text)
        # per-column verticals exist (several 'm x y l' stroke ops)
        self.assertGreaterEqual(text.count(" RG 0.55 w"), 1)

    def test_chip_states(self):
        self.assertEqual(PDF.chip(True), ("PASS", "#1f7a3d"))
        self.assertEqual(PDF.chip(False), ("FAIL", "#a3331c"))
        self.assertEqual(PDF.chip(None), ("SKIP", "#8a6d00"))

    def test_width_and_wrap(self):
        self.assertGreater(text_width("mmm", 10), text_width("iii", 10))
        self.assertAlmostEqual(text_width("abc", 10, "courier"),
                               10 * 0.6 * 3, delta=0.01)

    def test_svg_preview_draws_polygons(self):
        from panel import preview
        params = {"domain": [10, 10, 10], "seed": 42, "n_poly": 8,
                  "families": [{"shape": "rect", "distribution": "constant",
                                "constant": 2.0, "aspect": 1.0,
                                "probability": 1.0, "trend": 30.0,
                                "plunge": 20.0}]}
        svgs = preview.svg_network(preview.fractures_from_params(params))
        pdf = PDF(title="t")
        pdf.svg_preview(svgs["xy"], 150.0)
        text = pages_of(save(pdf))[0]
        # real path operators: initial m, at least one l, closed with h
        self.assertRegex(text, r"q [^q]*? \d+\.\d\d m \d+\.\d\d \d+\.\d\d l")
        self.assertIn(" h f Q", text)


class FlagshipSetupTest(unittest.TestCase):
    def test_params_mirror_the_example(self):
        from flagship_report import PARAMS
        frs = PARAMS["fractures"]
        self.assertEqual(len(frs), 4)                     # dfm_4_frac
        self.assertEqual([f["radii"] for f in frs],
                         [0.6, 1.0, 0.6, 0.6])
        self.assertEqual(frs[1]["normal"], [1.0, 0.0, 0.0])
        self.assertAlmostEqual(frs[1]["aspect_ratio"], 0.65)
        self.assertEqual(PARAMS["domain"], [1.0, 1.0, 1.0])
        self.assertEqual(PARAMS["h"], 0.1)
        self.assertIs(PARAMS["mesh_dfm"], True)
        self.assertEqual(PARAMS["families"], [])

    def test_every_stage_is_registered(self):
        from flagship_report import STAGES, STAGE_ORDER
        self.assertEqual(set(STAGES), set(STAGE_ORDER))

    def test_driver_script_uses_the_params(self):
        from flagship_report import PARAMS
        from panel.pipeline import write_driver_script
        driver = write_driver_script(
            Path(tempfile.mkdtemp(prefix="pdf-test-")), "t", PARAMS)
        text = driver.read_text()
        # user fractures emitted verbatim, no stochastic machinery
        self.assertIn("DFN.add_user_fract(shape='rect', radii=0.6, "
                      "translation=[-0.4, 0.0, 0.0]", text)
        self.assertIn("normal_vector=[0.0, 0.0, 1.0]", text)
        self.assertIn("permeability=2e-12", text)
        self.assertNotIn("stopCondition", text)
        self.assertNotIn("nPoly", text)
        self.assertIn("DFN.mesh_dfm(allowed_percentage=5.0", text)
        self.assertIn('domainSize"]["value"] = [1.0, 1.0, 1.0]', text)
        self.assertIn('h"]["value"] = 0.1', text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
