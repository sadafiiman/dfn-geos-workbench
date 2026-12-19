"""Server-rendered HTML for the AI-chat page (no template engine, like the
rest of the panel).

One markdown renderer lives here (:func:`md_to_html`) and is used for every
stored message, so the transcript is readable with JavaScript disabled; the
browser only needs JavaScript for streaming a *live* answer.
"""

from __future__ import annotations

import html
import re
import time

from . import chat
from .render import esc, fmt_size

# ------------------------------------------------------------- markdown ----
_FENCE_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.S)
_PLACEHOLDER_RE = re.compile(r"^\x00\d+\x00$")
_LANG_LABEL = {"mfront": "MFront", "mtest": "MTest", "python": "Python",
               "bash": "Shell", "sh": "Shell", "xml": "XML", "json": "JSON",
               "cpp": "C++", "c": "C", "fortran": "Fortran", "yaml": "YAML",
               "text": "text", "markdown": "Markdown", "ini": "ini"}


def _inline(text: str) -> str:
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    return text


def _code_block(info: str, code: str, chat_id: int | None) -> str:
    info = (info or "").strip()
    lang = info.split()[0].lower() if info else ""
    name = chat._name_from_info(info)
    label = _LANG_LABEL.get(lang, lang or "code")
    head = f'<span class="md-lang">{esc(label)}</span>'
    if name:
        head += f'<span class="md-name">{esc(name)}</span>'
        if chat_id:
            head += (f'<a class="md-dl" href="/chat/{int(chat_id)}/file?path='
                     f'agent/{esc(name)}">⬇ download</a>')
    return (f'<div class="md-code"><div class="md-code-head">{head}</div>'
            f"<pre><code>{esc(code.rstrip())}</code></pre></div>")


def md_to_html(text: str, chat_id: int | None = None) -> str:
    """Render assistant/user markdown to HTML (escaped, no raw HTML passes)."""
    text = (text or "").replace("\r\n", "\n")
    blocks: list[str] = []

    def stash(m):
        blocks.append(_code_block(m.group(1), m.group(2), chat_id))
        return f"\x00{len(blocks) - 1}\x00"

    text = _FENCE_RE.sub(stash, text)

    out: list[str] = []
    para: list[str] = []
    list_kind = ""
    quote: list[str] = []

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()

    def flush_list():
        nonlocal list_kind
        if list_kind:
            out.append(f"</{list_kind}>")
            list_kind = ""

    def flush_quote():
        if quote:
            out.append("<blockquote>" + "<br>".join(
                _inline(x) for x in quote) + "</blockquote>")
            quote.clear()

    def flush_all():
        flush_para()
        flush_list()
        flush_quote()

    for raw in text.split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if _PLACEHOLDER_RE.match(stripped):        # a fenced code block
            flush_all()
            out.append(stripped)
            continue
        if stripped in ("---", "***", "___"):
            flush_all()
            out.append("<hr>")
            continue
        h = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if h:
            flush_all()
            level = min(len(h.group(1)) + 1, 5)
            out.append(f"<h{level}>{_inline(h.group(2))}</h{level}>")
            continue
        if stripped.startswith(">"):
            flush_para()
            flush_list()
            quote.append(stripped[1:].strip())
            continue
        flush_quote()
        ul = re.match(r"^[-*+]\s+(.*)$", stripped)
        ol = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if ul or ol:
            flush_para()
            want = "ul" if ul else "ol"
            if list_kind and list_kind != want:
                flush_list()
            if not list_kind:
                out.append(f"<{want}>")
                list_kind = want
            out.append("<li>" + _inline((ul or ol).group(1)) + "</li>")
            continue
        if not stripped:
            flush_all()
            continue
        flush_list()
        para.append(stripped)
    flush_all()

    body = "\n".join(out)
    for i, block in enumerate(blocks):
        body = body.replace(f"\x00{i}\x00", block)
    return body


# ----------------------------------------------------------------- pieces ----
def _file_chips(atts: list[dict], chat_id: int, role: str) -> str:
    if not atts:
        return ""
    chips = []
    for att in atts:
        rel = att.get("rel_path") or ""
        name = att.get("name") or rel or "file"
        size = fmt_size(att.get("size") or 0) if att.get("size") else ""
        href = f"/chat/{int(chat_id)}/file?path={esc(rel)}"
        chips.append(f'<a class="chip" href="{href}" download>{esc(name)}'
                     f'{f" · {esc(size)}" if size else ""}</a>')
    return f'<div class="chips {"chips-user" if role == "user" else ""}">' \
           + "".join(chips) + "</div>"


def _usage_note(usage: dict) -> str:
    if not usage:
        return ""
    bits = []
    if usage.get("prompt_tokens") is not None:
        bits.append(f"in {usage['prompt_tokens']}")
    if usage.get("completion_tokens") is not None:
        bits.append(f"out {usage['completion_tokens']}")
    if usage.get("cost") is not None:
        try:
            bits.append(f"${float(usage['cost']):.5f}")
        except (TypeError, ValueError):
            pass
    return f'<span class="msg-meta">{esc(" · ".join(bits))}</span>' if bits else ""


def message_html(msg: dict, chat_id: int, agent_label: str) -> str:
    """One transcript entry (used for the initial page and the streamed end)."""
    role = msg.get("role") or "assistant"
    content = msg.get("content") or ""
    atts = msg.get("attachments") or []
    arts = msg.get("artifacts") or []
    if role == "user":
        body = md_to_html(content, chat_id)
        return (f'<div class="msg user" id="msg-{int(msg["id"])}" '
                f'data-mid="{int(msg["id"])}">'
                f'<div class="bubble">{body}</div>'
                f'{_file_chips(atts, chat_id, "user")}</div>')
    who = esc(agent_label or "Assistant")
    model = msg.get("model") or ""
    meta = f"{who}" + (f" · {esc(model)}" if model else "")
    return (f'<div class="msg ai" id="msg-{int(msg["id"])}" '
            f'data-mid="{int(msg["id"])}">'
            f'<div class="who"><span class="avatar">◆</span>{meta}</div>'
            f'<div class="bubble">{md_to_html(content, chat_id)}</div>'
            f'{_file_chips(arts, chat_id, "assistant")}'
            f'{_usage_note(msg.get("usage") or {})}</div>')


def intro_html(agents: list[dict]) -> str:
    cards = "".join(
        f'<div class="mode-card"><h3>{esc(a["name"])}</h3>'
        f'<p>{esc(a["tagline"])}</p>'
        f'<p class="muted">{"Read-only · never changes the source tree" if a["read_only"] else "No role · general conversation"}</p>'
        f"</div>" for a in agents)
    return f"""
    <div class="chat-intro">
      <h2>Ask the workbench</h2>
      <p class="muted">Two assistants share one hard rule: neither can modify
      this project. They explain, they plan, and they hand you files to download
      — you apply them yourself.</p>
      <div class="mode-cards">{cards}</div>
    </div>"""


def sidebar_html(chats: list[dict], active_id: int | None) -> str:
    rows = []
    for c in chats:
        agent = chat.agent_def(c.get("agent") or "general")
        active = " active" if active_id and int(c["id"]) == int(active_id) else ""
        when = time.strftime("%b %d %H:%M", time.localtime(c.get("updated_at")
                                                           or 0))
        rows.append(
            f'<a class="chat-item{active}" href="/chat/{int(c["id"])}">'
            f'<span class="ci-ico">{esc(agent["name"][:1])}</span>'
            f'<span class="ci-body"><span class="ci-title">'
            f'{esc(c.get("title") or "New chat")}</span>'
            f'<span class="ci-sub">{esc(agent["name"])} · {esc(when)}</span>'
            f"</span></a>")
    if not rows:
        rows.append('<p class="muted ci-empty">No conversations yet.</p>')
    return "".join(rows)


def agent_select(agents: list[dict], current: str) -> str:
    opts = "".join(
        f'<option value="{esc(a["id"])}"'
        f'{" selected" if a["id"] == current else ""}>{esc(a["name"])}</option>'
        for a in agents)
    return f'<select name="agent" id="agent-select">{opts}</select>'


def model_picker(current: str, fallback: str, models: list[dict],
                 name: str = "model", field_id: str = "model-select",
                 placeholder: str = "Search all models — try “glm”, “qwen” or “free”",
                 ) -> str:
    """A model field that ``chat.js`` upgrades into a searchable picker.

    Without JavaScript it stays a plain text input (type a model id) with the
    server-cached catalog as ``<datalist>`` suggestions; with JavaScript the
    wrapper ``[data-model-picker]`` becomes a dropdown that filters the whole
    OpenRouter catalog live as you type.
    """
    value = current or fallback
    options = "".join(f'<option value="{esc(m["id"])}"></option>'
                      for m in (models or []))
    return (f'<span class="mp-wrap" data-model-picker>'
            f'<input class="mp-input" type="text" name="{esc(name)}"'
            f' id="{esc(field_id)}" value="{esc(value)}"'
            f' list="chat-models" autocomplete="off" spellcheck="false"'
            f' placeholder="{esc(placeholder)}"'
            f' title="Search the OpenRouter catalog by id or name">'
            f'<datalist id="chat-models">{options}</datalist></span>')


def card(title: str, body: str, cls: str = "") -> str:
    return f'<div class="card {cls}"><h2>{esc(title)}</h2>{body}</div>'


def agents_page(agents: list[dict], custom: list[dict], error: str = "") -> str:
    rows = []
    for a in agents:
        rows.append(
            f'<tr><td><b>{esc(a["name"])}</b><br>'
            f'<span class="muted">{esc(a["tagline"])}</span></td>'
            f'<td>{"read-only" if a["read_only"] else "general"}</td>'
            f'<td class="muted">built-in — not editable</td></tr>')
    for a in custom:
        rows.append(
            f'<tr><td><b>{esc(a["name"])}</b><br><span class="muted">'
            f'{esc((a.get("instructions") or "")[:160])}</span></td>'
            f'<td>{"read-only" if a.get("readonly") else "general"}</td>'
            f'<td class="actions">'
            f'<form method="post" action="/agents/{int(a["id"])}/delete">'
            f'<button class="link-btn">delete</button></form></td></tr>')
        rows.append(
            f'<tr><td colspan="3"><form method="post" action="/agents/'
            f'{int(a["id"])}/edit" class="stack tight">'
            f'<input name="name" value="{esc(a.get("name"))}" required>'
            f'<textarea name="instructions" rows="4">{esc(a.get("instructions"))}</textarea>'
            f'<label class="chk"><input type="checkbox" name="readonly" '
            f'{"checked" if a.get("readonly") else ""}> include the strict '
            f'no-source-changes rule</label>'
            f'<button class="btn">Save agent</button></form></td></tr>')
    err = f'<p class="warn">⚠ {esc(error)}</p>' if error else ""
    return f"""
    <div class="card"><h2>Assistants</h2>{err}
    <p class="muted">The chat engine has <b>no way to write into this project</b>
    — every assistant is read-only by construction. The flag below only decides
    whether a custom assistant gets the strict "never touch the source" briefing
    block.</p>
    <table><thead><tr><th>Assistant</th><th>Mode</th><th></th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div>
    <div class="card narrow"><h3>New assistant</h3>
    <form method="post" action="/agents/new" class="stack">
      <input name="name" placeholder="Name" required>
      <textarea name="instructions" rows="4"
        placeholder="Extra instructions for this assistant"></textarea>
      <label class="chk"><input type="checkbox" name="readonly" checked>
        include the strict no-source-changes rule</label>
      <button class="btn primary">Create</button>
    </form></div>"""


def files_page(chat_row: dict, files: list[dict]) -> str:
    cid = int(chat_row["id"])
    if not files:
        body = '<p class="muted">No files in this conversation yet.</p>'
    else:
        rows = "".join(
            f'<tr><td><a href="/chat/{cid}/file?path={esc(f["rel_path"])}" '
            f'download>{esc(f["name"])}</a></td>'
            f'<td>{"you" if f["role"] == "user" else "assistant"}</td>'
            f'<td>{esc(fmt_size(f.get("size") or 0))}</td>'
            f'<td class="actions"><form method="post" '
            f'action="/chat/{cid}/file/delete">'
            f'<input type="hidden" name="path" value="{esc(f["rel_path"])}">'
            f'<button class="link-btn">delete</button></form></td></tr>'
            for f in files)
        body = (f"<table><thead><tr><th>File</th><th>From</th><th>Size</th>"
                f"<th></th></tr></thead><tbody>{rows}</tbody></table>")
    return f"""
    <div class="card-head"><h2>Files · {esc(chat_row.get("title"))}</h2>
      <a class="btn" href="/chat/{cid}">← back to chat</a></div>
    <div class="card">{body}
    <p class="muted">Files the assistant offered are written to this
    conversation's sandbox only (<code>chats/{cid}/agent/</code>) — never into
    the project. Upload new files from the chat composer.</p></div>"""
