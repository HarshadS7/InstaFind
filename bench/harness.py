"""Index a corpus into a temporary folder, run the queries through the engine and score them."""

from __future__ import annotations

import tempfile
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from bench import metrics
from bench.queries import Answer, Query
from engine.api.real import RealBackend
from engine.contracts import Result
from engine.index.indexer import Indexer
from engine.index.scheduler import ReadPages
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


@contextmanager
def _open_index(
    corpus: Path, embedder: TextEmbedder, readers: Mapping[str, ReadPages]
) -> Iterator[tuple[RealBackend, IndexStats]]:
    with tempfile.TemporaryDirectory(prefix="instafind-bench-") as tmp:
        store = Store(Path(tmp) / "bench.sqlite")
        try:
            vectors = VectorIndex(embedder.dim, Path(tmp) / "vectors.usearch")
            stats = _index_corpus(Indexer(store, vectors, embedder), corpus, readers)
            yield RealBackend(store, vectors, embedder), stats
        finally:
            store.close()  # Windows can't delete an open database


def _matches(result: Result, answer: Answer, corpus: Path) -> bool:
    doc = Path(result.path).relative_to(corpus).as_posix()
    same_doc = doc.casefold() == answer.doc.casefold()
    return same_doc and (answer.page is None or result.page == answer.page)


def score(query: Query, results: Sequence[Result], corpus: Path) -> tuple[int | None, bool | None]:
    """Rank of the first correct result, and whether its highlight hits the answer box."""
    rank = metrics.first_correct_rank(
        [any(_matches(r, a, corpus) for a in query.answers) for r in results]
    )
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
) -> BenchResult:
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    corpus = corpus.resolve()  # the walker reports resolved paths
    with _open_index(corpus, embedder, readers) as (backend, stats):
        for query in queries[:WARMUP_QUERIES]:
            backend.search(query.query, None, LIMIT)
        outcomes: list[Outcome] = []
        for query in queries:
            latencies: list[float] = []
            for _ in range(repeat):
                started = time.perf_counter()
                results = backend.search(query.query, None, LIMIT)
                latencies.append((time.perf_counter() - started) * 1000)
            rank, hit = score(query, results, corpus)
            outcomes.append(Outcome(query.id, query.query, query.type, rank, hit, tuple(latencies)))
    return BenchResult(stats, tuple(outcomes))
