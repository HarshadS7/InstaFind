"""What the HTTP layer needs from the engine. The mock and the real engine both implement it."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from engine.contracts import Result, Scope


@dataclass(frozen=True, slots=True)
class TierProgress:
    name: str  # "files", "text", "ocr", "visual"
    done: int
    total: int


@dataclass(frozen=True, slots=True)
class Status:
    files: int
    pages: int
    tiers: tuple[TierProgress, ...] = ()


@dataclass(slots=True)
class Settings:
    folders: list[str] = field(default_factory=list)
    paused: bool = False


class Backend(Protocol):
    def search(self, query: str, scope: Scope | None, limit: int) -> list[Result]: ...

    def status(self) -> Status: ...

    def get_settings(self) -> Settings: ...

    def set_settings(self, settings: Settings) -> Settings: ...

    def open_pdf(self, path: str) -> None:
        """Prioritise deep indexing of a PDF the user just opened."""

    def thumbnail(self, thumb_id: int) -> bytes | None:
        """PNG bytes for a page thumbnail, or None if unknown."""

    def resolve_file(self, path: str) -> Path | None:
        """The file on disk for an indexed path, or None. Only indexed files may be served."""
