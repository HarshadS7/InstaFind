"""Pick the most relevant short passage of a page to show under a result."""

from __future__ import annotations

import re

_WORD = re.compile(r"\S+")
_STRIP = re.compile(r"^\W+|\W+$")
_MIN_PREFIX = 4  # "processes" matches "process", "waiting" matches "wait"


def _matches(word: str, term: str) -> bool:
    word = _STRIP.sub("", word.lower())
    if word == term:
        return True
    shared = min(len(word), len(term))
    return shared >= _MIN_PREFIX and word[:shared] == term[:shared]


def make_snippet(
    text: str, terms: list[str], *, anchor: int | None = None, max_words: int = 32
) -> str:
    """The `max_words` window with the most distinct query terms.

    With no term in the text, start at character `anchor` (e.g. the best chunk) or at the top.
    """
    words = [(m.start(), m.end(), m.group()) for m in _WORD.finditer(text)]
    if not words:
        return ""
    hits = [{t for t in terms if _matches(w, t)} for _, _, w in words]

    best_start, best_score = None, 0
    for start in range(len(words)):
        if not hits[start]:
            continue  # windows worth showing start on a hit
        covered = set().union(*hits[start : start + max_words])
        if len(covered) > best_score:
            best_start, best_score = start, len(covered)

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
