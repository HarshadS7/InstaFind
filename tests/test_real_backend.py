from __future__ import annotations

import io
import json
import time
from pathlib import Path

import pytest
from PIL import Image

from engine.api.backend import Settings
from engine.api.real import RealBackend
from engine.api.routes import Api
from engine.api.thumbs import ThumbnailCache
from engine.contracts import ResultKind
from engine.index.indexer import Indexer
from engine.index.scheduler import Scheduler
from engine.readers.pdf import read_pdf
from engine.scan.watcher import FolderWatcher
from engine.store.db import Store
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_page, make_pdf, text_at


@pytest.fixture
def backend(tmp_path):
    store = Store()
    embedder = HashingEmbedder(64)
    vectors = VectorIndex(dim=64)
    indexer = Indexer(store, vectors, embedder)
    book = make_file("C:/books/operating_systems.pdf")
    indexer.index_pages(
        book,
        [
            make_page(book.path, 1, "Introduction to processes and threads.", chapter="Ch 1"),
            make_page(
                book.path,
                212,
                "A deadlock occurs when two processes each hold a resource and wait forever.",
                chapter="Ch 7 Deadlocks",
            ),
        ],
    )
    indexer.add_file(make_file("C:/notes/laser_formulas.pdf"))
    return RealBackend(store, vectors, embedder, settings_path=tmp_path / "settings.json")


def test_search_goes_through_the_real_searcher(backend):
    top = backend.search("deadlock between two processes", None, 5)[0]
    assert (top.kind, top.page, top.chapter) == (ResultKind.TEXT, 212, "Ch 7 Deadlocks")


def test_search_over_http_shape(backend):
    response = Api(backend).handle(
        "POST", "/search", json.dumps({"query": "deadlock", "limit": 3}).encode()
    )
    body = json.loads(response.body)
    assert response.status == 200
    assert body["results"][0]["page"] == 212
    assert body["results"][0]["thumbnail"] == "/thumb/2"


def test_status_counts_the_index(backend):
    status = backend.status()
    assert (status.files, status.pages) == (2, 2)
    tiers = {t.name: (t.done, t.total) for t in status.tiers}
    assert tiers["files"] == (2, 2)
    assert tiers["text"] == (1, 1)  # nothing is waiting to be read
    assert tiers["meaning"][0] == tiers["meaning"][1] > 0


def test_settings_persist_across_restarts(backend, tmp_path):
    backend.set_settings(Settings(["C:/Courses"], True))
    reopened = RealBackend(
        Store(), VectorIndex(dim=64), HashingEmbedder(64), tmp_path / "settings.json"
    )
    assert reopened.get_settings() == Settings(["C:/Courses"], True)


def test_corrupt_settings_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    backend = RealBackend(Store(), VectorIndex(dim=64), HashingEmbedder(64), path)
    assert backend.get_settings() == Settings()


def test_thumbnail_of_a_real_page(tmp_path):
    pdf = tmp_path / "os.pdf"
    pdf.write_bytes(make_pdf((text_at(50, 700, "a deadlock is a cycle"), "")))
    store, embedder, vectors = Store(), HashingEmbedder(64), VectorIndex(dim=64)
    Indexer(store, vectors, embedder).index_pages(make_file(str(pdf)), read_pdf(pdf))
    backend = RealBackend(store, vectors, embedder, thumbs=ThumbnailCache(tmp_path / "thumbs"))

    url = backend.search("deadlock", None, 5)[0].thumbnail
    png = backend.thumbnail(int(url.removeprefix("/thumb/")))
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (192, 256)
    pdf.unlink()  # served from the cache now
    assert backend.thumbnail(int(url.removeprefix("/thumb/"))) == png


def test_no_thumbnail_for_unknown_pages_or_missing_files(backend):
    assert backend.thumbnail(999) is None
    assert backend.thumbnail(1) is None  # C:/books/operating_systems.pdf doesn't exist


def test_missing_model_gives_a_clear_error(tmp_path):
    from engine.api.real import open_engine

    with pytest.raises(FileNotFoundError, match="fetch_models"):
        open_engine(tmp_path / "data", tmp_path / "models")


def test_text_results_carry_word_boxes_when_the_page_has_them(tmp_path):
    from engine.contracts import PageRecord, Word

    store = Store()
    embedder = HashingEmbedder(64)
    vectors = VectorIndex(dim=64)
    path = "C:/books/os.pdf"
    page = PageRecord(
        path,
        7,
        "A deadlock needs a cycle of waiting processes.",
        (600.0, 800.0),
        words=(
            Word("A", (10.0, 10.0, 20.0, 22.0)),
            Word("deadlock", (30.0, 10.0, 100.0, 22.0)),
            Word("needs", (110.0, 10.0, 150.0, 22.0)),
            Word("processes.", (160.0, 10.0, 230.0, 22.0)),
        ),
    )
    Indexer(store, vectors, embedder).index_pages(make_file(path), [page])
    backend = RealBackend(store, vectors, embedder)

    hit = backend.search("deadlock processes", None, 5)[0]
    assert hit.highlight is not None
    assert hit.highlight.page_size == (600.0, 800.0)
    assert hit.highlight.boxes == ((30.0, 10.0, 100.0, 22.0), (160.0, 10.0, 230.0, 22.0))


def test_pages_without_word_boxes_get_no_highlight(backend):
    hit = backend.search("deadlock", None, 5)[0]
    assert hit.page == 212
    assert hit.highlight is None


# ---------- with the background scheduler ----------


class _Battery:
    """On battery and in use: background embedding is not allowed."""

    def on_ac_power(self):
        return False

    def idle_seconds(self):
        return 0.0


@pytest.fixture
def scheduled(tmp_path):
    store, embedder = Store(), HashingEmbedder(64)
    vectors = VectorIndex(dim=64, path=tmp_path / "vectors.usearch")
    scheduler = Scheduler(Indexer(store, vectors, embedder), {}, _Battery())
    backend = RealBackend(
        store,
        vectors,
        embedder,
        settings_path=tmp_path / "settings.json",
        scheduler=scheduler,
        watcher=FolderWatcher(scheduler, settle_seconds=0.05),
    )
    pdf = tmp_path / "docs" / "os.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF")
    path = str(pdf)
    record = make_file(path)
    scheduler.indexer.index_pages(
        record, [make_page(path, 1, "a deadlock is a cycle of waiting processes")], embed=False
    )
    return backend, path


def test_status_meaning_tier_counts_embedded_pages(scheduled):
    backend, _ = scheduled
    tiers = {t.name: (t.done, t.total) for t in backend.status().tiers}
    assert tiers["meaning"] == (0, 1)


def test_search_hits_get_embedded_first_even_on_battery(scheduled):
    backend, path = scheduled
    assert backend.search("deadlock", None, 5)[0].path == path
    backend.scheduler.run_pending()
    assert not backend.scheduler.indexer.needs_embedding(path)


def test_open_pdf_only_accepts_indexed_files(scheduled, tmp_path):
    backend, path = scheduled
    stray = tmp_path / "secret.pdf"
    stray.write_bytes(b"%PDF")
    backend.open_pdf(str(stray))
    assert backend.scheduler.pending() == 0 and backend.store.get_file(str(stray)) is None
    backend.open_pdf(path)
    backend.scheduler.run_pending()
    assert not backend.scheduler.indexer.needs_embedding(path)


def test_settings_pause_and_folders_reach_the_index(scheduled):
    backend, path = scheduled
    folder = str(Path(path).parent)
    backend.set_settings(Settings([folder], paused=True))
    assert backend.scheduler.paused
    backend.watcher.start()
    backend.set_settings(Settings([], paused=False))
    assert not backend.scheduler.paused
    deadline = time.monotonic() + 5
    while backend.resolve_file(path) and time.monotonic() < deadline:
        backend.scheduler.run_pending()
        time.sleep(0.01)
    backend.watcher.stop()
    assert backend.resolve_file(path) is None


def test_close_stops_the_scheduler(scheduled):
    backend, _ = scheduled
    backend.scheduler.start()
    backend.close()
    assert backend.scheduler._thread is None
