"""Readers turn a file into PageRecords (contract 4.1)."""

from __future__ import annotations

from collections.abc import Mapping

from engine.contracts import ReadPages
from engine.readers.image import read_image
from engine.readers.office import read_docx, read_pptx
from engine.readers.pdf import read_pdf
from engine.readers.render import IMAGE_EXTS
from engine.readers.text import read_text

READERS: Mapping[str, ReadPages] = {
    "docx": read_docx,
    "md": read_text,
    "pdf": read_pdf,
    "pptx": read_pptx,
    "txt": read_text,
    **dict.fromkeys(IMAGE_EXTS, read_image),
}
"""Lower-case extension -> reader."""
