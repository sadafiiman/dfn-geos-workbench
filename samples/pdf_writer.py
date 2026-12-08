#!/usr/bin/env python3
"""Minimal dependency-free PDF writer for the sample-results report.

The workbench ships as *standard library only* (see README), and the tutorial
PDF is built through headless Chrome, which is not present everywhere, so the
sample report carries its own tiny PDF backend: pages, headings, paragraphs,
tables, monospace log blocks, PASS/FAIL chips and *vector* fracture-network
previews (polygons with fill opacity — exactly what ``panel.preview`` draws
as SVG).

Everything is A4 portrait; text uses the PDF standard-14 fonts (Helvetica,
Courier) so nothing has to be embedded.  Content streams are Flate-compressed.

    import sys; sys.path.insert(0, "samples")
    from pdf_writer import PDF
    pdf = PDF(title="My report")
    pdf.h1("Hello")
    pdf.table(["stage", "status"], [["mesh", "PASS"]])
    pdf.save("report.pdf")
"""
from __future__ import annotations

import re
import zlib
from pathlib import Path

# ---------------------------------------------------------------- palette --
INK = "#1c2733"        # body text
MUTED = "#45596b"
BLUE = "#0b4f6c"       # headings / table header
ACCENT = "#16697a"
GREEN = "#1f7a3d"
RED = "#a3331c"
AMBER = "#8a6d00"
RULE = "#c9d4dc"
ZEBRA = "#f4f7f9"
CODE_BG = "#f4f6f8"
CODE_EDGE = "#dbe3e8"

PAGE_W, PAGE_H = 595.27, 841.89          # A4 portrait, points
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 48.0, 48.0, 54.0, 52.0
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R

# Helvetica advance widths (AFM, 1/1000 em) for printable ASCII; Courier is
# exactly 600/1000 em per glyph so it needs no table.
_HELV = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333,
    278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278,
    584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278,
    500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944,
    667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556,
    278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500,
    278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
)
# typographic characters that have no direct WinAnsi glyph -> ASCII stand-ins
_SUBS = {
    "\u2192": "->", "\u2190": "<-", "\u2013": "-", "\u2014": "-",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u00b5": "u", "\u03bc": "u", "\u00b7": "*", "\u2022": "-",
    "\u2713": "OK", "\u2717": "x", "\u2264": "<=", "\u2265": ">=",
    "\u00d7": "x", "\u2248": "~", "\u2026": "...", "\u00a0": " ",
    "\u03a3": "Sum", "\u03b8": "theta", "\u03c6": "phi", "\u21d2": "=>",
    "\u00a7": "#", "\u2718": "x", "\u2028": " ", "\u2029": " ",
}


def _sanitize(text: str) -> str:
    for bad, good in _SUBS.items():
        text = text.replace(bad, good)
    return text.encode("cp1252", "replace").decode("cp1252")


def _esc(text: str) -> str:
    """Escape a string for a PDF literal (after cp1252 sanitisation)."""
    out = []
    for ch in _sanitize(text):
        if ch in "\\()":
            out.append("\\" + ch)
        elif " " <= ch <= "\x7e":
            out.append(ch)
        else:
            out.append(f"\\{ord(ch) & 0xff:03o}")
    return "".join(out)


_WIDTH_CACHE: dict[tuple[str, str], float] = {}


def text_width(text: str, size: float, font: str = "helv") -> float:
    """Approximate rendered width of *text* at *size* points."""
    text = _sanitize(text)
    key = (font, text)
    hit = _WIDTH_CACHE.get(key)
    if hit is None:
        if font.startswith("courier"):
            hit = 600.0 * len(text)
        else:
            bold = "bold" in font
            total = 0.0
            for ch in text:
                o = ord(ch)
                total += _HELV[o - 32] if 32 <= o <= 126 else 556
            if bold:
                total = total * 1.075 + 22 * len(text)
            hit = total
        _WIDTH_CACHE[key] = hit
    return hit * size / 1000.0


def _wrap(text: str, size: float, width: float, font: str = "helv") \
        -> list[str]:
    words = _sanitize(str(text)).split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for word in words[1:]:
        trial = cur + " " + word
        if text_width(trial, size, font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def _hex_rgb(color: str) -> tuple[float, float, float]:
    color = (color or "#000000").lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    return tuple(int(color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


_FONTS = {
    "F1": "Helvetica",
    "F2": "Helvetica-Bold",
    "F3": "Helvetica-Oblique",
    "F4": "Courier",
    "F5": "Courier-Bold",
}
_FONT_OF = {"helv": "F1", "helvbold": "F2", "helvobl": "F3",
            "courier": "F4", "courierbold": "F5"}


class PDF:
    """A page-based PDF document with a simple top-down layout cursor."""

    def __init__(self, title: str = "", subject: str = "", footer: str = ""):
        self.title = title
        self.subject = subject
        self.footer_text = footer or title
        self.pages: list[list[str]] = []      # content ops per page
        self._ops: list[str] | None = None
        self._draw: list[str] = []            # buffered vector ops
        self.y = 0.0
        self.page_num = 0
        self._gs_fill: dict[float, str] = {}
        self._gs_stroke: dict[float, str] = {}
        self._start_page()

    # ------------------------------------------------------------ plumbing --
    def _start_page(self) -> None:
        if self._ops is not None:
            self._footer_ops()
        self._flush_vector()
        self.pages.append([])
        self._ops = self.pages[-1]
        self.page_num += 1
        self.y = PAGE_H - MARGIN_T

    def page_break(self) -> None:
        self._start_page()

    def cursor(self) -> float:
        return self.y

    def sp(self, pts: float) -> None:
        self.y -= pts

    def ensure(self, needed: float, poll: float = 0.0) -> None:
        """Page-break unless *needed* points fit above the bottom margin."""
        if self.y - needed < MARGIN_B + poll:
            self._start_page()

    def _footer_ops(self) -> None:
        y = MARGIN_B - 8
        ops = self._ops
        if ops is None:
            return
        ops.append(f"0.55 0.62 0.68 RG 0.6 w {MARGIN_L} {y + 11:.2f} m "
                   f"{PAGE_W - MARGIN_R} {y + 11:.2f} l S")
        ops.append(f"BT /F1 7.5 Tf 0.35 0.42 0.48 rg {MARGIN_L} {y:.2f} Td "
                   f"({_esc(self.footer_text)}) Tj ET")
        num = f"Page {self.page_num}"
        nx = PAGE_W - MARGIN_R - text_width(num, 7.5)
        ops.append(f"BT /F1 7.5 Tf 0.35 0.42 0.48 rg {nx:.2f} {y:.2f} Td "
                   f"({_esc(num)}) Tj ET")

    # ------------------------------------------------------------ headings --
    def h1(self, text: str, color: str = BLUE) -> None:
        self.ensure(50)
        self.sp(2)
        self._text(text, 17.5, "helvbold", color)
        self.sp(17.5 * 1.32)
        self._rule(color, 1.6)
        self.sp(9)

    def h2(self, text: str, color: str = BLUE) -> None:
        self.ensure(32)
        self.sp(4)
        self._text(text, 13, "helvbold", color)
        self.sp(13 * 1.32)

    def h3(self, text: str, color: str = ACCENT) -> None:
        self.ensure(26)
        self.sp(3)
        self._text(text, 10.5, "helvbold", color)
        self.sp(10.5 * 1.32)

    def para(self, text: str, size: float = 9.3, color: str = INK,
             font: str = "helv", indent: float = 0.0) -> None:
        for line in _wrap(text, size, CONTENT_W - indent, font):
            self.ensure(size * 1.5)
            self._text(line, size, font, color, x=MARGIN_L + indent)
            self.sp(size * 1.42)
        self.sp(1.5)

    def muted(self, text: str, size: float = 8.3, indent: float = 0.0) -> None:
        self.para(text, size=size, color=MUTED, indent=indent)

    def bullets(self, items: list, size: float = 9.3, color: str = INK) -> None:
        for item in items:
            self.ensure(size * 1.6)
            self._text("-", size, "helvbold", color, x=MARGIN_L + 2)
            first = True
            for line in _wrap(item, size, CONTENT_W - 14):
                if not first:
                    self.ensure(size * 1.5)
                self._text(line, size, "helv", color, x=MARGIN_L + 14)
                self.sp(size * 1.42)
                first = False
        self.sp(2)

    def rule(self, color: str = RULE, width: float = 0.8) -> None:
        self.ensure(7)
        self._rule(color, width)
        self.sp(7)

    @staticmethod
    def chip(ok: bool | None) -> tuple[str, str]:
        """(label, colour) for a tri-state status."""
        if ok is True:
            return "PASS", GREEN
        if ok is False:
            return "FAIL", RED
        return "SKIP", AMBER

    def status(self, ok: bool | None, note: str = "") -> None:
        label, color = self.chip(ok)
        self.ensure(13)
        self._text(f"{label}  {note}".rstrip(), 9.5, "helvbold", color)
        self.sp(14)

    # -------------------------------------------------------------- tables --
    def table(self, headers: list, rows: list, widths: list | None = None,
              size: float = 8.3, header_size: float | None = None,
              aligns: list | None = None) -> None:
        """Bordered table: coloured header row, zebra body, wrapped cells.

        Column widths may be passed in points; otherwise they are estimated
        from the content and stretched to the full content width.
        """
        ncols = len(headers) or max((len(r) for r in rows), default=0)
        if not ncols:
            return
        headers = [str(h) for h in list(headers) + [""] * ncols][:ncols]
        rows = [[str(c) for c in list(r) + [""] * ncols][:ncols] for r in rows]
        aligns = (aligns or ["l"] * ncols)[:ncols]
        header_size = header_size or size

        if not widths:
            weights = []
            for c in range(ncols):
                cells = [headers[c], headers[c]]
                cells += [r[c] for r in rows]
                weights.append(max(
                    (text_width(t, size) for t in cells), default=12.0))
            total = sum(weights)
            widths = [CONTENT_W * w / total for w in weights]
            widths[-1] += CONTENT_W - sum(widths)
            # no column may end up narrower than its own header
            for c in range(ncols):
                need = text_width(headers[c], header_size, "helvbold") + 10
                if widths[c] < need:
                    donor = max(range(ncols),
                                key=lambda i: widths[i] if i != c else -1)
                    widths[donor] -= need - widths[c]
                    widths[c] = need

        def row_height(vals: list, is_head: bool) -> tuple[float, list]:
            fsize = header_size if is_head else size
            font = "helvbold" if is_head else "helv"
            lh = fsize * 1.38
            cell_lines = [_wrap(v, fsize, widths[c] - 6, font)[:6]
                          for c, v in enumerate(vals)]
            height = max(
                [lh * max(len(ls) for ls in cell_lines) + 4.5,
                 fsize * 2.0])
            return height, cell_lines

        def draw_row(vals: list, y: float, is_head: bool,
                     zebra: bool) -> float:
            height, cell_lines = row_height(vals, is_head)
            fsize = header_size if is_head else size
            font = "helvbold" if is_head else "helv"
            fam = _FONT_OF[font]
            bg = BLUE if is_head else (ZEBRA if zebra else "#ffffff")
            r, g, b = _hex_rgb(bg)
            tr, tg, tb = _hex_rgb("#ffffff" if is_head else INK)
            self._draw.append(
                f"{r:.3f} {g:.3f} {b:.3f} rg {MARGIN_L:.2f} "
                f"{round(y - height, 2):.2f} {CONTENT_W:.2f} "
                f"{round(height, 2):.2f} re f")
            for c, lines in enumerate(cell_lines):
                x = MARGIN_L + sum(widths[:c]) + 3
                if aligns[c] == "r":
                    x = MARGIN_L + sum(widths[:c]) + widths[c] - 3 - max(
                        (text_width(l, fsize, font) for l in lines),
                        default=0.0)
                elif aligns[c] == "c":
                    x = (MARGIN_L + sum(widths[:c]) + widths[c] / 2 - max(
                        (text_width(l, fsize, font) for l in lines),
                        default=0.0) / 2)
                ty = y - 3.2 - fsize
                for line in lines:
                    self._draw.append(
                        f"BT /{fam} {fsize:.2f} Tf {tr:.3f} {tg:.3f} "
                        f"{tb:.3f} rg {x:.2f} {round(ty, 2):.2f} Td "
                        f"({_esc(line)}) Tj ET")
                    ty -= fsize * 1.38
            # horizontal borders + verticals for this row
            self._draw.append(
                f"0.72 0.78 0.83 RG 0.55 w {MARGIN_L:.2f} "
                f"{round(y, 2):.2f} m {MARGIN_L + CONTENT_W:.2f} "
                f"{round(y, 2):.2f} l S "
                f"{MARGIN_L:.2f} {round(y - height, 2):.2f} m "
                f"{MARGIN_L + CONTENT_W:.2f} {round(y - height, 2):.2f} l S")
            x = MARGIN_L
            for w in list(widths) + [0.0]:
                self._draw.append(
                    f"{x:.2f} {round(y, 2):.2f} m {x:.2f} "
                    f"{round(y - height, 2):.2f} l S")
                x += w
            return height

        head_h, _ = row_height(headers, True)
        first_h = row_height(rows[0], False)[0] if rows else size * 2
        self.ensure(head_h + first_h + 4, poll=2)
        y = self.y
        y -= draw_row(headers, y, True, False)
        self._flush_vector()
        for ri, row in enumerate(rows):
            h, _ = row_height(row, False)
            if y - h < MARGIN_B:
                self._start_page()
                y = self.y
                y -= draw_row(headers, y, True, False)
                self._flush_vector()
            y -= draw_row(row, y, False, ri % 2 == 1)
            self._flush_vector()
        self.y = y - 10

    # ------------------------------------------------------- code / logs --
    def mono(self, text: str, size: float = 6.9, max_lines: int | None = None,
             title: str = "") -> None:
        """Monospace block on a light background; long blocks split."""
        lines = str(text).rstrip("\n").split("\n")
        if max_lines and len(lines) > max_lines:
            hidden = len(lines) - max_lines
            lines = lines[:max_lines]
            lines.append(f"... ({hidden} more lines)")
        if title:
            self.ensure(15)
            self._text(title, 8.2, "helvbold", MUTED)
            self.sp(8.2 * 1.4)
        line_h = size * 1.34
        max_chars = max(int((CONTENT_W - 8) / (size * 0.6)) - 1, 20)

        def draw_chunk(chunk: list[str], y_top: float) -> float:
            height = line_h * len(chunk) + 5
            r, g, b = _hex_rgb(CODE_BG)
            self._draw.append(
                f"{r:.3f} {g:.3f} {b:.3f} rg {MARGIN_L:.2f} "
                f"{round(y_top - height, 2):.2f} {CONTENT_W:.2f} "
                f"{round(height, 2):.2f} re f")
            r, g, b = _hex_rgb(CODE_EDGE)
            self._draw.append(
                f"{r:.3f} {g:.3f} {b:.3f} RG 0.5 w {MARGIN_L:.2f} "
                f"{round(y_top - height, 2):.2f} {CONTENT_W:.2f} "
                f"{round(height, 2):.2f} re S")
            ty = y_top - line_h + 1.5
            for line in chunk:
                self._draw.append(
                    f"BT /F4 {size:.2f} Tf 0.12 0.16 0.2 rg "
                    f"{MARGIN_L + 4:.2f} {round(ty, 2):.2f} Td "
                    f"({_esc(line[:max_chars])}) Tj ET")
                ty -= line_h
            self._flush_vector()
            return height

        chunk: list[str] = []
        y_top = self.y + 2
        for line in lines:
            if y_top - line_h * (len(chunk) + 1) < MARGIN_B:
                self.y = y_top
                draw_chunk(chunk, y_top)
                self._start_page()
                chunk, y_top = [], self.y + 2
            chunk.append(line)
        self.y = y_top
        height = draw_chunk(chunk, y_top)
        self.y = y_top - height - 8

    # ---------------------------------------------------- vector previews --
    def svg_preview(self, svg: str, width: float, x: float | None = None,
                    y: float | None = None) -> float:
        """Draw one ``panel.preview`` SVG string as vector polygons.

        Returns the height used.  The SVGs carry their world-coordinates
        viewBox, so this only re-scales polygons into PDF space (Y flipped)
        and reproduces fill / stroke / opacity.
        """
        m = re.search(r'viewBox="([-\d.eE+ ]+)"', svg)
        if not m:
            return 0.0
        vx, vy, vw, vh = (float(t) for t in m.group(1).split())
        scale = width / vw
        height = vh * scale
        left = x if x is not None else MARGIN_L
        top = y if y is not None else self.y
        bottom = top - height
        r, g, b = _hex_rgb("#fafafa")
        self._draw.append(
            f"{r:.3f} {g:.3f} {b:.3f} rg {left:.2f} {bottom:.2f} "
            f"{width:.2f} {round(height, 2):.2f} re f")

        def tx(px: float) -> float:
            return left + (px - vx) * scale

        def ty(py: float) -> float:
            return bottom + (vh - (py - vy)) * scale

        for attrs_s in re.findall(r"<polygon ([^>]+?)/>", svg):
            attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs_s))
            if "points" not in attrs:
                continue
            pts = []
            for pair in attrs["points"].split():
                px_s, _, py_s = pair.partition(",")
                pts.append((tx(float(px_s)), ty(float(py_s))))
            if len(pts) < 3:
                continue
            path = (f"{pts[0][0]:.2f} {pts[0][1]:.2f} m "
                    + " ".join(f"{px:.2f} {py:.2f} l" for px, py in pts[1:])
                    + " h")
            fill = attrs.get("fill", "none")
            stroke = attrs.get("stroke", "none")
            pre = ""
            if fill != "none":
                fo = float(attrs.get("fill-opacity", "1") or 1)
                if fo < 1.0:
                    pre += f"/{self._gs(fo, True)} gs "
                r, g, b = _hex_rgb(fill)
                self._draw.append(
                    f"q {pre}{r:.3f} {g:.3f} {b:.3f} rg {path} f Q")
            if stroke != "none":
                so = float(attrs.get("stroke-opacity", "1") or 1)
                pre = f"/{self._gs(so, False)} gs " if so < 1.0 else ""
                r, g, b = _hex_rgb(stroke)
                sw = max(float(attrs.get("stroke-width", "1") or 1) * scale,
                         0.15)
                self._draw.append(
                    f"q {pre}{r:.3f} {g:.3f} {b:.3f} RG {sw:.3f} w {path} s Q")
        self._flush_vector()
        return height

    def svg_row(self, svgs: list, width_each: float, gap: float = 10.0,
                captions: list | None = None) -> None:
        """Several previews side by side at the current cursor."""
        n = len(svgs)
        w = min(width_each, (CONTENT_W - gap * (n - 1)) / n)
        needed = max((self._svg_height(s, w) for s in svgs), default=0.0)
        self.ensure(needed + (14 if captions else 4))
        x = MARGIN_L
        top = self.y
        for s in svgs:
            self.svg_preview(s, w, x=x, y=top)
            x += w + gap
        self.y = top - needed
        if captions:
            x = MARGIN_L
            for cap in captions:
                self._text_at(cap, x, self.y - 9, size=7.8, color=MUTED,
                              center_w=w)
                x += w + gap
            self.sp(12)
        self.sp(4)

    def _svg_height(self, svg: str, width: float) -> float:
        m = re.search(r'viewBox="([-\d.eE+ ]+)"', svg)
        if not m:
            return 0.0
        _, _, vw, vh = (float(t) for t in m.group(1).split())
        return vh * (width / vw)

    def _text_at(self, text: str, x: float, y: float, size: float = 9.0,
                 color: str = INK, font: str = "helv",
                 center_w: float | None = None) -> None:
        if center_w is not None:
            x += max((center_w - text_width(text, size, font)) / 2, 0.0)
        fam = _FONT_OF[font]
        r, g, b = _hex_rgb(color)
        ops = self._ops
        if ops is None:
            return
        ops.append(
            f"BT /{fam} {size:.2f} Tf {r:.3f} {g:.3f} {b:.3f} rg "
            f"{x:.2f} {round(y, 2):.2f} Td ({_esc(text)}) Tj ET")

    # ---------------------------------------------------------------- save --
    def save(self, path: str | Path) -> Path:
        if self._ops is not None:
            self._footer_ops()
        self._flush_vector()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        objs: list[bytes] = []

        def add(data: bytes) -> int:
            objs.append(data)
            return len(objs)

        def stream(content: str) -> int:
            raw = zlib.compress(content.encode("latin-1"))
            return add(f"<< /Length {len(raw)} /Filter /FlateDecode >>"
                       .encode() + b"\nstream\n" + raw + b"\nendstream")

        font_ids = {k: add(
            f"<< /Type /Font /Subtype /Type1 /BaseFont /{v} "
            f"/Encoding /WinAnsiEncoding >>".encode())
            for k, v in _FONTS.items()}
        gs_ids = {}
        gs_defs: dict[float, tuple[str, str]] = {}
        for alpha, name in self._gs_fill.items():
            gs_defs[alpha] = ("ca", name)
        for alpha, name in self._gs_stroke.items():
            gs_defs.setdefault(alpha, ("CA", name))
        for alpha, (mode, name) in sorted(gs_defs.items()):
            gs_ids[name] = add(
                f"<< /Type /ExtGState /{mode} {alpha:.4f} >>".encode())

        content_ids = [stream("\n".join(ops)) for ops in self.pages]

        # numbers for the page objects are known before they are created
        page_ids = list(range(len(objs) + 1,
                              len(objs) + 1 + len(self.pages)))
        pages_id = len(objs) + 1 + len(self.pages)
        res = ("<< /Font << " + " ".join(
            f"/{k} {font_ids[k]} 0 R" for k in sorted(font_ids)) + " >>"
            + ("/ExtGState << " + " ".join(
                f"/{n} {gs_ids[n]} 0 R" for n in sorted(gs_ids)) + " >>"
               if gs_ids else "") + " >>")
        for pid, cid in zip(page_ids, content_ids):
            add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 "
                f"{PAGE_W:.2f} {PAGE_H:.2f}] /Resources {res} /Contents "
                f"{cid} 0 R >>".encode())
        add(f"<< /Type /Pages /Kids [{' '.join(str(i) + ' 0 R' for i in page_ids)}] "
            f"/Count {len(page_ids)} >>".encode())
        info_id = add(
            f"<< /Title ({_esc(self.title)}) /Subject "
            f"({_esc(self.subject)}) /Producer "
            f"(dfn-geos-workbench samples/pdf_writer.py) >>".encode())
        cat_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = {}
        for oid, data in enumerate(objs, start=1):
            offsets[oid] = len(out)
            out += f"{oid} 0 obj\n".encode() + data + b"\nendobj\n"
        xref_at = len(out)
        n = len(objs) + 1
        out += f"xref\n0 {n}\n".encode() + b"0000000000 65535 f \n"
        for oid in range(1, n):
            out += f"{offsets.get(oid, 0):010d} 00000 n \n".encode()
        out += (f"trailer\n<< /Size {n} /Root {cat_id} 0 R /Info "
                f"{info_id} 0 R >>\nstartxref\n{xref_at}\n%%EOF\n").encode()
        path.write_bytes(bytes(out))
        return path

    # ------------------------------------------------------------ internals --
    def _text(self, text: str, size: float, font: str, color: str,
              x: float | None = None) -> None:
        self._text_at(text, MARGIN_L if x is None else x,
                      self.y - size, size=size, color=color, font=font)

    def _rule(self, color: str, width: float) -> None:
        r, g, b = _hex_rgb(color)
        self._ops.append(
            f"{r:.3f} {g:.3f} {b:.3f} RG {width} w {MARGIN_L} "
            f"{round(self.y, 2)} m {PAGE_W - MARGIN_R} "
            f"{round(self.y, 2):.2f} l S")

    def _gs(self, alpha: float, fill: bool) -> str:
        table = self._gs_fill if fill else self._gs_stroke
        name = table.get(alpha)
        if not name:
            kind = "GSf" if fill else "GSs"
            name = f"{kind}{len(table) + 1}"
            table[alpha] = name
        return name

    def _flush_vector(self) -> None:
        if self._draw and self._ops is not None:
            self._ops.extend(self._draw)
        self._draw = []
