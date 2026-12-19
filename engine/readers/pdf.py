
from pathlib import Path
from collections.abc import Iterator

import pypdfium2 as pdfium

from engine.contracts import PageRecord, Word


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

                for i, char in enumerate(text):
                    box = text_page.get_charbox(i)

                    if char.isspace():
                        if current_word and current_boxes:
                            x0 = min(b[0] for b in current_boxes)
                            y0 = min(b[1] for b in current_boxes)
                            x1 = max(b[2] for b in current_boxes)
                            y1 = max(b[3] for b in current_boxes)

                            words.append(
                                Word(
                                    text=current_word,
                                    box=(x0, y0, x1, y1)
                                )
                            )

                        current_word = ""
                        current_boxes = []

                    else:
                        current_word += char
                        if box:
                            current_boxes.append(box)

                # Save the final word on the page
                if current_word and current_boxes:
                    x0 = min(b[0] for b in current_boxes)
                    y0 = min(b[1] for b in current_boxes)
                    x1 = max(b[2] for b in current_boxes)
                    y1 = max(b[3] for b in current_boxes)

                    words.append(
                        Word(
                            text=current_word,
                            box=(x0, y0, x1, y1)
                        )
                    )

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
