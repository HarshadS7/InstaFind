import pytest

from engine.index.chunking import chunk_spans


def test_empty_text_has_no_chunks():
    assert chunk_spans("   \n ") == []


def test_short_text_is_one_chunk():
    text = "  deadlock between two processes  "
    (span,) = chunk_spans(text, window=10, stride=8)
    assert text[slice(*span)] == "deadlock between two processes"


def test_windows_overlap_and_cover_all_words():
    text = " ".join(f"w{i}" for i in range(25))
    spans = chunk_spans(text, window=10, stride=8)
    chunks = [text[s:e].split() for s, e in spans]
    assert [c[0] for c in chunks] == ["w0", "w8", "w16"]
    assert chunks[-1][-1] == "w24"
    assert all(len(c) <= 10 for c in chunks)


def test_exact_fit_does_not_add_empty_tail():
    text = " ".join(f"w{i}" for i in range(10))
    assert len(chunk_spans(text, window=10, stride=8)) == 1


def test_invalid_stride_rejected():
    with pytest.raises(ValueError):
        chunk_spans("a b", window=4, stride=5)
