"""Page thumbnails, drawn on first use and kept on disk."""

from __future__ import annotations

import hashlib
import io
import logging
from pathlib import Path

from engine.readers.render import render_page

log = logging.getLogger(__name__)

THUMB_SIDE = 256  # shown at half this size or less, so it stays sharp on high-DPI screens
MAX_THUMBS = 3000  # roughly 50 MB


class ThumbnailCache:
    def __init__(self, folder: Path | None = None) -> None:
        """Without a folder, thumbnails are drawn every time."""
        self.folder = folder
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            self._prune(folder)

    def get(self, path: str, page_no: int, mtime: float) -> bytes | None:
        """PNG bytes, or None if the file is gone or can't be drawn. `mtime` is part of the
        key, so an edited file gets a new picture."""
        key = hashlib.sha256(f"{path}|{page_no}|{mtime}".encode()).hexdigest()[:32]
        cached = self.folder / f"{key}.png" if self.folder else None
        if cached and cached.exists():
            return cached.read_bytes()
        try:
            image = render_page(path, page_no, THUMB_SIDE)
        except Exception:  # readers of damaged files raise all sorts of errors
            log.warning("no thumbnail for page %d of %s", page_no, path)
            return None
        out = io.BytesIO()
        image.save(out, "PNG")
        if cached:
            cached.write_bytes(out.getvalue())
        return out.getvalue()

    def clear(self) -> None:
        for file in self.folder.glob("*.png") if self.folder else ():
            file.unlink(missing_ok=True)

    @staticmethod
    def _prune(folder: Path) -> None:
        """Drop the oldest thumbnails beyond the limit. Runs once, at start-up."""
        files = sorted(folder.glob("*.png"), key=lambda f: f.stat().st_mtime, reverse=True)
        for file in files[MAX_THUMBS:]:
            file.unlink(missing_ok=True)
