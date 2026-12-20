
from pathlib import Path
from collections.abc import Iterator

from engine.contracts import FileRecord


def walk_files(root: str | Path) -> Iterator[FileRecord]:
    """
    Recursively scan a folder and return metadata for every file.
    """
    root = Path(root).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Invalid folder: {root}")

    for path in root.rglob("*"):
        try:
            if not path.is_file():
                continue

            stat = path.stat()

            yield FileRecord(
                path=str(path),
                name=path.name,
                ext=path.suffix.lower().lstrip("."),
                size=stat.st_size,
                mtime=stat.st_mtime,
                folder=str(path.parent),
            )

        except (PermissionError, OSError):
            continue
