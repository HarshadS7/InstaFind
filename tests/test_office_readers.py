"""DOCX and PPTX readers, on packages built in the test."""

from __future__ import annotations

from zipfile import BadZipFile, ZipFile

import pytest

from engine.readers.office import read_docx, read_pptx

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"

PAGE_BREAK = '<w:r><w:br w:type="page"/></w:r>'
RENDERED = "<w:r><w:lastRenderedPageBreak/></w:r>"


def package(path, parts: dict[str, str]):
    with ZipFile(path, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


def run(text: str) -> str:
    return f"<w:r><w:t>{text}</w:t></w:r>"


def para(content: str, style: str = "") -> str:
    props = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{props}{content}</w:p>"


def docx(tmp_path, body: str):
    xml = f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
    return list(read_docx(package(tmp_path / "a.docx", {"word/document.xml": xml})))


def test_docx_text_tables_and_chapters(tmp_path):
    body = (
        para(run("Intro"), "Heading1")
        + para(run("a") + "<w:r><w:tab/></w:r>" + run("b") + "<w:r><w:br/></w:r>" + run("c"))
        + f"<w:tbl><w:tr><w:tc>{para(run('cell'))}</w:tc></w:tr></w:tbl>"
        + para(PAGE_BREAK)
        + para(RENDERED + run("Next"), "heading2")
        + para(run("tail"))
    )
    first, second = docx(tmp_path, body)
    assert first.text == "Intro\na\tb\nc\ncell"
    assert (first.page_no, first.chapter) == (1, "Intro")
    assert second.text == "Next\ntail"
    assert (second.page_no, second.chapter) == (2, "Next")
    assert second.page_size == (0.0, 0.0)


def test_docx_breaks_within_a_paragraph(tmp_path):
    body = para(run("one") + RENDERED + run("two") + PAGE_BREAK + run("three"))
    assert [p.text for p in docx(tmp_path, body)] == ["one", "two", "three"]


def test_docx_without_breaks_is_split(tmp_path):
    pages = docx(tmp_path, para(run("word " * 300)) * 5)
    assert [p.page_no for p in pages] == [1, 2, 3, 4, 5]


def test_docx_empty(tmp_path):
    assert docx(tmp_path, para("")) == []


def shape(kind: str, *lines: str) -> str:
    paragraphs = "".join(f"<a:p><a:r><a:t>{line}</a:t></a:r></a:p>" for line in lines)
    return (
        f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr>'
        f"<p:txBody>{paragraphs}</p:txBody></p:sp>"
    )


def slide(*shapes: str) -> str:
    return f'<p:sld xmlns:p="{P}" xmlns:a="{A}">{"".join(shapes)}</p:sld>'


def rels(*items: tuple[str, str, str]) -> str:
    body = "".join(
        f'<Relationship Id="{i}" Type="{R}/{kind}" Target="{target}"/>' for i, kind, target in items
    )
    return f'<Relationships xmlns="{PR}">{body}</Relationships>'


def test_pptx_order_titles_and_notes(tmp_path):
    ids = '<p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId1"/>'
    parts = {
        "ppt/presentation.xml": (
            f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}</p:sldIdLst>'
            "</p:presentation>"
        ),
        "ppt/_rels/presentation.xml.rels": rels(
            ("rId1", "slide", "slides/slide1.xml"), ("rId2", "slide", "/ppt/slides/slide2.xml")
        ),
        "ppt/slides/slide1.xml": slide(shape("body", "last")),
        "ppt/slides/slide2.xml": slide(shape("ctrTitle", "Opening"), shape("body", "x", "y")),
        "ppt/slides/_rels/slide2.xml.rels": rels(
            ("rId1", "notesSlide", "../notesSlides/notesSlide1.xml")
        ),
        "ppt/notesSlides/notesSlide1.xml": slide(shape("sldNum", "1"), shape("body", "say this")),
    }
    first, second = read_pptx(package(tmp_path / "a.pptx", parts))
    assert (first.page_no, first.chapter, first.text) == (1, "Opening", "Opening\nx\ny\nsay this")
    assert (second.page_no, second.chapter, second.text) == (2, None, "last")


@pytest.mark.parametrize("reader", [read_docx, read_pptx])
def test_corrupt_file_raises(tmp_path, reader):
    path = tmp_path / "bad"
    path.write_bytes(b"not a zip")
    with pytest.raises(BadZipFile):
        list(reader(path))
