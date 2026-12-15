"""Reorder the top results with a cross-encoder, which reads query and passage together."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from engine.contracts import Result
from engine.models.base import Reranker


def passage_for(result: Result) -> str:
    """Short text the reranker reads: file name, chapter and snippet keep it fast."""
    return " · ".join(part for part in (result.title, result.chapter, result.snippet) if part)


def rerank(query: str, results: list[Result], reranker: Reranker, top_n: int) -> list[Result]:
    """Reorder the first `top_n` results; the rest keep their place after them."""
    head, tail = results[:top_n], results[top_n:]
    if len(head) < 2:
        return results
    scores = reranker.score(query, [passage_for(r) for r in head])
    order = np.argsort(-scores, kind="stable")
    reordered = [
        replace(head[i], extra={**head[i].extra, "rerank": float(scores[i])}) for i in order
    ]
    return reordered + tail
