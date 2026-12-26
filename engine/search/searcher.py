"""Hybrid search: page keywords + chunk embeddings + file names, merged with RRF (contract 4.3)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from engine.contracts import Result, ResultKind, Scope
from engine.models.base import Reranker, TextEmbedder
from engine.readers.render import is_image
from engine.search.fuse import rrf
from engine.search.keyword import content_terms, query_terms, to_match
from engine.search.rerank import rerank
from engine.search.snippet import make_snippet
from engine.store.db import Store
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
    snippet_words: int = 32
    # Rerank the top N with a cross-encoder. Off by default: ~270 ms for 20 on a laptop CPU,
    # over the whole 200 ms budget. Turn on once the benchmark shows it pays for itself.
    rerank_n: int = 0
    # Meaning-only hits below this cosine similarity are noise. With bge-small on the sample
    # benchmark, right pages score 0.70 or more and unrelated ones mostly below 0.6.
    dense_min_similarity: float = 0.55
    # A scoped search compares every chunk in scope, up to this many. That is exact, and quick for
    # the usual case of one open document.
    exact_chunks: int = 20_000


@dataclass(slots=True)
class _DenseHits:
    ranking: list[PageKey]
    anchor: dict[int, int]  # page id -> char offset of its best chunk
    score: dict[int, float]  # page id -> best chunk similarity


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
        keyword = self._keyword_pages(content_terms(terms), scope)
        dense = self._dense_pages(query, scope)
        rankings = [
            keyword,
            dense.ranking,
            self._file_names(terms, scope, require_all=True),
            self._file_names(terms, scope, require_all=False),
        ]
        fused = rrf(rankings, k=cfg.rrf_k, weights=cfg.weights)

        rerank_n = cfg.rerank_n if self.reranker else 0
        want = max(limit, rerank_n)
        top = fused[:want]
        pages = self.store.page_rows([key[1] for key, _ in top if key[0] == "p"])
        file_rows = self.store.files_by_id([key[1] for key, _ in top if key[0] == "f"])

        results: list[Result] = []
        for (kind, item_id), score in top:
            if kind == "p" and (row := pages.get(item_id)):
                results.append(
                    Result(
                        path=row.path,
                        title=row.name,
                        score=score,
                        kind=ResultKind.IMAGE if is_image(row.path) else ResultKind.TEXT,
                        page=row.page_no,
                        chapter=row.chapter,
                        snippet=make_snippet(
                            row.text,
                            terms,
                            anchor=dense.anchor.get(item_id),
                            max_words=cfg.snippet_words,
                        ),
                        extra={"dense": dense.score.get(item_id, 0.0)},
                    )
                )
            elif kind == "f" and (f := file_rows.get(item_id)):
                results.append(Result(path=f.path, title=f.name, score=score, kind=ResultKind.FILE))
        if rerank_n:
            results = rerank(query, results, self.reranker, rerank_n)
        return results[:limit]

    def _keyword_pages(self, terms: list[str], scope: Scope | None) -> list[PageKey]:
        match = to_match(terms)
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
        for chunk_id, similarity in chunk_hits:
            if similarity < self.config.dense_min_similarity:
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
