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


def test_text_only_then_embed_file(indexer, store):
    f = make_file("C:/os.pdf")
    indexer.index_pages(f, [make_page(f.path, 1, "deadlock wait")], embed=False)
    assert len(indexer.vectors) == 0 and indexer.needs_embedding(f.path)
    assert indexer.embed_file(f.path) is True
    assert len(indexer.vectors) == 1 and not indexer.needs_embedding(f.path)
    assert indexer.embed_file(f.path) is False  # nothing left to do


def test_reindex_without_embedding_clears_vectors(indexer):
    f = make_file("C:/os.pdf")
    indexer.index_pages(f, [make_page(f.path, 1, "deadlock")])
    indexer.index_pages(make_file(f.path, mtime=2.0), [make_page(f.path, 1, "new")], embed=False)
    assert len(indexer.vectors) == 0 and indexer.needs_embedding(f.path)


def test_embed_file_skips_when_file_changes_mid_embed(store):
    f = make_file("C:/os.pdf")

    class Racing(HashingEmbedder):
        """Re-indexes the file while its old version is being embedded."""

        def embed_documents(self, texts):
            if self.calls == 0:
                indexer.index_pages(
                    make_file(f.path, mtime=2.0), [make_page(f.path, 1, "v2")], embed=False
                )
            return super().embed_documents(texts)

    indexer = Indexer(store, VectorIndex(dim=64), Racing(64))
    indexer.index_pages(f, [make_page(f.path, 1, "v1")], embed=False)
    assert indexer.embed_file(f.path) is False
    assert len(indexer.vectors) == 0 and indexer.needs_embedding(f.path)


def test_embed_unknown_or_unread_file_is_noop(indexer):
    assert indexer.embed_file("C:/missing.pdf") is False
    indexer.add_file(make_file("C:/name_only.pdf"))
    assert indexer.embed_file("C:/name_only.pdf") is False
    assert not indexer.needs_embedding("C:/name_only.pdf")


def test_maintain_saves_vectors(store, tmp_path):
    vectors = VectorIndex(dim=64, path=tmp_path / "v.usearch")
    indexer = Indexer(store, vectors, HashingEmbedder(64))
    indexer.index_pages(make_file("C:/os.pdf"), [make_page("C:/os.pdf", 1, "deadlock")])
    indexer.maintain()
    assert (tmp_path / "v.usearch").exists()


def test_embed_next_works_in_batches(indexer):
    f = make_file("C:/book.pdf")
    pages = [make_page(f.path, n, f"page {n} words") for n in range(1, 6)]
    indexer.index_pages(f, pages, embed=False)
    assert indexer.embed_next(f.path, max_pages=2) == 3
    assert indexer.embed_next(f.path, max_pages=2) == 1
    assert indexer.needs_embedding(f.path)
    assert indexer.embed_next(f.path, max_pages=2) == 0
    assert not indexer.needs_embedding(f.path) and len(indexer.vectors) == 5
    assert indexer.embed_next(f.path) is None


def test_repair_after_a_crash_lost_vector_updates(store, tmp_path):
    path = tmp_path / "v.usearch"
    indexer = Indexer(store, VectorIndex(64, path), HashingEmbedder(64))
    kept, edited, added = (make_file(f"C:/{name}.pdf") for name in ("kept", "edited", "added"))
    for file in (kept, edited):
        indexer.index_pages(file, [make_page(file.path, 1, "first version")])
    indexer.maintain()
    for file in (edited, added):  # in the database, but never saved to the vector file
        indexer.index_pages(file, [make_page(file.path, 1, "second version")])

    restarted = Indexer(store, VectorIndex(64, path), HashingEmbedder(64))
    assert restarted.repair() == 2
    assert not restarted.needs_embedding(kept.path)
    assert restarted.embed_file(edited.path) and restarted.embed_file(added.path)
    assert sorted(restarted.vectors.keys()) == sorted(store.chunk_ids())
    assert restarted.repair() == 0


def test_changing_the_text_model_embeds_everything_again(store, tmp_path):
    path = tmp_path / "v.usearch"
    indexer = Indexer(store, VectorIndex(64, path), HashingEmbedder(64))
    indexer.use_model("old")
    book = make_file("C:/a.pdf")
    indexer.index_pages(book, [make_page(book.path, 1, "deadlock")])
    indexer.use_model("old")
    assert len(indexer.vectors) == 1 and indexer.repair() == 0
    indexer.use_model("new")
    assert len(VectorIndex(64, path)) == 0  # gone on disk too, in case of a crash
    assert indexer.repair() == 1 and indexer.needs_embedding(book.path)
