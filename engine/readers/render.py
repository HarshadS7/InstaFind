"""Draw a page or an image file as pixels, for thumbnails and OCR."""

from __future__ import annotations

import os

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from engine.readers.pdfium import LOCK

IMAGE_EXTS = frozenset({"bmp", "gif", "jpeg", "jpg", "png", "tif", "tiff", "webp"})


def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lstrip(".").lower()


def is_image(path: str) -> bool:
    return _ext(path) in IMAGE_EXTS


def can_render(path: str) -> bool:
    return is_image(path) or _ext(path) == "pdf"


def render_page(path: str, page_no: int, max_side: int) -> Image.Image:
    """Page `page_no` (1-based) as RGB, its longer side `max_side` pixels or, for a smaller
    image file, its own size."""
    if is_image(path):
        return _load_image(path, max_side)
    with LOCK:
        document = pdfium.PdfDocument(path)
        try:
            page = document[page_no - 1]
            scale = max_side / max(page.get_size())
            return page.render(scale=scale).to_pil().convert("RGB")  # convert copies the pixels
        finally:
            document.close()


def _load_image(path: str, max_side: int) -> Image.Image:
    with Image.open(path) as image:
        image.draft("RGB", (max_side, max_side))  # lets JPEG skip decoding detail we drop
        image.thumbnail((max_side, max_side))
        return ImageOps.exif_transpose(image).convert("RGB")
