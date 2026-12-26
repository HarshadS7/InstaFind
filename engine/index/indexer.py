"""Write documents into the store: keyword index (tier 1) and chunk embeddings (tier 2).

Embedding is the slow part (seconds per file), so it runs outside `lock`; only the quick store
and vector writes hold it. Pass the same lock the search side uses so writes never interleave
with a query.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass

import numpy as np

from engine.contracts import FileRecord, PageRecord
from engine.index.chunking import chunk_spans
from engine.models.base import TextEmbedder
from engine.store.db import Store
from engine.store.vectors import VectorIndex

Chunker = Callable[[str], list[tuple[int, int]]]


@dataclass(frozen=True, slots=True)
class _Prepared:
    spans: list[list[tuple[int, int]]]  # chunk spans, one list per page
    vectors: np.ndarray  # one row per chunk, in page then span order


class Indexer:
    def __init__(
        self,
        store: Store,
        vectors: VectorIndex,
        embedder: TextEmbedder,
        chunker: Chunker = chunk_spans,
        lock: AbstractContextManager | None = None,
    ) -> None:
        if vectors.dim != embedder.dim:
            raise ValueError(f"vector index dim {vectors.dim} != embedder dim {embedder.dim}")
        self.store = store
        self.vectors = vectors
        self.embedder = embedder
        self.chunker = chunker
        self.lock = lock if lock is not None else threading.RLock()

    def add_file(self, file: FileRecord) -> int:
        """Tier 0: record the file so its name is searchable. Returns the file id."""
        with self.lock:
            row = self.store.get_file(file.path)
            if row is not None and row.mtime == file.mtime:
                return row.id  # a rescan of a big folder is mostly unchanged files
            return self.store.upsert_file(file)

    def index_pages(
        self, file: FileRecord, pages: Iterable[PageRecord], *, embed: bool = True
    ) -> int:
        """Tier 1 (+ tier 2 if `embed`): replace the file's pages. Returns pages written."""
        pages = list(pages)
        prepared = self._prepare([p.text for p in pages]) if embed else None
        with self.lock:
            file_id = self.store.upsert_file(file)
            page_ids, stale_chunks = self.store.replace_pages(file_id, pages)
            self.vectors.remove(stale_chunks)
            if prepared is not None:
                self._write(page_ids, prepared)
                self.store.mark_pages_embedded(page_ids)
            self.store.mark_embedded(file_id, file.mtime if prepared is not None else None)
            self.store.mark_indexed(file_id, file.mtime)
        return len(page_ids)

    def embed_next(self, path: str, max_pages: int = 16) -> int | None:
        """Tier 2 for up to `max_pages` pages of an already-read file.

        Small batches keep each step short, so the scheduler can switch to more urgent work
        (a PDF the user just opened) between them. Returns the pages still waiting, or None if
        nothing was done: unknown file, nothing pending, or the file was re-read meanwhile
        (the newer version gets its own embed job).
        """
        with self.lock:
            row = self.store.get_file(path)
            if row is None or row.indexed_mtime is None or row.embedded_mtime == row.indexed_mtime:
                return None
            pages = self.store.unembedded_pages(row.id, max_pages)
        prepared = self._prepare([text for _, text in pages])
        with self.lock:
            now = self.store.get_file(path)
            if now is None or now.indexed_mtime != row.indexed_mtime:
                return None
            page_ids = [page_id for page_id, _ in pages]
            self._write(page_ids, prepared)
            self.store.mark_pages_embedded(page_ids)
            left = self.store.count_unembedded(now.id)
            if left == 0:
                self.store.mark_embedded(now.id, now.indexed_mtime)
        return left

    def embed_file(self, path: str, batch_pages: int = 64) -> bool:
        """Embed every waiting page of a file. False if nothing could be done."""
        done = False
        while (left := self.embed_next(path, batch_pages)) is not None:
            done = True
            if left == 0:
                break
        return done

    def remove_file(self, path: str) -> None:
        with self.lock:
            self.vectors.remove(self.store.delete_file(path))

    def needs_indexing(self, file: FileRecord) -> bool:
        with self.lock:
            row = self.store.get_file(file.path)
        return row is None or row.indexed_mtime != file.mtime

    def needs_embedding(self, path: str) -> bool:
        with self.lock:
            row = self.store.get_file(path)
        return (
            row is not None
            and row.indexed_mtime is not None
            and (row.embedded_mtime != row.indexed_mtime)
        )

    def maintain(self) -> None:
        """Compact the keyword index and persist the vector index. Run when idle."""
        with self.lock:
            self.store.optimize()
            if self.vectors.path is not None:
                self.vectors.save()

    def _prepare(self, texts: Sequence[str]) -> _Prepared:
        spans = [self.chunker(text) for text in texts]
        chunk_texts = [text[s:e] for text, page in zip(texts, spans, strict=True) for s, e in page]
        return _Prepared(spans, self.embedder.embed_documents(chunk_texts))

    def _write(self, page_ids: Sequence[int], prepared: _Prepared) -> None:
        chunk_ids: list[int] = []
        for page_id, spans in zip(page_ids, prepared.spans, strict=True):
            chunk_ids += self.store.add_chunks(page_id, spans)
        self.vectors.add(chunk_ids, prepared.vectors)
