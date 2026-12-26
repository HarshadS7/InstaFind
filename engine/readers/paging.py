"""Page splitting for formats that have no real pages, so results still point somewhere."""

from __future__ import annotations

from collections.abc import Iterator

PAGE_WORDS = 500


def split_pages(text: str, max_words: int = PAGE_WORDS) -> Iterator[str]:
    """Group lines into pages of about max_words, breaking only between paragraphs."""
    page: list[str] = []
    count = 0
    for paragraph in text.split("\n"):
        for piece in _fit(paragraph, max_words):
            size = len(piece.split())
            if count and count + size > max_words:
                yield from _close(page)
                page, count = [], 0
            page.append(piece)
            count += size
    yield from _close(page)


def _fit(paragraph: str, max_words: int) -> Iterator[str]:
    """Hard split only paragraphs far too long to sit on one page (minified or unwrapped text)."""
    words = paragraph.split()
    if len(words) <= 2 * max_words:
        yield paragraph
        return
    for start in range(0, len(words), max_words):
        yield " ".join(words[start : start + max_words])


def _close(lines: list[str]) -> Iterator[str]:
    """Skip pages that hold only blank lines."""
    text = "\n".join(lines).strip()
    if text:
        yield text
