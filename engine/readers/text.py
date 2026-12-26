"""Reader for plain text and markdown files."""

from __future__ import annotations

import codecs
import re
from collections.abc import Iterator
from pathlib import Path

from engine.contracts import PageRecord
from engine.readers.paging import split_pages

MAX_BYTES = 5 * 1024 * 1024
_HEADING = re.compile(r" {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")


def read_text(path: str | Path) -> Iterator[PageRecord]:
    """Yield virtual pages; markdown pages carry the heading they start under."""
    file = Path(path).resolve()
    with file.open("rb") as handle:
        text = _decode(handle.read(MAX_BYTES)).replace("\r\n", "\n").replace("\r", "\n")
    markdown = file.suffix.lower() == ".md"
    sections = _sections(text) if markdown else [(None, text)]
    pages = ((chapter, page) for chapter, body in sections for page in split_pages(body))
    for page_no, (chapter, page) in enumerate(pages, start=1):
        yield PageRecord(
            doc_path=str(file), page_no=page_no, text=page, page_size=(0.0, 0.0), chapter=chapter
        )


def _decode(data: bytes) -> str:
    """Honour a BOM, then try UTF-8, then the usual Windows code page."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    try:
        # Incremental decoding tolerates a character cut in half by the size cap.
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        return decoder.decode(data, final=len(data) < MAX_BYTES)
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _sections(text: str) -> Iterator[tuple[str | None, str]]:
    """Cut markdown at ATX headings so every page has exactly one chapter."""
    chapter: str | None = None
    fence = ""
    lines: list[str] = []
    for line in text.split("\n"):
        marker = _FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence):
                fence = ""
        elif marker:
            fence = marker[1]
        elif heading := _HEADING.match(line):
            yield chapter, "\n".join(lines)
            chapter, lines = heading[1] or None, []
        lines.append(line)
    yield chapter, "\n".join(lines)
