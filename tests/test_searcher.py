import pytest

from engine.contracts import ResultKind, Scope
from engine.index.indexer import Indexer
from engine.search.searcher import Searcher, in_scope
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_page


@pytest.fixture
def searcher(store):
    embedder = HashingEmbedder(64)
    vectors = VectorIndex(dim=64)
    indexer = Indexer(store, vectors, embedder)
    os_book = make_file("C:/books/operating_systems.pdf")
    indexer.index_pages(
        os_book,
        [
            make_page(os_book.path, 1, "Introduction to processes and threads.", chapter="Ch 1"),
            make_page(
                os_book.path,
                212,
                "A deadlock occurs when two processes each hold a "
                "resource and wait for the other forever.",
                chapter="Ch 7 Deadlocks",
            ),
        ],
    )
    bio = make_file("C:/notes/biology.pdf")
    indexer.index_pages(bio, [make_page(bio.path, 3, "Enzymes speed up reactions.")])
    indexer.add_file(make_file("C:/notes/laser_formulas.pdf"))
    return Searcher(store, vectors, embedder)


def test_finds_right_page_with_chapter_and_snippet(searcher):
    top = searcher.search("deadlock between two processes")[0]
    assert (top.kind, top.title, top.page, top.chapter) == (
        ResultKind.TEXT,
        "operating_systems.pdf",
        212,
        "Ch 7 Deadlocks",
    )
    assert "deadlock" in top.snippet.lower()


def test_file_name_match_while_typing(searcher):
    results = searcher.search("laser form")
    assert results[0].kind == ResultKind.FILE and results[0].title == "laser_formulas.pdf"


def test_scope_filters_results(searcher):
    results = searcher.search("processes", scope=Scope(folders=("C:/notes",)))
    assert all(r.path.startswith("C:/notes") for r in results)


def test_empty_and_punctuation_queries(searcher):
    assert searcher.search("") == []
    assert searcher.search("  ?! ") == []


def test_limit_respected(searcher):
    assert len(searcher.search("processes enzymes deadlock", limit=1)) == 1


def test_in_scope_rules():
    assert in_scope("C:\\Notes\\a.pdf", Scope(folders=("c:/notes",)))
    assert not in_scope("C:/notesX/a.pdf", Scope(folders=("C:/notes",)))
    assert in_scope("C:/a.PDF", Scope(exts=(".pdf",)))
    assert not in_scope("C:/a.pdf", Scope(paths=("C:/b.pdf",)))
    assert in_scope("C:/a.pdf", None)


class ReverseReranker:
    """Prefers whichever passage mentions enzymes: lets tests see reordering."""

    def score(self, query, passages):
        import numpy as np

        return np.array([1.0 if "Enzymes" in p else 0.0 for p in passages], dtype=np.float32)


def test_reranker_reorders_head(store, searcher):
    from engine.search.searcher import SearchConfig, Searcher

    ranked = Searcher(
        store, searcher.vectors, searcher.embedder, SearchConfig(rerank_n=5), ReverseReranker()
    ).search("processes enzymes")
    assert ranked[0].title == "biology.pdf" and "rerank" in ranked[0].extra
