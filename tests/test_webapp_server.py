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


if __name__ == "__main__":
    unittest.main()
