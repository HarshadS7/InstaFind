"""Deterministic stand-ins for real models, so tests need no downloads."""

from __future__ import annotations

import re
import zlib
from collections.abc import Sequence

import numpy as np

from engine.contracts import Word
from engine.models.base import l2_normalize

_TOKEN = re.compile(r"[a-z0-9]+")


class HashingEmbedder:
    """Bag-of-words hashed into `dim` buckets. Shared words -> similar vectors."""

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim
        self.calls = 0

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def _embed(self, texts: Sequence[str]) -> np.ndarray:
        self.calls += 1
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in _TOKEN.findall(text.lower()):
                out[row, zlib.crc32(token[:5].encode()) % self.dim] += 1.0
        return l2_normalize(out)


class FakeOcr:
    """Reads the same words, laid out over the left half of the picture, from every page."""

    def __init__(self, text: str = "handwritten banker algorithm", fail: bool = False) -> None:
        self.text, self.fail = text, fail
        self.closed = False

    def read(self, image):
        if self.fail:
            raise ValueError("unreadable")
        box = (0.0, 0.0, image.width / 2, image.height / 2)
        return self.text, tuple(Word(word, box) for word in self.text.split())

    def close(self) -> None:
        self.closed = True
