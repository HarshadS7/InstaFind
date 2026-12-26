"""Figures: from drawings and captions in a PDF to a boxed search result."""

import pytest

from engine.contracts import ResultKind
from engine.index.figures import find_figures
from engine.index.indexer import Indexer
from engine.readers.pdf import read_pdf
from engine.search.searcher import Searcher, pick_figure
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder
from tests.helpers import make_file, make_pdf, text_at

GRAPH = "100 500 200 150 re S\n"  # y 150..300 from the top
QUEUE = "100 200 200 150 re S\n"  # y 450..600 from the top
TWO_FIGURES = (
    text_at(50, 750, "Figure 7.3 shows how processes wait for each other.")
    + GRAPH
    + text_at(100, 485, "Figure 7.3: Resource graph with a deadlock")
    + text_at(100, 472, "between two processes")
    + QUEUE
    + text_at(100, 185, "Fig. 7.4 Ready queue")
)


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "os.pdf"
    prose = text_at(50, 700, "A deadlock between two processes: diagram, diagram, deadlock.")
    path.write_bytes(make_pdf((prose, ""), (TWO_FIGURES, "")))
    return str(path)


def test_captions_go_to_the_picture_next_to_them(book):
    page = list(read_pdf(book))[1]
    figures = {f.caption: f.box for f in find_figures(page)}
    assert set(figures) == {
        "Figure 7.3: Resource graph with a deadlock between two processes",
        "Fig. 7.4 Ready queue",
    }
    assert figures["Fig. 7.4 Ready queue"] == pytest.approx((100, 450, 300, 600), abs=2)


def test_asking_for_a_diagram_returns_the_boxed_figure(store, book):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    indexer.index_pages(make_file(book), read_pdf(book))
    searcher = Searcher(store, indexer.vectors, indexer.embedder)

    hit = searcher.search("diagram showing deadlock between two processes")[0]
    assert (hit.kind, hit.page) == (ResultKind.FIGURE, 2)
    assert hit.snippet.startswith("Figure 7.3")
    assert hit.highlight.boxes[0] == pytest.approx((100, 150, 300, 300), abs=2)

    plain = searcher.search("deadlock between two processes")
    assert all(r.kind == ResultKind.TEXT for r in plain)


def test_reindexing_replaces_figures(store, book):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    for _ in range(2):
        indexer.index_pages(make_file(book), read_pdf(book))
    assert store.conn.execute("SELECT COUNT(*) FROM figures").fetchone() == (2,)


def test_pick_figure_does_not_guess_between_unrelated_figures():
    a, b = (0, 0, 1, 1), (2, 2, 3, 3)
    assert pick_figure([("Figure 1 Cats", a), ("Figure 2 Dogs", b)], ["process"]) is None
    assert pick_figure([("Figure 1 Cats", a), ("Figure 2 Processes", b)], ["process"])[1] == b
    assert pick_figure([("", a)], ["process"]) == ("", a)
