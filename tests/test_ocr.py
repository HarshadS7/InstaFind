"""Scanned pages and images: read by OCR in the background, then searchable like any page."""

import pytest
from PIL import Image, ImageDraw, ImageFont

from engine.contracts import ResultKind
from engine.index.indexer import Indexer
from engine.index.power import AlwaysReady
from engine.index.scheduler import Scheduler
from engine.models.ocr import RapidOcr
from engine.readers import READERS
from engine.readers.image import read_image
from engine.scan.records import file_record
from engine.search.searcher import Searcher
from engine.store.vectors import VectorIndex
from tests.fakes import FakeOcr, HashingEmbedder
from tests.helpers import make_pdf, text_at


@pytest.fixture
def scan(tmp_path):
    """A PDF with one normal page and one page without text."""
    path = tmp_path / "notes.pdf"
    path.write_bytes(make_pdf((text_at(50, 700, "typed introduction"), ""), ("", "")))
    return str(path)


def index(store, path, ocr):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64), ocr=ocr)
    scheduler = Scheduler(indexer, READERS, AlwaysReady())
    scheduler.sync(path.rpartition("\\")[0] or path.rpartition("/")[0], [file_record(path)])
    scheduler.run_pending()
    return indexer


def test_scanned_page_becomes_searchable(store, scan):
    ocr = FakeOcr()
    indexer = index(store, scan, ocr)
    hit = Searcher(store, indexer.vectors, indexer.embedder).search("banker algorithm")[0]
    assert (hit.path, hit.page) == (scan, 2)
    assert hit.extra["dense"] > 0  # embedded after OCR, not only found by keyword
    counts = store.counts()
    assert (counts["scanned_pages"], counts["unread_scans"]) == (1, 0)
    assert ocr.closed  # models are freed once nothing is left to read


def test_ocr_boxes_are_in_page_units(store, scan):
    index(store, scan, FakeOcr())
    layout = store.page_layout(scan, 2)
    assert layout.page_size == (600.0, 800.0)
    assert layout.words[0].box == pytest.approx((0, 0, 300, 400), abs=1)


def test_an_unreadable_page_does_not_block_the_queue(store, scan):
    indexer = index(store, scan, FakeOcr(fail=True))
    assert not indexer.needs_ocr(scan) and not indexer.needs_embedding(scan)


def test_image_files_are_found_by_the_text_in_them(store, tmp_path):
    path = str(tmp_path / "whiteboard.png")
    Image.new("RGB", (400, 300), "white").save(path)
    indexer = index(store, path, FakeOcr())
    hits = Searcher(store, indexer.vectors, indexer.embedder).search("banker")
    assert [(h.path, h.kind) for h in hits] == [(path, ResultKind.IMAGE)]


def test_image_reader_honours_rotation_and_skips_icons(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # turned a quarter
    photo, icon = tmp_path / "photo.jpg", tmp_path / "icon.png"
    Image.new("RGB", (400, 300)).save(photo, exif=exif)
    Image.new("RGB", (32, 32)).save(icon)
    assert [p.page_size for p in read_image(str(photo))] == [(300.0, 400.0)]
    assert list(read_image(str(icon))) == []


def test_real_ocr_reads_words_with_boxes():
    image = Image.new("RGB", (900, 160), "white")
    font = ImageFont.load_default(size=36)
    ImageDraw.Draw(image).text((40, 50), "Theorem 4.2 mutual exclusion", fill="black", font=font)
    text, words = RapidOcr().read(image)
    assert "mutual exclusion" in text
    x0, y0, x1, y1 = next(w.box for w in words if w.text == "Theorem")
    assert 25 < x0 < 60 and 40 < y0 < y1 < 110 and x1 < 230
