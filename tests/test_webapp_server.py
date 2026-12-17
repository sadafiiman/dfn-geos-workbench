#!/usr/bin/env python3
"""HTTP-boundary tests: the panel survives clients that hang up on it.

A browser reload, a closed tab or a local proxy/firewall that resets the
connection must not print a traceback — the panel treats a client abort as the
client's business (see ``Handler.handle_one_request``).  These tests cover that
guard plus a real request/response round trip on a loopback port.

Run from the workbench root:  python3 tests/test_webapp_server.py
"""
import contextlib
import io
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel.webapp import Handler, Panel, PanelServer  # noqa: E402


def _raiser(exc: Exception):
    def route():
        raise exc
    return route


def _bare_handler(route):
    """A Handler with no socket — enough to drive do_GET and watch _html."""
    handler = Handler.__new__(Handler)
    handler.close_connection = False
    handler._route_get = route
    calls: list[tuple] = []
    handler._html = lambda code, title, body, active="": calls.append(
        (code, title))
    return handler, calls


class DisconnectTests(unittest.TestCase):
    """A client that goes away is not a panel error."""

    def test_abort_is_swallowed_without_an_error_page(self):
        handler, calls = _bare_handler(
            _raiser(ConnectionAbortedError(10053, "aborted by the host")))
        handler.do_GET()                      # must not raise
        self.assertTrue(handler.close_connection)
        self.assertEqual(calls, [], "no error page for a dead client")

    def test_reset_and_broken_pipe_are_also_quiet(self):
        for exc in (ConnectionResetError(10054, "reset by peer"),
                    BrokenPipeError(32, "broken pipe")):
            with self.subTest(exc=type(exc).__name__):
                handler, calls = _bare_handler(_raiser(exc))
                handler.do_GET()
                self.assertEqual(calls, [])

    def test_a_real_error_still_gets_the_500_page(self):
        handler, calls = _bare_handler(_raiser(ValueError("bad deck")))
        handler.do_GET()
        self.assertEqual([code for code, _ in calls], [500])


class RoundTripTests(unittest.TestCase):
    """A real server on an ephemeral loopback port."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.panel = Panel(home=Path(self.tmp.name))
        self.srv = PanelServer(("127.0.0.1", 0), self.panel)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever,
                                       daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _get(self, path="/"):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}",
                                    timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")

    def test_dashboard_round_trip(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("Dashboard", body)

    def test_an_aborted_client_leaves_the_server_healthy_and_quiet(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            # SO_LINGER 0 makes close() send a TCP reset mid-response
            sock = socket.create_connection(("127.0.0.1", self.port),
                                            timeout=15)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                            struct.pack("ii", 1, 0))
            sock.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            sock.close()
            time.sleep(0.4)
            status, _ = self._get("/case/new")      # still serving
        self.assertEqual(status, 200)
        self.assertNotIn("Traceback", err.getvalue())


class UploadSubdirTests(unittest.TestCase):
    """'Upload input files' honours the sub-directory for every file."""

    def _handler(self, panel, body, ctype):
        handler = Handler.__new__(Handler)
        handler.server = type("S", (), {"panel": panel})()
        handler.headers = {"Content-Type": ctype}
        handler._body = lambda: body
        return handler

    def test_files_land_in_the_named_subdir(self):
        panel = Panel(Path(tempfile.mkdtemp(prefix="wb-up-")))
        cid = panel.db.create_case("u", "", {})
        b = "----b"
        def part(name, fn=None, data=b""):
            cd = f'name="{name}"' + (f'; filename="{fn}"' if fn else "")
            return (f"--{b}\r\nContent-Disposition: form-data; {cd}\r\n\r\n"
                    .encode() + data + b"\r\n")
        body = (part("subdir", data=b"synthetic")
                + part("files", "a.xml", b"<A/>")
                + part("files", "b.xml", b"<B/>")
                + part("files", "c.txt", b"C")
                + f"--{b}--\r\n".encode())
        redirects = []
        handler = self._handler(panel, body,
                                f"multipart/form-data; boundary={b}")
        handler._redirect = lambda p: redirects.append(p)
        handler.action_upload(cid)
        cdir = panel.case_dir(panel.db.get_case(cid))
        for name in ("a.xml", "b.xml", "c.txt"):        # all three files
            self.assertTrue((cdir / "synthetic" / name).is_file(), name)
            self.assertFalse((cdir / name).exists(), name)
        rels = {a["rel_path"] for a in panel.db.list_artifacts(cid)}
        self.assertIn("synthetic/a.xml", rels)
        self.assertEqual(redirects, [f"/case/{cid}"])

    def test_upload_without_subdir_lands_in_the_root(self):
        panel = Panel(Path(tempfile.mkdtemp(prefix="wb-up2-")))
        cid = panel.db.create_case("u", "", {})
        b = "----b"
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"subdir\""
                "\r\n\r\n\r\n".encode()
                + f"--{b}\r\nContent-Disposition: form-data; name=\"files\";"
                ' filename="x.xml"\r\n\r\n<x/>\r\n'.encode()
                + f"--{b}--\r\n".encode())
        handler = self._handler(panel, body,
                                f"multipart/form-data; boundary={b}")
        handler._redirect = lambda p: None
        handler.action_upload(cid)
        cdir = panel.case_dir(panel.db.get_case(cid))
        self.assertTrue((cdir / "x.xml").is_file())


class QuickProcessTests(unittest.TestCase):
    """The Quick-process upload: the constitutive choice reaches the case."""

    DECK = (b'<?xml version="1.0" ?>\n<Problem><Constitutive>'
            b'<ElasticIsotropic name="rock" defaultDensity="2700" '
            b'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
            b'</Constitutive></Problem>\n')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.panel = Panel(home=Path(tmp.name))
        self.submitted = []
        self.panel.runner.submit = (
            lambda *a, **k: self.submitted.append((a, k)) or 0)

    @staticmethod
    def _multipart(fields, files, boundary="----panelTEST"):
        out = []
        for key, value in fields.items():
            out.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                       f'name="{key}"\r\n\r\n{value}\r\n'.encode())
        for field, (filename, data) in files.items():
            out.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                       f'name="{field}"; filename="{filename}"\r\n'
                       "Content-Type: application/octet-stream\r\n\r\n"
                       .encode())
            out.append(data)
            out.append(b"\r\n")
        out.append(f"--{boundary}--\r\n".encode())
        return b"".join(out), f"multipart/form-data; boundary={boundary}"

    def _handler(self):
        handler = Handler.__new__(Handler)
        handler.server = type("S", (), {"panel": self.panel})()
        return handler

    def _post(self, fields, files):
        body, ctype = self._multipart(fields, files)
        handler = self._handler()
        handler.headers = {"Content-Type": ctype}
        handler._body = lambda: body
        redirects = []
        handler._redirect = lambda path: redirects.append(path)
        handler.action_quick()
        return redirects

    def _quick(self, **fields):
        fields.setdefault("name", "c")
        fields.setdefault("action", "geos")
        return self._post(fields, {"files": ("deck.xml", self.DECK)})

    def _get_quick(self):
        handler = self._handler()
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.page_quick()
        return pages[0]

    def test_quick_page_offers_the_three_backends(self):
        page = self._get_quick()
        self.assertIn('name="constitutive"', page)
        self.assertIn("Marmot", page)
        self.assertIn("MFront", page)

    def test_marmot_choice_is_stored_on_the_case(self):
        self._quick(constitutive="marmot", marmot_model="LinearElastic",
                    marmot_properties="")
        case = self.panel.db.list_cases()[0]
        self.assertEqual(case["params"]["constitutive"], "marmot")
        self.assertEqual(case["params"]["marmot_model"], "LinearElastic")
        self.assertTrue(self.submitted, "the GEOS stage is queued")

    def test_mfront_fields_are_stored(self):
        self._quick(constitutive="mfront", mfront_library="/opt/x/libHB.so",
                    mfront_behaviour="HB", mfront_properties="YoungModulus:1.0")
        params = self.panel.db.list_cases()[0]["params"]
        self.assertEqual(params["constitutive"], "mfront")
        self.assertEqual(params["mfront_behaviour"], "HB")
        self.assertEqual(params["mfront_properties"], "YoungModulus:1.0")

    def test_builtin_is_the_default(self):
        self._quick()
        self.assertEqual(
            self.panel.db.list_cases()[0]["params"]["constitutive"], "builtin")

    def test_marmot_without_a_mat_image_falls_back_to_builtin(self):
        self.panel.config.geos_mat_ready = lambda: False
        self._quick(constitutive="marmot")
        self.assertEqual(
            self.panel.db.list_cases()[0]["params"]["constitutive"], "builtin")

    def test_an_unknown_backend_is_ignored(self):
        self._quick(constitutive="not-a-backend")
        self.assertEqual(
            self.panel.db.list_cases()[0]["params"]["constitutive"], "builtin")

    def _case_page(self, params):
        cid = self.panel.db.create_case("m1", "", params)
        handler = self._handler()
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.page_case(cid)
        return pages[0]

    def test_case_page_shows_the_marmot_choice(self):
        page = self._case_page({"constitutive": "marmot",
                                "marmot_model": "LinearElastic"})
        self.assertIn("Constitutive model", page)
        self.assertIn("Marmot model", page)
        self.assertIn("__marmot.xml", page)

    def test_case_page_shows_the_mfront_choice(self):
        page = self._case_page({"constitutive": "mfront",
                                "mfront_behaviour": "HoekBrownC2",
                                "mfront_library": "/opt/materials/hb/libHoekBrownC2.so"})
        self.assertIn("HoekBrownC2", page)
        self.assertIn("libHoekBrownC2.so", page)
        self.assertIn("__mfront.xml", page)

    def test_case_page_says_builtin_by_default(self):
        page = self._case_page({})
        self.assertIn("Built-in GEOS models", page)


class PerRegionReviewTests(unittest.TestCase):
    """The case page reports which constitutive model each layer/zone uses."""

    LAYERED = ('<?xml version="1.0" ?>\n<Problem>\n'
               '  <Mesh><InternalMesh name="m" elementTypes="{ C3D8 }"\n'
               '    xCoords="{ 0, 1 }" yCoords="{ 0, 1 }"\n'
               '    zCoords="{ 0, 4, 8, 12 }" nx="{ 1 }" ny="{ 1 }" nz="{ 3 }"\n'
               '    cellBlockNames="{ cb0, cb1, cb2 }"/></Mesh>\n'
               '  <ElementRegions>\n'
               '    <CellElementRegion name="Layer1" cellBlocks="{ cb0 }" '
               'materialList="{ rock1 }"/>\n'
               '    <CellElementRegion name="Layer2" cellBlocks="{ cb1 }" '
               'materialList="{ rock2 }"/>\n'
               '    <CellElementRegion name="Layer3" cellBlocks="{ cb2 }" '
               'materialList="{ rock3 }"/>\n'
               '  </ElementRegions>\n'
               '  <Constitutive>\n'
               '    <MFront name="rock1" library="libIso.so" '
               'behaviour="IsotropicLinearElasticity" '
               'materialProperties="YoungModulus:5.0e9;PoissonRatio:0.25"/>\n'
               '    <ElasticIsotropic name="rock2" defaultDensity="2700" '
               'defaultYoungModulus="1.0e10" defaultPoissonRatio="0.2"/>\n'
               '    <Marmot name="rock3" model="LinearElastic" '
               'materialProperties="8.0e9;0.3"/>\n'
               '  </Constitutive>\n'
               '</Problem>\n')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.panel = Panel(home=Path(tmp.name))

    def _handler(self):
        handler = Handler.__new__(Handler)
        handler.server = type("S", (), {"panel": self.panel})()
        return handler

    def _case_page(self, deck_text, params):
        cid = self.panel.db.create_case("layered", "", params)
        case = self.panel.db.get_case(cid)
        cdir = self.panel.case_dir(case)
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "layered.xml").write_text(deck_text, encoding="utf-8")
        handler = self._handler()
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.page_case(cid)
        return pages[0]

    def test_review_card_lists_each_region_and_backend(self):
        page = self._case_page(self.LAYERED, {"deck": "layered.xml"})
        self.assertIn("Constitutive review", page)
        for region in ("Layer1", "Layer2", "Layer3"):
            self.assertIn(region, page)
        self.assertIn("mfront", page)
        self.assertIn("marmot", page)
        self.assertIn("OK for run", page)

    def test_no_deck_means_no_review_card(self):
        cid = self.panel.db.create_case("empty", "", {})
        handler = self._handler()
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.page_case(cid)
        self.assertNotIn("Constitutive review", pages[0])

    def test_assignment_form_lists_solids_and_backends(self):
        page = self._case_page(self.LAYERED, {"deck": "layered.xml"})
        self.assertIn("Assign constitutive model per region", page)
        for solid in ("rock1", "rock2", "rock3"):
            self.assertIn(f'name="backend__{solid}"', page)
        self.assertIn("Save assignments", page)

    def test_regions_post_persists_the_assignments(self):
        cid = self.panel.db.create_case("layered", "",
                                        {"deck": "layered.xml"})
        case = self.panel.db.get_case(cid)
        cdir = self.panel.case_dir(case)
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "layered.xml").write_text(self.LAYERED, encoding="utf-8")
        handler = self._handler()
        handler._form = lambda: {"backend__rock1": "marmot",
                                 "model__rock1": "LinearElastic",
                                 "properties__rock1": "9e9;0.3",
                                 "backend__rock2": "builtin"}
        redirects = []
        handler._redirect = lambda path: redirects.append(path)
        handler.action_case_regions(cid)
        self.assertEqual(redirects, [f"/case/{cid}"])
        regions = self.panel.db.get_case(cid)["params"]["regions"]
        self.assertEqual(regions["rock1"]["backend"], "marmot")
        self.assertEqual(regions["rock1"]["properties"], "9e9;0.3")
        self.assertEqual(regions["rock2"], {"backend": "builtin"})


class LayeredPageTests(unittest.TestCase):
    """The layered-model page: generate a deck and create a case."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.panel = Panel(home=Path(tmp.name))

    def _handler(self):
        handler = Handler.__new__(Handler)
        handler.server = type("S", (), {"panel": self.panel})()
        return handler

    def test_page_renders_the_form(self):
        handler = self._handler()
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.page_layers()
        self.assertIn("Layered model", pages[0])
        self.assertIn('name="layers"', pages[0])

    def test_post_creates_a_case_with_a_layered_deck(self):
        handler = self._handler()
        handler._form = lambda: {"name": "col", "layers": "4,4,4,4,4",
                                 "top": "0", "x": "2", "y": "2",
                                 "young": "1e10", "poisson": "0.25",
                                 "density": "2700"}
        redirects = []
        handler._redirect = lambda path: redirects.append(path)
        handler.action_layers()
        case = self.panel.db.list_cases()[0]
        self.assertEqual(case["name"], "col")
        self.assertEqual(redirects, [f"/case/{case['id']}"])
        deck = (self.panel.case_dir(case) / "layered.xml").read_text()
        self.assertEqual(deck.count("<CellElementRegion"), 5)

    def test_a_bad_layer_spec_reports_an_error(self):
        handler = self._handler()
        handler._form = lambda: {"name": "col", "layers": "4,0,4"}
        pages = []
        handler._html = lambda code, title, body, active="": pages.append(body)
        handler.action_layers()
        self.assertIn("Could not build the layers", pages[0])
        self.assertEqual(self.panel.db.list_cases(), [])


if __name__ == "__main__":
    unittest.main()
