#!/usr/bin/env python3
"""Panel-level tests for the AI assistant page (routing + streaming + files).

The OpenRouter client is monkeypatched, so nothing here touches the network:
the fake stream emits a couple of deltas and a named code block, which lets the
tests prove the whole path end to end — SSE framing, persistence, the artifact
saved into the conversation sandbox and its download route.

Run from the workbench root:  python3 tests/test_webapp_chat.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import chat  # noqa: E402
from panel.webapp import Panel, PanelServer  # noqa: E402


def _fake_stream(text_chunks=("Hel", "lo", "\n\n```mfront filename=H.mfront\n"
                                          "@Behaviour H;\n```")):
    """A drop-in for ``OpenRouter.stream`` that plays a fixed answer."""
    def stream(self, model, messages, cancel=None):
        yield {"type": "delta", "text": ""}          # a no-op first chunk
        for chunk in text_chunks:
            yield {"type": "delta", "text": chunk}
        yield {"type": "usage", "usage": {"prompt_tokens": 7,
                                          "completion_tokens": 5,
                                          "cost": 0.000123}}
        yield {"type": "done", "model": model}
    return stream


def _multipart(fields: dict, files: list[tuple[str, str, bytes]] | None = None):
    boundary = "----wbtest"
    parts = []
    for name, value in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{name}"\r\n\r\n{value}\r\n'.encode())
    for name, filename, data in (files or []):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{name}"; filename="{filename}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n".encode()
                     + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class ServerCase(unittest.TestCase):
    """A real panel on a loopback port, with a throwaway home."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.panel = Panel(home=self.home)
        self.srv = PanelServer(("127.0.0.1", 0), self.panel)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever,
                                       daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def get(self, path: str, raw: bool = False):
        with urllib.request.urlopen(self.url(path), timeout=20) as resp:
            body = resp.read()
            return resp.status, body if raw else body.decode("utf-8", "replace")

    def post(self, path: str, fields: dict | None = None,
             files: list | None = None, raw: bool = False):
        if files is None:
            data = urllib.parse.urlencode(fields or {}).encode()
            ctype = "application/x-www-form-urlencoded"
        else:
            data, ctype = _multipart(fields or {}, files)
        req = urllib.request.Request(self.url(path), data=data,
                                     headers={"Content-Type": ctype})
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            return resp.status, body if raw else body.decode("utf-8", "replace")

    def new_chat(self) -> int:
        self.post("/chat/new", {})
        return int(self.panel.db.list_chats(limit=1)[0]["id"])


class PageTests(ServerCase):
    def test_chat_root_creates_a_session_and_redirects(self):
        status, body = self.get("/chat")
        self.assertEqual(status, 200)
        self.assertIn("Ask the workbench", body)       # the intro, empty chat
        self.assertEqual(len(self.panel.db.list_chats()), 1)

    def test_chat_root_reuses_the_latest_session(self):
        self.new_chat()
        self.get("/chat")
        self.assertEqual(len(self.panel.db.list_chats()), 1)

    def test_open_session_renders_transcript_and_composer(self):
        cid = self.new_chat()
        self.panel.db.add_message(cid, "user", "hello **you**")
        status, body = self.get(f"/chat/{cid}")
        self.assertEqual(status, 200)
        self.assertIn("hello <strong>you</strong>", body)
        self.assertIn('id="chat-form"', body)
        self.assertIn("/chat/%d/send" % cid, body)

    def test_missing_session_redirects_home(self):
        status, body = self.get("/chat/9999")
        self.assertEqual(status, 200)                  # followed the redirect
        self.assertIn("Ask the workbench", body)

    def test_agents_page_lists_the_two_builtins(self):
        status, body = self.get("/agents")
        self.assertEqual(status, 200)
        self.assertIn("Workbench Engineer", body)
        self.assertIn("General assistant", body)
        self.assertIn("no way to write into this project", body)

    def test_files_page_lists_and_downloads_an_upload(self):
        cid = self.new_chat()
        saved = chat.save_upload(self.home, cid, "deck.xml", b"<Problem/>")
        self.panel.db.add_chat_file(cid, "user", saved["name"],
                                    saved["rel_path"], saved["size"])
        status, body = self.get(f"/chat/{cid}/files")
        self.assertEqual(status, 200)
        self.assertIn("deck.xml", body)
        status, raw = self.get(f"/chat/{cid}/file?path=uploads/deck.xml",
                               raw=True)
        self.assertEqual(raw, b"<Problem/>")

    def test_download_refuses_a_path_outside_the_sandbox(self):
        cid = self.new_chat()
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get(f"/chat/{cid}/file?path=../../config.json")
        self.assertEqual(ctx.exception.code, 404)

    def test_static_assets_are_served(self):
        for path, needle in (("/static/chat.css", ".mp-list"),
                             ("/static/chat.js", "/api/chat/credits")):
            status, body = self.get(path)
            self.assertEqual(status, 200, path)
            self.assertIn(needle, body)

    def test_chat_page_renders_the_searchable_model_picker(self):
        self.panel.config["openrouter_api_key"] = "sk-test"
        self.panel.config["openrouter_default_model"] = "z-ai/glm-4.6"
        cid = self.new_chat()
        _, body = self.get(f"/chat/{cid}")
        self.assertIn("data-model-picker", body)
        self.assertIn('id="model-select"', body)
        self.assertIn('value="z-ai/glm-4.6"', body)
        self.assertIn("glm", body)                     # search hint
        _, js = self.get("/static/chat.js")
        self.assertIn("filterCatalog", js)             # the live filter ships
        self.assertIn('q === "free"', js)               # ...and the free token

    def test_settings_picker_posts_the_default_model_field(self):
        self.panel.config["openrouter_default_model"] = "z-ai/glm-4.6"
        _, body = self.get("/settings")
        self.assertIn('name="openrouter_default_model"', body)
        self.assertIn('id="default-model"', body)
        self.assertIn('value="z-ai/glm-4.6"', body)

    def test_api_without_a_key_is_honest(self):
        status, body = self.get("/api/chat/models")
        data = json.loads(body)
        self.assertFalse(data["key_set"])
        self.assertEqual(data["models"], [])
        status, body = self.get("/api/chat/credits")
        self.assertEqual(json.loads(body), {"key_set": False})

    def test_page_render_never_calls_openrouter(self):
        # with a key set but a cold model cache, rendering must not touch the
        # network: the server shows the configured model and JS upgrades it.
        self.panel.config["openrouter_api_key"] = "sk-test"
        self.panel.config["openrouter_default_model"] = "acme/offline"
        chat._models_cache.clear()

        def boom(*_args, **_kw):
            raise AssertionError("the page render must not fetch models")
        cid = self.new_chat()
        with mock.patch.object(chat.OpenRouter, "_get_json", boom):
            status, body = self.get(f"/chat/{cid}")
        self.assertEqual(status, 200)
        self.assertIn("acme/offline", body)

    def test_models_api_returns_the_catalog_when_the_key_works(self):
        self.panel.config["openrouter_api_key"] = "sk-test"
        chat._models_cache.clear()
        payload = {"data": [{"id": "acme/free", "name": "Free",
                             "context_length": 1000,
                             "pricing": {"prompt": "0", "completion": "0"}}]}
        with mock.patch.object(chat.OpenRouter, "_get_json",
                               return_value=payload):
            status, body = self.get("/api/chat/models")
        data = json.loads(body)
        self.assertTrue(data["key_set"])
        self.assertEqual([m["id"] for m in data["models"]], ["acme/free"])
        self.assertTrue(data["models"][0]["free"])
        # the picker searches ids *and* names, so both must reach the client
        self.assertEqual(data["models"][0]["name"], "Free")
        self.assertEqual(data["count"], 1)
        chat._models_cache.clear()

    def test_models_api_filters_live_with_q(self):
        self.panel.config["openrouter_api_key"] = "sk-test"
        catalog = [
            {"id": "z-ai/glm-4.6", "name": "Z.AI: GLM 4.6", "free": False,
             "context_length": 200000, "input_per_million": 0.4,
             "output_per_million": 1.8},
            {"id": "z-ai/glm-4.5-air:free", "name": "Z.AI: GLM 4.5 Air (free)",
             "free": True, "context_length": 128000,
             "input_per_million": 0.0, "output_per_million": 0.0},
            {"id": "anthropic/claude-sonnet-4.5", "name": "Anthropic: Sonnet",
             "free": False, "context_length": 200000,
             "input_per_million": 3.0, "output_per_million": 15.0},
        ]
        chat._models_cache[chat.OPENROUTER_BASE] = (time.monotonic(), catalog)
        status, body = self.get("/api/chat/models?q=glm")
        data = json.loads(body)
        self.assertEqual([m["id"] for m in data["models"]],
                         ["z-ai/glm-4.6", "z-ai/glm-4.5-air:free"])
        self.assertEqual((data["matched"], data["count"]), (2, 3))
        self.assertEqual(data["query"], "glm")
        status, body = self.get("/api/chat/models?q=free")
        self.assertEqual([m["id"] for m in json.loads(body)["models"]],
                         ["z-ai/glm-4.5-air:free"])
        status, body = self.get("/api/chat/models?q=nothing-matches-this")
        self.assertEqual(json.loads(body)["models"], [])
        chat._models_cache.clear()


class SettingsTests(ServerCase):
    def test_ai_form_stores_the_key_and_default_model(self):
        self.post("/settings", {"form": "ai",
                                "openrouter_api_key": "sk-or-v1-secret",
                                "openrouter_default_model": "acme/model"})
        self.assertEqual(self.panel.config["openrouter_api_key"],
                         "sk-or-v1-secret")
        self.assertEqual(self.panel.config["openrouter_default_model"],
                         "acme/model")

    def test_blank_key_keeps_the_stored_one_and_clear_removes_it(self):
        self.panel.config["openrouter_api_key"] = "sk-or-v1-secret"
        self.post("/settings", {"form": "ai", "openrouter_api_key": "",
                                "openrouter_default_model": "m"})
        self.assertEqual(self.panel.config["openrouter_api_key"],
                         "sk-or-v1-secret")
        self.post("/settings", {"form": "ai", "clear_key": "on"})
        self.assertEqual(self.panel.config["openrouter_api_key"], "")

    def test_main_form_does_not_touch_the_key(self):
        self.panel.config["openrouter_api_key"] = "sk-or-v1-secret"
        self.post("/settings", {"form": "main", "dfnworks_path": "/tmp/dw"})
        self.assertEqual(self.panel.config["dfnworks_path"], "/tmp/dw")
        self.assertEqual(self.panel.config["openrouter_api_key"],
                         "sk-or-v1-secret")

    def test_settings_page_shows_the_ai_card(self):
        self.panel.config["openrouter_api_key"] = "sk-or-v1-secret"
        status, body = self.get("/settings")
        self.assertIn("AI assistant (OpenRouter)", body)
        self.assertIn("a key is stored", body)         # never echoed back
        self.assertNotIn("sk-or-v1-secret", body)


class AgentTests(ServerCase):
    def test_create_edit_and_delete_a_custom_agent(self):
        self.post("/agents/new", {"name": "My agent",
                                  "instructions": "be terse",
                                  "readonly": "on"})
        rows = self.panel.db.list_agents()
        self.assertEqual(len(rows), 1)
        aid = rows[0]["id"]
        self.post(f"/agents/{aid}/edit", {"name": "Renamed",
                                          "instructions": "shorter"})
        row = self.panel.db.get_agent(aid)
        self.assertEqual(row["name"], "Renamed")
        self.assertEqual(row["readonly"], 0)           # unchecked box
        self.post(f"/agents/{aid}/delete", {})
        self.assertEqual(self.panel.db.list_agents(), [])

    def test_a_custom_agent_becomes_a_chat_mode(self):
        self.post("/agents/new", {"name": "Reviewer", "instructions": "review"})
        aid = self.panel.db.list_agents()[0]["id"]
        self.post("/chat/new", {"agent": f"custom:{aid}", "model": "m"})
        cid = int(self.panel.db.list_chats(limit=1)[0]["id"])
        status, body = self.get(f"/chat/{cid}")
        self.assertIn("Reviewer", body)


class StreamTests(ServerCase):
    """The full send path, with a fake OpenRouter answer."""

    def setUp(self):
        super().setUp()
        self.panel.config["openrouter_api_key"] = "sk-test"
        self.cid = self.new_chat()

    def _send(self, message="build me a Hoek-Brown behaviour",
              files=None, extra=None):
        fields = {"message": message, "agent": "engineer", "model": "acme/m"}
        fields.update(extra or {})
        return self.post(f"/chat/{self.cid}/send", fields, files=files,
                         raw=True)[1].decode("utf-8", "replace")

    def _events(self, text):
        out = []
        for block in text.split("\n\n"):
            event, data = None, ""
            for line in block.splitlines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data += line[5:].strip()
            if event and data:
                out.append((event, json.loads(data)))
        return out

    def test_stream_frames_meta_deltas_and_done(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            events = self._events(self._send())
        kinds = [e for e, _ in events]
        self.assertEqual(kinds[0], "meta")
        self.assertEqual(kinds[-1], "done")
        self.assertIn("delta", kinds)
        text = "".join(d["text"] for e, d in events if e == "delta")
        self.assertIn("Hello", text)
        self.assertIn("@Behaviour H;", text)

    def test_answer_is_persisted_with_usage_and_model(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            self._send()
        msgs = self.panel.db.list_messages(self.cid)
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant"])
        self.assertIn("Hello", msgs[1]["content"])
        self.assertEqual(msgs[1]["usage"]["completion_tokens"], 5)
        self.assertEqual(msgs[1]["model"], "acme/m")

    def test_the_first_message_titles_the_chat(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            self._send("how do I compile a behaviour?")
        self.assertEqual(self.panel.db.get_chat(self.cid)["title"],
                         "how do I compile a behaviour?")

    def test_a_named_code_block_becomes_a_downloadable_artifact(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            self._send()
        arts = self.panel.db.list_messages(self.cid)[1]["artifacts"]
        self.assertEqual([a["name"] for a in arts], ["H.mfront"])
        self.assertTrue((chat.chat_dir(self.home, self.cid)
                         / arts[0]["rel_path"]).is_file())
        status, raw = self.get(
            f"/chat/{self.cid}/file?path=agent/H.mfront", raw=True)
        self.assertEqual(raw, b"@Behaviour H;")
        _, body = self.get(f"/chat/{self.cid}")
        self.assertIn("download", body)                # the chip is rendered

    def test_an_uploaded_file_is_stored_and_attached(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            self._send("look at this deck",
                       files=[("files", "deck.xml", b"<Problem/>")])
        msgs = self.panel.db.list_messages(self.cid)
        self.assertEqual([a["name"] for a in msgs[0]["attachments"]],
                         ["deck.xml"])
        self.assertTrue((chat.chat_dir(self.home, self.cid)
                         / "uploads" / "deck.xml").is_file())
        roles = {row["name"]: row["role"]
                 for row in self.panel.db.list_chat_files(self.cid)}
        self.assertEqual(roles["deck.xml"], "user")
        self.assertEqual(roles["H.mfront"], "agent")

    def test_the_model_receives_the_attachment_and_the_brief(self):
        seen = {}

        def spy(self, model, messages, cancel=None):
            seen["messages"] = messages
            yield {"type": "done", "model": model}

        with mock.patch.object(chat.OpenRouter, "stream", spy):
            self._send("study this", files=[("files", "deck.xml",
                                             b"<Problem>P</Problem>")])
        system = [m for m in seen["messages"] if m["role"] == "system"][0]
        self.assertIn("never", system["content"].lower())     # the hard rule
        self.assertIn("Hoek", system["content"])              # briefing/docs
        last = seen["messages"][-1]
        self.assertIn("<Problem>P</Problem>", last["content"])

    def test_no_key_persists_a_pointer_to_settings(self):
        self.panel.config["openrouter_api_key"] = ""
        events = self._events(self._send())
        self.assertEqual([e for e, _ in events][-1], "done")
        content = self.panel.db.list_messages(self.cid)[-1]["content"]
        self.assertIn("Settings", content)

    def test_an_openrouter_error_is_visible_in_the_transcript(self):
        def broken(self, model, messages, cancel=None):
            yield {"type": "delta", "text": "partial"}
            yield {"type": "error", "message": "insufficient credits"}
        with mock.patch.object(chat.OpenRouter, "stream", broken):
            events = self._events(self._send())
        # the partial answer and the reason are both kept: the answer still
        # ends cleanly (done carries the rendered message, error note inside).
        self.assertEqual([e for e, _ in events][-1], "done")
        html = [d.get("html") for e, d in events if e == "done"][0]
        self.assertIn("insufficient credits", html)
        content = self.panel.db.list_messages(self.cid)[-1]["content"]
        self.assertIn("partial", content)
        self.assertIn("insufficient credits", content)

    def test_a_failure_before_the_first_token_is_an_error_event(self):
        def broken(self, model, messages, cancel=None):
            yield {"type": "error", "message": "bad key"}
        with mock.patch.object(chat.OpenRouter, "stream", broken):
            events = self._events(self._send())
        self.assertIn("error", [e for e, _ in events])
        self.assertIn("bad key",
                      self.panel.db.list_messages(self.cid)[-1]["content"])

    def test_the_nostream_path_answers_and_redirects(self):
        with mock.patch.object(chat.OpenRouter, "stream", _fake_stream()):
            self.post(f"/chat/{self.cid}/send",
                      {"message": "hi", "agent": "engineer",
                       "model": "acme/m", "nostream": "1"})
        self.assertIn("Hello", self.panel.db.list_messages(self.cid)[-1]
                      ["content"])

    def test_stop_sets_the_cancellation_flag(self):
        flag = threading.Event()
        self.panel.chat_streams[self.cid] = flag
        status, body = self.post(f"/chat/{self.cid}/stop", {})
        self.assertTrue(flag.is_set())
        self.assertTrue(json.loads(body)["stopped"])

    def test_a_disappearing_client_does_not_break_the_stream(self):
        # emulate the browser aborting: the write raises, the stream stops.
        cid = self.cid
        handler = self._bare(lambda: None)
        handler.send_response = lambda code: None     # no requestline needed
        handler.send_header = lambda key, value: None
        handler.end_headers = lambda: None

        def explode(_payload):
            raise BrokenPipeError(32, "client gone")
        handler.wfile = type("W", (), {"write": staticmethod(explode),
                                       "flush": lambda self: None})()
        events = [("meta", {"assistant_id": 1}), ("delta", {"text": "abc"}),
                  ("done", {"html": "<div/>"})]
        handler._stream_events(iter(events), cid)      # must not raise
        self.assertTrue(handler.close_connection)

    def test_stop_persists_the_partial_answer_as_stopped(self):
        def stoppable(self, model, messages, cancel=None):
            yield {"type": "delta", "text": "half an answer"}
            raise chat.Cancelled()
        with mock.patch.object(chat.OpenRouter, "stream", stoppable):
            self._send()
        content = self.panel.db.list_messages(self.cid)[-1]["content"]
        self.assertIn("half an answer", content)
        self.assertIn("(stopped)", content)

    # ------------------------------------------------------------------ utils
    def _bare(self, redirect):
        from panel.webapp import Handler
        handler = Handler.__new__(Handler)
        handler.close_connection = False
        handler.server = type("S", (), {"panel": self.panel})()
        handler._redirect = redirect
        return handler


class FileDeleteTests(ServerCase):
    def test_delete_removes_the_file_and_its_row(self):
        cid = self.new_chat()
        saved = chat.save_upload(self.home, cid, "a.txt", b"x")
        self.panel.db.add_chat_file(cid, "user", saved["name"],
                                    saved["rel_path"], saved["size"])
        self.post(f"/chat/{cid}/file/delete", {"path": "uploads/a.txt"})
        self.assertEqual(self.panel.db.list_chat_files(cid), [])
        self.assertFalse((chat.chat_dir(self.home, cid)
                          / "uploads" / "a.txt").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
