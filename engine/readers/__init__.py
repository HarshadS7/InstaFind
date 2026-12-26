"""Readers turn a file into PageRecords (contract 4.1)."""

from __future__ import annotations

from collections.abc import Mapping

from engine.index.scheduler import ReadPages
from engine.readers.office import read_docx, read_pptx
from engine.readers.pdf import read_pdf
from engine.readers.text import read_text

READERS: Mapping[str, ReadPages] = {
    "docx": read_docx,
    "md": read_text,
    "pdf": read_pdf,
    "pptx": read_pptx,
    "txt": read_text,
}
"""Lower-case extension -> reader."""
