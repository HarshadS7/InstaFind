"""Turn a user query into a safe SQLite FTS5 MATCH expression."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"\w+")

# Common words that match almost every page: they slow FTS down and add no signal.
STOPWORDS = frozenset(
    "a an and are as at be by for from has in is it of on or that the this to was were with"
    " what which who how why when where showing shows about between".split()
)


# Words that ask for a picture rather than describe what is in it.
FIGURE_WORDS = frozenset(
    "chart charts diagram diagrams drawing drawings fig figure figures flowchart flowcharts graph"
    " graphs illustration illustrations picture pictures plot plots schematic schematics".split()
)


def query_terms(query: str) -> list[str]:
    """Lower-cased word tokens in order, without duplicates."""
    return list(dict.fromkeys(t.lower() for t in _TOKEN.findall(query)))


def content_terms(terms: list[str]) -> list[str]:
    """Drop stopwords, unless that would leave nothing."""
    kept = [t for t in terms if t not in STOPWORDS]
    return kept or terms


def to_match(
    terms: list[str], *, prefix_last: bool = False, require_all: bool = False
) -> str | None:
    """Join quoted terms with OR (or AND if `require_all`); optionally treat the last one as a
    prefix, since the user may still be typing it.

    Terms come from `query_terms`, so they contain only word characters and cannot inject
    FTS5 syntax.
    """
    if not terms:
        return None
    quoted = [f'"{t}"' for t in terms]
    if prefix_last:
        quoted[-1] += "*"
    return (" AND " if require_all else " OR ").join(quoted)
