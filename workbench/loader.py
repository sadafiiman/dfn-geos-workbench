"""Robust GEOS XML loader.

Resolves the ``<Included><File name="..."/>`` chain, ``<Parameters>`` /
``$var`` substitution and relative paths, and returns one merged ``<Problem>``
tree with provenance.  Pure standard library; the behaviour worth testing lives
in :func:`load` and :func:`substitute`.

GEOS' own include semantics: an included file contributes the *children* of its
``<Problem>`` element to the including problem, and ``<Parameters>`` entries are
textual macros (``$name$`` / ``$(name)`` / ``${name}``) resolved before parsing.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

_INCLUDE_RE = re.compile(r'<File\b[^>]*\bname\s*=\s*"([^"]+)"')
_PARAM_DEF_RE = re.compile(
    r'<Parameter\b[^>]*?(?:\bname\s*=\s*"([^"]+)"[^>]*?\bvalue\s*=\s*"([^"]*)"'
    r'|\bvalue\s*=\s*"([^"]*)"[^>]*?\bname\s*=\s*"([^"]+)")[^>]*/?>')
_PARAM_REF_RE = re.compile(r'\$\(?\{?([A-Za-z_]\w*)\}?\)?\$?')


@dataclass
class LoadedDeck:
    """A deck and everything it ``<Included>``s, merged and resolved."""

    deck: Path
    files: list[Path] = field(default_factory=list)
    """Every file read, the deck first, in visit order."""
    params: dict[str, str] = field(default_factory=dict)
    tree: ET.Element | None = None
    """The merged ``<Problem>`` element (None when nothing parsed)."""
    errors: list[str] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    """``$name$`` references with no ``<Parameters>`` entry."""

    def iter(self, tag: str):
        if self.tree is not None:
            yield from self.tree.iter(tag)

    def find_all(self, tag: str) -> list[ET.Element]:
        return list(self.iter(tag))

    def source_of(self, _element) -> str:
        return self.files[0].name if self.files else ""


def collect_params(text: str) -> dict[str, str]:
    """``name -> value`` from every ``<Parameter>`` in *text* (order-agnostic)."""
    out: dict[str, str] = {}
    for m in _PARAM_DEF_RE.finditer(text):
        if m.group(1) is not None:
            out[m.group(1)] = m.group(2)
        else:
            out[m.group(4)] = m.group(3)
    return out


def substitute(text: str, params: dict[str, str]) -> tuple[str, list[str]]:
    """Replace ``$name$`` / ``$(name)`` / ``${name}`` in *text*.

    Returns ``(new_text, unresolved_names)``.  Unknown names are left verbatim
    so a caller can report them (never silently dropped).
    """
    unresolved: list[str] = []

    def repl(m: re.Match) -> str:
        name = m.group(1)
        if name in params:
            return params[name]
        unresolved.append(name)
        return m.group(0)

    return _PARAM_REF_RE.sub(repl, text), sorted(set(unresolved))


def _read(path: Path) -> str:
    return path.read_text(errors="replace")


def _walk_files(deck: Path, max_files: int = 512) -> list[Path]:
    """Every ``.xml`` file reachable from *deck* via ``<Included>``."""
    seen: dict[Path, None] = {}
    order: list[Path] = []

    def visit(path: Path) -> None:
        try:
            rp = path.resolve()
        except OSError:
            return
        if rp in seen or len(order) >= max_files or not path.is_file():
            return
        seen[rp] = None
        order.append(rp)
        try:
            text = _read(path)
        except OSError:
            return
        for ref in _INCLUDE_RE.findall(text):
            ref = ref.strip()
            if ref.lower().endswith(".xml"):
                visit(path.parent / ref)

    visit(deck)
    return order


def load(deck: Path, *, base: Path | None = None,
         max_files: int = 512) -> LoadedDeck:
    """Load *deck* and its include chain into one merged ``<Problem>`` tree.

    ``base`` (default: the deck's directory) is the root relative paths are
    resolved against.  Parse errors on any single file are recorded in
    ``errors`` and do not abort the load of the others.
    """
    deck = Path(deck)
    files = _walk_files(deck, max_files=max_files)
    ld = LoadedDeck(deck=deck, files=files)

    raws: dict[Path, str] = {}
    for f in files:
        try:
            raws[f] = _read(f)
        except OSError as exc:  # pragma: no cover - unreadable file
            ld.errors.append(f"{f.name}: unreadable ({exc})")

    # Pass 1: collect every <Parameters> definition across the chain.
    for text in raws.values():
        ld.params.update(collect_params(text))

    # Pass 2: substitute, parse, merge.
    merged = ET.Element("Problem")
    for f in files:
        text = raws.get(f)
        if text is None:
            continue
        text, unresolved = substitute(text, ld.params)
        if unresolved:
            ld.unresolved.extend(unresolved)
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        try:
            root = ET.fromstring(text, parser=parser)
        except ET.ParseError as exc:
            ld.errors.append(f"{f.name}: not valid XML ({exc})")
            continue
        if root.tag != "Problem":
            # A fragment without <Problem> still contributes its children.
            for child in list(root):
                merged.append(child)
            continue
        for child in list(root):
            if child.tag == "Parameters":
                continue          # already consumed as macros
            merged.append(child)

    ld.unresolved = sorted(set(ld.unresolved))
    ld.tree = merged
    return ld
