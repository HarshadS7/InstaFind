from pathlib import Path

from engine.readers.pdf import read_pdf

SAMPLES = Path(__file__).parent / "sample_pdfs"
SAMPLE = SAMPLES / "sample.pdf"      # 3 pages of text
NO_TEXT = SAMPLES / "no_text.pdf"    # 1 page, no text layer (like a scan)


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