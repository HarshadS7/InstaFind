"""Pick the most relevant short passage of a page to show under a result."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from functools import lru_cache

_WORD = re.compile(r"\S+")
_TOKEN = re.compile(r"[^\W_]+")  # as FTS splits them, so "laser_formulas.pdf" is three
_STRIP = re.compile(r"^\W+|\W+$")
_ENDING = re.compile(r"(?:ing|ed|es|(?<!s)s)$")
_MIN_ROOT = 3
_MIN_PREFIX = 4  # "processes" matches "process", "waiting" matches "wait"


class TermMatcher:
    """Which query terms a word matches, up to its ending: roughly what the stemming in keyword
    search accepts. A search tests every word on every result page, so the answers are kept."""

    def __init__(self, terms: Iterable[str]) -> None:
        self._roots = [_root(t) for t in terms]
        self._heads = {r[:_MIN_ROOT] for r in self._roots}
        self._seen: dict[str, tuple[int, ...]] = {}

    def __call__(self, word: str) -> tuple[int, ...]:
        """Indexes of the matching terms."""
        hits = self._seen.get(word)
        if hits is None:
            hits = self._seen[word] = self._match(word.lower())
        return hits

    def _match(self, word: str) -> tuple[int, ...]:
        if not (word[:1].isalnum() and word[-1:].isalnum()):
            word = _STRIP.sub("", word)
        if word[:_MIN_ROOT] not in self._heads:  # true for nearly every word
            return ()
        root = _root(word)
        return tuple(i for i, term in enumerate(self._roots) if _same_root(root, term))


@lru_cache(maxsize=8)
def matcher_for(terms: tuple[str, ...]) -> TermMatcher:
    """One matcher per query, shared by everything that looks at its results."""
    return TermMatcher(terms)


def coverage(text: str, terms: Sequence[str]) -> float:
    """Share of `terms` that appear in the text, up to their endings."""
    match = matcher_for(tuple(terms))
    found = {term for word in set(_TOKEN.findall(text)) for term in match(word)}
    return len(found) / len(terms) if terms else 0.0


def _same_root(a: str, b: str) -> bool:
    shared = min(len(a), len(b))
    return a == b or (shared >= _MIN_PREFIX and a[:shared] == b[:shared])


def _root(word: str) -> str:
    """Drop a common ending: swaps, swapped and swapping all become swap."""
    root = _ENDING.sub("", word)
    if len(root) < _MIN_ROOT:
        return word
    doubled = root != word and root[-1] == root[-2] and root[-1] not in "lsz"
    return root[:-1] if doubled and len(root) > _MIN_ROOT else root


def _best_window(hits: list[tuple[int, ...]], n_terms: int, size: int) -> int | None:
    """Start of the `size`-word window covering the most distinct terms, in one pass.

    Only windows that start on a hit count. None if no word matches.
    """
    counts = [0] * n_terms
    covered = 0

    def enter(word_hits: tuple[int, ...]) -> None:
        nonlocal covered
        for t in word_hits:
            covered += counts[t] == 0
            counts[t] += 1

    def leave(word_hits: tuple[int, ...]) -> None:
        nonlocal covered
        for t in word_hits:
            counts[t] -= 1
            covered -= counts[t] == 0

    for word_hits in hits[:size]:
        enter(word_hits)
    best_start, best_score = None, 0
    for start, word_hits in enumerate(hits):
        if word_hits and covered > best_score:
            best_start, best_score = start, covered
        leave(word_hits)
        if start + size < len(hits):
            enter(hits[start + size])
    return best_start


def make_snippet(
    text: str, terms: list[str], *, anchor: int | None = None, max_words: int = 32
) -> str:
    """The `max_words` window with the most distinct query terms.

    With no term in the text, start at character `anchor` (e.g. the best chunk) or at the top.
    """
    words = [(m.start(), m.end(), m.group()) for m in _WORD.finditer(text)]
    if not words:
        return ""
    match = matcher_for(tuple(terms))
    hits = [match(w) for _, _, w in words]
    best_start = _best_window(hits, len(terms), max_words)

    if best_start is None:
        best_start = next((i for i, (s, _, _) in enumerate(words) if s >= (anchor or 0)), 0)
    else:
        best_start -= 4  # show a little context before the first hit
    first = max(0, min(best_start, len(words) - max_words))
    last = min(first + max_words, len(words)) - 1
    body = text[words[first][0] : words[last][1]]
    prefix = "… " if first > 0 else ""
    suffix = " …" if last < len(words) - 1 else ""
    return prefix + " ".join(body.split()) + suffix
