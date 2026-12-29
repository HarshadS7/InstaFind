import time
from dataclasses import dataclass, replace

import pytest
from PIL import Image

from engine.contracts import ScanEvent, ScanEventKind
from engine.index.indexer import Indexer
from engine.index.scheduler import Scheduler
from engine.scan.records import file_record
from engine.store.vectors import VectorIndex
from tests.fakes import FakeOcr, HashingEmbedder
from tests.helpers import make_file, make_page


@dataclass
class Power:
    ac: bool = True
    idle: float = 0.0

    def on_ac_power(self):
        return self.ac

    def idle_seconds(self):
        return self.idle


class Reader:
    """Fake PDF reader: `pages` pages per file, records the order files are read in."""

    def __init__(self, pages=2, fail=()):
        self.pages, self.fail, self.read = pages, set(fail), []

    def __call__(self, path):
        self.read.append(path)
        if path in self.fail:
            raise ValueError("corrupt pdf")
        return [make_page(path, n, f"page {n} of {path}") for n in range(1, self.pages + 1)]


@pytest.fixture
def power():
    return Power()


@pytest.fixture
def reader():
    return Reader()


@pytest.fixture
def sched(store, power, reader):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    return Scheduler(indexer, {"pdf": reader}, power, idle_after=60, embed_batch_pages=16)


def real_file(tmp_path, name, text="x"):
    path = tmp_path / name
    path.write_text(text)
    return str(path)


def test_reads_now_embeds_only_when_plugged_in_or_idle(sched, power):
    power.ac = False
    sched.sync("C:/docs", [make_file("C:/docs/a.pdf")])
    sched.run_pending()
    assert sched.stats["text"] == 1 and len(sched.indexer.vectors) == 0
    assert sched.pending() == 1  # the embed job waits

    power.idle = 61  # nobody at the keyboard
    sched.run_pending()
    assert len(sched.indexer.vectors) == 2 and sched.pending() == 0


def test_files_without_a_reader_get_name_only(sched, store):
    sched.sync("C:/docs", [make_file("C:/docs/notes.xyz")])
    assert sched.pending() == 0
    assert store.get_file("C:/docs/notes.xyz") is not None


def test_newest_files_read_first(sched, reader):
    sched.sync("C:/d", [make_file("C:/d/old.pdf", mtime=1), make_file("C:/d/new.pdf", mtime=9)])
    sched.run_pending()
    assert reader.read == ["C:/d/new.pdf", "C:/d/old.pdf"]


def test_opened_pdf_jumps_the_queue(sched, reader, tmp_path):
    sched.sync("C:/d", [make_file(f"C:/d/{i}.pdf") for i in range(3)])
    opened = real_file(tmp_path, "open.pdf")
    sched.open_pdf(opened)
    sched.run_pending(max_steps=1)
    assert reader.read == [opened]


def test_opened_pdf_preempts_a_long_embed(store, power, tmp_path):
    reader = Reader(pages=40)
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    sched = Scheduler(indexer, {"pdf": reader}, power, embed_batch_pages=16)
    sched.sync("C:/d", [make_file("C:/d/book.pdf")])
    sched.run_pending(max_steps=2)  # read the book, embed its first 16 pages
    assert len(indexer.vectors) == 16

    opened = real_file(tmp_path, "open.pdf")
    sched.open_pdf(opened)
    sched.run_pending(max_steps=4)  # read it, then embed 16 + 16 + 8 pages
    assert reader.read[-1] == opened
    assert not indexer.needs_embedding(opened) and indexer.needs_embedding("C:/d/book.pdf")
    sched.run_pending()
    assert not indexer.needs_embedding("C:/d/book.pdf")


def test_pause_holds_everything_but_opened_and_removals(sched, reader, tmp_path):
    sched.set_paused(True)
    sched.sync("C:/d", [make_file("C:/d/a.pdf")])
    opened = real_file(tmp_path, "open.pdf")
    sched.open_pdf(opened)
    sched.run_pending()
    assert reader.read == [opened] and not sched.indexer.needs_embedding(opened)
    assert sched.pending() == 1
    sched.set_paused(False)
    sched.run_pending()
    assert reader.read == [opened, "C:/d/a.pdf"]


def test_search_boost_embeds_on_battery(sched, power):
    power.ac = False
    sched.sync("C:/d", [make_file("C:/d/a.pdf"), make_file("C:/d/b.pdf")])
    sched.run_pending()
    sched.boost(["C:/d/a.pdf", "C:/d/a.pdf", "C:/d/unknown.pdf"])
    sched.run_pending()
    assert not sched.indexer.needs_embedding("C:/d/a.pdf")
    assert sched.indexer.needs_embedding("C:/d/b.pdf")


def test_sync_removes_vanished_files_and_skips_unchanged(sched, reader, store):
    sched.sync("C:/d", [make_file("C:/d/a.pdf"), make_file("C:/d/b.pdf")])
    sched.run_pending()
    sched.sync("C:/d", [make_file("C:/d/a.pdf")])
    assert sched.pending() == 1  # just the removal: a.pdf is unchanged
    sched.run_pending()
    assert store.get_file("C:/d/b.pdf") is None and reader.read.count("C:/d/a.pdf") == 1


def test_drop_folder_forgets_its_files(sched, store):
    sched.sync("C:/d", [make_file("C:/d/a.pdf"), make_file("C:/e/b.pdf")])
    sched.drop_folder("C:/d")
    sched.run_pending()
    assert store.get_file("C:/d/a.pdf") is None and store.get_file("C:/e/b.pdf") is not None
    assert sched.pending() == 0  # a.pdf's queued read was cancelled, not run after removal


def test_watcher_events(sched, store, tmp_path):
    path = real_file(tmp_path, "a.pdf")
    sched.handle(ScanEvent(ScanEventKind.CREATED, path))
    sched.run_pending()
    assert store.get_file(path).indexed_mtime is not None

    moved = str(tmp_path / "b.pdf")
    (tmp_path / "a.pdf").rename(moved)
    sched.handle(ScanEvent(ScanEventKind.MOVED, moved, old_path=path))
    sched.run_pending()
    assert store.get_file(path) is None and store.get_file(moved) is not None

    sched.handle(ScanEvent(ScanEventKind.DELETED, moved))
    sched.run_pending()
    assert store.get_file(moved) is None


def test_failed_file_not_retried_until_it_changes(store, power):
    reader = Reader(fail={"C:/d/bad.pdf"})
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    sched = Scheduler(indexer, {".PDF": reader}, power)
    sched.sync("C:/d", [make_file("C:/d/bad.pdf")])
    sched.run_pending()
    assert sched.stats["failed"] == 1
    sched.sync("C:/d", [make_file("C:/d/bad.pdf")])
    assert sched.pending() == 0
    sched.sync("C:/d", [make_file("C:/d/bad.pdf", mtime=2.0)])
    assert sched.pending() == 1


def test_requeue_keeps_newest_file_details(sched, store):
    sched.sync("C:/d", [make_file("C:/d/a.pdf", mtime=1.0)])
    sched.sync("C:/d", [make_file("C:/d/a.pdf", mtime=2.0)])
    assert sched.pending() == 1
    sched.run_pending()
    assert store.get_file("C:/d/a.pdf").indexed_mtime == 2.0


def test_file_record_of_missing_file_is_none(tmp_path):
    assert file_record(str(tmp_path / "gone.pdf")) is None
    rec = file_record(real_file(tmp_path, "Report.PDF"))
    assert (rec.name, rec.ext, rec.folder) == ("Report.PDF", "pdf", str(tmp_path))


def test_worker_thread_drains_queue_and_stops(sched, store, tmp_path):
    sched.start()
    sched.sync("C:/d", [make_file(f"C:/d/{i}.pdf") for i in range(5)])
    deadline = time.monotonic() + 10
    while (sched.pending() or sched.stats["embed"] < 5) and time.monotonic() < deadline:
        time.sleep(0.01)
    sched.stop()
    assert sched.stats["text"] == 5 and sched.stats["embed"] == 5
    assert len(sched.indexer.vectors) == 10


def test_already_read_pages_embed_without_a_reader(store, power):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    sched = Scheduler(indexer, {}, power)
    f = make_file("C:/d/seeded.pdf")
    indexer.index_pages(f, [make_page(f.path, 1, "seeded text")], embed=False)
    sched.sync("C:/d", [f])
    sched.run_pending()
    assert not indexer.needs_embedding(f.path)


def test_one_file_is_finished_before_the_next(store, power):
    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64))
    sched = Scheduler(indexer, {"pdf": Reader(pages=40)}, power, embed_batch_pages=16)
    sched.sync("C:/d", [make_file("C:/d/a.pdf", mtime=9), make_file("C:/d/b.pdf", mtime=1)])
    sched.run_pending(max_steps=2 + 3)  # read both, then embed 16 + 16 + 8 pages
    assert not indexer.needs_embedding("C:/d/a.pdf")
    assert store.unembedded_pages(store.get_file("C:/d/b.pdf").id, 99)[0][1].startswith("page 1 ")


def test_scans_of_one_file_come_before_the_next_file(store, power, monkeypatch):
    monkeypatch.setattr("engine.index.indexer.render_page", lambda *_: Image.new("RGB", (8, 8)))

    def read(path):
        page = make_page(path, 1, "typed text")
        return [page, replace(page, page_no=2, text="", has_text_layer=False)]

    indexer = Indexer(store, VectorIndex(dim=64), HashingEmbedder(64), ocr=FakeOcr())
    sched = Scheduler(indexer, {"pdf": read}, power)
    sched.sync("C:/d", [make_file("C:/d/a.pdf", mtime=9), make_file("C:/d/b.pdf", mtime=1)])
    sched.run_pending(max_steps=2 + 3)  # read both; embed a, read its scan, embed that text
    assert len(indexer.vectors) == 2 and not indexer.needs_embedding("C:/d/a.pdf")
    assert indexer.needs_ocr("C:/d/b.pdf")


def test_vectors_are_saved_once_indexing_goes_quiet(store, power, reader, tmp_path):
    path = tmp_path / "v.usearch"
    indexer = Indexer(store, VectorIndex(64, path), HashingEmbedder(64))
    sched = Scheduler(indexer, {"pdf": reader}, power, poll_seconds=0.05)
    sched.start()
    sched.sync("C:/d", [make_file("C:/d/a.pdf")])
    deadline = time.monotonic() + 10
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    sched.stop()
    assert len(VectorIndex(64, path)) == 2
