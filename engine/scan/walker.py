"""List the files in a folder, leaving out what no user would search for."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from pathlib import Path

from engine.contracts import FileRecord
from engine.scan.records import file_record

# Machine-made folders: huge, constantly changing, and never what the user is looking for.
SKIPPED_DIRS = frozenset(
    {
        "$recycle.bin",
        "__pycache__",
        "appdata",
        "node_modules",
        "site-packages",
        "system volume information",
        "venv",
    }
)
SKIPPED_PREFIXES = (".", "~$")  # dot files, and the lock files Office leaves next to open documents
_HIDDEN = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


def normalize(path: str | Path) -> str:
    """The one spelling of a path used in the index: absolute, with the platform's separators."""
    return os.path.abspath(os.path.expanduser(path))


def is_skipped(path: str, root: str) -> bool:
    """Would a walk of `root` leave `path` out because of its name or a parent folder's name?"""
    *parents, name = os.path.relpath(path, root).split(os.sep)
    return name.startswith(SKIPPED_PREFIXES) or any(_skip_dir(p) for p in parents)


def walk_files(root: str | Path) -> Iterator[FileRecord]:
    """Every file under `root`. Folders that can't be read are left out.

    Raises NotADirectoryError if `root` itself is missing, so an unplugged drive is never
    mistaken for a folder whose files were all deleted.
    """
    root = normalize(root)
    if not os.path.isdir(root):
        raise NotADirectoryError(root)
    pending = [root]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    if _skip_entry(entry):
                        continue
                    if entry.is_dir():
                        pending.append(entry.path)
                    elif (record := file_record(entry.path)) is not None:
                        yield record
        except OSError:
            continue


def _skip_dir(name: str) -> bool:
    return name.startswith(SKIPPED_PREFIXES) or name.casefold() in SKIPPED_DIRS


def _skip_entry(entry: os.DirEntry[str]) -> bool:
    """Skipped names, hidden files, and links (which could loop back into the tree)."""
    if entry.name.startswith(SKIPPED_PREFIXES) or entry.is_symlink() or entry.is_junction():
        return True
    if getattr(entry.stat(), "st_file_attributes", 0) & _HIDDEN:
        return True
    return entry.is_dir() and _skip_dir(entry.name)
