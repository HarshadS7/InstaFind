"""Request handling for contract 4.4, free of any HTTP server so it is easy to test."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from typing import Any

from engine.api.backend import Backend, Settings
from engine.contracts import Scope

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    body: bytes
    content_type: str = "application/json"


class BadRequest(Exception):
    pass


def _json(status: int, payload: Any) -> Response:
    return Response(status, json.dumps(payload).encode())


def _error(status: int, message: str) -> Response:
    return _json(status, {"error": message})


def _string_list(data: dict[str, Any], key: str) -> tuple[str, ...]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise BadRequest(f"{key} must be a list of strings")
    return tuple(value)


def _parse_scope(raw: Any) -> Scope | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise BadRequest("scope must be an object")
    return Scope(
        folders=_string_list(raw, "folders"),
        paths=_string_list(raw, "paths"),
        exts=_string_list(raw, "exts"),
    )


def _object(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise BadRequest("body is not valid JSON") from None
    if not isinstance(data, dict):
        raise BadRequest("body must be a JSON object")
    return data


class Api:
    def __init__(self, backend: Backend) -> None:
        self.backend = backend

    def handle(self, method: str, path: str, body: bytes = b"") -> Response:
        try:
            return self._route(method, path, body)
        except BadRequest as exc:
            return _error(400, str(exc))

    def _route(self, method: str, path: str, body: bytes) -> Response:
        path = path.split("?", 1)[0]
        routes = {
            "/search": {"POST": self._search},
            "/status": {"GET": self._status},
            "/settings": {"GET": self._get_settings, "POST": self._set_settings},
            "/open-pdf": {"POST": self._open_pdf},
        }
        if path.startswith("/thumb/"):
            if method != "GET":
                return _error(405, "method not allowed")
            return self._thumb(path.removeprefix("/thumb/"))
        if path not in routes:
            return _error(404, "not found")
        handler = routes[path].get(method)
        if handler is None:
            return _error(405, "method not allowed")
        return handler(body)

    def _search(self, body: bytes) -> Response:
        data = _object(body)
        query = data.get("query")
        if not isinstance(query, str) or not query.strip():
            raise BadRequest("query must be a non-empty string")
        limit = data.get("limit", DEFAULT_LIMIT)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
            raise BadRequest(f"limit must be an integer from 1 to {MAX_LIMIT}")
        scope = _parse_scope(data.get("scope"))
        started = time.perf_counter()
        results = self.backend.search(query, scope, limit)
        took_ms = round((time.perf_counter() - started) * 1000, 1)
        return _json(200, {"results": [asdict(r) for r in results], "took_ms": took_ms})

    def _status(self, _: bytes) -> Response:
        return _json(200, asdict(self.backend.status()))

    def _get_settings(self, _: bytes) -> Response:
        return _json(200, asdict(self.backend.get_settings()))

    def _set_settings(self, body: bytes) -> Response:
        data = _object(body)
        current = self.backend.get_settings()
        paused = data.get("paused", current.paused)
        if not isinstance(paused, bool):
            raise BadRequest("paused must be a boolean")
        folders = list(_string_list(data, "folders")) if "folders" in data else current.folders
        return _json(200, asdict(self.backend.set_settings(Settings(folders, paused))))

    def _open_pdf(self, body: bytes) -> Response:
        path = _object(body).get("path")
        if not isinstance(path, str) or not path:
            raise BadRequest("path must be a non-empty string")
        self.backend.open_pdf(path)
        return _json(202, {"queued": True})

    def _thumb(self, raw_id: str) -> Response:
        if not raw_id.isdecimal():
            return _error(404, "not found")
        png = self.backend.thumbnail(int(raw_id))
        if png is None:
            return _error(404, "not found")
        return Response(200, png, "image/png")
