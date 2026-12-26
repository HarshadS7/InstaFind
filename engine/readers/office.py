"""DOCX and PPTX readers using only the standard library, to keep the installer small."""

from __future__ import annotations

import posixpath
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from engine.contracts import PageRecord
from engine.readers.paging import PAGE_WORDS, split_pages

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


def read_docx(path: str | Path) -> Iterator[PageRecord]:
    """Yield pages as Word last laid them out, further split when one is very long."""
    file = Path(path).resolve()
    with ZipFile(file) as archive:
        body = _xml(archive, "word/document.xml").find(f"{_W}body")
    if body is None:
        raise ValueError(f"no document body in {file}")
    return _records(file, _resplit(_docx_pages(body)))


def read_pptx(path: str | Path) -> Iterator[PageRecord]:
    """Yield one page per slide, in the order the presentation shows them."""
    file = Path(path).resolve()
    with ZipFile(file) as archive:
        slides = [_slide(archive, name) for name in _slide_names(archive)]
    return _records(file, iter(slides))


def _records(file: Path, pages: Iterator[tuple[str | None, str]]) -> Iterator[PageRecord]:
    for page_no, (chapter, text) in enumerate(pages, start=1):
        yield PageRecord(
            doc_path=str(file), page_no=page_no, text=text, page_size=(0.0, 0.0), chapter=chapter
        )


def _xml(archive: ZipFile, name: str) -> ET.Element:
    return ET.fromstring(archive.read(name))


def _walk(element: ET.Element) -> Iterator[ET.Element]:
    """Document-order walk that skips the duplicate fallback copy of text boxes."""
    yield element
    for child in element:
        if child.tag != _FALLBACK:
            yield from _walk(child)


def _resplit(pages: Iterator[tuple[str | None, str]]) -> Iterator[tuple[str | None, str]]:
    """Documents never laid out by Word have no break marks, so cap the page length."""
    for chapter, text in pages:
        if len(text.split()) <= 2 * PAGE_WORDS:
            yield chapter, text
        else:
            yield from ((chapter, part) for part in split_pages(text))


def _docx_pages(body: ET.Element) -> Iterator[tuple[str | None, str]]:
    """Group body text (tables included) into pages, noting the heading each starts under."""
    heading: str | None = None
    chapter: str | None = None
    parts: list[str] = []
    has_text = False
    for paragraph in (e for e in _walk(body) if e.tag == f"{_W}p"):
        if _is_heading(paragraph):
            heading = _docx_text(paragraph).strip() or heading
        for element in _own(paragraph):
            # Two marks for one break find no text in between, so they count once.
            if _is_page_break(element):
                if has_text:
                    yield chapter, "".join(parts).strip()
                    parts, has_text = [], False
                continue
            piece = _piece(element)
            if piece.strip() and not has_text:
                chapter, has_text = heading, True
            parts.append(piece)
        parts.append("\n")
    if has_text:
        yield chapter, "".join(parts).strip()


def _own(paragraph: ET.Element) -> Iterator[ET.Element]:
    """Elements of one paragraph, leaving nested text-box paragraphs to their own turn."""
    for child in paragraph:
        if child.tag not in (f"{_W}p", _FALLBACK):
            yield child
            yield from _own(child)


def _is_page_break(element: ET.Element) -> bool:
    if element.tag == f"{_W}lastRenderedPageBreak":
        return True
    return element.tag == f"{_W}br" and element.get(f"{_W}type") == "page"


def _piece(element: ET.Element) -> str:
    if element.tag == f"{_W}t":
        return element.text or ""
    if element.tag == f"{_W}tab":
        # A w:tab with a position is a tab-stop definition, not a typed tab.
        return "" if element.get(f"{_W}pos") else "\t"
    return "\n" if element.tag in (f"{_W}br", f"{_W}cr") else ""


def _docx_text(paragraph: ET.Element) -> str:
    return "".join(_piece(e) for e in _own(paragraph) if not _is_page_break(e))


def _is_heading(paragraph: ET.Element) -> bool:
    style = paragraph.find(f"{_W}pPr/{_W}pStyle")
    name = "" if style is None else style.get(f"{_W}val", "")
    return name.lower().startswith(("heading", "title"))


def _rels(archive: ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """Map relationship id to (type, archive path) for one package part."""
    folder, name = posixpath.split(part)
    try:
        root = _xml(archive, f"{folder}/_rels/{name}.rels")
    except KeyError:  # a part without relationships has no rels file
        return {}
    return {
        rel.get("Id", ""): (
            rel.get("Type", ""),
            posixpath.normpath(posixpath.join("/", folder, rel.get("Target", ""))).lstrip("/"),
        )
        for rel in root
    }


def _slide_names(archive: ZipFile) -> list[str]:
    main = "ppt/presentation.xml"
    rels = _rels(archive, main)
    ids = _xml(archive, main).iterfind(f"{_P}sldIdLst/{_P}sldId")
    return [rels[slide.get(f"{_R}id", "")][1] for slide in ids]


def _slide(archive: ZipFile, name: str) -> tuple[str | None, str]:
    """Return (title, slide text followed by speaker notes)."""
    slide = _xml(archive, name)
    lines = _a_lines(slide)
    for kind, target in _rels(archive, name).values():
        if kind.endswith("/notesSlide"):
            lines += _note_lines(_xml(archive, target))
    return _title(slide), "\n".join(lines)


def _a_lines(element: ET.Element) -> list[str]:
    """One line per DrawingML paragraph that has text."""
    lines = []
    for paragraph in (e for e in _walk(element) if e.tag == f"{_A}p"):
        line = "".join(
            "\n" if e.tag == f"{_A}br" else e.text or ""
            for e in paragraph.iter()
            if e.tag in (f"{_A}t", f"{_A}br")
        ).strip()
        if line:
            lines.append(line)
    return lines


def _shapes(root: ET.Element, *kinds: str) -> Iterator[ET.Element]:
    """Shapes whose placeholder type is one of kinds."""
    for shape in root.iter(f"{_P}sp"):
        holder = shape.find(f"{_P}nvSpPr/{_P}nvPr/{_P}ph")
        if holder is not None and holder.get("type") in kinds:
            yield shape


def _note_lines(notes: ET.Element) -> list[str]:
    """Only the body placeholder: the rest is the slide number and thumbnail."""
    return [line for shape in _shapes(notes, "body") for line in _a_lines(shape)]


def _title(slide: ET.Element) -> str | None:
    for shape in _shapes(slide, "title", "ctrTitle"):
        if title := " ".join(_a_lines(shape)):
            return title
    return None
