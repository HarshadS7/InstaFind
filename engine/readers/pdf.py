"""PDF reader: text, word boxes, picture boxes and chapter names of every page."""

from __future__ import annotations

import bisect
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator
from ctypes import c_int
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from engine.contracts import BBox, PageRecord, Word
from engine.geometry import area, cluster, union
from engine.readers.pdfium import LOCK

ToTopLeft = Callable[[tuple[float, float, float, float]], BBox]

_LINE_HYPHENS = frozenset("\x02\ufffe")  # PDFium's marks for a word split over two lines
_PICTURES = (
    pdfium_c.FPDF_PAGEOBJ_IMAGE,
    pdfium_c.FPDF_PAGEOBJ_FORM,
    pdfium_c.FPDF_PAGEOBJ_PATH,
    pdfium_c.FPDF_PAGEOBJ_SHADING,
)
_PICTURE_GAP = 10.0  # points; the parts of one drawing are closer together than this
_MIN_PICTURE = 40.0  # points; anything smaller is an icon, a bullet or a rule
_MAX_COVER = 0.9  # share of the page; anything larger is a background or a scan
_FEW_WORDS = 12  # a scanning app's stamp, not a real text layer


def read_pdf(file_path: str | Path) -> Iterator[PageRecord]:
    """Yield every page in order. Page numbers are 1-based."""
    path = str(file_path)
    with LOCK:
        document = pdfium.PdfDocument(path)
        starts, titles = _chapters(document)
        count = len(document)
    try:
        for index in range(count):
            at = bisect.bisect_right(starts, index) - 1
            with LOCK:
                record = _read_page(document, index, path, titles[at] if at >= 0 else None)
            yield record
    finally:
        with LOCK:
            document.close()


def _read_page(
    document: pdfium.PdfDocument, index: int, path: str, chapter: str | None
) -> PageRecord:
    page = document[index]
    try:
        size = page.get_size()
        to_top_left = _converter(page, size)
        text, words = _read_words(page, to_top_left)
        drawn = [to_top_left(o.get_bounds()) for o in page.get_objects(_PICTURES, max_depth=1)]
        is_scan = any(area(b) > _MAX_COVER * area((0, 0, *size)) for b in drawn)
        return PageRecord(
            doc_path=path,
            page_no=index + 1,
            text=text,
            page_size=size,
            words=words,
            image_boxes=_pictures(drawn, size),
            has_text_layer=len(words) >= (_FEW_WORDS if is_scan else 1),
            chapter=chapter,
        )
    finally:
        page.close()


def _converter(page: pdfium.PdfPage, size: tuple[float, float]) -> ToTopLeft:
    """PDF user space (origin bottom-left, before cropping and rotation) to the page as shown.

    PDFium does the maths, so rotated and cropped pages line up with what pdf.js draws.
    """
    scale = 100  # PDFium answers in whole pixels, so ask for hundredths of a point
    width, height = (round(side * scale) for side in size)

    def point(x: float, y: float) -> tuple[float, float]:
        px, py = c_int(), c_int()
        pdfium_c.FPDF_PageToDevice(page, 0, 0, width, height, 0, x, y, px, py)
        return px.value / scale, py.value / scale

    def convert(box: tuple[float, float, float, float]) -> BBox:
        (xa, ya), (xb, yb) = point(box[0], box[1]), point(box[2], box[3])
        return min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)

    return convert


def _read_words(page: pdfium.PdfPage, to_top_left: ToTopLeft) -> tuple[str, tuple[Word, ...]]:
    """The page's text and its words. A word hyphenated over two lines is one word in the text
    and gets one box per line."""
    textpage = page.get_textpage()
    out: list[str] = []
    words: list[Word] = []
    chars: list[str] = []
    parts: list[list[tuple[float, float, float, float]]] = [[]]  # char boxes, one list per line

    def close_word() -> None:
        word = _clean("".join(chars))
        if word:
            out.append(word)
            boxes = (to_top_left(union(part)) for part in parts if part)
            words.extend(Word(word, box) for box in boxes if area(box) > 0)
        chars.clear()
        parts[:] = [[]]

    try:
        joining = False
        # Going by character index keeps letters and boxes in step; PDFium's own string can
        # leave characters out.
        for i in range(textpage.count_chars()):
            char = chr(pdfium_c.FPDFText_GetUnicode(textpage, i))
            if char in _LINE_HYPHENS:
                joining = True
                parts.append([])
            elif char.isspace():
                if not joining:
                    close_word()
                    out.append("\n" if char == "\n" else " ")
            elif char != "\0":
                joining = False
                chars.append(char)
                parts[-1].append(textpage.get_charbox(i))
        close_word()
    finally:
        textpage.close()
    return "".join(out).strip(), tuple(words)


def _clean(word: str) -> str:
    """Join surrogate pairs and unfold ligatures, so typing "file" finds a typeset "ﬁle"."""
    word = word.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return unicodedata.normalize("NFKC", word).strip()


def _pictures(drawn: list[BBox], size: tuple[float, float]) -> tuple[BBox, ...]:
    """Boxes of the images and drawings on the page, with the parts of a drawing merged."""
    page = (0.0, 0.0, *size)
    marks = [
        (max(b[0], 0.0), max(b[1], 0.0), min(b[2], size[0]), min(b[3], size[1]))
        for b in drawn
        if area(b) <= _MAX_COVER * area(page) and not _is_rule(b, size)
    ]
    return tuple(
        box
        for box in cluster(marks, _PICTURE_GAP)
        if min(box[2] - box[0], box[3] - box[1]) >= _MIN_PICTURE
    )


def _is_rule(box: BBox, size: tuple[float, float]) -> bool:
    """A line across the page, as under a header. It would tie separate drawings together."""
    return box[3] - box[1] < 3 and box[2] - box[0] > size[0] / 2


def _chapters(document: pdfium.PdfDocument) -> tuple[list[int], list[str]]:
    """First page (0-based) and title of each chapter in the outline, in page order.

    Chapters are the outermost outline level with more than one entry: many books nest
    everything under a single entry holding the book's title.
    """
    entries: list[tuple[int, int, str]] = []
    for mark in document.get_toc():
        dest = mark.get_dest()
        index = dest.get_index() if dest else None
        title = " ".join(mark.get_title().split())
        if index is not None and title:
            entries.append((index, mark.level, title))
    per_level = Counter(level for _, level, _ in entries)
    wanted = next((lv for lv in sorted(per_level) if per_level[lv] > 1), min(per_level, default=0))
    chapters = sorted(((i, t) for i, level, t in entries if level == wanted), key=lambda c: c[0])
    return [i for i, _ in chapters], [t for _, t in chapters]
