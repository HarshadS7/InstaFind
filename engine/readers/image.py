"""Reader for image files: one page without text. OCR fills the text in later."""

from __future__ import annotations

from collections.abc import Iterator

from PIL import Image

from engine.contracts import PageRecord

_EXIF_ORIENTATION = 0x0112
_MIN_SIDE = 64  # pixels; smaller files are icons, found by name only


def read_image(path: str) -> Iterator[PageRecord]:
    with Image.open(path) as image:
        width, height = image.size
        if image.getexif().get(_EXIF_ORIENTATION, 1) >= 5:  # stored lying on its side
            width, height = height, width
    if min(width, height) >= _MIN_SIDE:
        size = (float(width), float(height))
        yield PageRecord(path, 1, text="", page_size=size, has_text_layer=False)
