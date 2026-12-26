"""The folder watcher against a real folder and the real file system events."""

import shutil
import time
from pathlib import Path

import pytest

from engine.index.indexer import Indexer
from engine.index.scheduler import Scheduler
from engine.scan.watcher import FolderWatcher
from engine.store.vectors import VectorIndex
from tests.fakes import HashingEmbedder


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "docs"
    root.mkdir()
    (root / "a.txt").write_text("a")
    return root


@pytest.fixture
def watcher(store):
    scheduler = Scheduler(Indexer(store, VectorIndex(dim=64), HashingEmbedder(64)), {})
    watcher = FolderWatcher(scheduler, settle_seconds=0.05)
    watcher.start()
    yield watcher
    watcher.stop()


def wait_for(watcher, *paths: Path):
    """Wait until the index holds exactly `paths`."""
    want = {str(p) for p in paths}
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        watcher.scheduler.run_pending()
        with watcher.scheduler.indexer.lock:
            rows = watcher.scheduler.indexer.store.conn.execute("SELECT path FROM files")
            have = {r[0] for r in rows}
        if have == want:
            return
        time.sleep(0.02)
    assert have == want


def test_scans_a_new_folder_then_follows_changes(watcher, folder):
    watcher.set_folders([str(folder)])
    wait_for(watcher, folder / "a.txt")

    (folder / "b.txt").write_text("b")
    wait_for(watcher, folder / "a.txt", folder / "b.txt")

    (folder / "a.txt").rename(folder / "c.txt")
    wait_for(watcher, folder / "b.txt", folder / "c.txt")

    (folder / "b.txt").unlink()
    wait_for(watcher, folder / "c.txt")


def test_whole_folders_moved_in_and_deleted(watcher, folder, tmp_path):
    watcher.set_folders([str(folder)])
    wait_for(watcher, folder / "a.txt")
    outside = tmp_path / "course"
    (outside / "week1").mkdir(parents=True)
    (outside / "week1" / "notes.txt").write_text("n")

    outside.rename(folder / "course")
    wait_for(watcher, folder / "a.txt", folder / "course" / "week1" / "notes.txt")

    shutil.rmtree(folder / "course")
    wait_for(watcher, folder / "a.txt")


def test_removing_a_folder_keeps_files_another_folder_covers(watcher, folder):
    inner = folder / "inner"
    inner.mkdir()
    (inner / "i.txt").write_text("i")
    watcher.set_folders([str(folder), str(inner)])
    wait_for(watcher, folder / "a.txt", inner / "i.txt")

    watcher.set_folders([str(folder)])
    time.sleep(0.2)
    wait_for(watcher, folder / "a.txt", inner / "i.txt")

    watcher.set_folders([str(inner)])
    wait_for(watcher, inner / "i.txt")


def test_a_missing_folder_never_empties_the_index(watcher, folder, tmp_path):
    watcher.set_folders([str(folder), str(tmp_path / "unplugged")])
    wait_for(watcher, folder / "a.txt")
