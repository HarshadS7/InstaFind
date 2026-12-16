"""Fill the local index with a few made-up pages so the app has real results to show.

Usage: uv run python scripts/seed_demo.py [--data-dir data] [--models-dir models]
Run `scripts/fetch_models.py` first. The documents do not exist on disk.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from engine.api.real import open_engine
from engine.contracts import FileRecord, PageRecord
from engine.index.indexer import Indexer

ROOT = Path(__file__).resolve().parent.parent

DOCS: dict[str, list[tuple[int, str, str]]] = {
    "C:/Courses/os/operating-systems.pdf": [
        (
            27,
            "Chapter 2: Processes and Threads",
            "A process is a program in execution. Each process has its own address space, "
            "while the threads inside it share memory and open files. Context switches between "
            "threads of one process are cheaper than switches between processes.",
        ),
        (
            412,
            "Chapter 7: Deadlocks",
            "A set of processes is deadlocked when each process waits for a resource held by "
            "another process in the set. Four conditions must hold together: mutual exclusion, "
            "hold and wait, no preemption and circular wait.",
        ),
        (
            415,
            "Chapter 7: Deadlocks",
            "Figure 7.3 shows a resource-allocation graph. A cycle in the graph means the "
            "processes may be deadlocked. Banker's algorithm avoids deadlock by granting a "
            "request only if the system stays in a safe state.",
        ),
    ],
    "C:/Courses/networks/computer-networks.pdf": [
        (
            88,
            "Chapter 3: Transport Layer",
            "TCP provides reliable, ordered delivery using sequence numbers, acknowledgements "
            "and retransmission timers. The three-way handshake opens a connection.",
        ),
        (
            131,
            "Chapter 4: Routing",
            "Link-state routing floods each router's neighbours to every node, then runs "
            "Dijkstra's shortest path algorithm. Distance-vector routing exchanges tables "
            "with neighbours only.",
        ),
    ],
    "C:/Courses/databases/database-systems.pdf": [
        (
            203,
            "Chapter 9: Transactions",
            "A transaction is atomic, consistent, isolated and durable. Two-phase locking "
            "guarantees serialisable schedules but can cause deadlock between transactions.",
        ),
        (
            251,
            "Chapter 11: Indexing",
            "A B+ tree keeps keys sorted in its leaves, which are linked for range scans. "
            "Hash indexes answer equality lookups faster but cannot serve range queries.",
        ),
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    args = parser.parse_args()

    engine = open_engine(args.data_dir, args.models_dir)
    indexer = Indexer(engine.store, engine.vectors, engine.embedder)
    for path, pages in DOCS.items():
        name = path.rsplit("/", 1)[-1]
        record = FileRecord(path, name, "pdf", 1_000_000, 1.0, path.rsplit("/", 1)[0])
        indexer.index_pages(
            record,
            [
                PageRecord(path, no, text, (595.0, 842.0), chapter=chapter)
                for no, chapter, text in pages
            ],
        )
        print(f"indexed {name}: {len(pages)} pages")
    engine.close()


if __name__ == "__main__":
    main()
