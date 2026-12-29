"""Turn a user query into a safe SQLite FTS5 MATCH expression."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"\w+")

# Common words that match almost every page, and the filler of a query typed the way people talk
# ("i remember something about the one where..."). They slow FTS down and drown out the real words.
STOPWORDS = frozenset(
    "a an and are as at be by for from has in is it of on or that the this to was were with"
    " what which who how why when where showing shows about between"
    " i me my we our you your they them its he she his her"
    " do does did don doesn didn can could will would should not no so if than then there"
    " these those some something someone somewhere somehow thing things stuff one ones"
    " remember recall maybe really like keeps"
    " s t ll ve re".split()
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


def is_typing(query: str, terms: list[str]) -> bool:
    """Is the last of `terms` the word the query ends in, perhaps unfinished? Shorter beginnings
    fit too many words to be worth completing."""
    last = _TOKEN.findall(query)[-1:]
    ends_in_word = bool(query) and not query[-1].isspace()
    return ends_in_word and terms[-1:] == [w.lower() for w in last] and len(terms[-1]) >= 4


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
