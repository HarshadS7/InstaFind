"""Write a small real PDF whose word positions are known exactly.

Courier is monospaced, so every word's box can be computed without a PDF reader. The demo
index uses this to exercise the viewer's highlight overlay before the real reader exists.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass

from engine.contracts import Word

PAGE_W, PAGE_H = 595.0, 842.0
MARGIN = 72.0
SIZE = 12.0
LEADING = 18.0
CHAR_W = 0.6 * SIZE  # Courier advance width
WRAP = int((PAGE_W - 2 * MARGIN) // CHAR_W)


@dataclass(frozen=True)
class DemoPage:
    heading: str
    body: str


def _layout(page: DemoPage) -> tuple[list[str], list[Word]]:
    lines = [page.heading, "", *textwrap.wrap(page.body, WRAP)]
    words: list[Word] = []
    for row, line in enumerate(lines):
        top = MARGIN + row * LEADING
        col = 0
        for token in line.split(" "):
            if token:
                x0 = MARGIN + col * CHAR_W
                # The baseline sits SIZE below `top`; Courier glyphs rise ~0.63 em above it and
                # drop ~0.2 em below.
                box = (x0, top + SIZE * 0.3, x0 + len(token) * CHAR_W, top + SIZE * 1.25)
                words.append(Word(token, box))
            col += len(token) + 1
    return lines, words


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build(pages: list[DemoPage]) -> tuple[bytes, list[list[Word]]]:
    """The PDF bytes, and each page's word boxes (PDF points, origin top-left)."""
    objects: list[bytes] = []

    def add(body: str | bytes) -> int:
        objects.append(body.encode("latin-1") if isinstance(body, str) else body)
        return len(objects)

    catalog = add("")  # filled in below once the page tree id is known
    tree = add("")
    font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    layouts = [_layout(p) for p in pages]
    kids: list[int] = []
    for lines, _ in layouts:
        ops = [f"BT /F1 {SIZE} Tf {LEADING} TL {MARGIN} {PAGE_H - MARGIN - SIZE} Td"]
        ops += [f"({_escape(line)}) Tj T*" for line in lines]
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(
            add(
                f"<< /Type /Page /Parent {tree} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Resources << /Font << /F1 {font} 0 R >> >> /Contents {content} 0 R >>"
            )
        )
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {tree} 0 R >>".encode()
    refs = " ".join(f"{k} 0 R" for k in kids)
    objects[tree - 1] = f"<< /Type /Pages /Kids [{refs}] /Count {len(kids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        catalog,
        xref,
    )
    return bytes(out), [words for _, words in layouts]
