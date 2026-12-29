"""One result per file: the best page leads, the file's other pages are listed with it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from engine.contracts import Result
from engine.store.db import PageRow

MAX_OTHER_PAGES = 5


def without_copies(rows: Iterable[PageRow]) -> list[PageRow]:
    """Drop pages that repeat an earlier page word for word, as in a second copy of a book."""
    seen: set[str] = set()
    kept = []
    for row in rows:
        text = " ".join(row.text.split())
        if text in seen:
            continue
        if text:  # pictures without text aren't copies of each other
            seen.add(text)
        kept.append(row)
    return kept


def one_per_file(results: Iterable[Result]) -> list[Result]:
    """Keep each file's first result, in order, and add the pages of its later ones."""
    leads: dict[str, Result] = {}
    others: dict[str, list[int]] = {}
    for result in results:
        lead = leads.setdefault(result.path, result)
        if lead is not result and result.page is not None:
            others.setdefault(result.path, []).append(result.page)
    return [
        replace(lead, other_pages=tuple(others.get(path, ())[:MAX_OTHER_PAGES]))
        for path, lead in leads.items()
    ]
