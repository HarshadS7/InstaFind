"""Model interfaces. Search code depends on these, never on a concrete runtime."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import numpy as np
from PIL import Image

from engine.contracts import Word


class TextEmbedder(Protocol):
    """Turns text into L2-normalised float32 vectors of size `dim`."""

    dim: int

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...


class Reranker(Protocol):
    """Scores how well each passage answers the query. Higher is better."""

    def score(self, query: str, passages: Sequence[str]) -> np.ndarray: ...


class PageOcr(Protocol):
    """Reads the text in a picture of a page."""

    def read(self, image: Image.Image) -> tuple[str, tuple[Word, ...]]:
        """The text, and its words with boxes in pixels."""

    def close(self) -> None:
        """Free the model's memory; the next `read` loads it again."""


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.maximum(norms, 1e-12)).astype(np.float32)
