from __future__ import annotations

import json

import pytest

from engine.api.backend import Settings
from engine.api.real import RealBackend
from engine.api.routes import Api
from engine.contracts import ResultKind
from engine.index.indexer import Indexer
from engine.store.db import Store
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_page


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
    assert body["results"][0]["thumbnail"] is None


def test_status_counts_the_index(backend):
    status = backend.status()
    assert (status.files, status.pages) == (2, 2)
    tiers = {t.name: (t.done, t.total) for t in status.tiers}
    assert tiers["files"] == (2, 2)
    assert tiers["text"] == (1, 2)  # the laser_formulas file has a name but no pages yet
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


def test_no_thumbnails_yet(backend):
    assert backend.thumbnail(1) is None
    assert Api(backend).handle("GET", "/thumb/1").status == 404


def test_missing_model_gives_a_clear_error(tmp_path):
    from engine.api.real import open_engine

    with pytest.raises(FileNotFoundError, match="fetch_models"):
        open_engine(tmp_path / "data", tmp_path / "models")
