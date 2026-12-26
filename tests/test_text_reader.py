"""Plain text and markdown reader."""

from __future__ import annotations

import pytest

from engine.readers.paging import split_pages
from engine.readers.text import MAX_BYTES, read_text


def read(tmp_path, data: bytes, name: str = "a.txt"):
    path = tmp_path / name
    path.write_bytes(data)
    return list(read_text(path))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_decodes_common_encodings(tmp_path, encoding):
    (page,) = read(tmp_path, "café\r\nnaïve".encode(encoding))
    assert page.text == "café\nnaïve"
    assert (page.page_no, page.page_size, page.words, page.chapter) == (1, (0.0, 0.0), (), None)
    assert page.has_text_layer


def test_empty_document_has_no_pages(tmp_path):
    assert read(tmp_path, b" \n\n") == []


def test_long_text_splits_at_paragraphs(tmp_path):
    pages = read(tmp_path, "\n".join(["word " * 200] * 5).encode())
    assert [len(p.text.split()) for p in pages] == [400, 400, 200]
    assert [p.page_no for p in pages] == [1, 2, 3]


def test_huge_paragraph_is_hard_split():
    assert [len(p.split()) for p in split_pages("w " * 1201)] == [500, 500, 201]


def test_markdown_chapters_ignore_fenced_code(tmp_path):
    source = b"intro\n# One\ntext\n```\n# not a heading\n```\n## Two ##\nmore\n"
    pages = read(tmp_path, source, "a.md")
    assert [p.chapter for p in pages] == [None, "One", "Two"]
    assert "# not a heading" in pages[1].text
    assert [p.page_no for p in pages] == [1, 2, 3]


def test_reading_is_capped(tmp_path):
    pages = read(tmp_path, b"a\n" * (MAX_BYTES // 2) + b"tail")
    assert not any("tail" in p.text for p in pages)


def test_cap_cutting_a_character_keeps_utf8(tmp_path):
    pages = read(tmp_path, b"a" + "é".encode() * (MAX_BYTES // 2))
    assert "Ã" not in "".join(p.text for p in pages)
