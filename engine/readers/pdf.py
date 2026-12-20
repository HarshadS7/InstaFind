from pathlib import Path
from collections.abc import Iterator

import pypdfium2 as pdfium

from engine.contracts import PageRecord, Word


def _make_word(text: str, boxes: list, page_height: float) -> Word | None:
    """Build one Word from its characters' boxes.

    pypdfium2 boxes are (left, bottom, right, top) measured from the
    BOTTOM of the page. Word.box is (x0, top, x1, bottom) measured from
    the TOP of the page, so we flip the y values.
    """
    if not text or not boxes:
        return None

    left = min(b[0] for b in boxes)
    bottom = min(b[1] for b in boxes)
    right = max(b[2] for b in boxes)
    top = max(b[3] for b in boxes)

    return Word(text=text, box=(left, page_height - top, right, page_height - bottom))


def read_pdf(file_path: str | Path) -> Iterator[PageRecord]:
    """
    Extract text and word positions from every page of a PDF.
    Page numbers are 1-based.
    """
    path = str(Path(file_path).resolve())
    document = pdfium.PdfDocument(path)

    try:
        for page_index in range(len(document)):
            page = document[page_index]
            text_page = page.get_textpage()

            try:
                text = text_page.get_text_range()
                width, height = page.get_size()

                words = []
                current_word = ""
                current_boxes = []

                # A trailing space makes the loop close the last word too,
                # so no second copy of the closing code is needed.
                for i, char in enumerate(text + " "):
                    if char.isspace():
                        word = _make_word(current_word, current_boxes, height)
                        if word:
                            words.append(word)
                        current_word = ""
                        current_boxes = []
                    else:
                        current_word += char
                        box = text_page.get_charbox(i)
                        if box:
                            current_boxes.append(box)

                yield PageRecord(
                    doc_path=path,
                    page_no=page_index + 1,
                    text=text,
                    page_size=(width, height),
                    words=tuple(words),
                    image_boxes=(),
                    has_text_layer=bool(text.strip()),
                )
            finally:
                text_page.close()
                page.close()
    finally:
        document.close()
