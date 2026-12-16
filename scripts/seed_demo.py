"""Fill the local index with a few made-up pages so the app has real results to show.

Usage: uv run python scripts/seed_demo.py [--data-dir data] [--models-dir models]
Run `scripts/fetch_models.py` first. One document is a real PDF written to the data dir;
the rest are made up.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from demo_pdf import PAGE_H, PAGE_W, DemoPage, build

from engine.api.real import open_engine
from engine.contracts import FileRecord, PageRecord
from engine.index.indexer import Indexer

ROOT = Path(__file__).resolve().parent.parent

# One real PDF, written to the data dir, so search -> viewer -> highlight works end to end.
OS_PAGES = [
    DemoPage(
        "Chapter 2: Processes and Threads",
        "A process is a program in execution. Each process has its own address space, while "
        "the threads inside it share memory and open files. Context switches between threads "
        "of one process are cheaper than switches between processes.",
    ),
    DemoPage(
        "Chapter 7: Deadlocks",
        "A set of processes is deadlocked when each process waits for a resource held by "
        "another process in the set. Four conditions must hold together: mutual exclusion, "
        "hold and wait, no preemption and circular wait.",
    ),
    DemoPage(
        "Chapter 7: Deadlocks (continued)",
        "A resource-allocation graph shows which process holds and which process requests "
        "each resource. A cycle in the graph means the processes may be deadlocked. Banker's "
        "algorithm avoids deadlock by granting a request only if the system stays in a safe "
        "state.",
    ),
]


# Made-up documents: searchable, but they do not exist on disk, so the viewer cannot open them.
DOCS: dict[str, list[tuple[int, str, str]]] = {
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
    pdf_path = args.data_dir / "demo" / "operating-systems.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes, page_words = build(OS_PAGES)
    pdf_path.write_bytes(pdf_bytes)
    path = pdf_path.as_posix()
    record = FileRecord(path, pdf_path.name, "pdf", len(pdf_bytes), 1.0, pdf_path.parent.as_posix())
    indexer.index_pages(
        record,
        [
            PageRecord(
                path,
                number,
                page.heading + " " + page.body,
                (PAGE_W, PAGE_H),
                words=tuple(words),
                chapter=page.heading.split(" (")[0],
            )
            for number, (page, words) in enumerate(zip(OS_PAGES, page_words, strict=True), 1)
        ],
    )
    print(f"indexed {pdf_path.name}: {len(OS_PAGES)} pages (real PDF at {path})")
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
