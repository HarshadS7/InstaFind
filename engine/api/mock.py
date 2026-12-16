"""Canned backend so the app can be built before the real engine is wired in."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from engine.api.backend import Settings, Status, TierProgress
from engine.contracts import Highlight, Result, ResultKind, Scope

_PAGE = (595.0, 842.0)  # A4 in PDF points


def placeholder_png(width: int = 96, height: int = 128, gray: int = 235) -> bytes:
    """A flat gray PNG, standing in for a page thumbnail."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + bytes([gray]) * width
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * height))
        + chunk(b"IEND", b"")
    )


class MockBackend:
    def __init__(self) -> None:
        self._settings = Settings()
        self.opened: list[str] = []

    def search(self, query: str, scope: Scope | None, limit: int) -> list[Result]:
        results = [
            Result(
                path="C:/Courses/os/operating-systems.pdf",
                title="operating-systems.pdf",
                score=0.92,
                kind=ResultKind.TEXT,
                page=412,
                chapter="Chapter 7: Deadlocks",
                snippet=f"…a set of processes is deadlocked when each waits for {query}…",
                highlight=Highlight(boxes=((72.0, 310.0, 280.0, 326.0),), page_size=_PAGE),
                thumbnail="/thumb/1",
            ),
            Result(
                path="C:/Courses/os/operating-systems.pdf",
                title="operating-systems.pdf",
                score=0.81,
                kind=ResultKind.FIGURE,
                page=415,
                chapter="Chapter 7: Deadlocks",
                snippet="Figure 7.3: Resource-allocation graph with a cycle",
                highlight=Highlight(boxes=((90.0, 200.0, 500.0, 420.0),), page_size=_PAGE),
                thumbnail="/thumb/2",
            ),
            Result(
                path=f"C:/Courses/os/{query.strip().replace(' ', '-')}-notes.docx",
                title=f"{query.strip().replace(' ', '-')}-notes.docx",
                score=0.55,
                kind=ResultKind.FILE,
            ),
        ]
        return results[:limit]

    def status(self) -> Status:
        return Status(
            files=353,
            pages=18_240,
            tiers=(
                TierProgress("files", 353, 353),
                TierProgress("text", 12_000, 18_240),
                TierProgress("visual", 0, 18_240),
            ),
        )

    def get_settings(self) -> Settings:
        return Settings(list(self._settings.folders), self._settings.paused)

    def set_settings(self, settings: Settings) -> Settings:
        self._settings = Settings(list(settings.folders), settings.paused)
        return self.get_settings()

    def open_pdf(self, path: str) -> None:
        self.opened.append(path)

    def thumbnail(self, thumb_id: int) -> bytes | None:
        return placeholder_png() if thumb_id > 0 else None

    def resolve_file(self, path: str) -> Path | None:
        return None  # the mock's documents are made up and do not exist on disk
