import pytest

from engine.search.fuse import rrf
from engine.search.keyword import content_terms, query_terms, to_match
from engine.search.snippet import TermMatcher, make_snippet


def test_query_terms_lowercase_dedupe_and_strip_syntax():
    assert query_terms('Deadlock "OR" deadlock* NEAR(x)') == ["deadlock", "or", "near", "x"]


def test_content_terms_drop_stopwords_unless_all_stopwords():
    assert content_terms(["diagram", "showing", "the", "deadlock"]) == ["diagram", "deadlock"]
    assert content_terms(["the", "of"]) == ["the", "of"]


def test_to_match_quotes_and_prefix():
    assert to_match(["dead", "proc"], prefix_last=True) == '"dead" OR "proc"*'
    assert to_match(["dead", "proc"], require_all=True) == '"dead" AND "proc"'
    assert to_match([]) is None


def test_rrf_rewards_agreement_and_is_deterministic():
    fused = rrf([["a", "b", "c"], ["b", "a"]])
    assert [k for k, _ in fused][:2] in (["a", "b"], ["b", "a"])
    assert fused[0][1] == pytest.approx(fused[1][1])
    assert [k for k, _ in rrf([["x", "y"], ["y"]])] == ["y", "x"]


def test_rrf_weights_and_validation():
    assert [k for k, _ in rrf([["a"], ["b"]], weights=[1.0, 2.0])] == ["b", "a"]
    with pytest.raises(ValueError):
        rrf([["a"]], weights=[1.0, 2.0])


def test_snippet_picks_window_with_most_terms():
    middle = ["deadlock", "occurs", "when", "processes", "wait"]
    text = " ".join(["filler"] * 50 + middle + ["tail"] * 50)
    snip = make_snippet(text, ["deadlock", "process"], max_words=10)
    assert "deadlock" in snip and "processes" in snip
    assert snip.startswith("… ") and snip.endswith(" …")


def test_snippet_falls_back_to_anchor_then_start():
    text = "alpha beta gamma delta epsilon"
    anchored = make_snippet(text, ["zzz"], anchor=text.index("gamma"), max_words=2)
    assert anchored.startswith("… gamma")
    assert make_snippet(text, ["zzz"], max_words=2) == "alpha beta …"
    assert make_snippet("", ["x"]) == ""


def test_sliding_window_matches_brute_force():
    import random

    from engine.search.snippet import _best_window

    rng = random.Random(1)
    for _ in range(200):
        n_terms, size = rng.randint(1, 4), rng.randint(1, 6)
        hits = [
            tuple(t for t in range(n_terms) if rng.random() < 0.2)
            for _ in range(rng.randint(0, 30))
        ]
        best, best_score = None, 0
        for start, h in enumerate(hits):
            score = len({t for w in hits[start : start + size] for t in w})
            if h and score > best_score:
                best, best_score = start, score
        assert _best_window(hits, n_terms, size) == best


def test_term_matcher_accepts_the_endings_keyword_search_does():
    for word, term in [
        ("swapping", "swaps"),
        ("Processes,", "process"),
        ("scheduled", "scheduling"),
        ("waiting", "wait"),
        ("dogs", "dog"),
        ("running", "run"),
    ]:
        assert TermMatcher([term])(word), (word, term)
    for word, term in [("process", "procedure"), ("ring", "string"), ("class", "clause")]:
        assert not TermMatcher([term])(word), (word, term)
