"""Serve an indexed file to the viewer, with HTTP Range support so pdf.js can load big PDFs
a few pages at a time instead of downloading all 800 pages first."""

from __future__ import annotations

import mimetypes
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CHUNK = 256 * 1024
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")

# Headers a cross-origin page may not read unless the server exposes them. pdf.js needs these.
EXPOSE = "Content-Length, Content-Range, Accept-Ranges"


class Unsatisfiable(Exception):
    pass


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """The inclusive byte range a `Range` header asks for, or None to send the whole file.

    Multi-range and malformed headers are ignored (RFC 9110 allows a full 200 response).
    Raises Unsatisfiable when the range lies outside the file.
    """
    if not header or not (m := _RANGE.match(header.strip())):
        return None
    first, last = m.groups()
    if not first and not last:
        return None
    if not first:  # suffix: the last N bytes
        count = int(last)
        if count == 0 or size == 0:
            raise Unsatisfiable
        return max(size - count, 0), size - 1
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    if start >= size or end < start:
        raise Unsatisfiable
    return start, end


def requested_path(raw_path: str) -> str | None:
    values = parse_qs(urlsplit(raw_path).query).get("path")
    return values[0] if values and values[0] else None


def content_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def serve(handler: BaseHTTPRequestHandler, resolve, raw_path: str, origin: str | None) -> None:
    """Handle `GET /file?path=...`. `resolve` maps a path to a readable file, or None."""
    wanted = requested_path(raw_path)
    file = resolve(wanted) if wanted else None
    if file is None or not file.is_file():
        _plain(handler, 404, b'{"error": "not found"}', origin)
        return
    try:
        size = file.stat().st_size
        span = parse_range(handler.headers.get("Range"), size)
    except Unsatisfiable:
        _plain(
            handler,
            416,
            b'{"error": "range not satisfiable"}',
            origin,
            {"Content-Range": f"bytes */{size}"},
        )
        return
    except OSError:
        _plain(handler, 404, b'{"error": "not found"}', origin)
        return

    start, end = span if span else (0, size - 1)
    length = end - start + 1 if size else 0
    handler.send_response(206 if span else 200)
    handler.send_header("Content-Type", content_type(file))
    handler.send_header("Content-Length", str(length))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "no-cache")
    if span:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    _cors(handler, origin)
    handler.end_headers()
    try:
        with file.open("rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                block = f.read(min(CHUNK, left))
                if not block:
                    break
                handler.wfile.write(block)
                left -= len(block)
    except (BrokenPipeError, ConnectionResetError):
        handler.close_connection = True  # the viewer cancelled the request


def _cors(handler: BaseHTTPRequestHandler, origin: str | None) -> None:
    if origin:
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Access-Control-Expose-Headers", EXPOSE)
        handler.send_header("Vary", "Origin")


def _plain(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: bytes,
    origin: str | None,
    extra: dict[str, str] | None = None,
) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    for key, value in (extra or {}).items():
        handler.send_header(key, value)
    _cors(handler, origin)
    handler.end_headers()
    handler.wfile.write(body)
