#!/usr/bin/env python3
"""Route B in the panel: a case can run on the mesh the user uploaded.

Covers the three stages' wiring — stage 1 generates the DFN inside the mesh's
extent, stage 2 builds the EDFM deck on the mesh (and stages the file next to
the deck), stage 3 runs that deck — plus the case-page form that sets it.

Run from the workbench root:  python3 tests/test_webapp_matrix.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel.config import Config  # noqa: E402
from panel.jobs import stage_convert, stage_dfn_mesh  # noqa: E402
from panel.webapp import (Panel, PanelServer, matrix_mesh_card)  # noqa: E402
from panel.ingest import (GENERATED_BOX, matrix_box_of,  # noqa: E402
                          write_matrix_box)

PARAMS_TXT = "24\n0.3\n0\n0\n6.0\n6.0\n6.0\n"
POLY = """        4        2          0          0          0
1  -1.0 -1.0 0.0
2   1.0 -1.0 0.0
3   1.0  1.0 0.0
4  -1.0  1.0 0.0
1  1 tri 1 2 3
2  1 tri 2 4 3
"""
BOX = [100.0, 200.0, 100.0, 200.0, -50.0, -20.0]

UCD_TET = """4 1 0 0 0
1 100.0 100.0 -50.0
2 200.0 100.0 -50.0
3 100.0 200.0 -50.0
4 100.0 100.0 -20.0
1 1 tet 1 2 3 4
"""


def make_case_dir(root: Path, name: str = "c1") -> Path:
    """A case directory holding dfnWorks outputs + an uploaded mesh."""
    case_dir = root / "cases" / name
    out = case_dir / "output"
    (out / "polys").mkdir(parents=True)
    (out / "params.txt").write_text(PARAMS_TXT)
    (out / "full_mesh.inp").write_text("  4  2  0  0  0\n")
    (out / "polys" / "poly_1.inp").write_text(POLY)
    (case_dir / "pit.vtu").write_bytes(b"<VTKFile/>")   # the uploaded mesh
    return case_dir


class StageConvertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.case_dir = make_case_dir(self.root)
        self.config = Config(home=self.root / "home")

    def tearDown(self):
        self.tmp.cleanup()

    def _commands(self, params: dict):
        case = {"name": "c1", "params": params}
        commands, _env, _dir, _docker = stage_convert(self.config, case,
                                                      self.case_dir)
        return commands

    def _edfm(self, params: dict):
        cmds = self._commands(params)
        return [c for c in cmds if "poly_to_geos_edfm" in " ".join(c)][0]

    def test_choosing_the_generated_box_is_unchanged(self):
        edfm = self._edfm({"matrix_mesh": GENERATED_BOX})
        self.assertNotIn("--matrix-mesh", edfm)
        self.assertNotIn("--matrix-bounds", edfm)

    def test_a_single_uploaded_mesh_is_used_automatically(self):
        # the user's complaint: a run kept coming back as a cube although a mesh
        # was uploaded.  One uploaded mesh is unambiguous -> use it.
        self.case_dir.joinpath("out.vtu").unlink(missing_ok=True)
        edfm = self._edfm({"matrix_box": BOX})
        self.assertIn("--matrix-mesh", edfm)
        self.assertIn("--matrix-bounds", edfm)
        self.assertEqual(Path(edfm[edfm.index("--matrix-mesh") + 1]).name,
                         "pit.vtu")

    def test_no_uploaded_mesh_keeps_the_box_path(self):
        self.case_dir.joinpath("pit.vtu").unlink()
        edfm = self._edfm({})
        self.assertNotIn("--matrix-mesh", edfm)

    def test_an_uploaded_inp_matrix_mesh_is_converted_to_vtu(self):
        # GEOS cannot read LaGriT .inp, but the pipeline must run on it, not
        # fall back to the generated box (a cube): translate it next to the deck.
        self.case_dir.joinpath("pit.vtu").unlink()
        (self.case_dir / "pit.inp").write_text(UCD_TET)
        edfm = self._edfm({"matrix_box": BOX})        # single upload -> auto
        self.assertIn("--matrix-mesh", edfm)
        staged = Path(edfm[edfm.index("--matrix-mesh") + 1])
        self.assertEqual(staged.name, "pit.vtu")
        self.assertTrue(staged.is_file())
        self.assertIn('<VTKFile type="UnstructuredGrid"',
                      staged.read_text())

    def test_the_mesh_and_its_box_reach_the_deck_builder(self):
        cmds = self._commands({"matrix_mesh": "pit.vtu", "matrix_box": BOX})
        edfm = [c for c in cmds if "poly_to_geos_edfm" in " ".join(c)][0]
        self.assertIn("--matrix-mesh", edfm)
        staged = Path(edfm[edfm.index("--matrix-mesh") + 1])
        self.assertEqual(staged.name, "pit.vtu")
        self.assertTrue(staged.is_file())
        self.assertEqual(staged.parent.name, "geos_case_edfm")
        bounds = [float(v) for v in edfm[edfm.index("--matrix-bounds") + 1:]]
        self.assertEqual(bounds, BOX)

    def test_a_measured_extent_cached_beside_the_case_is_used(self):
        # what the runner does on the first stage: measure once, cache the box,
        # so the next stages never have to ask (this is the error the user hit:
        # every sample with an uploaded mesh demanded a matrix_box)
        write_matrix_box(self.case_dir, BOX)
        self.assertEqual(matrix_box_of({}, self.case_dir), BOX)
        edfm = self._edfm({"matrix_mesh": "pit.vtu"})
        bounds = [float(v) for v in edfm[edfm.index("--matrix-bounds") + 1:]]
        self.assertEqual(bounds, BOX)

    def test_the_case_value_wins_over_the_cache(self):
        write_matrix_box(self.case_dir, BOX)
        self.assertEqual(matrix_box_of({"matrix_box": [1, 2, 3, 4, 5, 6]},
                                       self.case_dir), [1, 2, 3, 4, 5, 6])

    def test_a_mesh_without_its_box_is_a_clear_error(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._commands({"matrix_mesh": "pit.vtu"})
        self.assertIn("matrix_box", str(ctx.exception))
        self.assertIn("Read the extent", str(ctx.exception))

    def test_a_mesh_that_is_not_in_the_case_is_a_clear_error(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._commands({"matrix_mesh": "gone.vtu", "matrix_box": BOX})
        self.assertIn("gone.vtu", str(ctx.exception))


class StageDfnMeshTests(unittest.TestCase):
    """Stage 1 must put the DFN inside the uploaded mesh's extent."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.case_dir = make_case_dir(self.root)
        self.config = Config(home=self.root / "home")

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_domain_comes_from_the_mesh_box(self):
        case = {"name": "c1", "params": {"matrix_mesh": "pit.vtu",
                                         "matrix_box": BOX}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        # span x = 100, y = 100, z = 30 from BOX
        self.assertIn('"value"] = [100.0, 100.0, 30.0]', driver)

    def test_an_automatically_chosen_mesh_also_skips_meshing(self):
        # the same design gap the e2e run found: with auto-use, stage 1 must be
        # DFN-only too, or it grinds through LaGriT on a model-sized domain
        case = {"name": "c1", "params": {"matrix_box": BOX}}   # one upload: pit.vtu
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn("DFN.create_network()", driver)
        self.assertNotIn("mesh_network", driver)
        self.assertIn('"value"] = [100.0, 100.0, 30.0]', driver)

    def test_route_b_generates_only_the_network(self):
        # meshing a model-sized domain with LaGriT would be pointless and
        # enormous: the matrix is the uploaded mesh, so only polys/ is needed
        case = {"name": "c1", "params": {"matrix_mesh": "pit.vtu",
                                         "matrix_box": BOX}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn("DFN.create_network()", driver)
        self.assertNotIn("mesh_network", driver)
        self.assertNotIn("lagrit2pflotran", driver)

    def test_without_a_mesh_the_case_domain_is_used_and_meshed(self):
        self.case_dir.joinpath("pit.vtu").unlink()
        case = {"name": "c1", "params": {"domain": [7.0, 8.0, 9.0]}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn('"value"] = [7.0, 8.0, 9.0]', driver)
        self.assertIn("mesh_network", driver)          # the box path meshes

    def test_pinning_the_generated_box_uses_the_case_domain(self):
        case = {"name": "c1", "params": {"matrix_mesh": GENERATED_BOX,
                                         "domain": [7.0, 8.0, 9.0]}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn('"value"] = [7.0, 8.0, 9.0]', driver)
        self.assertIn("mesh_network", driver)

    def test_a_quick_mesh_only_upload_gets_extent_scaled_defaults(self):
        # a bare mesh upload has no DFN parameters: the 6 m-box defaults (2 m
        # fractures) would be invisible in a 100x100x30 m mesh and dfnGen would
        # stop with "no intersecting fractures".  Scale them and keep isolated
        # fractures so route B always produces a network.
        case = {"name": "c1", "params": {"matrix_box": BOX}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn("constant=10.0", driver)         # 2 m * (30 m / 6 m)
        self.assertIn("keepIsolatedFractures']['value'] = 1", driver)

    def test_explicit_network_settings_are_not_rescaled(self):
        case = {"name": "c1", "params": {
            "matrix_box": BOX, "keep_isolated_fractures": False,
            "families": [{"shape": "rect", "distribution": "constant",
                          "constant": 3.0, "probability": 1.0}]}}
        cmd, _env, _dir, _docker = stage_dfn_mesh(self.config, case,
                                                  self.case_dir)
        driver = Path(cmd[-1]).read_text()
        self.assertIn("constant=3.0", driver)
        self.assertIn("keepIsolatedFractures']['value'] = 0", driver)

    def test_a_chosen_mesh_without_its_extent_is_refused_early(self):
        # otherwise dfnGen spins forever placing model-sized fractures in the
        # case's own small domain (the run that took 300 s and never finished)
        from panel.jobs import StageBlocked
        case = {"name": "c1", "params": {"matrix_mesh": "pit.vtu"}}
        with self.assertRaises(StageBlocked) as ctx:
            stage_dfn_mesh(self.config, case, self.case_dir)
        self.assertIn("Read the extent", str(ctx.exception))


class AutoMeasureTests(unittest.TestCase):
    """No stage should ever fail because the extent was not measured."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.panel = Panel(home=self.root)
        self.cid = self.panel.db.create_case("auto", "", {})
        self.case_dir = self.root / "cases" / "auto"
        self.case_dir.mkdir(parents=True)
        (self.case_dir / "cave.vtu").write_bytes(b"<VTKFile/>")
        self.case_dir.joinpath("logs").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_runner_measures_the_extent_before_the_stage(self):
        case = self.panel.db.get_case(self.cid)
        log = self.case_dir / "logs" / "job_1.log"
        measured = {}

        def fake_measure(case_dir, mesh_rel, stream=None):
            measured["mesh"] = mesh_rel
            return [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        self.panel.runner.measure_matrix_extent = fake_measure
        self.panel.runner._ensure_matrix_extent(case, self.case_dir, log)
        self.assertEqual(measured["mesh"], "cave.vtu")
        self.assertEqual(matrix_box_of({}, self.case_dir),
                         [1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        self.assertIn("mesh extent measured", log.read_text())

    def test_nothing_is_measured_when_the_extent_is_known(self):
        self.panel.db.update_case(self.cid, params={"matrix_box": [1, 2, 3, 4, 5, 6]})
        called = []
        self.panel.runner.measure_matrix_extent = lambda *a, **k: called.append(1)
        self.panel.runner._ensure_matrix_extent(self.panel.db.get_case(self.cid),
                                                self.case_dir,
                                                self.case_dir / "logs" / "job_2.log")
        self.assertEqual(called, [])

    def test_a_failed_measurement_is_logged_not_crashed(self):
        case = self.panel.db.get_case(self.cid)
        log = self.case_dir / "logs" / "job_3.log"
        self.panel.runner.measure_matrix_extent = lambda *a, **k: None
        self.panel.runner._ensure_matrix_extent(case, self.case_dir, log)
        self.assertFalse((self.case_dir / "matrix_box.json").exists())


class MatrixCardTests(unittest.TestCase):
    def test_the_card_lists_the_upload_and_asks_for_the_box(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp)
            (case_dir / "pit.vtu").write_bytes(b"x")
            (case_dir / "output").mkdir()
            (case_dir / "output" / "full_mesh.inp").write_bytes(b"x")
            html = matrix_mesh_card(7, {"matrix_mesh": "pit.vtu",
                                        "matrix_box": BOX}, case_dir)
            self.assertIn('action="/case/7/matrix"', html)
            self.assertIn('<option value="pit.vtu" selected>', html)
            self.assertIn('name="zmax" value="-20.0"', html)
            self.assertNotIn("full_mesh.inp", html)     # a stage output
            self.assertNotIn("⚠", html)                 # box is complete

    def test_geos_result_vtms_are_not_mistaken_for_uploaded_meshes(self):
        # a run-geos-only sample writes vtkOutput/000001.vtm + vtkOutput.pvd;
        # those must not trigger "a mesh is uploaded here but not used"
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp)
            (case_dir / "pit.vtu").write_bytes(b"x")
            out = case_dir / "vtkOutput"
            out.mkdir()
            (out / "000001.vtm").write_text("<VTKFile/>")
            (out / "000002.vtm").write_text("<VTKFile/>")
            (case_dir / "vtkOutput.pvd").write_text("<VTKFile/>")
            (case_dir / "mesh_probe").mkdir()
            (case_dir / "mesh_probe" / "000000.vtm").write_text("<VTKFile/>")
            html = matrix_mesh_card(7, {}, case_dir)
            self.assertIn('<option value="pit.vtu"', html)
            self.assertNotIn("vtkOutput", html)
            self.assertNotIn("mesh_probe", html)

    def test_no_form_is_nested_inside_another(self):
        # nested <form>s are invalid HTML: the browser drops the outer one and
        # "Save" stops submitting the mesh and its extent
        from html.parser import HTMLParser

        class Nested(HTMLParser):
            depth = 0
            worst = 0

            def handle_starttag(self, tag, attrs):
                if tag == "form":
                    self.depth += 1
                    self.worst = max(self.worst, self.depth)

            def handle_endtag(self, tag):
                if tag == "form":
                    self.depth -= 1

        for params in ({}, {"matrix_mesh": "pit.vtu"},
                       {"matrix_mesh": "pit.vtu",
                        "matrix_box": [1, 2, 3, 4, 5, 6]},
                       {"matrix_mesh": GENERATED_BOX}):
            with self.subTest(params=params):
                with tempfile.TemporaryDirectory() as tmp:
                    case_dir = Path(tmp)
                    (case_dir / "pit.vtu").write_bytes(b"x")
                    html = matrix_mesh_card(7, params, case_dir)
                    p = Nested()
                    p.feed(html)
                    self.assertEqual(p.depth, 0, "unbalanced forms")
                    self.assertEqual(p.worst, 1, "a form is nested inside another")

    def test_a_mesh_with_an_incomplete_box_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp)
            (case_dir / "pit.vtu").write_bytes(b"x")
            html = matrix_mesh_card(7, {"matrix_mesh": "pit.vtu"}, case_dir)
            self.assertIn("⚠", html)


class MatrixRouteTests(unittest.TestCase):
    """The form's POST stores (or clears) the setting."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.panel = Panel(home=self.home)
        self.cid = self.panel.db.create_case("m1", "", {})
        case_dir = self.home / "cases" / "m1"
        case_dir.mkdir(parents=True)
        (case_dir / "pit.vtu").write_bytes(b"<VTKFile/>")
        self.srv = PanelServer(("127.0.0.1", 0), self.panel)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _post(self, fields: dict):
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/case/{self.cid}/matrix", data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode()

    def test_saving_a_mesh_and_box(self):
        self._post({"matrix_mesh": "pit.vtu", "xmin": "100", "xmax": "200",
                    "ymin": "100", "ymax": "200", "zmin": "-50", "zmax": "-20"})
        params = self.panel.db.get_case(self.cid)["params"]
        self.assertEqual(params["matrix_mesh"], "pit.vtu")
        self.assertEqual(params["matrix_box"], BOX)

    def test_an_incomplete_box_is_not_stored(self):
        self._post({"matrix_mesh": "pit.vtu", "xmin": "100"})
        params = self.panel.db.get_case(self.cid)["params"]
        self.assertEqual(params["matrix_mesh"], "pit.vtu")
        self.assertNotIn("matrix_box", params)

    def test_choosing_the_generated_box_clears_the_setting(self):
        self.panel.db.update_case(self.cid, params={"matrix_mesh": "pit.vtu",
                                                    "matrix_box": BOX})
        self._post({"matrix_mesh": ""})
        params = self.panel.db.get_case(self.cid)["params"]
        self.assertNotIn("matrix_mesh", params)
        self.assertNotIn("matrix_box", params)

    def test_the_case_page_shows_the_card(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/case/{self.cid}",
                                    timeout=20) as resp:
            body = resp.read().decode()
        self.assertIn("Matrix mesh", body)
        self.assertIn("pit.vtu", body)
        self.assertIn("Read the extent", body)          # one-click measurement


if __name__ == "__main__":
    unittest.main(verbosity=2)
