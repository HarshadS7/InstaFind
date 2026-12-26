"""Small helpers for BBox (x0, y0, x1, y1, origin top-left)."""

from __future__ import annotations

from collections.abc import Iterable

from engine.contracts import BBox


def union(boxes: Iterable[BBox]) -> BBox:
    """The smallest box around all of `boxes` (at least one)."""
    x0, y0, x1, y1 = zip(*boxes, strict=True)
    return min(x0), min(y0), max(x1), max(y1)


def area(box: BBox) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def touches(a: BBox, b: BBox, gap: float = 0.0) -> bool:
    """Do the boxes overlap, or lie within `gap` of each other?"""
    return a[0] <= b[2] + gap and b[0] <= a[2] + gap and a[1] <= b[3] + gap and b[1] <= a[3] + gap


def cluster(boxes: Iterable[BBox], gap: float) -> list[BBox]:
    """Merge boxes closer than `gap` into one, until every remaining pair is further apart."""
    clusters: list[BBox] = []
    for box in sorted(set(boxes), key=lambda b: (b[1], b[0])):
        while near := [c for c in clusters if touches(c, box, gap)]:
            clusters = [c for c in clusters if c not in near]
            box = union([box, *near])
        clusters.append(box)
    return clusters
