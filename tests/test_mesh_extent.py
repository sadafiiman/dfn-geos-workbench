#!/usr/bin/env python3
"""Reading a mesh's extent (conversion/mesh_extent.py).

The panel cannot decode VTK's appended + base64 + zlib layout with the standard
library — only VTK/ParaView/GEOS can — so the reader covers what it *can* read
(ASCII and binary VTK XML, legacy .vtk) and is honest about the rest; the panel
then asks GEOS for an ASCII copy and measures that.

Run from the workbench root:  python3 tests/test_mesh_extent.py
"""
from __future__ import annotations

import base64
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from conversion import mesh_extent as ME  # noqa: E402

ASCII_VTU = """<?xml version="1.0"?>
<VTKFile type="UnstructuredGrid" byte_order="LittleEndian">
 <UnstructuredGrid><Piece NumberOfPoints="3" NumberOfCells="1">
  <PointData></PointData><CellData></CellData>
  <Points><DataArray type="Float64" Name="Points" NumberOfComponents="3"
                     format="ascii">
   1 2 3   -1 0 5   4 -2 0
  </DataArray></Points>
 </Piece></UnstructuredGrid></VTKFile>
"""

LEGACY_VTK = """# vtk DataFile Version 3.0
mesh
ASCII
DATASET UNSTRUCTURED_GRID
POINTS 3 float
0 0 0  10 20 30  -5 2 7
CELLS 1 5
4 0 1 2 2
"""

UCD_TET = """4 1 0 0 0
1 -1.0 -2.0 0.0
2  4.0 -2.0 0.0
3 -1.0  2.0 0.0
4 -1.0 -2.0 5.0
1 1 tet 1 2 3 4
"""

UCD_SURFACE = """4 2 0 0 0
1 0 0 0
2 1 0 0
3 1 1 0
4 0 1 0
1 1 tri 1 2 3
2 1 tri 2 4 3
"""

# Some LaGriT/model exports pad missing id/material columns with "**".
UCD_STARS = """4 1 0 0 0
1 0 0 0
2 10 0 0
3 0 20 0
4 0 0 30
** ** tet 1 2 3 4
"""


def binary_vtu(points: list[tuple[float, float, float]]) -> str:
    flat = [v for p in points for v in p]
    data = struct.pack(f"<{len(flat)}d", *flat)
    blob = base64.b64encode(struct.pack("<I", len(data)) + data).decode()
    return (f'<?xml version="1.0"?>\n<VTKFile type="UnstructuredGrid" '
            f'byte_order="LittleEndian" header_type="UInt32">\n'
            f' <UnstructuredGrid><Piece NumberOfPoints="{len(points)}" '
            f'NumberOfCells="1">\n  <Points><DataArray type="Float64" '
            f'Name="Points" NumberOfComponents="3" format="binary">\n{blob}\n'
            f'  </DataArray></Points>\n </Piece></UnstructuredGrid></VTKFile>')


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name: str, text: str) -> Path:
        p = self.dir / name
        p.write_text(text)
        return p

    def test_ascii_vtu(self):
        self.assertEqual(ME.box_of_mesh(self._write("a.vtu", ASCII_VTU)),
                         [-1.0, 4.0, -2.0, 2.0, 0.0, 5.0])

    def test_binary_vtu(self):
        p = self._write("b.vtu", binary_vtu([(1, 2, 3), (-4, 5, 6)]))
        self.assertEqual(ME.box_of_mesh(p), [-4.0, 1.0, 2.0, 5.0, 3.0, 6.0])

    def test_legacy_ascii_vtk(self):
        self.assertEqual(ME.box_of_mesh(self._write("c.vtk", LEGACY_VTK)),
                         [-5.0, 10.0, 0.0, 20.0, 0.0, 30.0])

    def test_ucd_inp_is_measured_directly(self):
        # an uploaded LaGriT .inp can be measured here, without asking GEOS
        self.assertEqual(ME.box_of_mesh(self._write("m.inp", UCD_TET)),
                         [-1.0, 4.0, -2.0, 2.0, 0.0, 5.0])

    def test_ucd_inp_converts_to_geos_readable_vtu(self):
        src = self._write("m.inp", UCD_TET)
        dst = self.dir / "m.vtu"
        ME.ucd_to_vtu(src, dst)
        text = dst.read_text()
        self.assertIn('<VTKFile type="UnstructuredGrid"', text)
        self.assertIn("NumberOfPoints=\"4\"", text)
        self.assertIn("NumberOfCells=\"1\"", text)
        self.assertEqual(ME.box_of_mesh(dst), [-1.0, 4.0, -2.0, 2.0, 0.0, 5.0])

    def test_ucd_inp_with_star_placeholders_is_read(self):
        src = self._write("stars.inp", UCD_STARS)
        self.assertEqual(ME.box_of_mesh(src), [0.0, 10.0, 0.0, 20.0, 0.0, 30.0])
        dst = self.dir / "stars.vtu"
        ME.ucd_to_vtu(src, dst)
        self.assertIn('NumberOfCells="1"', dst.read_text())

    def test_a_surface_inp_is_not_a_matrix(self):
        with self.assertRaises(ValueError) as ctx:
            ME.ucd_to_vtu(self._write("surface.inp", UCD_SURFACE),
                          self.dir / "surface.vtu")
        self.assertIn("no volumetric cells", str(ctx.exception))

    def test_appended_base64_is_reported_unreadable(self):
        # the shape of the file the GEOS probe exists for
        text = ('<?xml version="1.0"?>\n<VTKFile type="UnstructuredGrid">\n'
                '<UnstructuredGrid><Piece NumberOfPoints="2">\n<Points>'
                '<DataArray type="Float64" Name="Points" NumberOfComponents="3"'
                ' format="appended" offset="0"/></Points>\n'
                '</Piece></UnstructuredGrid>\n'
                '<AppendedData encoding="raw">_AAAA</AppendedData></VTKFile>')
        self.assertIsNone(ME.box_of_mesh(self._write("d.vtu", text)))

    def test_a_degenerate_or_broken_file_is_not_guessed(self):
        self.assertIsNone(ME.box_of_mesh(self.dir / "missing.vtu"))
        self.assertIsNone(ME.box_of_mesh(self._write("e.vtu", "<not-vtk/>")))
        flat = ASCII_VTU.replace("1 2 3   -1 0 5   4 -2 0", "1 1 1 1 1 1 1 1 1")
        self.assertIsNone(ME.box_of_mesh(self._write("flat.vtu", flat)))


class ProbeTests(unittest.TestCase):
    def test_the_probe_deck_targets_the_mesh_and_writes_ascii(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = ME.write_probe_deck(Path(tmp) / "probe", "model.vtu")
            text = deck.read_text()
            self.assertIn('file="model.vtu"', text)
            self.assertIn('name="matrix"', text)
            self.assertIn('format="ascii"', text)
            self.assertIn('cellBlocks="{ * }"', text)
            # attribute names this GEOS build accepts (a typo here aborts the
            # probe with "contains unused attribute"): viscosibility, not
            # viscosidity - learned the hard way on a real run
            for attr in ("defaultDensity", "defaultViscosity", "compressibility",
                         "viscosibility", "referencePressure"):
                self.assertIn(f'{attr}="', text)

    def test_bounds_from_the_probe_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp)
            out = probe / "mesh_probe" / "000000" / "matrix"
            out.mkdir(parents=True)
            (out / "rank_0.vtu").write_text(ASCII_VTU)
            self.assertEqual(ME.bounds_from_probe_output(probe),
                             {"x": (-1.0, 4.0), "y": (-2.0, 2.0), "z": (0.0, 5.0)})

    def test_no_output_is_no_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(ME.bounds_from_probe_output(Path(tmp)))


class FailureReasonTests(unittest.TestCase):
    """A failed probe must say *why*, in one actionable sentence."""

    def test_a_surface_mesh_is_named_as_such(self):
        text = "Classified mesh: 0 3D cells, 677790 2D cells (from 677790 total)"
        self.assertIn("no volumetric cells", ME.probe_failure(text))

    def test_an_attribute_this_build_rejects(self):
        text = ("Message from water (deck.xml, l.31): XML Node at '/x' contains "
                "unused attribute 'viscosidity'.")
        self.assertIn("viscosidity", ME.probe_failure(text))

    def test_a_moved_mesh_file(self):
        self.assertIn("not where the deck expects",
                      ME.probe_failure("No such file or directory: '/app/m.vtu'"))

    def test_a_generic_cause_is_passed_through(self):
        self.assertIn("some deep complaint",
                      ME.probe_failure("***** Error cause: some deep complaint"))

    def test_an_empty_log_admits_it(self):
        self.assertIn("whole output is in the log", ME.probe_failure(""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
