from dataclasses import replace

import pytest

from engine.contracts import ResultKind, Scope
from engine.index.indexer import Indexer
from engine.search.searcher import SearchConfig, Searcher
from engine.store.scope import in_scope, scope_filter
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_page

STRICT = SearchConfig(dense_min_similarity=0.67)  # suits the fake embedder, not the real model
ANY_WORD = replace(STRICT, min_coverage=0.0)  # shows pages with any of the words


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
    return Searcher(store, vectors, embedder, STRICT)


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
    loose = Searcher(searcher.store, searcher.vectors, searcher.embedder, ANY_WORD)
    assert len(loose.search("processes enzymes deadlock")) == 2
    assert len(loose.search("processes enzymes deadlock", limit=1)) == 1


def test_weak_matches_are_left_out(searcher):
    assert searcher.search("banana helicopter") == []
    assert searcher.search("deadlock recipes with chicken and rice") == []  # one word of four
    assert searcher.search("i remember something about a deadlock")[0].page == 212


def test_unfinished_last_word_matches_by_its_beginning(searcher):
    assert searcher.search("deadl")[0].page == 212
    assert searcher.search("deadl ") == []  # a space ends the word


def test_one_row_per_file_and_no_second_copies(store):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    texts = ["deadlock deadlock", "deadlock and more words", "deadlock again with other words"]
    for path in ("C:/a/book.pdf", "C:/b/book copy.pdf"):
        pages = [make_page(path, n, text) for n, text in enumerate(texts, 1)]
        indexer.index_pages(make_file(path), pages)
    searcher = Searcher(store, indexer.vectors, indexer.embedder)
    (row,) = searcher.search("deadlock")
    assert {row.page, *row.other_pages} == {1, 2, 3}
    inside = searcher.search("deadlock", Scope(paths=("C:/b/book copy.pdf",)))
    assert sorted(r.page for r in inside) == [1, 2, 3]  # find in document lists every page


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
    ranked = Searcher(
        store,
        searcher.vectors,
        searcher.embedder,
        replace(ANY_WORD, rerank_n=5),
        ReverseReranker(),
    ).search("processes enzymes")
    assert ranked[0].title == "biology.pdf" and "rerank" in ranked[0].extra


def test_in_scope_and_its_sql_version_agree(store):
    paths = ["C:\\Notes\\a.pdf", "C:/notesX/a.pdf", "C:/Notes/sub/É.docx", "D:/b.pdf"]
    for path in paths:
        store.upsert_file(make_file(path))
    for scope in (
        None,
        Scope(folders=("c:/notes/",)),
        Scope(folders=("C:\\Notes", "D:/")),
        Scope(paths=("c:/notes/SUB/é.docx",)),
        Scope(exts=(".PDF",), folders=("C:/",)),
    ):
        where, params = scope_filter(scope)
        rows = store.conn.execute(f"SELECT path FROM files f WHERE {where}", params)
        assert {r[0] for r in rows} == {p for p in paths if in_scope(p, scope)}


def test_find_in_one_document_is_not_crowded_out_by_the_rest(store):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    for n in range(5):
        file = make_file(f"C:/lib/{n}.pdf")
        indexer.index_pages(file, [make_page(file.path, p, "deadlock " * 9) for p in range(1, 40)])
    mine = make_file("C:/mine.pdf")
    text = "one long page of other words that mentions deadlock once"
    indexer.index_pages(mine, [make_page(mine.path, 1, text)])
    config = SearchConfig(dense_min_similarity=0.0)
    searcher = Searcher(store, indexer.vectors, indexer.embedder, config)
    hits = searcher.search("deadlock", Scope(paths=(mine.path,)), 10)
    assert [h.path for h in hits] == [mine.path]
    assert hits[0].extra["dense"] > 0
