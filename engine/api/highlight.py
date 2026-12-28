"""Where the matched words of a text result are (contract 4.3, `Result.highlight`): boxes to draw in
the app's own viewer, and quotes with which other PDF programs can find the same words."""

from __future__ import annotations

from engine.contracts import Highlight, Quote
from engine.search.keyword import content_terms, query_terms
from engine.search.snippet import matcher_for
from engine.store.db import PageLayout

_CONTEXT = 5  # words on each side of a quote, enough to be found nowhere else in the document
_MAX_QUOTES = 8  # they all go into one link


def query_highlight_terms(query: str) -> list[str]:
    """The query words worth highlighting: the same ones keyword search uses."""
    return content_terms(query_terms(query))


def highlight_words(layout: PageLayout, terms: list[str]) -> Highlight | None:
    """One box per word on the page that matches a query term, in reading order."""
    if not terms:
        return None
    match = matcher_for(tuple(terms))
    hits = [i for i, word in enumerate(layout.words) if match(word.text)]
    if not hits:
        return None
    # The words of a scan come from OCR: other programs see only a picture there.
    quotes = _quotes([w.text for w in layout.words], hits) if layout.has_text_layer else ()
    return Highlight(tuple(layout.words[i].box for i in hits), layout.page_size, quotes)


def _quotes(words: list[str], hits: list[int]) -> tuple[Quote, ...]:
    """A quote for each run of neighbouring hits, the longest runs first."""
    runs: list[tuple[int, int]] = []  # (first word, one past the last)
    for i in hits:
        if runs and runs[-1][1] == i:
            runs[-1] = (runs[-1][0], i + 1)
        else:
            runs.append((i, i + 1))
    runs.sort(key=lambda run: run[0] - run[1])
    return tuple(_quote(words, *run) for run in runs[:_MAX_QUOTES])


def _quote(words: list[str], start: int, end: int) -> Quote:
    """Punctuation around the matched words counts as context."""
    run = " ".join(words[start:end])
    first = next(i for i, c in enumerate(run) if c.isalnum())
    last = next(i for i in range(len(run), 0, -1) if run[i - 1].isalnum())
    before = " ".join([*words[max(0, start - _CONTEXT) : start], run[:first]])
    after = " ".join([run[last:], *words[end : end + _CONTEXT]])
    return Quote(before.strip(), run[first:last], after.strip())
