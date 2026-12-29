"""Split page text into overlapping word windows for embedding."""

from __future__ import annotations

import re

_WORD = re.compile(r"\S+")

DEFAULT_WINDOW = 160  # words; the text model sees up to 512 tokens
DEFAULT_STRIDE = 128  # 32-word overlap so a sentence on a boundary isn't lost


def chunk_spans(
    text: str, window: int = DEFAULT_WINDOW, stride: int = DEFAULT_STRIDE
) -> list[tuple[int, int]]:
    """Character spans (start, end) of word windows covering the text.

    A page shorter than one window becomes a single chunk. Empty text gives no chunks.
    """
    if not 0 < stride <= window:
        raise ValueError("need 0 < stride <= window")
    words = [m.span() for m in _WORD.finditer(text)]
    if not words:
        return []
    spans = []
    for first in range(0, len(words), stride):
        last = min(first + window, len(words)) - 1
        spans.append((words[first][0], words[last][1]))
        if last == len(words) - 1:
            break
    return spans
