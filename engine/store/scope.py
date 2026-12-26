"""What a search `Scope` lets through, as a check on one path and as an SQL condition."""

from __future__ import annotations

from engine.contracts import Scope


def norm_path(path: str) -> str:
    """Windows paths ignore case and take either slash. `Store` offers this to SQL as well."""
    return path.replace("\\", "/").lower()


def _prefix(folder: str) -> str:
    return norm_path(folder).rstrip("/") + "/"


def _ext(ext: str) -> str:
    return ext.lower().lstrip(".")


def in_scope(path: str, scope: Scope | None) -> bool:
    if scope is None:
        return True
    p = norm_path(path)
    checks = []
    if scope.paths:
        checks.append(p in {norm_path(x) for x in scope.paths})
    if scope.folders:
        checks.append(any(p.startswith(_prefix(f)) for f in scope.folders))
    if scope.exts:
        checks.append(p.rsplit(".", 1)[-1] in {_ext(e) for e in scope.exts})
    return all(checks)


def scope_filter(scope: Scope | None) -> tuple[str, list[str]]:
    """The same rule as an SQL condition on the files table (as `f`), with its parameters."""
    conditions, params = ["1"], []
    if scope is None:
        return "1", params
    path = "norm_path(f.path)"
    if scope.paths:
        conditions.append(f"{path} IN ({_marks(scope.paths)})")
        params += map(norm_path, scope.paths)
    if scope.folders:
        prefixes = [_prefix(f) for f in scope.folders]
        conditions.append(
            "(" + " OR ".join(f"substr({path}, 1, length(?)) = ?" for _ in prefixes) + ")"
        )
        params += [p for prefix in prefixes for p in (prefix, prefix)]
    if scope.exts:
        conditions.append(f"f.ext IN ({_marks(scope.exts)})")
        params += map(_ext, scope.exts)
    return " AND ".join(conditions), params


def _marks(values: tuple[str, ...]) -> str:
    return ",".join("?" * len(values))
