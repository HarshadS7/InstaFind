"""Background indexing: what to index next, and when (docs/plan.md, Phase 3).

Work comes in from the folder scanner (`sync`, `handle`), from the app (`open_pdf`, folder
changes) and from searches (`boost`). One worker thread runs it in priority order:

  OPENED      the PDF the user just opened, and removals of deleted files
  SEARCHED    files that showed up in search results but aren't embedded yet
  NORMAL      reading new or changed files (tier 1, keyword index), newest first
  BACKGROUND  embedding and OCR for everything else (tier 2), only when plugged in or the user
              is idle

Pausing stops everything except OPENED work. Embedding and OCR run a few pages per step, so a
newly opened PDF never waits behind a whole book. Between steps the file keeps its place at the
front: one file is finished, scans included, before the next begins. Taking turns would leave every
large file half searchable until the whole folder is done.
"""

from __future__ import annotations

import heapq
import itertools
import logging
import threading
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum

from engine.contracts import FileRecord, ReadPages, ScanEvent, ScanEventKind
from engine.index.indexer import Indexer
from engine.index.power import Conditions, heavy_work_allowed, system_conditions
from engine.scan.records import file_record

log = logging.getLogger(__name__)

_SCAN_BATCH = 500  # files recorded per database transaction


class Priority(IntEnum):
    OPENED = 0
    SEARCHED = 1
    NORMAL = 2
    BACKGROUND = 3


class JobKind(IntEnum):
    REMOVE = 0
    TEXT = 1
    EMBED = 2
    OCR = 3


@dataclass(frozen=True, slots=True)
class Job:
    kind: JobKind
    path: str
    file: FileRecord | None = None  # set for TEXT jobs

    @property
    def key(self) -> tuple[JobKind, str]:
        return self.kind, self.path


class Scheduler:
    def __init__(
        self,
        indexer: Indexer,
        readers: Mapping[str, ReadPages],
        conditions: Conditions | None = None,
        *,
        idle_after: float = 120.0,
        poll_seconds: float = 15.0,
        embed_batch_pages: int = 16,
        maintain_every: int = 200,
    ) -> None:
        """`readers` maps a lower-case extension ("pdf") to the reader for it."""
        self.indexer = indexer
        self.readers = {ext.lower().lstrip("."): read for ext, read in readers.items()}
        self.conditions = conditions or system_conditions()
        self.idle_after = idle_after
        self.poll_seconds = poll_seconds
        self.embed_batch_pages = embed_batch_pages
        self.maintain_every = maintain_every
        self.stats: Counter[str] = Counter()

        self._cv = threading.Condition()
        # Heap entries are (priority, is it slow work, newest first, turn, key). They point at
        # `_jobs`; an entry whose priority no longer matches is stale.
        self._heap: list[tuple[int, bool, float, int, tuple[JobKind, str]]] = []
        self._jobs: dict[tuple[JobKind, str], tuple[Priority, Job]] = {}
        self._seq = itertools.count()
        self._opened: set[str] = set()
        self._failed: dict[str, float] = {}  # path -> mtime its reader failed on
        self._paused = False
        self._stopping = False
        self._thread: threading.Thread | None = None
        self._since_maintain = 0
        self._unsaved = False  # vectors changed since they were last written to disk

    # ---------- feeding work ----------

    def sync(self, folder: str, files: Iterable[FileRecord]) -> None:
        """A full scan of `folder`: queue new or changed files, remove vanished ones."""
        seen = set()
        for batch in itertools.batched(files, _SCAN_BATCH):
            seen.update(file.path for file in batch)
            self._consider(batch, Priority.NORMAL)
        self._remove_all(p for p in self._known_under(folder) if p not in seen)

    def drop_folder(self, folder: str, keep: Iterable[str] = ()) -> None:
        """The user stopped indexing `folder`: forget everything in it, except what lies in a
        `keep` folder (one of the two can contain the other)."""
        kept = {path for other in keep for path in self._known_under(other)}
        self._remove_all(p for p in self._known_under(folder) if p not in kept)

    def handle(self, event: ScanEvent) -> None:
        """One change reported by the file watcher (contract 4.2)."""
        if event.kind == ScanEventKind.MOVED and event.old_path:
            self._remove_all([event.old_path])
        file = None if event.kind == ScanEventKind.DELETED else file_record(event.path)
        if file is None:  # Windows doesn't say whether it was a file or a whole folder
            self._remove_all([event.path, *self._known_under(event.path)])
        else:
            self._consider([file], Priority.NORMAL)

    def open_pdf(self, path: str) -> None:
        """The user opened this file: read and embed it ahead of everything else."""
        file = file_record(path)
        if file is not None:
            with self._cv:
                self._opened.add(path)
            self._consider([file], Priority.OPENED)

    def boost(self, paths: Iterable[str]) -> None:
        """Files that just appeared in results: embed them soon so meaning search finds them."""
        for path in dict.fromkeys(paths):
            if self.indexer.needs_embedding(path):
                self._enqueue(Job(JobKind.EMBED, path), Priority.SEARCHED)

    # ---------- control ----------

    @property
    def paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        with self._cv:
            self._paused = paused
            self._cv.notify_all()

    def pending(self) -> int:
        with self._cv:
            return len(self._jobs)

    def pending_reads(self) -> int:
        """Files waiting to be read (tier 1)."""
        with self._cv:
            return sum(kind == JobKind.TEXT for kind, _ in self._jobs)

    def start(self) -> None:
        if self._thread is None:
            self._stopping = False
            self._thread = threading.Thread(target=self._loop, name="indexer", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 30.0) -> None:
        """Finish the current step. Whoever owns the index saves it afterwards."""
        with self._cv:
            self._stopping = True
            self._cv.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def run_pending(self, max_steps: int | None = None) -> int:
        """Run allowed jobs on the calling thread until none are left. Returns steps run."""
        steps = 0
        while max_steps is None or steps < max_steps:
            with self._cv:
                taken = self._take()
            if taken is None:
                break
            self._run(*taken)
            steps += 1
        return steps

    # ---------- queue ----------

    def _consider(self, files: Sequence[FileRecord], priority: Priority) -> None:
        self.indexer.add_files(files)  # tier 0 right away: cheap, makes the names searchable
        for file in files:
            self._enqueue_missing(file, priority)

    def _enqueue_missing(self, file: FileRecord, priority: Priority) -> None:
        """Queue whatever the index still lacks for this file."""
        readable = file.ext.lower() in self.readers and self._failed.get(file.path) != file.mtime
        if readable and self.indexer.needs_indexing(file):
            self._enqueue(Job(JobKind.TEXT, file.path, file), priority)
        else:
            self._enqueue_deep(file.path, priority)

    def _enqueue_deep(self, path: str, priority: Priority, *, first: bool = False) -> None:
        """Queue the slow work (tier 2) the file still needs."""
        priority = self._deep_priority(path, priority)
        if self.indexer.needs_embedding(path):
            self._enqueue(Job(JobKind.EMBED, path), priority, first=first)
        if self.indexer.needs_ocr(path):
            self._enqueue(Job(JobKind.OCR, path), priority, first=first)

    def _deep_priority(self, path: str, asked: Priority) -> Priority:
        """Opened files go first; reading a file never makes the slow work on it urgent."""
        if path in self._opened:
            return Priority.OPENED
        return asked if asked <= Priority.SEARCHED else Priority.BACKGROUND

    def _known_under(self, folder: str) -> list[str]:
        with self.indexer.lock:
            return self.indexer.store.paths_under(folder)

    def _remove_all(self, paths: Iterable[str]) -> None:
        """Queue removals, and cancel other queued work on those paths."""
        for path in paths:
            with self._cv:
                for kind in (JobKind.TEXT, JobKind.EMBED, JobKind.OCR):
                    self._jobs.pop((kind, path), None)  # heap entries go stale
                self._opened.discard(path)
            self._enqueue(Job(JobKind.REMOVE, path), Priority.OPENED)

    def _enqueue(self, job: Job, priority: Priority, *, first: bool = False) -> None:
        """Queue `job`, or update a queued copy: keep the more urgent priority, newest details.
        `first` puts it ahead of the other slow work of its priority."""
        with self._cv:
            current = self._jobs.get(job.key)
            if current is not None and current[0] <= priority:
                self._jobs[job.key] = (current[0], job)
                return
            self._jobs[job.key] = (priority, job)
            newest_first = -(job.file.mtime if job.file else 0.0)
            turn = -next(self._seq) if first else next(self._seq)
            is_slow = job.kind in (JobKind.EMBED, JobKind.OCR)
            heapq.heappush(self._heap, (priority, is_slow, newest_first, turn, job.key))
            self._cv.notify()

    def _allowed(self, priority: Priority) -> bool:
        if priority == Priority.OPENED:
            return True
        if self._paused:
            return False
        if priority == Priority.BACKGROUND:
            return heavy_work_allowed(self.conditions, self.idle_after)
        return True

    def _take(self) -> tuple[Priority, Job] | None:
        """Pop the most urgent allowed job. Caller holds `_cv`.

        What's blocked is always a tail of the order (pause blocks everything below OPENED,
        power blocks only BACKGROUND), so if the head is blocked, everything is.
        """
        while self._heap:
            priority, *_, key = self._heap[0]
            current = self._jobs.get(key)
            if current is None or current[0] != priority:
                heapq.heappop(self._heap)  # stale: taken already, or queued more urgently
                continue
            if not self._allowed(current[0]):
                return None
            heapq.heappop(self._heap)
            del self._jobs[key]
            return current
        return None

    # ---------- work ----------

    def _run(self, priority: Priority, job: Job) -> None:
        try:
            if job.kind == JobKind.REMOVE:
                self.indexer.remove_file(job.path)
            elif job.kind == JobKind.TEXT:
                self._read(job)
            elif job.kind == JobKind.OCR:
                self._ocr_step(priority, job)
            else:
                self._embed_step(priority, job)
            self.stats[job.kind.name.lower()] += 1
        except Exception:
            log.exception("indexing %s failed: %s", job.kind.name, job.path)
            self.stats["failed"] += 1
            if job.kind == JobKind.TEXT and job.file is not None:
                self._failed[job.path] = job.file.mtime  # don't retry until the file changes
        self._unsaved = True
        self._since_maintain += 1
        if self._since_maintain >= self.maintain_every and self._allowed(Priority.BACKGROUND):
            self._since_maintain = 0
            self.indexer.maintain()

    def _read(self, job: Job) -> None:
        assert job.file is not None
        pages = self.readers[job.file.ext.lower()](job.path)
        self.indexer.index_pages(job.file, pages, embed=False)
        self._failed.pop(job.path, None)
        self._enqueue_deep(job.path, Priority.BACKGROUND)

    def _embed_step(self, priority: Priority, job: Job) -> None:
        if self.indexer.embed_next(job.path, self.embed_batch_pages):
            # More pages wait: requeue, so more urgent work can run in between.
            self._enqueue(job, self._deep_priority(job.path, priority), first=True)

    def _ocr_step(self, priority: Priority, job: Job) -> None:
        if self.indexer.ocr_next(job.path):
            self._enqueue(job, self._deep_priority(job.path, priority), first=True)
            return
        self._enqueue_deep(job.path, priority, first=True)  # the text just read needs embedding
        with self._cv:
            more = any(kind == JobKind.OCR for kind, _ in self._jobs)
        if not more and self.indexer.ocr:
            self.indexer.ocr.close()

    def _loop(self) -> None:
        while True:
            with self._cv:
                taken = quiet = None
                while not self._stopping and (taken := self._take()) is None:
                    if quiet and self._unsaved:
                        break
                    # Nothing allowed right now: sleep until new work arrives, or re-check
                    # power and idle state every `poll_seconds`.
                    quiet = not self._cv.wait(self.poll_seconds)
                if self._stopping:
                    return
            if taken is None:
                self._unsaved = False
                self.indexer.save()
            else:
                self._run(*taken)
