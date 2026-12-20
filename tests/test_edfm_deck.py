#!/usr/bin/env python3
"""EDFM deck builder: the generated box vs. the user's own mesh (route B).

The builder can put the fracture network on a *generated* Cartesian box
(the default) or on an **existing VTK mesh** the user uploaded, in which case
its element region takes every cell block and the fracture rectangles are
translated into that mesh's bounding box.

Run from the workbench root:  python3 tests/test_edfm_deck.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "conversion"))

from poly_to_geos_edfm import build_edfm_deck  # noqa: E402

# a quad in the z = 0 plane, centred on the origin, as two triangles
POLY = """        4        2          0          0          0
1  -1.0 -1.0 0.0
2   1.0 -1.0 0.0
3   1.0  1.0 0.0
4  -1.0  1.0 0.0
1  1 tri 1 2 3
2  1 tri 2 4 3
"""
PARAMS = "1\n0.3\n0\n0\n6.0\n6.0\n6.0\n"


def make_job(root: Path) -> Path:
    job = root / "output"
    (job / "polys").mkdir(parents=True)
    (job / "params.txt").write_text(PARAMS)
    (job / "polys" / "poly_1.inp").write_text(POLY)
    return job


class GeneratedBoxTests(unittest.TestCase):
    """The default (and previously only) behaviour must not change."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.job = make_job(self.root)
        self.out = self.root / "geos_case_edfm"
        build_edfm_deck(self.job, self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def test_deck_uses_the_generated_internal_mesh(self):
        deck = (self.out / "geos_dfn_edfm.xml").read_text()
        self.assertIn("<InternalMesh", deck)
        self.assertNotIn("<VTKMesh", deck)
        self.assertIn('cellBlocks="{ cb1 }"', deck)
        self.assertIn('nx="{ 20 }"', deck)
        # the source/sink slabs sit at the ends of the 6 m box
        self.assertIn('xMin="{ -3.01, -3.01, -3.01 }"', deck)
        self.assertIn("domain 6.0x6.0x6.0 m", deck)
        self.assertNotIn("file=", deck.split("<Mesh>")[1].split("</Mesh>")[0])

    def test_fracture_rectangles_stay_where_the_dfn_put_them(self):
        deck = (self.out / "geos_dfn_edfm.xml").read_text()
        self.assertIn('origin="{ 0, 0, 0 }"', deck)


class UserMeshTests(unittest.TestCase):
    """Route B: run on the uploaded mesh instead of a generated box."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.job = make_job(self.root)
        self.out = self.root / "geos_case_edfm"
        self.summary = build_edfm_deck(
            self.job, self.out,
            matrix_mesh=self.root / "pit.vtu",
            matrix_bounds=[10.0, 20.0, 100.0, 110.0, -5.0, 5.0])
        self.deck = (self.out / "geos_dfn_edfm.xml").read_text()

    def tearDown(self):
        self.tmp.cleanup()

    def test_mesh_is_the_uploaded_file_and_the_region_takes_every_block(self):
        self.assertIn("<VTKMesh", self.deck)
        self.assertNotIn("<InternalMesh", self.deck)
        self.assertIn('file="pit.vtu"', self.deck)
        self.assertIn('useGlobalIds="0"', self.deck)
        self.assertIn('cellBlocks="{ * }"', self.deck)
        self.assertEqual(self.summary["matrix_mesh"], str(self.root / "pit.vtu"))

    def test_fractures_are_translated_into_the_mesh_box(self):
        # the DFN is generated at the origin; its centre must land on the
        # mesh's centre (15, 105, 0)
        self.assertIn('origin="{ 15, 105, 0 }"', self.deck)

    def test_source_and_sink_slabs_are_thin_and_inset(self):
        # inset by 10-11% of the x span and one metre thick - not 5% of the
        # span, which on a kilometre-scale model would be 50 m of rock at a
        # 1 MPa jump (that is what made GEOS diverge on the pit mesh)
        self.assertIn('xMin="{ 11, 99.999, -5.001 }"', self.deck)      # source
        self.assertIn('xMax="{ 11.5, 110.001, 5.001 }"', self.deck)
        self.assertIn('xMin="{ 18.5, 99.999, -5.001 }"', self.deck)    # sink
        self.assertIn('xMax="{ 19, 110.001, 5.001 }"', self.deck)

    def test_model_scale_numerics(self):
        # an iterative solve and a short time span for a mesh with 10^5 cells
        self.assertIn('solverType="cg"', self.deck)
        self.assertIn('preconditionerType="amg"', self.deck)
        # krylovTol is the name this GEOS revision accepts (kspTolerance aborts)
        self.assertIn('krylovTol="1.0e-10"', self.deck)
        self.assertIn('maxTime="1000"', self.deck)
        self.assertIn('forceDt="100"', self.deck)
        self.assertIn('newtonMaxIter="20"', self.deck)
        self.assertIn('lineSearchAction="Attempt"', self.deck)

    def test_the_deck_says_which_matrix_it_runs_on(self):
        self.assertIn("Matrix: pit.vtu", self.deck)

    def test_an_invalid_box_is_rejected(self):
        with self.assertRaises(ValueError):
            build_edfm_deck(self.job, self.root / "bad",
                            matrix_mesh="m.vtu",
                            matrix_bounds=[0, 0, 0, 1, 0, 1])   # xmin == xmax


if __name__ == "__main__":
    unittest.main(verbosity=2)
