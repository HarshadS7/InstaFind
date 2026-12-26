"""Approximate nearest-neighbour index over chunk embeddings (usearch HNSW)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from usearch.index import Index

from engine.models.base import l2_normalize


class VectorIndex:
    """Cosine-similarity index keyed by chunk id. Vectors are stored as int8."""

    def __init__(self, dim: int, path: str | Path | None = None, dtype: str = "i8") -> None:
        self.dim = dim
        self.path = Path(path) if path else None
        self._index = Index(ndim=dim, metric="cos", dtype=dtype)
        if self.path and self.path.exists():
            self._index.load(str(self.path))

    def __len__(self) -> int:
        return len(self._index)

    def add(self, keys: Sequence[int], vectors: np.ndarray) -> None:
        if not len(keys):
            return
        self._index.add(np.asarray(keys, dtype=np.uint64), np.asarray(vectors, dtype=np.float32))

    def remove(self, keys: Sequence[int]) -> None:
        if len(keys):
            self._index.remove(np.asarray(keys, dtype=np.uint64))

    def search(self, vector: np.ndarray, k: int) -> list[tuple[int, float]]:
        """Nearest chunks as (chunk id, cosine similarity), best first."""
        if not len(self._index):
            return []
        matches = self._index.search(np.asarray(vector, dtype=np.float32), min(k, len(self)))
        return [
            (int(key), 1.0 - float(dist))
            for key, dist in zip(matches.keys, matches.distances, strict=True)
        ]

    def search_among(
        self, vector: np.ndarray, keys: Sequence[int], k: int
    ) -> list[tuple[int, float]]:
        """Like `search`, but compares the vector with exactly these chunks."""
        wanted = np.asarray(keys, dtype=np.uint64)
        if len(wanted):
            wanted = wanted[self._index.contains(wanted)]
        if not len(wanted):
            return []
        candidates = l2_normalize(np.asarray(self._index.get(wanted, "f32")))
        scores = candidates @ l2_normalize(np.asarray(vector, dtype=np.float32)[None])[0]
        best = np.argsort(-scores, kind="stable")[:k]
        return [(int(wanted[i]), float(scores[i])) for i in best]

    def save(self) -> None:
        if self.path is None:
            raise ValueError("VectorIndex has no path to save to")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        self._index.save(str(tmp))
        tmp.replace(self.path)
