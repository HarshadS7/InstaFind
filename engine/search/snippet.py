"""Pick the most relevant short passage of a page to show under a result."""

from __future__ import annotations

import re

_WORD = re.compile(r"\S+")
_STRIP = re.compile(r"^\W+|\W+$")
_ENDING = re.compile(r"(?:ing|ed|es|(?<!s)s)$")
_MIN_ROOT = 3
_MIN_PREFIX = 4  # "processes" matches "process", "waiting" matches "wait"


def matches_term(word: str, term: str) -> bool:
    """Same word up to its ending, roughly what the stemming in keyword search accepts."""
    word = _STRIP.sub("", word.lower())
    word, term = _root(word), _root(term)
    if word == term:
        return True
    shared = min(len(word), len(term))
    return shared >= _MIN_PREFIX and word[:shared] == term[:shared]


def _root(word: str) -> str:
    """Drop a common ending: swaps, swapped and swapping all become swap."""
    root = _ENDING.sub("", word)
    if len(root) < _MIN_ROOT:
        return word
    doubled = root != word and root[-1] == root[-2] and root[-1] not in "lsz"
    return root[:-1] if doubled and len(root) > _MIN_ROOT else root


def _term_hits(words: list[str], terms: list[str]) -> list[tuple[int, ...]]:
    """For each word, the indexes of the query terms it matches. Pages repeat words, so cache."""
    cache: dict[str, tuple[int, ...]] = {}
    out = []
    for word in words:
        hit = cache.get(word)
        if hit is None:
            hit = cache[word] = tuple(i for i, t in enumerate(terms) if matches_term(word, t))
        out.append(hit)
    return out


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
    hits = _term_hits([w for _, _, w in words], terms)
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
