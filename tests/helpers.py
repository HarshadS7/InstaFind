"""Builders for test records."""

from __future__ import annotations

from engine.contracts import FileRecord, PageRecord


def make_file(path: str, size: int = 100, mtime: float = 1.0) -> FileRecord:
    name = path.rsplit("/", 1)[-1]
    folder = path.rsplit("/", 1)[0] if "/" in path else ""
    return FileRecord(
        path=path, name=name, ext=name.rsplit(".", 1)[-1], size=size, mtime=mtime, folder=folder
    )


def make_page(path: str, page_no: int, text: str, chapter: str | None = None) -> PageRecord:
    return PageRecord(
        doc_path=path, page_no=page_no, text=text, page_size=(612.0, 792.0), chapter=chapter
    )
