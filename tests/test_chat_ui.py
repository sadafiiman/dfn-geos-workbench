#!/usr/bin/env python3
"""Renderer tests for panel/chat_ui.py — the transcript is server-rendered, so
the markdown and the page fragments are part of the contract.

Run from the workbench root:  python3 tests/test_chat_ui.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import chat_ui as ui  # noqa: E402


class MarkdownTests(unittest.TestCase):
    def test_paragraph_headings_and_rules(self):
        html = ui.md_to_html("# Title\n\ntext\n\n---\n\nafter")
        self.assertIn("<h2>Title</h2>", html)
        self.assertIn("<p>text</p>", html)
        self.assertIn("<hr>", html)
        self.assertIn("<p>after</p>", html)

    def test_inline_markup_and_links(self):
        html = ui.md_to_html("**bold** *em* `code` [x](https://a.b/c)")
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<em>em</em>", html)
        self.assertIn("<code>code</code>", html)
        self.assertIn('href="https://a.b/c"', html)

    def test_lists_and_quotes(self):
        html = ui.md_to_html("- a\n- b\n\n1. one\n\n> quoted")
        self.assertIn("<ul><li>a</li><li>b</li></ul>", html.replace("\n", ""))
        self.assertIn("<ol><li>one</li></ol>", html.replace("\n", ""))
        self.assertIn("<blockquote>quoted</blockquote>", html)

    def test_raw_html_is_escaped(self):
        html = ui.md_to_html("<script>alert(1)</script> **b**")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_code_block_is_block_level_not_inside_a_paragraph(self):
        html = ui.md_to_html("intro\n\n```python\nx = 1\n```\n\nend")
        self.assertNotIn("<p><div", html)
        self.assertIn('<span class="md-lang">Python</span>', html)
        self.assertIn("x = 1", html)
        self.assertIn("<p>intro</p>", html)

    def test_a_named_block_gets_a_download_link_only_with_a_chat_id(self):
        md = "```mfront filename=H.mfront\n@Behaviour H;\n```"
        with_id = ui.md_to_html(md, chat_id=4)
        self.assertIn('href="/chat/4/file?path=agent/H.mfront"', with_id)
        without = ui.md_to_html(md)
        self.assertNotIn("/file?path=", without)
        self.assertIn('class="md-name"', without)


class MessageTests(unittest.TestCase):
    def test_user_message_with_attachment_chip(self):
        html = ui.message_html(
            {"id": 3, "role": "user", "content": "see **this**",
             "attachments": [{"name": "deck.xml", "rel_path": "uploads/deck.xml",
                              "size": 2048}]}, 7, "Assistant")
        self.assertIn('id="msg-3"', html)
        self.assertIn("<strong>this</strong>", html)
        self.assertIn('href="/chat/7/file?path=uploads/deck.xml"', html)
        self.assertIn("deck.xml · 2.0 KB", html)

    def test_assistant_message_shows_agent_model_artifacts_and_usage(self):
        html = ui.message_html(
            {"id": 4, "role": "assistant", "content": "done", "model": "acme/m",
             "artifacts": [{"name": "H.mfront", "rel_path": "agent/H.mfront",
                            "size": 10}],
             "usage": {"prompt_tokens": 5, "completion_tokens": 6,
                       "cost": 0.0001}}, 7, "Workbench Engineer")
        self.assertIn("Workbench Engineer", html)
        self.assertIn("acme/m", html)
        self.assertIn('href="/chat/7/file?path=agent/H.mfront"', html)
        self.assertIn("in 5", html)
        self.assertIn("out 6", html)
        self.assertIn("$0.00010", html)


class FragmentTests(unittest.TestCase):
    def test_sidebar_marks_the_active_chat(self):
        chats = [{"id": 1, "title": "first", "agent": "engineer",
                  "updated_at": 1_700_000_000},
                 {"id": 2, "title": "second", "agent": "general",
                  "updated_at": 1_700_000_000}]
        html = ui.sidebar_html(chats, 2)
        self.assertIn('class="chat-item active" href="/chat/2"', html)
        self.assertNotIn('class="chat-item active" href="/chat/1"', html)
        self.assertIn("General assistant", html)

    def test_sidebar_without_chats(self):
        self.assertIn("No conversations", ui.sidebar_html([], None))

    def test_agent_select_marks_the_current_one(self):
        agents = [{"id": "engineer", "name": "Workbench Engineer"},
                  {"id": "general", "name": "General assistant"}]
        html = ui.agent_select(agents, "general")
        self.assertIn('<option value="general" selected>', html)
        self.assertIn('<option value="engineer">', html)

    def test_model_picker_renders_a_searchable_field(self):
        models = [{"id": "a/b"}, {"id": "z-ai/glm-4.6"}]
        html = ui.model_picker("a/b", "z-ai/glm-4.6", models)
        self.assertIn("data-model-picker", html)
        self.assertIn('name="model"', html)
        self.assertIn('id="model-select"', html)
        self.assertIn('value="a/b"', html)
        self.assertIn('<datalist id="chat-models">', html)
        self.assertIn('<option value="z-ai/glm-4.6">', html)
        self.assertIn("glm", html)          # the hint advertises live search

    def test_model_picker_falls_back_to_the_default_and_copes_with_no_catalog(self):
        html = ui.model_picker("", "openai/gpt-4o-mini", [])
        self.assertIn('value="openai/gpt-4o-mini"', html)
        self.assertIn('<datalist id="chat-models"></datalist>', html)

    def test_model_picker_carries_a_custom_field_name_for_settings(self):
        html = ui.model_picker("m", "m", [], name="openrouter_default_model",
                               field_id="default-model")
        self.assertIn('name="openrouter_default_model"', html)
        self.assertIn('id="default-model"', html)

    def test_model_picker_escapes_a_hostile_model_id(self):
        html = ui.model_picker('"><script>x</script>', "m", [])
        self.assertNotIn("<script>", html)

    def test_intro_promises_the_read_only_rule(self):
        html = ui.intro_html([
            {"name": "Workbench Engineer", "tagline": "t", "read_only": True},
            {"name": "General assistant", "tagline": "g", "read_only": False}])
        self.assertIn("never changes the source tree", html)
        self.assertIn("neither can modify", html)
        self.assertIn("Workbench Engineer", html)

    def test_agents_page_lists_builtins_and_custom_agents(self):
        html = ui.agents_page(
            [{"name": "Workbench Engineer", "tagline": "t", "read_only": True}],
            [{"id": 5, "name": "Reviewer", "instructions": "check it",
              "readonly": 1}])
        self.assertIn("built-in — not editable", html)
        self.assertIn('action="/agents/5/edit"', html)
        self.assertIn('action="/agents/5/delete"', html)
        self.assertIn("no way to write into this project", html)

    def test_files_page_rows_and_delete(self):
        html = ui.files_page({"id": 9, "title": "t"},
                             [{"name": "H.mfront", "rel_path": "agent/H.mfront",
                               "role": "agent", "size": 12}])
        self.assertIn('href="/chat/9/file?path=agent/H.mfront"', html)
        self.assertIn("assistant", html)
        self.assertIn('action="/chat/9/file/delete"', html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
