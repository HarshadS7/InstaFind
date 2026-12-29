"""Benchmark metrics, query validation and one small end-to-end run."""

from __future__ import annotations

import json

import pytest

from bench import metrics
from bench.harness import run_benchmark, score
from bench.queries import QueryError, check_documents, load_queries
from bench.report import save, summaries
from engine.contracts import Result, ResultKind
from engine.readers.pdf import read_pdf
from scripts.demo_pdf import DemoPage, build
from tests.fakes import HashingEmbedder


def test_ranking_metrics():
    ranks = [1, 4, None, 7]
    assert metrics.first_correct_rank([False, True, True]) == 2
    assert metrics.first_correct_rank([False]) is None
    assert metrics.recall_at_k(ranks, 1) == 0.25
    assert metrics.recall_at_k(ranks, 5) == 0.5
    assert metrics.mrr(ranks) == pytest.approx((1 + 1 / 4 + 1 / 7) / 4)


def test_percentile_is_nearest_rank():
    values = [40, 10, 30, 20]
    assert metrics.percentile(values, 50) == 20
    assert metrics.percentile(values, 95) == 40
    with pytest.raises(ValueError):
        metrics.percentile([], 50)


def test_highlight_hit():
    answer = (10, 10, 20, 20)
    assert metrics.highlight_hit([(0, 0, 1, 1), (14, 14, 16, 16)], answer) is True
    assert metrics.highlight_hit([(16, 10, 26, 20)], answer) is False
    assert metrics.highlight_hit([], answer) is False
    assert metrics.highlight_hit([answer], None) is None
    assert metrics.iou(answer, answer) == 1.0


GOOD = {"id": "q1", "query": "x", "type": "text", "answers": [{"doc": "a.pdf", "page": 1}]}


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("{not json", "line 3"),
        (json.dumps(GOOD), "duplicate id"),
        (json.dumps({**GOOD, "id": "q2", "type": "photo"}), "'type'"),
        (json.dumps({**GOOD, "id": "q2", "answers": []}), "'answers'"),
        (json.dumps({**GOOD, "id": "q2", "answers": [{"doc": "../a.pdf"}]}), "relative"),
        (json.dumps({**GOOD, "id": "q2", "answers": [{"doc": "a.pdf", "page": 0}]}), "'page'"),
        (
            json.dumps({**GOOD, "id": "q2", "answers": [{"doc": "a.pdf", "box": [0, 0, 1, 1]}]}),
            "needs a 'page'",
        ),
    ],
)
def test_bad_query_lines_are_reported_with_their_number(tmp_path, bad, message):
    path = tmp_path / "q.jsonl"
    path.write_text(f"{json.dumps(GOOD)}\n\n{bad}\n", encoding="utf-8")
    with pytest.raises(QueryError, match=message) as error:
        load_queries(path)
    assert "line 3" in str(error.value)


def test_expected_text_and_queries_without_an_answer(tmp_path):
    path = tmp_path / "q.jsonl"
    lines = [
        {"id": "e", "query": "x", "type": "text", "expect": "dead.?lock"},
        {"id": "n", "query": "x", "type": "none"},
    ]
    path.write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    expect, none = load_queries(path)
    results = [Result("a.pdf", "a.pdf", 1.0, ResultKind.TEXT, page=n) for n in (1, 2)]
    assert score(expect, results, tmp_path, ["other", "A Deadlock"]) == (2, None)
    assert score(none, results, tmp_path) == (None, None)
    assert score(none, [], tmp_path) == (1, None)


def test_end_to_end(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    pdf, words = build(
        [DemoPage("Fruit", "Bananas are yellow."), DemoPage("Space", "Comets have icy tails.")]
    )
    (corpus / "notes.pdf").write_bytes(pdf)
    (corpus / "holiday plans.bin").write_bytes(b"no reader for this")
    box = next(w.box for w in words[1] if w.text == "icy")
    rows = [
        {**GOOD, "query": "icy comets", "answers": [{"doc": "notes.pdf", "page": 2, "box": box}]},
        {"id": "q2", "query": "holiday", "type": "filename"}
        | {"answers": [{"doc": "holiday plans.bin"}]},
    ]
    path = tmp_path / "q.jsonl"
    path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    queries = load_queries(path)
    check_documents(queries, corpus, path)

    result = run_benchmark(corpus, queries, HashingEmbedder(), {"pdf": read_pdf}, repeat=2)

    assert (result.index.files, result.index.pages, result.index.failed) == (2, 2, ())
    assert [o.rank for o in result.outcomes] == [1, 1]
    assert [o.highlight_hit for o in result.outcomes] == [True, None]
    overall = summaries(result)[-1]
    assert overall.recall[1] == 1.0 and overall.highlight_hit_rate == 1.0
    json_path, md_path = save(result, tmp_path / "out", {})
    assert json_path.name.endswith(".local.json") and md_path.name.endswith(".local.md")


def test_missing_document_names_the_line(tmp_path):
    path = tmp_path / "q.jsonl"
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    with pytest.raises(QueryError, match="line 1"):
        check_documents(load_queries(path), tmp_path, path)
