"""Hybrid search: page keywords + chunk embeddings + file names, merged with RRF (contract 4.3)."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from engine.contracts import BBox, Highlight, Result, ResultKind, Scope
from engine.models.base import Reranker, TextEmbedder
from engine.readers.render import is_image
from engine.search.fuse import rrf
from engine.search.group import one_per_file, without_copies
from engine.search.keyword import FIGURE_WORDS, content_terms, is_typing, query_terms, to_match
from engine.search.rerank import rerank
from engine.search.snippet import coverage, make_snippet, matcher_for
from engine.store.db import PageRow, Store
from engine.store.vectors import VectorIndex

PageKey = tuple[str, int]  # ("p", page id) or ("f", file id)


@dataclass(frozen=True, slots=True)
class SearchConfig:
    keyword_k: int = 100
    dense_k: int = 100
    file_k: int = 20
    rrf_k: int = 60
    # keyword pages, dense pages, file name matching every term, file name matching any term
    weights: tuple[float, float, float, float] = (1.0, 1.0, 1.5, 0.8)
    caption_k: int = 20
    caption_weight: float = 2.0  # figure captions, only when the query asks for a picture
    snippet_words: int = 32
    # Rerank the top N with a cross-encoder. Off by default: ~270 ms for 20 on a laptop CPU,
    # over the whole 200 ms budget. Turn on once the benchmark shows it pays for itself.
    rerank_n: int = 0
    # A page is shown only if its meaning is close to the query, or it has most of its words.
    # Close means at least `dense_min_similarity`, and not far behind the best page. Tuned on
    # the off-topic queries in bench/conversational.jsonl for bge-small-en-v1.5; another
    # model needs other numbers.
    dense_min_similarity: float = 0.55
    dense_max_gap: float = 0.08
    min_coverage: float = 0.75  # share of the query's words, not counting stopwords
    pool: int = 60  # best candidates checked for relevance
    # A scoped search compares every chunk in scope, up to this many. That is exact, and quick for
    # the usual case of one open document.
    exact_chunks: int = 20_000


@dataclass(slots=True)
class _DenseHits:
    ranking: list[PageKey]
    anchor: dict[int, int]  # page id -> char offset of its best chunk
    score: dict[int, float]  # page id -> best chunk similarity


def subject_of(terms: list[str]) -> list[str]:
    """What a picture should show: "diagram of a deadlock" -> deadlock."""
    return [t for t in content_terms(terms) if t not in FIGURE_WORDS]


def pick_figure(figures: list[tuple[str, BBox]], subject: list[str]) -> tuple[str, BBox] | None:
    """The (caption, box) that fits `subject` best. Without a fitting caption, only a page's
    sole figure is a safe guess."""

    match = matcher_for(tuple(subject))

    def fit(figure: tuple[str, BBox]) -> int:
        return len({term for word in figure[0].split() for term in match(word)})

    best = max(figures, key=fit, default=None)
    return best if best and (fit(best) or len(figures) == 1) else None


def _as_figure(result: Result, row: PageRow, caption: str, box: BBox) -> Result:
    return replace(
        result,
        kind=ResultKind.FIGURE,
        snippet=caption,
        highlight=Highlight(boxes=(box,), page_size=(row.width, row.height)),
    )


class Searcher:
    def __init__(
        self,
        store: Store,
        vectors: VectorIndex,
        embedder: TextEmbedder,
        config: SearchConfig = SearchConfig(),
        reranker: Reranker | None = None,
    ) -> None:
        self.store = store
        self.vectors = vectors
        self.embedder = embedder
        self.config = config
        self.reranker = reranker

    def search(self, query: str, scope: Scope | None = None, limit: int = 20) -> list[Result]:
        terms = query_terms(query)
        if not terms:
            return []
        cfg = self.config
        content = content_terms(terms)
        dense = self._dense_pages(query, scope)
        named = self._file_names(content, scope, require_all=True)
        rankings = [
            self._keyword_pages(content, scope, is_typing(query, content)),
            dense.ranking,
            named,
            self._file_names(content, scope, require_all=False),
        ]
        weights = cfg.weights
        wants_figure = not FIGURE_WORDS.isdisjoint(terms)
        subject = subject_of(terms) if wants_figure else content
        if wants_figure:
            rankings.append(self._figure_pages(subject, scope))
            weights += (cfg.caption_weight,)
        fused = rrf(rankings, k=cfg.rrf_k, weights=weights)

        rerank_n = cfg.rerank_n if self.reranker else 0
        top = fused[: max(limit, rerank_n, cfg.pool)]
        # Looking inside one document lists its pages; anything wider lists files.
        by_file = scope is None or not scope.paths

        def covers(text: str) -> bool:
            return coverage(text, subject or content) >= cfg.min_coverage

        rows = self.store.page_rows([key[1] for key, _ in top if key[0] == "p"])
        relevant = [
            row
            for (kind, item_id), _ in top
            if kind == "p"
            and (row := rows.get(item_id))
            and (item_id in dense.score or covers(f"{row.chapter or ''} {row.text}"))
        ]
        pages = {row.id: row for row in (without_copies(relevant) if by_file else relevant)}
        file_rows = {
            file_id: file
            for file_id, file in self.store.files_by_id(
                [key[1] for key, _ in top if key[0] == "f"]
            ).items()
            if ("f", file_id) in named or covers(file.path)
        }
        figures = self.store.page_figures(list(pages)) if wants_figure else {}

        results: list[Result] = []
        for (kind, item_id), score in top:
            if kind == "p" and (row := pages.get(item_id)):
                result = self._page_result(row, dense, score)
                if (figure := pick_figure(figures.get(item_id, []), subject)) is not None:
                    result = _as_figure(result, row, *figure)
                results.append(result)
            elif kind == "f" and (f := file_rows.get(item_id)):
                results.append(Result(path=f.path, title=f.name, score=score, kind=ResultKind.FILE))

        places = {(row.path, row.page_no): row for row in pages.values()}

        def with_snippet(result: Result) -> Result:
            row = places.get((result.path, result.page))
            if row is None or result.snippet:
                return result
            anchor, size = dense.anchor.get(row.id), cfg.snippet_words
            return replace(
                result, snippet=make_snippet(row.text, terms, anchor=anchor, max_words=size)
            )

        if rerank_n:
            results = rerank(query, [with_snippet(r) for r in results], self.reranker, rerank_n)
        # Snippets are the slowest part of a search, so only the rows on show get one.
        shown = (one_per_file(results) if by_file else results)[:limit]
        return [with_snippet(r) for r in shown]

    def _page_result(self, row: PageRow, dense: _DenseHits, score: float) -> Result:
        return Result(
            path=row.path,
            title=row.name,
            score=score,
            kind=ResultKind.IMAGE if is_image(row.path) else ResultKind.TEXT,
            page=row.page_no,
            chapter=row.chapter,
            extra={"dense": dense.score.get(row.id, 0.0)},
        )

    def _figure_pages(self, terms: list[str], scope: Scope | None) -> list[PageKey]:
        match = to_match(terms)
        if match is None:
            return []
        hits = self.store.search_captions_fts(match, self.config.caption_k, scope)
        return [("p", pid) for pid in hits]

    def _keyword_pages(self, terms: list[str], scope: Scope | None, typing: bool) -> list[PageKey]:
        match = to_match(terms, prefix_last=typing)
        if match is None:
            return []
        hits = self.store.search_pages_fts(match, self.config.keyword_k, scope)
        return [("p", pid) for pid, _ in hits]

    def _file_names(
        self, terms: list[str], scope: Scope | None, *, require_all: bool
    ) -> list[PageKey]:
        match = to_match(terms, prefix_last=True, require_all=require_all)
        if match is None:
            return []
        hits = self.store.search_files_fts(match, self.config.file_k, scope)
        return [("f", fid) for fid, _ in hits]

    def _dense_pages(self, query: str, scope: Scope | None) -> _DenseHits:
        hits = _DenseHits([], {}, {})
        if not len(self.vectors):
            return hits
        vector = self.embedder.embed_queries([query])[0]
        chunk_hits = self._nearest_chunks(vector, scope)
        chunks = self.store.chunk_pages([cid for cid, _ in chunk_hits])
        best = chunk_hits[0][1] if chunk_hits else 0.0
        floor = max(self.config.dense_min_similarity, best - self.config.dense_max_gap)
        for chunk_id, similarity in chunk_hits:
            if similarity < floor:
                break  # hits are sorted, the rest are weaker
            if chunk_id not in chunks:
                continue  # chunk deleted since the vector was written
            page_id, start, _ = chunks[chunk_id]
            if page_id not in hits.score:  # first hit is the page's best chunk
                hits.ranking.append(("p", page_id))
                hits.anchor[page_id] = start
                hits.score[page_id] = similarity
        return hits

    def _nearest_chunks(self, vector: np.ndarray, scope: Scope | None) -> list[tuple[int, float]]:
        """Chunks closest to the query as (chunk id, similarity), best first."""
        cfg = self.config
        if scope is None:
            return self.vectors.search(vector, cfg.dense_k)
        ids = self.store.chunk_ids_in(scope, cfg.exact_chunks + 1)
        if len(ids) <= cfg.exact_chunks:
            return self.vectors.search_among(vector, ids, cfg.dense_k)
        # A big folder: search everything, then keep what lies in scope.
        allowed = set(self.store.chunk_ids_in(scope, -1))
        return [hit for hit in self.vectors.search(vector, cfg.dense_k * 10) if hit[0] in allowed]
