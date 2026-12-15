"""Write documents into the store: keyword index (tier 1) and chunk embeddings (tier 2)."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from engine.contracts import FileRecord, PageRecord
from engine.index.chunking import chunk_spans
from engine.models.base import TextEmbedder
from engine.store.db import Store
from engine.store.vectors import VectorIndex

Chunker = Callable[[str], list[tuple[int, int]]]


class Indexer:
    def __init__(
        self,
        store: Store,
        vectors: VectorIndex,
        embedder: TextEmbedder,
        chunker: Chunker = chunk_spans,
    ) -> None:
        if vectors.dim != embedder.dim:
            raise ValueError(f"vector index dim {vectors.dim} != embedder dim {embedder.dim}")
        self.store = store
        self.vectors = vectors
        self.embedder = embedder
        self.chunker = chunker

    def add_file(self, file: FileRecord) -> int:
        """Tier 0: record the file so its name is searchable. Returns the file id."""
        return self.store.upsert_file(file)

    def index_pages(
        self, file: FileRecord, pages: Iterable[PageRecord], *, embed: bool = True
    ) -> int:
        """Tier 1 (+ tier 2 if `embed`): replace the file's pages. Returns pages written."""
        file_id = self.store.upsert_file(file)
        pages = list(pages)
        page_ids, stale_chunks = self.store.replace_pages(file_id, pages)
        self.vectors.remove(stale_chunks)
        if embed:
            self._embed_pages(zip(page_ids, pages, strict=True))
        self.store.mark_indexed(file_id, file.mtime)
        return len(page_ids)

    def remove_file(self, path: str) -> None:
        self.vectors.remove(self.store.delete_file(path))

    def needs_indexing(self, file: FileRecord) -> bool:
        row = self.store.get_file(file.path)
        return row is None or row.indexed_mtime != file.mtime

    def _embed_pages(self, pages: Iterable[tuple[int, PageRecord]]) -> None:
        chunk_ids: list[int] = []
        texts: list[str] = []
        for page_id, page in pages:
            spans = self.chunker(page.text)
            chunk_ids += self.store.add_chunks(page_id, spans)
            texts += [page.text[start:end] for start, end in spans]
        if texts:
            self.vectors.add(chunk_ids, self.embedder.embed_documents(texts))
