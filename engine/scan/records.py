"""Turning a path on disk into a FileRecord (contract 4.2)."""

from __future__ import annotations

import os

from engine.contracts import FileRecord


def file_record(path: str) -> FileRecord | None:
    """Stat a file into a FileRecord, or None if it no longer exists."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lstrip(".").lower()
    return FileRecord(path, name, ext, st.st_size, st.st_mtime, os.path.dirname(path))
