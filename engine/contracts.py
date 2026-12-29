"""Shared data types passed between engine modules and the app (docs/plan.md, section 4).

Every workstream builds against these types, so change them only by agreement.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum

BBox = tuple[float, float, float, float]
"""(x0, y0, x1, y1) in PDF points, page coordinates, origin top-left."""


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    box: BBox


@dataclass(frozen=True, slots=True)
class PageRecord:
    """One page of a document, as produced by a reader (contract 4.1)."""

    doc_path: str
    page_no: int  # 1-based
    text: str
    page_size: tuple[float, float]
    words: tuple[Word, ...] = ()
    image_boxes: tuple[BBox, ...] = ()
    has_text_layer: bool = True
    chapter: str | None = None


ReadPages = Callable[[str], Iterable[PageRecord]]
"""A reader (contract 4.1): file path -> its pages."""


@dataclass(frozen=True, slots=True)
class FileRecord:
    """One file found on disk, as produced by the scanner (contract 4.2)."""

    path: str
    name: str
    ext: str
    size: int
    mtime: float
    folder: str


class ScanEventKind(StrEnum):
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    MOVED = "moved"


@dataclass(frozen=True, slots=True)
class ScanEvent:
    kind: ScanEventKind
    path: str
    old_path: str | None = None  # set only for MOVED


@dataclass(frozen=True, slots=True)
class Scope:
    """Optional search filter: limit results to these folders, files or extensions."""

    folders: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    exts: tuple[str, ...] = ()


class ResultKind(StrEnum):
    FILE = "file"
    TEXT = "text"
    FIGURE = "figure"
    IMAGE = "image"


@dataclass(frozen=True, slots=True)
class Quote:
    """Matched words exactly as they stand on the page, with a few words from either side."""

    before: str
    text: str
    after: str


@dataclass(frozen=True, slots=True)
class Highlight:
    boxes: tuple[BBox, ...]
    page_size: tuple[float, float]
    quotes: tuple[Quote, ...] = ()  # longest first; empty where the page has no text of its own


@dataclass(frozen=True, slots=True)
class Result:
    """One search hit returned by search() (contract 4.3)."""

    path: str
    title: str
    score: float
    kind: ResultKind
    page: int | None = None
    chapter: str | None = None
    snippet: str = ""
    highlight: Highlight | None = None
    thumbnail: str | None = None
    other_pages: tuple[int, ...] = ()  # more matching pages of the same file, best first
    extra: dict[str, float] = field(default_factory=dict)  # debug scores per signal
