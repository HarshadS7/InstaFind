from pathlib import Path

import pytest

from engine.readers.pdf import read_pdf
from tests.helpers import make_pdf, text_at

SAMPLES = Path(__file__).parent / "sample_pdfs"
SAMPLE = SAMPLES / "sample.pdf"  # 3 pages of text
NO_TEXT = SAMPLES / "no_text.pdf"  # 1 page, no text layer (like a scan)


def test_page_count_and_numbering():
    pages = list(read_pdf(SAMPLE))
    assert len(pages) == 3
    assert [p.page_no for p in pages] == [1, 2, 3]  # 1-based


def test_extracted_text():
    pages = list(read_pdf(SAMPLE))
    assert "apples and oranges" in pages[0].text
    assert "rivers and mountains" in pages[1].text
    assert "networks and protocols" in pages[2].text
    assert all(p.has_text_layer for p in pages)


def test_page_without_text_layer():
    page = next(read_pdf(NO_TEXT))
    assert page.has_text_layer is False
    assert page.words == ()


def test_word_coordinates_use_top_left_origin():
    page = next(read_pdf(SAMPLE))
    width, height = page.page_size
    assert page.words

    # Every box must sit inside the page, with top above bottom.
    for w in page.words:
        x0, top, x1, bottom = w.box
        assert 0 <= x0 < x1 <= width
        assert 0 <= top < bottom <= height

    # The title is near the top of the page and the footer near the bottom.
    # With a top-left origin the title's "top" number is the smaller one.
    by_text = {w.text: w for w in page.words}
    title = by_text["Instant"]
    footer = by_text["Footer"]
    assert title.box[1] < height * 0.25
    assert footer.box[1] > height * 0.75
    assert title.box[1] < footer.box[1]


def read(tmp_path, *pages, **kwargs):
    path = tmp_path / "made.pdf"
    path.write_bytes(make_pdf(*pages, **kwargs))
    return list(read_pdf(path))


def test_boxes_follow_page_rotation(tmp_path):
    # Written near the bottom-left, then the page is turned 90 degrees clockwise: top-left.
    (page,) = read(tmp_path, (text_at(50, 100, "corner"), "/Rotate 90"))
    assert page.page_size == (800, 600)
    x0, y0, x1, y1 = page.words[0].box
    assert 85 < x0 < x1 < 110 and 45 < y0 < y1 < 100


def test_boxes_are_relative_to_the_crop_box(tmp_path):
    (page,) = read(tmp_path, (text_at(150, 600, "word"), "/CropBox [100 100 500 700]"))
    assert page.page_size == (400, 600)
    x0, y0, x1, y1 = page.words[0].box
    assert x0 == pytest.approx(50, abs=2) and y1 == pytest.approx(100, abs=4)


def test_word_split_over_two_lines_is_searchable_and_boxed_twice(tmp_path):
    content = text_at(400, 700, "a commu-") + text_at(50, 685, "nication protocol")
    (page,) = read(tmp_path, (content, ""))
    assert "communication protocol" in page.text
    assert [w.text for w in page.words].count("communication") == 2


def test_chapters_come_from_the_outline(tmp_path):
    pages = [(text_at(50, 700, f"p{i}"), "") for i in range(4)]
    read_pages = read(tmp_path, *pages, outline=[("Processes", 1), ("Deadlocks", 3)])
    assert [p.chapter for p in read_pages] == [None, "Processes", "Processes", "Deadlocks"]


def test_drawings_become_one_picture_and_page_furniture_is_ignored(tmp_path):
    drawing = "100 400 50 50 re S 155 400 50 50 re S 100 455 105 40 re S\n"
    furniture = "0 0 600 800 re f 40 750 520 1 re f 300 100 5 5 re f\n"
    (page,) = read(tmp_path, (furniture + drawing + text_at(50, 700, "text"), ""))
    (box,) = page.image_boxes
    assert box == pytest.approx((100, 305, 205, 400), abs=2)


def test_a_scan_with_a_stamp_still_needs_ocr(tmp_path):
    page_filling = "0 0 600 800 re f\n"
    (page,) = read(tmp_path, (page_filling + text_at(50, 20, "Scanned with an app"), ""))
    assert not page.has_text_layer
