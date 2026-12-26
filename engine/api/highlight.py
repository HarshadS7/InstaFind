"""Boxes to draw over the matched words of a text result (contract 4.3, `Result.highlight`)."""

from __future__ import annotations

from engine.contracts import Highlight, Word
from engine.search.keyword import content_terms, query_terms
from engine.search.snippet import matcher_for


def query_highlight_terms(query: str) -> list[str]:
    """The query words worth highlighting: the same ones keyword search uses."""
    return content_terms(query_terms(query))


def highlight_words(
    words: list[Word], terms: list[str], page_size: tuple[float, float]
) -> Highlight | None:
    """One box per word on the page that matches a query term, in reading order."""
    if not terms:
        return None
    match = matcher_for(tuple(terms))
    boxes = tuple(w.box for w in words if match(w.text))
    return Highlight(boxes=boxes, page_size=page_size) if boxes else None
