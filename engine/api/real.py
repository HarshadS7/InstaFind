"""Backend that serves the real index: A's `Searcher` over the SQLite store and vector index."""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from dataclasses import asdict, replace
from pathlib import Path

from engine.api.backend import Settings, Status, TierProgress
from engine.api.highlight import highlight_words, query_highlight_terms
from engine.contracts import Result, ResultKind, Scope
from engine.index.indexer import Indexer
from engine.index.scheduler import ReadPages, Scheduler
from engine.models.base import TextEmbedder
from engine.readers import READERS
from engine.scan.watcher import FolderWatcher
from engine.search.searcher import Searcher
from engine.store.db import Store
from engine.store.vectors import VectorIndex

TEXT_MODEL = "bge-small-en-v1.5"


class RealBackend:
    """The HTTP server is threaded but the store and vector index are single-writer, so every
    call takes one lock. Searches take milliseconds, so this is not a bottleneck. With a
    scheduler, the lock is the indexer's: background writes are short and never overlap a
    search, and the slow embedding runs outside it."""

    def __init__(
        self,
        store: Store,
        vectors: VectorIndex,
        embedder: TextEmbedder,
        settings_path: Path | None = None,
        searcher: Searcher | None = None,
        scheduler: Scheduler | None = None,
        watcher: FolderWatcher | None = None,
    ) -> None:
        self.store = store
        self.vectors = vectors
        self.embedder = embedder
        self.searcher = searcher or Searcher(store, vectors, embedder)
        self.scheduler = scheduler
        self._settings_path = settings_path
        self._settings = self._load_settings()
        self._lock = scheduler.indexer.lock if scheduler else threading.RLock()
        if scheduler:
            scheduler.set_paused(self._settings.paused)
        self.watcher = watcher
        if watcher:
            watcher.set_folders(self._settings.folders)

    def search(self, query: str, scope: Scope | None, limit: int) -> list[Result]:
        with self._lock:
            results = self.searcher.search(query, scope, limit)
            terms = query_highlight_terms(query)
            results = [self._with_highlight(r, terms) for r in results]
        if self.scheduler:  # files the user is looking for get embedded first
            self.scheduler.boost(r.path for r in results)
        return results

    def _with_highlight(self, result: Result, terms: list[str]) -> Result:
        """Add word boxes to a text hit. Needs the lock held. Pages indexed without word
        boxes (no reader yet, or scanned pages) simply get no highlight."""
        if result.kind != ResultKind.TEXT or result.page is None:
            return result
        layout = self.store.page_layout(result.path, result.page)
        if layout is None:
            return result
        words, page_size = layout
        return replace(result, highlight=highlight_words(words, terms, page_size))

    def status(self) -> Status:
        with self._lock:
            counts = self.store.counts()
        unread = self.scheduler.pending_reads() if self.scheduler else 0
        read = counts["indexed_files"]
        return Status(
            files=counts["files"],
            pages=counts["pages"],
            tiers=(
                TierProgress("files", counts["files"], counts["files"]),
                TierProgress("text", read, read + unread),  # many files have no text to read
                TierProgress("meaning", counts["embedded_pages"], counts["pages"]),
            ),
        )

    def get_settings(self) -> Settings:
        with self._lock:
            return Settings(list(self._settings.folders), self._settings.paused)

    def set_settings(self, settings: Settings) -> Settings:
        with self._lock:
            self._settings = Settings(list(settings.folders), settings.paused)
            self._save_settings()
            saved = Settings(list(self._settings.folders), self._settings.paused)
        if self.scheduler:
            self.scheduler.set_paused(saved.paused)
        if self.watcher:
            self.watcher.set_folders(saved.folders)
        return saved

    def open_pdf(self, path: str) -> None:
        """Read and embed an indexed file ahead of everything else. Unknown paths are ignored,
        so the API can't be used to pull arbitrary files into the index."""
        if self.scheduler and self.resolve_file(path) is not None:
            self.scheduler.open_pdf(path)

    def thumbnail(self, thumb_id: int) -> bytes | None:
        return None  # no thumbnail cache yet; results carry `thumbnail: null`

    def resolve_file(self, path: str) -> Path | None:
        """Only files already in the index may be served, so the API can't read arbitrary paths."""
        with self._lock:
            row = self.store.get_file(path)
        return Path(row.path) if row else None

    def save(self) -> None:
        with self._lock:
            self.store.conn.commit()
            self.vectors.save()

    def close(self) -> None:
        if self.watcher:
            self.watcher.stop()
        if self.scheduler:
            self.scheduler.stop()  # finish the current step before saving
        self.save()
        self.store.close()

    def _load_settings(self) -> Settings:
        if self._settings_path is None or not self._settings_path.exists():
            return Settings()
        try:
            raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
            folders = [f for f in raw.get("folders", []) if isinstance(f, str)]
            return Settings(folders, bool(raw.get("paused", False)))
        except (OSError, ValueError, AttributeError):
            return Settings()  # unreadable settings fall back to defaults

    def _save_settings(self) -> None:
        if self._settings_path is None:
            return
        self._settings_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._settings_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self._settings)), encoding="utf-8")
        tmp.replace(self._settings_path)


def open_engine(
    data_dir: Path, models_dir: Path, readers: Mapping[str, ReadPages] = READERS
) -> RealBackend:
    """Open (or create) the index in `data_dir`, load the text model from `models_dir`, then
    start watching the user's folders and indexing in the background."""
    from engine.models.onnx_text import OnnxTextEmbedder  # heavy import, only for real runs

    model_dir = models_dir / TEXT_MODEL
    if not model_dir.exists():
        raise FileNotFoundError(
            f"Model not found at {model_dir}. Run: uv run python scripts/fetch_models.py"
        )
    data_dir.mkdir(parents=True, exist_ok=True)
    embedder = OnnxTextEmbedder(model_dir)
    store = Store(data_dir / "instafind.sqlite")
    vectors = VectorIndex(embedder.dim, data_dir / "vectors.usearch")
    scheduler = Scheduler(Indexer(store, vectors, embedder), readers)
    watcher = FolderWatcher(scheduler)
    backend = RealBackend(
        store,
        vectors,
        embedder,
        settings_path=data_dir / "settings.json",
        scheduler=scheduler,
        watcher=watcher,
    )
    scheduler.start()
    watcher.start()
    return backend
