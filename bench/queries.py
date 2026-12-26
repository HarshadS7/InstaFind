"""Load and validate a benchmark query file (docs/plan.md, section 4.5)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from engine.contracts import BBox

QUERY_TYPES = ("text", "diagram", "scanned", "filename")


class QueryError(ValueError):
    """A query file that can't be used. The message names the file and line."""


@dataclass(frozen=True, slots=True)
class Answer:
    doc: str  # relative to the corpus folder, with forward slashes
    page: int | None = None
    box: BBox | None = None


@dataclass(frozen=True, slots=True)
class Query:
    id: str
    query: str
    type: str
    answers: tuple[Answer, ...]
    line: int


def _text(item: dict, key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' must be a non-empty string")
    return value


def _box(value: object) -> BBox:
    if (
        not isinstance(value, list)
        or len(value) != 4
        or not all(type(v) in (int, float) for v in value)
        or not (value[0] < value[2] and value[1] < value[3])
    ):
        raise ValueError("'box' must be [x0, y0, x1, y1] with x0 < x1 and y0 < y1")
    return (float(value[0]), float(value[1]), float(value[2]), float(value[3]))


def _answer(item: object) -> Answer:
    if not isinstance(item, dict):
        raise ValueError("each answer must be an object")
    doc = _text(item, "doc").replace("\\", "/")
    if PureWindowsPath(doc).anchor or ".." in PurePosixPath(doc).parts:
        raise ValueError("'doc' must be a path relative to the corpus folder")
    page = item.get("page")
    if page is not None and (type(page) is not int or page < 1):
        raise ValueError("'page' must be a whole number from 1")
    box = None if item.get("box") is None else _box(item["box"])
    if box is not None and page is None:
        raise ValueError("'box' needs a 'page'")
    return Answer(PurePosixPath(doc).as_posix(), page, box)


def _query(item: object, line: int) -> Query:
    if not isinstance(item, dict):
        raise ValueError("expected a JSON object")
    query_type = item.get("type")
    if query_type not in QUERY_TYPES:
        raise ValueError(f"'type' must be one of {', '.join(QUERY_TYPES)}")
    answers = item.get("answers")
    if not isinstance(answers, list) or not answers:
        raise ValueError("'answers' must be a non-empty list")
    return Query(
        _text(item, "id"),
        _text(item, "query"),
        query_type,
        tuple(_answer(a) for a in answers),
        line,
    )


def load_queries(path: Path) -> list[Query]:
    """Read one query per non-blank line. Raises QueryError on the first bad line."""
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise QueryError(f"cannot read {path}: {error}") from error
    queries: list[Query] = []
    seen: set[str] = set()
    for number, line in enumerate(content.split("\n"), 1):
        if not line.strip():
            continue
        try:
            query = _query(json.loads(line), number)
            if query.id in seen:
                raise ValueError(f"duplicate id '{query.id}'")
        except ValueError as error:
            raise QueryError(f"{path}, line {number}: {error}") from error
        seen.add(query.id)
        queries.append(query)
    if not queries:
        raise QueryError(f"{path}: no queries")
    return queries


def check_documents(queries: list[Query], corpus: Path, path: Path) -> None:
    """Every answer document must exist, or its query could never be answered."""
    for query in queries:
        for answer in query.answers:
            if not (corpus / answer.doc).is_file():
                raise QueryError(
                    f"{path}, line {query.line}: '{answer.doc}' is not in {corpus} "
                    "(for the sample corpus run: python -m bench.sample)"
                )
