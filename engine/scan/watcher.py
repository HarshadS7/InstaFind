"""Keep the index in step with the user's folders: a full scan first, then live changes."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Iterable, Iterator

from watchdog.events import (
    EVENT_TYPE_CREATED,
    EVENT_TYPE_DELETED,
    EVENT_TYPE_MODIFIED,
    EVENT_TYPE_MOVED,
    EventsLostEvent,
    FileSystemEvent,
    FileSystemEventHandler,
)
from watchdog.observers import Observer
from watchdog.observers.api import ObservedWatch

from engine.contracts import FileRecord, ScanEvent, ScanEventKind
from engine.index.scheduler import Scheduler
from engine.scan.walker import is_skipped, normalize, walk_files

log = logging.getLogger(__name__)

_CHANGES = {EVENT_TYPE_CREATED, EVENT_TYPE_DELETED, EVENT_TYPE_MODIFIED, EVENT_TYPE_MOVED}


class _FolderRemoved(Exception):
    """The user removed a folder while it was being scanned."""


class FolderWatcher:
    """One worker thread does every scan, removal and file change in turn, so they can't race."""

    def __init__(
        self, scheduler: Scheduler, *, settle_seconds: float = 1.0, rescan_seconds: float = 3600.0
    ) -> None:
        """`settle_seconds`: how long a file must be quiet before it is read, so a file being
        copied or saved is read once. `rescan_seconds`: every folder is walked again this often, to
        pick up drives that were plugged in and anything the live events missed."""
        self.scheduler = scheduler
        self.settle_seconds = settle_seconds
        self.rescan_seconds = rescan_seconds
        self._cv = threading.Condition()
        self._folders: tuple[str, ...] = ()
        self._dropped: set[str] = set()
        self._to_scan: list[str] = []
        self._changed: dict[str, float] = {}  # path -> when it is due
        self._next_rescan = 0.0
        self._stopping = False
        self._observer = Observer(timeout=settle_seconds)
        self._watches: dict[str, ObservedWatch] = {}
        self._thread: threading.Thread | None = None

    def set_folders(self, folders: Iterable[str]) -> None:
        """Watch exactly these folders. New ones are scanned, removed ones forgotten."""
        wanted = tuple(dict.fromkeys(normalize(f) for f in folders))
        with self._cv:
            added = [f for f in wanted if f not in self._folders]
            self._dropped.update(f for f in self._folders if f not in wanted)
            self._dropped.difference_update(wanted)
            self._to_scan += added
            self._folders = wanted
            self._cv.notify_all()

    def start(self) -> None:
        if self._thread is None:
            self._next_rescan = time.monotonic() + self.rescan_seconds
            self._observer.start()
            self._thread = threading.Thread(target=self._loop, name="folders", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._cv:
            self._stopping = True
            self._cv.notify_all()
        if self._thread is not None:
            self._observer.stop()
            self._thread.join()
            self._observer.join()
            self._thread = None

    # ---------- worker ----------

    def _loop(self) -> None:
        while (work := self._next_work()) is not None:
            dropped, folders, changed = work
            for folder in dropped:
                self._forget(folder)
            for folder in folders:
                self._watch(folder)  # before the scan, so changes made during it aren't missed
                self._scan(folder)
            for path in changed:
                self._apply(path)

    def _next_work(self) -> tuple[list[str], list[str], list[str]] | None:
        """Block until something needs doing. None means stop."""
        with self._cv:
            while not self._stopping:
                now = time.monotonic()
                if now >= self._next_rescan:
                    self._next_rescan = now + self.rescan_seconds
                    self._to_scan = list(self._folders)
                due = [p for p, when in self._changed.items() if when <= now]
                if self._dropped or self._to_scan or due:
                    dropped, self._dropped = list(self._dropped), set()
                    folders, self._to_scan = self._to_scan, []
                    for path in due:
                        del self._changed[path]
                    return dropped, folders, due
                self._cv.wait(min([self._next_rescan, *self._changed.values()]) - now)
        return None

    def _watch(self, folder: str) -> None:
        # watchdog opens the folder on its own thread, where a failure can't be caught.
        if folder not in self._watches and os.path.isdir(folder):
            self._watches[folder] = self._observer.schedule(
                _Handler(self, folder), folder, recursive=True
            )

    def _unwatch(self, folder: str) -> None:
        if (watch := self._watches.pop(folder, None)) is not None:
            self._observer.unschedule(watch)

    def _forget(self, folder: str) -> None:
        self._unwatch(folder)
        self.scheduler.drop_folder(folder, keep=self._folders)

    def _scan(self, folder: str) -> None:
        try:
            self.scheduler.sync(folder, self._walk(folder))
        except _FolderRemoved:
            log.info("stopped scanning %s", folder)
        except OSError:
            log.warning("cannot scan %s; trying again at the next rescan", folder)
            self._unwatch(folder)  # a drive that comes back needs a new watch

    def _walk(self, folder: str) -> Iterator[FileRecord]:
        """Walk that gives up once nobody wants the folder. Raising (not returning) matters:
        `sync` would take a short list to mean the remaining files were deleted."""
        for record in walk_files(folder):
            if self._stopping or not self._root_of(folder):
                raise _FolderRemoved
            yield record

    def _apply(self, path: str) -> None:
        """Bring the index in line with whatever is at `path` now."""
        root = self._root_of(path)
        if root is None or is_skipped(path, root):
            return
        if os.path.isdir(path):
            self._scan(path)  # a folder moved in reports only itself, not its files
        else:
            kind = ScanEventKind.MODIFIED if os.path.exists(path) else ScanEventKind.DELETED
            self.scheduler.handle(ScanEvent(kind, path))

    def _root_of(self, path: str) -> str | None:
        """The watched folder that `path` is or lies in."""
        return next(
            (f for f in self._folders if path == f or path.startswith(f.rstrip(os.sep) + os.sep)),
            None,
        )

    def _rescan(self, folder: str) -> None:
        with self._cv:
            if folder not in self._to_scan:
                self._to_scan.append(folder)
                self._cv.notify_all()

    def _touch(self, path: str) -> None:
        with self._cv:
            self._changed[path] = time.monotonic() + self.settle_seconds
            self._cv.notify_all()


class _Handler(FileSystemEventHandler):
    """Runs on watchdog's thread: only notes which paths changed."""

    def __init__(self, watcher: FolderWatcher, root: str) -> None:
        self._watcher = watcher
        self._root = root

    def on_any_event(self, event: FileSystemEvent) -> None:
        if isinstance(event, EventsLostEvent):  # too many changes at once to report
            self._watcher._rescan(self._root)
        if event.event_type not in _CHANGES:
            return
        if event.is_directory and event.event_type == EVENT_TYPE_MODIFIED:
            return  # its contents changed, and those report themselves
        for path in (event.src_path, event.dest_path):
            if path and path != self._root:
                self._watcher._touch(os.fsdecode(path))
