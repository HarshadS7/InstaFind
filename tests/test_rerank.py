import numpy as np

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
