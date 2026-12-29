"""Index a corpus into a temporary folder, run the queries through the engine and score them."""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from bench import metrics
from bench.queries import Answer, Query
from engine.api.real import DATABASE, VECTORS, RealBackend
from engine.contracts import ReadPages, Result
from engine.index.indexer import Indexer
from engine.models.base import TextEmbedder
from engine.scan.walker import walk_files
from engine.store.db import Store
from engine.store.vectors import VectorIndex

LIMIT = 20  # what the app asks for, so latency matches what the user waits for
WARMUP_QUERIES = 3


@dataclass(frozen=True, slots=True)
class IndexStats:
    files: int
    pages: int
    seconds: float
    failed: tuple[str, ...] = ()  # files a reader could not read; searchable by name only


@dataclass(frozen=True, slots=True)
class Outcome:
    id: str
    query: str
    type: str
    rank: int | None
    highlight_hit: bool | None
    latencies_ms: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class BenchResult:
    index: IndexStats
    outcomes: tuple[Outcome, ...]


def _index_corpus(indexer: Indexer, corpus: Path, readers: Mapping[str, ReadPages]) -> IndexStats:
    files = pages = 0
    failed: list[str] = []
    started = time.perf_counter()
    for file in walk_files(corpus):
        files += 1
        read = readers.get(file.ext)
        if read is not None:
            try:
                pages += indexer.index_pages(file, read(file.path))
                continue
            except Exception as error:  # one broken file must not end the run
                failed.append(f"{file.path}: {error}")
        indexer.add_file(file)
    return IndexStats(files, pages, time.perf_counter() - started, tuple(failed))


def _open_read_only(index: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{(index / DATABASE).resolve().as_uri()}?mode=ro", uri=True)


def index_model(index: Path) -> str | None:
    """The text model that made an engine data folder's vectors."""
    with closing(_open_read_only(index)) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'text_model'").fetchone()
    return row[0] if row else None


def _copy_index(index: Path, target: Path) -> None:
    """Copy an engine data folder's index, so a benchmark never touches the original."""
    source = _open_read_only(index)
    copy = sqlite3.connect(target / DATABASE)
    try:
        source.backup(copy)  # unlike a file copy, this includes what is still in the WAL
    finally:
        copy.close()
        source.close()
    shutil.copyfile(index / VECTORS, target / VECTORS)


@contextmanager
def _open_index(
    corpus: Path,
    embedder: TextEmbedder,
    readers: Mapping[str, ReadPages],
    index: Path | None = None,
) -> Iterator[tuple[RealBackend, IndexStats]]:
    with tempfile.TemporaryDirectory(prefix="instafind-bench-") as tmp:
        if index is not None:
            _copy_index(index, Path(tmp))
        store = Store(Path(tmp) / DATABASE)
        try:
            vectors = VectorIndex(embedder.dim, Path(tmp) / VECTORS)
            if index is None:
                stats = _index_corpus(Indexer(store, vectors, embedder), corpus, readers)
            else:
                counts = store.counts()
                stats = IndexStats(counts["files"], counts["pages"], 0.0)
            yield RealBackend(store, vectors, embedder), stats
        finally:
            store.close()  # Windows can't delete an open database


def _matches(result: Result, answer: Answer, corpus: Path) -> bool:
    doc = Path(result.path).relative_to(corpus).as_posix()
    same_doc = doc.casefold() == answer.doc.casefold()
    return same_doc and (answer.page is None or result.page == answer.page)


def _page_texts(store: Store, results: Sequence[Result]) -> list[str]:
    """The full text of each result's page; empty for a file found by name."""
    sql = """
        SELECT p.text FROM pages p JOIN files f ON f.id = p.file_id
        WHERE f.path = ? AND p.page_no = ?
    """
    rows = [store.conn.execute(sql, (r.path, r.page)).fetchone() for r in results]
    return [row[0] if row else "" for row in rows]


def score(
    query: Query, results: Sequence[Result], corpus: Path, texts: Sequence[str] = ()
) -> tuple[int | None, bool | None]:
    """Rank of the first correct result, and whether its highlight hits the answer box. `texts`
    holds the page text of each result, for queries with an `expect`. A "none" query is answered
    correctly by no results at all."""
    if query.type == "none":
        return (None if results else 1), None
    correct = [any(_matches(r, a, corpus) for a in query.answers) for r in results]
    if query.expect is not None:
        found = [query.expect.search(text) is not None for text in texts]
        correct = [a or b for a, b in zip(correct, found, strict=True)]
    rank = metrics.first_correct_rank(correct)
    boxed = [a for a in query.answers if a.box is not None]
    if not boxed:
        return rank, None
    for result in results:
        here = [a for a in boxed if _matches(result, a, corpus)]
        if here:
            found = result.highlight.boxes if result.highlight else ()
            return rank, any(metrics.highlight_hit(found, a.box) for a in here)
    return rank, False  # the boxed page never came up, so nothing was highlighted


def run_benchmark(
    corpus: Path,
    queries: Sequence[Query],
    embedder: TextEmbedder,
    readers: Mapping[str, ReadPages],
    repeat: int = 5,
    index: Path | None = None,
) -> BenchResult:
    """`index` is an engine data folder to search instead of indexing `corpus` from scratch."""
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    corpus = corpus.resolve()  # the walker reports resolved paths
    with _open_index(corpus, embedder, readers, index) as (backend, stats):
        for query in queries[:WARMUP_QUERIES]:
            backend.search(query.query, None, LIMIT)
        outcomes: list[Outcome] = []
        for query in queries:
            latencies: list[float] = []
            for _ in range(repeat):
                started = time.perf_counter()
                results = backend.search(query.query, None, LIMIT)
                latencies.append((time.perf_counter() - started) * 1000)
            texts = _page_texts(backend.store, results) if query.expect else ()
            rank, hit = score(query, results, corpus, texts)
            outcomes.append(Outcome(query.id, query.query, query.type, rank, hit, tuple(latencies)))
    return BenchResult(stats, tuple(outcomes))
