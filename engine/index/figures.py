"""Pair the pictures on a page with their captions, so "diagram of a deadlock" finds the figure.

This goes by layout and wording only: a caption is a line that starts like "Figure 7.3", and it
belongs to the closest picture straight above or below it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from engine.contracts import BBox, PageRecord, Word
from engine.geometry import union

_CAPTION = re.compile(r"(?:fig(?:ure|\.)?|diagram|chart|illustration|plate|exhibit)\s*\d", re.I)
_MAX_DISTANCE = 60.0  # points between a picture and its caption
_MAX_CAPTION_WORDS = 60


@dataclass(frozen=True, slots=True)
class Figure:
    box: BBox
    caption: str = ""


@dataclass(frozen=True, slots=True)
class _Line:
    text: str
    box: BBox


def find_figures(page: PageRecord) -> list[Figure]:
    """Every picture on the page, with its caption if it has one."""
    if not page.image_boxes:
        return []
    captions: dict[BBox, list[str]] = {box: [] for box in page.image_boxes}
    for caption in _captions(_lines(page.words)):
        near = [(d, b) for b in captions if (d := _distance(caption.box, b)) is not None]
        if near and min(near)[0] <= _MAX_DISTANCE:
            captions[min(near)[1]].append(caption.text)
    return [Figure(box, " ".join(texts)) for box, texts in captions.items()]


def _lines(words: Sequence[Word]) -> list[_Line]:
    """Group words, which come in reading order, into lines."""
    lines: list[list[Word]] = []
    for word in words:
        if lines and _continues(lines[-1][-1].box, word.box):
            lines[-1].append(word)
        else:
            lines.append([word])
    return [_Line(" ".join(w.text for w in ws), union(w.box for w in ws)) for ws in lines]


def _continues(last: BBox, box: BBox) -> bool:
    """Is `box` to the right of `last`, at about the same height?"""
    overlap = min(last[3], box[3]) - max(last[1], box[1])
    return box[0] >= last[0] and overlap > 0.3 * min(last[3] - last[1], box[3] - box[1])


def _captions(lines: Sequence[_Line]) -> list[_Line]:
    """Caption lines, each joined with the lines that directly continue it."""
    captions: list[_Line] = []
    is_open = False  # does the previous line belong to the last caption?
    for line in lines:
        if _CAPTION.match(line.text):
            captions.append(line)
            is_open = True
        elif is_open and _is_next_line(captions[-1], line):
            last = captions[-1]
            captions[-1] = _Line(f"{last.text} {line.text}", union((last.box, line.box)))
        else:
            is_open = False
    return captions


def _is_next_line(caption: _Line, line: _Line) -> bool:
    height = line.box[3] - line.box[1]
    return (
        line.box[1] - caption.box[1] >= 0
        and line.box[1] - caption.box[3] < 0.8 * height
        and _side_by_side_gap(caption.box, line.box) < 0
        and len(caption.text.split()) < _MAX_CAPTION_WORDS
    )


def _side_by_side_gap(a: BBox, b: BBox) -> float:
    """Horizontal space between the boxes; negative if one is above the other."""
    return max(a[0], b[0]) - min(a[2], b[2])


def _distance(caption: BBox, picture: BBox) -> float | None:
    """Vertical space between them, or None if they aren't above one another."""
    if _side_by_side_gap(caption, picture) >= 0:
        return None
    return max(0.0, max(caption[1], picture[1]) - min(caption[3], picture[3]))
