import pytest

from engine.index.indexer import Indexer
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_page


@pytest.fixture
def indexer(store):
    return Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))


def test_dim_mismatch_rejected(store):
    with pytest.raises(ValueError):
        Indexer(store, VectorIndex(dim=32), HashingEmbedder(64))


def test_index_pages_writes_keyword_and_vectors(indexer, store):
    f = make_file("C:/os.pdf")
    n = indexer.index_pages(f, [make_page(f.path, 1, "deadlock wait"), make_page(f.path, 2, "")])
    assert n == 2
    assert len(store.search_pages_fts('"deadlock"', 5)) == 1
    assert len(indexer.vectors) == 1  # empty page makes no chunk
    assert not indexer.needs_indexing(f)


def test_reindex_replaces_vectors(indexer):
    f = make_file("C:/os.pdf")
    indexer.index_pages(f, [make_page(f.path, 1, "old words here")])
    indexer.index_pages(f, [make_page(f.path, 1, "new words")])
    assert len(indexer.vectors) == 1


def test_changed_mtime_needs_indexing(indexer):
    indexer.index_pages(make_file("C:/os.pdf", mtime=1.0), [make_page("C:/os.pdf", 1, "x")])
    assert indexer.needs_indexing(make_file("C:/os.pdf", mtime=2.0))
    assert indexer.needs_indexing(make_file("C:/new.pdf"))


def test_remove_file_clears_vectors(indexer, store):
    f = make_file("C:/os.pdf")
    indexer.index_pages(f, [make_page(f.path, 1, "deadlock")])
    indexer.remove_file(f.path)
    assert len(indexer.vectors) == 0 and store.get_file(f.path) is None


def test_add_file_is_tier_zero_only(indexer, store):
    indexer.add_file(make_file("C:/notes/lasers.pdf"))
    assert store.search_files_fts('"lasers"', 5)
    assert len(indexer.vectors) == 0
