#!/usr/bin/env python3
"""Unit tests for the AI-chat engine (panel/chat.py).

Everything here is offline: the OpenRouter client is exercised against a small
fake ``urlopen``, so the tests never touch the network and never need a key.

Run from the workbench root:  python3 tests/test_chat.py
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import chat  # noqa: E402


class FakeResponse(io.BytesIO):
    """Minimal stand-in for an ``http.client.HTTPResponse``."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __iter__(self):
        for line in self.getvalue().splitlines(keepends=True):
            yield line


def _ok(payload: dict):
    return FakeResponse(json.dumps(payload).encode())


def _sse(*chunks: str):
    return FakeResponse("".join(chunks).encode())


class NamesTests(unittest.TestCase):
    def test_sanitize_strips_paths_and_unsafe(self):
        self.assertEqual(chat.sanitize_name("../../etc/passwd"), "passwd")
        self.assertEqual(chat.sanitize_name("a b.mfront"), "a_b.mfront")
        self.assertEqual(chat.sanitize_name(".hidden"), "hidden")
        self.assertEqual(chat.sanitize_name(""), "")
        self.assertEqual(chat.sanitize_name('"x.mfront"'), "x.mfront")

    def test_sanitize_caps_length_but_keeps_the_extension(self):
        out = chat.sanitize_name("x" * 200 + ".mfront")
        self.assertTrue(out.endswith(".mfront"))
        self.assertLessEqual(len(out), 96)

    def test_looks_like_filename(self):
        self.assertTrue(chat.looks_like_filename("HoekBrown.mfront"))
        self.assertTrue(chat.looks_like_filename("run_2.sh"))
        self.assertFalse(chat.looks_like_filename("mfront"))
        self.assertFalse(chat.looks_like_filename("a/b.mfront"))

    def test_windows_reserved_device_names_are_defused(self):
        for name in ("CON", "nul.txt", "aux.mfront", "COM1.dat", "lpt9.log"):
            with self.subTest(name=name):
                out = chat.sanitize_name(name)
                self.assertTrue(out.startswith("_"), out)
        # ...without over-matching names that merely start with those letters
        self.assertEqual(chat.sanitize_name("console.mfront"), "console.mfront")
        self.assertEqual(chat.sanitize_name("nullable.mfront"),
                         "nullable.mfront")

    def test_trailing_dots_and_spaces_are_removed(self):
        # NTFS silently strips these, so a name must not rely on them
        self.assertEqual(chat.sanitize_name("foo."), "foo")
        self.assertEqual(chat.sanitize_name("foo.  "), "foo")
        self.assertEqual(chat.sanitize_name("foo.mfront. "), "foo.mfront")


class ArtifactTests(unittest.TestCase):
    def test_filename_info_string(self):
        text = ("```mfront filename=HoekBrown.mfront\n@Behaviour H;\n```")
        self.assertEqual(
            chat.extract_artifacts(text),
            [{"name": "HoekBrown.mfront", "content": "@Behaviour H;"}])

    def test_bare_name_info_string_and_quotes(self):
        self.assertEqual(
            chat.extract_artifacts('```bash filename="run.sh"\necho hi\n```'),
            [{"name": "run.sh", "content": "echo hi"}])
        self.assertEqual(
            chat.extract_artifacts("```HoekBrown.mfront\nx\n```"),
            [{"name": "HoekBrown.mfront", "content": "x"}])

    def test_marker_line_is_consumed_by_the_next_fence_only(self):
        text = ("<!-- file: run.sh -->\n```bash\necho hi\n```\n"
                "```python\nprint(1)\n```")
        self.assertEqual(chat.extract_artifacts(text),
                         [{"name": "run.sh", "content": "echo hi"}])

    def test_unnamed_and_non_file_fences_are_ignored(self):
        self.assertEqual(chat.extract_artifacts("```python\nprint(1)\n```"), [])
        self.assertEqual(chat.extract_artifacts("```xml\n<a/>\n```"), [])

    def test_count_and_size_are_capped(self):
        many = "".join(f"```a{i}.txt\nx\n```\n" for i in range(50))
        self.assertLessEqual(len(chat.extract_artifacts(many)),
                             chat.ARTIFACT_MAX_COUNT)
        huge = "```big.txt\n" + "x" * (chat.ARTIFACT_MAX_BYTES + 10) + "\n```"
        self.assertEqual(chat.extract_artifacts(huge), [])


class AgentTests(unittest.TestCase):
    def test_builtins(self):
        eng = chat.agent_def("engineer")
        self.assertEqual(eng["name"], "Workbench Engineer")
        self.assertTrue(eng["read_only"])
        self.assertFalse(chat.agent_def("general")["read_only"])

    def test_custom_and_unknown(self):
        custom = chat.agent_def(
            "custom:7", [{"id": 7, "name": "Mine", "instructions": "be terse",
                          "readonly": 1}])
        self.assertEqual((custom["name"], custom["instructions"]),
                         ("Mine", "be terse"))
        self.assertEqual(chat.agent_def("nope")["id"], "general")

    def test_engineer_prompt_states_the_rule_and_the_brief(self):
        prompt = chat.system_prompt(chat.agent_def("engineer"), "BRIEF-XYZ")
        self.assertIn("never", prompt.lower())
        self.assertIn("BRIEF-XYZ", prompt)
        self.assertIn("artifact", prompt.lower())

    def test_general_prompt_has_no_brief(self):
        prompt = chat.system_prompt(chat.agent_def("general"), "BRIEF-XYZ")
        self.assertNotIn("BRIEF-XYZ", prompt)
        self.assertIn("anything", prompt)


class BriefTests(unittest.TestCase):
    def test_brief_includes_env_models_and_docs(self):
        home = Path(tempfile.mkdtemp())
        (home / "docs").mkdir()
        (home / "docs" / "MATERIAL_LIBRARIES.md").write_text("# MFront howto\n")
        (home / "README.md").write_text("# dfn-GEOS Workbench\n")
        brief = chat.project_brief(
            home, {"MFront": ["HoekBrown", "DruckerPrager"],
                   "Marmot": ["LinearElastic"]},
            {"mfront_version": "5.1.0", "mgis_version": "3.1"})
        self.assertIn("HoekBrown", brief)
        self.assertIn("LinearElastic", brief)
        self.assertIn("5.1.0", brief)
        self.assertIn("MFront howto", brief)
        self.assertIn("dfn-GEOS Workbench", brief)

    def test_brief_survives_a_missing_checkout(self):
        brief = chat.project_brief(Path(tempfile.mkdtemp()))
        self.assertIn("not detected", brief.lower())


class MessageTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.root = chat.chat_dir(self.home, 1)
        (self.root / "uploads").mkdir(parents=True)
        (self.root / "uploads" / "deck.xml").write_text("<Problem>hi</Problem>")
        (self.root / "uploads" / "blob.bin").write_bytes(b"\x00\x01")

    def _messages(self, history, text="hello", attachments=None):
        return chat.build_messages(chat.agent_def("engineer"), "BRIEF",
                                   history, self.root, text, attachments)

    def test_first_message_is_the_system_prompt(self):
        msgs = self._messages([])
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[-1], {"role": "user", "content": "hello"})

    def test_history_is_windowed(self):
        history = [{"role": "user", "content": f"m{i}"}
                   for i in range(chat.MAX_CONTEXT_MESSAGES + 10)]
        msgs = self._messages(history)
        self.assertEqual(len(msgs), chat.MAX_CONTEXT_MESSAGES + 2)

    def test_text_attachment_is_inlined_and_binary_is_announced(self):
        atts = [{"name": "deck.xml", "rel_path": "uploads/deck.xml"},
                {"name": "blob.bin", "rel_path": "uploads/blob.bin"}]
        msgs = self._messages([], attachments=atts)
        self.assertIn("<Problem>hi</Problem>", msgs[-1]["content"])

    def test_current_turn_inlines_text_sends_images_and_never_xml_as_image(self):
        (self.root / "uploads" / "shot.png").write_bytes(
            b"\x89PNG\r\n\x1a\n" + b"0" * 32)
        atts = [{"name": "deck.xml", "rel_path": "uploads/deck.xml"},
                {"name": "blob.bin", "rel_path": "uploads/blob.bin", "size": 2},
                {"name": "shot.png", "rel_path": "uploads/shot.png"}]
        content = self._messages([], attachments=atts)[-1]["content"]
        self.assertIsInstance(content, list, "images force content parts")
        text = content[0]["text"]
        self.assertIn("<Problem>hi</Problem>", text)   # xml is text, not image
        self.assertIn("blob.bin (binary, 2 bytes)", text)
        self.assertEqual([p["type"] for p in content[1:]], ["image_url"])
        self.assertTrue(content[1]["image_url"]["url"].startswith(
            "data:image/png"))

    def test_old_attachment_text_is_replayed_within_a_budget(self):
        history = [{"role": "user", "content": "here",
                    "attachments": [{"name": "deck.xml",
                                     "rel_path": "uploads/deck.xml"}]}]
        msgs = self._messages(history)
        self.assertIn("[attached file: deck.xml", msgs[-2]["content"])
        self.assertIn("<Problem>hi</Problem>", msgs[-2]["content"])


class SandboxTests(unittest.TestCase):
    def test_save_artifacts_lands_in_the_agent_folder(self):
        home = Path(tempfile.mkdtemp())
        saved = chat.save_artifacts(home, 5, [
            {"name": "../evil.mfront", "content": "ok"},
            {"name": "good.mfront", "content": "@Behaviour G;"}])
        self.assertEqual([a["name"] for a in saved], ["evil.mfront",
                                                      "good.mfront"])
        for art in saved:
            p = chat.chat_dir(home, 5) / art["rel_path"]
            self.assertTrue(p.is_file())
            self.assertIn("agent", str(p))

    def test_save_upload_and_traversal_guard(self):
        home = Path(tempfile.mkdtemp())
        up = chat.save_upload(home, 2, "deck.xml", b"<a/>")
        self.assertEqual(up["rel_path"], "uploads/deck.xml")
        self.assertTrue((chat.chat_dir(home, 2) / up["rel_path"]).is_file())
        self.assertIsNone(chat.safe_chat_path(home, 2, "../../panel/webapp.py"))
        self.assertIsNotNone(chat.safe_chat_path(home, 2, "uploads/deck.xml"))

    def test_artifacts_keep_unix_line_endings_on_every_os(self):
        # a handed-back shell script must stay runnable inside the Linux
        # toolchain image: on Windows the default newline translation would
        # write CRLF and break it.
        home = Path(tempfile.mkdtemp())
        saved = chat.save_artifacts(home, 3, [
            {"name": "run_mtest.sh", "content": "#!/bin/sh\nmtest x\n"}])
        raw = (chat.chat_dir(home, 3) / saved[0]["rel_path"]).read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertIn(b"#!/bin/sh\nmtest x\n", raw)

    def test_artifact_text_is_written_and_read_as_utf8(self):
        home = Path(tempfile.mkdtemp())
        saved = chat.save_artifacts(home, 4, [
            {"name": "notes.txt", "content": "≈ π ≤ µ — ok\n"}])
        path = chat.chat_dir(home, 4) / saved[0]["rel_path"]
        self.assertEqual(path.read_text(encoding="utf-8"), "≈ π ≤ µ — ok\n")
        self.assertEqual(chat._attachment_text(path, 1000),
                         "[attached file: notes.txt]\n```text\n"
                         "≈ π ≤ µ — ok\n```")


class ClientTests(unittest.TestCase):
    def test_models_are_trimmed_sorted_and_free_flagged(self):
        payload = {"data": [
            {"id": "acme/paid", "name": "Paid",
             "context_length": 8000,
             "pricing": {"prompt": "0.000003", "completion": "0.000009"}},
            {"id": "acme/free", "name": "Free", "context_length": 4000,
             "pricing": {"prompt": "0", "completion": "0"}},
        ]}
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=_ok(payload)):
            models = chat.OpenRouter("k").models(ttl=0)
        self.assertEqual([m["id"] for m in models],
                         ["acme/free", "acme/paid"])       # free first
        self.assertTrue(models[0]["free"])
        self.assertAlmostEqual(models[1]["input_per_million"], 3.0)
        self.assertAlmostEqual(models[1]["output_per_million"], 9.0)

    def test_key_info_computes_the_remaining_credit(self):
        payload = {"data": {"label": "k1", "usage": 2.5, "limit": 10,
                            "is_free_tier": False,
                            "rate_limit": {"requests": 20, "interval": "1m"}}}
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=_ok(payload)):
            info = chat.OpenRouter("k").key_info()
        self.assertEqual(info["remaining"], 7.5)
        self.assertFalse(info["unlimited"])
        self.assertEqual(info["rate_requests"], 20)

    def test_key_info_unlimited_when_no_limit(self):
        payload = {"data": {"usage": 3.0, "limit": None}}
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=_ok(payload)):
            info = chat.OpenRouter("k").key_info()
        self.assertTrue(info["unlimited"])
        self.assertIsNone(info["remaining"])

    def test_missing_key_is_a_friendly_error(self):
        with self.assertRaises(chat.ChatError):
            chat.OpenRouter("").key_info()

    def test_http_error_is_mapped_to_a_sentence(self):
        err = chat.urllib.error.HTTPError(
            "https://x", 402, "Payment Required", {},
            io.BytesIO(json.dumps(
                {"error": {"message": "Insufficient credits"}}).encode()))
        self.assertIn("credits", chat._http_message(err).lower())

    def test_stream_parses_deltas_usage_and_done(self):
        body = _sse(
            'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n',
            'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n',
            'data: {"usage":{"prompt_tokens":3,"completion_tokens":2}}\n\n',
            "data: [DONE]\n\n")
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=body):
            events = list(chat.OpenRouter("k").stream("m", []))
        self.assertEqual("".join(e["text"] for e in events
                                 if e["type"] == "delta"), "Hello")
        self.assertEqual([e["type"] for e in events],
                         ["delta", "delta", "usage", "done"])

    def test_stream_surfaces_an_error_event(self):
        body = _sse('data: {"error":{"message":"boom"}}\n\n')
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=body):
            events = list(chat.OpenRouter("k").stream("m", []))
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("boom", events[0]["message"])

    def test_stream_honours_cancel(self):
        body = _sse('data: {"choices":[{"delta":{"content":"a"}}]}\n\n',
                    'data: {"choices":[{"delta":{"content":"b"}}]}\n\n')
        stop = threading.Event()
        stop.set()
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=body):
            with self.assertRaises(chat.Cancelled):
                list(chat.OpenRouter("k").stream("m", [], cancel=stop))

    def test_complete_returns_text_and_usage(self):
        payload = {"model": "m", "usage": {"total_tokens": 5},
                   "choices": [{"message": {"content": "hi"}}]}
        with mock.patch.object(chat.urllib.request, "urlopen",
                               return_value=_ok(payload)):
            out = chat.OpenRouter("k").complete("m", [])
        self.assertEqual(out["text"], "hi")
        self.assertEqual(out["usage"]["total_tokens"], 5)

    def test_cached_models_never_touches_the_network(self):
        base = "https://example.test/api/v1"
        chat._models_cache.pop(base, None)
        self.assertEqual(chat.cached_models(base), [])   # cold: no fetch
        chat._models_cache[base] = (0.0, [{"id": "a/b"}])
        self.assertEqual(chat.cached_models(base), [{"id": "a/b"}])
        chat._models_cache.pop(base, None)

    def test_metadata_lookups_have_a_short_timeout(self):
        client = chat.OpenRouter("k")
        self.assertLess(client.meta_timeout, client.timeout)
        self.assertLessEqual(client.meta_timeout, 30.0)


class ModelFilterTests(unittest.TestCase):
    """Live search over the catalog: ``glm`` must list every GLM model."""

    CATALOG = [
        {"id": "z-ai/glm-4.6", "name": "Z.AI: GLM 4.6", "free": False},
        {"id": "z-ai/glm-4.5-air:free", "name": "Z.AI: GLM 4.5 Air (free)",
         "free": True},
        {"id": "anthropic/claude-sonnet-4.5", "name": "Anthropic: Claude 4.5",
         "free": False},
        {"id": "meta-llama/llama-3.3:free", "name": "Meta: Llama 3.3 (free)",
         "free": True},
    ]

    def test_query_matches_every_glm_model(self):
        got = [m["id"] for m in chat.filter_models(self.CATALOG, "glm")]
        self.assertEqual(got, ["z-ai/glm-4.6", "z-ai/glm-4.5-air:free"])

    def test_search_is_case_insensitive_and_matches_ids_and_names(self):
        self.assertEqual([m["id"] for m in chat.filter_models(self.CATALOG,
                                                              "GLM")],
                         ["z-ai/glm-4.6", "z-ai/glm-4.5-air:free"])
        # "sonnet" appears only in the name, "claude" in both
        self.assertEqual([m["id"] for m in chat.filter_models(self.CATALOG,
                                                              "sonnet")],
                         ["anthropic/claude-sonnet-4.5"])
        self.assertEqual([m["id"] for m in chat.filter_models(self.CATALOG,
                                                              "claude")],
                         ["anthropic/claude-sonnet-4.5"])

    def test_the_free_token_selects_free_models(self):
        got = [m["id"] for m in chat.filter_models(self.CATALOG, "free")]
        self.assertEqual(got, ["z-ai/glm-4.5-air:free",
                               "meta-llama/llama-3.3:free"])

    def test_blank_query_returns_everything_and_a_miss_returns_nothing(self):
        self.assertEqual(len(chat.filter_models(self.CATALOG, "   ")), 4)
        self.assertEqual(chat.filter_models(self.CATALOG, "zzz"), [])
        self.assertEqual(chat.filter_models([], "glm"), [])

    def test_id_and_name_are_searched_separately_like_the_browser(self):
        # a query must not match across the id/name boundary: the browser
        # filter (filterCatalog in panel/static/chat.js) checks each field
        # alone, and the API has to agree with it.
        self.assertEqual(chat.filter_models(self.CATALOG, "4.6 z.ai"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
