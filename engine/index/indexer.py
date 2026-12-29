"""Write documents into the store: keyword index (tier 1), chunk embeddings and OCR (tier 2).

Embedding and OCR are the slow parts (seconds per file or page), so they run outside `lock`; only
the quick store and vector writes hold it. Pass the same lock the search side uses so writes never
interleave with a query.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass

import numpy as np

from engine.contracts import FileRecord, PageRecord, Word
from engine.index.chunking import chunk_spans
from engine.index.figures import find_figures
from engine.models.base import PageOcr, TextEmbedder
from engine.readers.render import render_page
from engine.store.db import Store
from engine.store.vectors import VectorIndex

log = logging.getLogger(__name__)

OCR_SIDE = 1754  # pixels for the longer side: an A4 page at 150 dpi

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
        ocr: PageOcr | None = None,
    ) -> None:
        if vectors.dim != embedder.dim:
            raise ValueError(f"vector index dim {vectors.dim} != embedder dim {embedder.dim}")
        self.store = store
        self.vectors = vectors
        self.embedder = embedder
        self.chunker = chunker
        self.ocr = ocr
        self.lock = lock if lock is not None else threading.RLock()

    def add_files(self, files: Sequence[FileRecord]) -> None:
        """Tier 0: record the files so their names are searchable."""
        with self.lock:
            known = self.store.file_mtimes([f.path for f in files])
            # A rescan of a big folder is mostly unchanged files.
            self.store.upsert_files(f for f in files if known.get(f.path) != f.mtime)

    def add_file(self, file: FileRecord) -> None:
        self.add_files([file])

    def index_pages(
        self, file: FileRecord, pages: Iterable[PageRecord], *, embed: bool = True
    ) -> int:
        """Tier 1 (+ tier 2 if `embed`): replace the file's pages. Returns pages written."""
        pages = list(pages)
        figures = [find_figures(p) for p in pages]
        prepared = self._prepare([p.text for p in pages]) if embed else None
        with self.lock:
            file_id = self.store.upsert_file(file)
            page_ids, stale_chunks = self.store.replace_pages(file_id, pages)
            self.vectors.remove(stale_chunks)
            for page_id, found in zip(page_ids, figures, strict=True):
                if found:
                    self.store.add_figures(page_id, [(f.caption, f.box) for f in found])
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

    def ocr_next(self, path: str) -> int | None:
        """Tier 2: read the file's next scanned page with OCR. Returns the scans still waiting,
        or None if nothing was done (as in `embed_next`)."""
        with self.lock:
            row = self.store.get_file(path)
            scan = self.store.next_scan(row.id) if row and self.ocr else None
        if scan is None:
            return None
        page_id, page_no, page_size = scan
        text, words = self._recognize(path, page_no, page_size)
        with self.lock:
            now = self.store.get_file(path)
            if now is None or now.indexed_mtime != row.indexed_mtime:
                return None
            self.vectors.remove(self.store.set_ocr_text(page_id, text, words))
            return self.store.count_scans(now.id)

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

    def needs_ocr(self, path: str) -> bool:
        with self.lock:
            row = self.store.get_file(path)
            return bool(self.ocr and row and self.store.count_scans(row.id))

    def use_model(self, name: str) -> None:
        """Drop the vectors if another text model made them, as the two can't be compared.
        `repair` then queues every page again. Run once at start-up, before it."""
        with self.lock:
            if self.store.text_model() != name:
                self.vectors.clear()
                self.save()  # first, so a crash here can't leave old vectors under the new name
                self.store.set_text_model(name)

    def repair(self) -> int:
        """Make the vector index and the database agree again. Run once at start-up.

        The database is saved at every step but the vectors only now and then, so after a crash
        some pages count as embedded without having vectors, and some vectors belong to chunks
        that are gone. Returns the number of pages that need embedding again.
        """
        with self.lock:
            stored, chunks = self.vectors.keys(), self.store.chunk_ids()
            self.vectors.remove(np.setdiff1d(stored, chunks))
            pages, leftover = self.store.reset_embedding(np.setdiff1d(chunks, stored).tolist())
            self.vectors.remove(np.intersect1d(np.asarray(leftover, np.uint64), stored))
        return pages

    def save(self) -> None:
        """Write the vector index to disk. The database saves itself at every step."""
        with self.lock:
            if self.vectors.path is not None:
                self.vectors.save()

    def maintain(self) -> None:
        """Compact the keyword index and save. Run when idle."""
        with self.lock:
            self.store.optimize()
            self.save()

    def _recognize(
        self, path: str, page_no: int, page_size: tuple[float, float]
    ) -> tuple[str, list[Word]]:
        """OCR one page, with word boxes scaled from pixels to page units. A page that can't be
        read counts as empty, so it doesn't hold up the pages after it."""
        try:
            image = render_page(path, page_no, OCR_SIDE)
            text, words = self.ocr.read(image)
        except Exception:
            log.exception("OCR failed on page %d of %s", page_no, path)
            return "", []
        sx, sy = page_size[0] / image.width, page_size[1] / image.height
        return text, [
            Word(w.text, (w.box[0] * sx, w.box[1] * sy, w.box[2] * sx, w.box[3] * sy))
            for w in words
        ]

    def _prepare(self, texts: Sequence[str]) -> _Prepared:
        spans = [self.chunker(text) for text in texts]
        chunk_texts = [text[s:e] for text, page in zip(texts, spans, strict=True) for s, e in page]
        return _Prepared(spans, self.embedder.embed_documents(chunk_texts))

    def _write(self, page_ids: Sequence[int], prepared: _Prepared) -> None:
        chunk_ids: list[int] = []
        for page_id, spans in zip(page_ids, prepared.spans, strict=True):
            chunk_ids += self.store.add_chunks(page_id, spans)
        self.vectors.add(chunk_ids, prepared.vectors)
