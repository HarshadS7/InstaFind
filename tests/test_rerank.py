import os
from pathlib import Path

import numpy as np
import pytest

from engine.contracts import Result, ResultKind
from engine.search.rerank import passage_for, rerank


class ByLength:
    def score(self, query, passages):
        return np.array([len(p) for p in passages], dtype=np.float32)


def _r(title, snippet=""):
    return Result(path=title, title=title, score=0.0, kind=ResultKind.TEXT, snippet=snippet)


def test_passage_joins_non_empty_parts():
    r = Result(path="x", title="os.pdf", score=0, kind=ResultKind.TEXT, chapter=None, snippet="hi")
    assert passage_for(r) == "os.pdf · hi"


def test_rerank_reorders_only_head():
    results = [_r("a"), _r("b", "long snippet"), _r("c", "x")]
    out = rerank("q", results, ByLength(), top_n=2)
    assert [r.title for r in out] == ["b", "a", "c"]
    assert "rerank" in out[0].extra and "rerank" not in out[2].extra


def test_rerank_single_result_untouched():
    results = [_r("a")]
    assert rerank("q", results, ByLength(), top_n=5) == results


RERANK_DIR = Path(os.environ.get("INSTAFIND_RERANK_MODEL", "models/jina-reranker-v1-tiny-en"))


@pytest.mark.skipif(not RERANK_DIR.exists(), reason="reranker model not downloaded")
def test_real_reranker_prefers_relevant_passage():
    from engine.models.onnx_rerank import OnnxReranker

    scores = OnnxReranker(RERANK_DIR).score(
        "two processes waiting on each other forever",
        [
            "Photosynthesis converts light into chemical energy.",
            "Deadlock occurs when processes hold resources and wait for each other.",
        ],
    )
    assert scores.shape == (2,) and scores[1] > scores[0]
