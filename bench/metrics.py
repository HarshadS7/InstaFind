"""Pure scoring functions for the benchmark."""

from __future__ import annotations

import math
from collections.abc import Sequence

from engine.contracts import BBox

IOU_HIT = 0.5


def first_correct_rank(correct: Sequence[bool]) -> int | None:
    """1-based rank of the first correct result, or None if there is none."""
    return next((rank for rank, ok in enumerate(correct, 1) if ok), None)


def recall_at_k(ranks: Sequence[int | None], k: int) -> float:
    """Share of queries whose first correct result is in the top `k`."""
    if not ranks:
        return 0.0
    return sum(rank is not None and rank <= k for rank in ranks) / len(ranks)


def mrr(ranks: Sequence[int | None]) -> float:
    """Mean reciprocal rank; a query with no correct result counts as 0."""
    if not ranks:
        return 0.0
    return sum(1 / rank for rank in ranks if rank is not None) / len(ranks)


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile, 0 < p <= 100."""
    if not values:
        raise ValueError("percentile of no values")
    if not 0 < p <= 100:
        raise ValueError("need 0 < p <= 100")
    return sorted(values)[math.ceil(p * len(values) / 100) - 1]


def iou(a: BBox, b: BBox) -> float:
    """Intersection over union of two boxes."""
    width = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def covers(box: BBox, answer: BBox) -> bool:
    """Whether `box` covers the centre of `answer`, or overlaps it with IoU >= 0.5."""
    x, y = (answer[0] + answer[2]) / 2, (answer[1] + answer[3]) / 2
    return (box[0] <= x <= box[2] and box[1] <= y <= box[3]) or iou(box, answer) >= IOU_HIT


def highlight_hit(returned: Sequence[BBox], answer: BBox | None) -> bool | None:
    """Whether any returned box covers the answer box; None when there is no answer box."""
    if answer is None:
        return None
    return any(covers(box, answer) for box in returned)
