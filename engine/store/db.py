"""SQLite store: files, pages, chunks and their FTS5 keyword indexes."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from engine.contracts import BBox, FileRecord, PageRecord, Scope, Word
from engine.store.scope import norm_path, scope_filter

SCHEMA_VERSION = 4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS files (
    id            INTEGER PRIMARY KEY,
    path          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    ext           TEXT NOT NULL,
    size          INTEGER NOT NULL,
    mtime         REAL NOT NULL,
    folder        TEXT NOT NULL,
    indexed_mtime REAL,  -- file mtime when its pages were last read (tier 1)
    embedded_mtime REAL  -- file mtime when its chunks were last embedded (tier 2)
);

CREATE TABLE IF NOT EXISTS pages (
    id             INTEGER PRIMARY KEY,
    file_id        INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    page_no        INTEGER NOT NULL,
    chapter        TEXT,
    has_text_layer INTEGER NOT NULL,
    width          REAL NOT NULL,
    height         REAL NOT NULL,
    text           TEXT NOT NULL,
    words          TEXT NOT NULL DEFAULT '[]',
    image_boxes    TEXT NOT NULL DEFAULT '[]',
    embedded       INTEGER NOT NULL DEFAULT 0,  -- chunks written to the vector index
    needs_ocr      INTEGER NOT NULL DEFAULT 0,  -- no text layer, and not read by OCR yet
    UNIQUE (file_id, page_no)
);

-- AUTOINCREMENT: an id is never used twice, so a vector left over from a deleted chunk can't be
-- taken for a new one's.
CREATE TABLE IF NOT EXISTS chunks (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    start   INTEGER NOT NULL,
    end     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS figures (
    id      INTEGER PRIMARY KEY,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    caption TEXT NOT NULL,  -- empty if it has none
    box     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS figures_page ON figures(page_id);
CREATE VIRTUAL TABLE IF NOT EXISTS figures_fts USING fts5(
    caption,
    content='figures', content_rowid='id',
    tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS figures_ai AFTER INSERT ON figures BEGIN
    INSERT INTO figures_fts(rowid, caption) VALUES (new.id, new.caption);
END;
CREATE TRIGGER IF NOT EXISTS figures_ad AFTER DELETE ON figures BEGIN
    INSERT INTO figures_fts(figures_fts, rowid, caption) VALUES ('delete', old.id, old.caption);
END;

CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
    text, chapter,
    content='pages', content_rowid='id',
    tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS pages_ai AFTER INSERT ON pages BEGIN
    INSERT INTO pages_fts(rowid, text, chapter) VALUES (new.id, new.text, new.chapter);
END;
CREATE TRIGGER IF NOT EXISTS pages_ad AFTER DELETE ON pages BEGIN
    INSERT INTO pages_fts(pages_fts, rowid, text, chapter)
    VALUES ('delete', old.id, old.text, old.chapter);
END;
CREATE TRIGGER IF NOT EXISTS pages_au AFTER UPDATE OF text ON pages BEGIN
    INSERT INTO pages_fts(pages_fts, rowid, text, chapter)
    VALUES ('delete', old.id, old.text, old.chapter);
    INSERT INTO pages_fts(rowid, text, chapter) VALUES (new.id, new.text, new.chapter);
END;

CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
    name, folder,
    content='files', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2',
    prefix='2 3'
);
CREATE TRIGGER IF NOT EXISTS files_ai AFTER INSERT ON files BEGIN
    INSERT INTO files_fts(rowid, name, folder) VALUES (new.id, new.name, new.folder);
END;
CREATE TRIGGER IF NOT EXISTS files_ad AFTER DELETE ON files BEGIN
    INSERT INTO files_fts(files_fts, rowid, name, folder)
    VALUES ('delete', old.id, old.name, old.folder);
END;
CREATE TRIGGER IF NOT EXISTS files_au AFTER UPDATE OF name, folder ON files BEGIN
    INSERT INTO files_fts(files_fts, rowid, name, folder)
    VALUES ('delete', old.id, old.name, old.folder);
    INSERT INTO files_fts(rowid, name, folder) VALUES (new.id, new.name, new.folder);
END;
"""

# Kept apart from the tables: on an old database the columns exist only after `_migrate`.
_INDEXES = """
CREATE INDEX IF NOT EXISTS chunks_page ON chunks(page_id);
CREATE INDEX IF NOT EXISTS files_norm_path ON files(norm_path(path));  -- for path scopes
CREATE INDEX IF NOT EXISTS pages_embedded ON pages(embedded);
CREATE INDEX IF NOT EXISTS pages_scanned ON pages(needs_ocr, file_id) WHERE has_text_layer = 0;
"""


@dataclass(frozen=True, slots=True)
class PageRow:
    id: int
    file_id: int
    path: str
    name: str
    page_no: int
    chapter: str | None
    text: str
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class PageLayout:
    page_id: int
    words: list[Word]
    page_size: tuple[float, float]
    has_text_layer: bool


def _dump_words(words: Iterable[Word]) -> str:
    return json.dumps([[w.text, *w.box] for w in words])


_FILE_COLS = "id, path, name, mtime, indexed_mtime, embedded_mtime"


@dataclass(frozen=True, slots=True)
class FileRow:
    id: int
    path: str
    name: str
    mtime: float
    indexed_mtime: float | None
    embedded_mtime: float | None


class Store:
    """Single-writer SQLite store. One instance per process."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.create_function("norm_path", 1, norm_path, deterministic=True)
        if str(path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
            self.conn.execute("PRAGMA synchronous = NORMAL")
        self.conn.executescript(_SCHEMA)
        self._migrate()
        self.conn.executescript(_INDEXES)
        self.conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        self.conn.commit()

    def _migrate(self) -> None:
        """Bring databases made by older versions up to the current schema."""
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(files)")}
        if "embedded_mtime" not in columns:  # added in schema 2
            self.conn.execute("ALTER TABLE files ADD COLUMN embedded_mtime REAL")
        page_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(pages)")}
        if "embedded" not in page_columns:  # added in schema 2
            self.conn.execute("ALTER TABLE pages ADD COLUMN embedded INTEGER NOT NULL DEFAULT 0")
            self.conn.execute(
                "UPDATE pages SET embedded = 1 WHERE id IN (SELECT page_id FROM chunks)"
            )
        if "needs_ocr" not in page_columns:  # added in schema 3
            self.conn.execute("ALTER TABLE pages ADD COLUMN needs_ocr INTEGER NOT NULL DEFAULT 0")
            self.conn.execute("UPDATE pages SET needs_ocr = 1 WHERE has_text_layer = 0")
        chunks_sql = "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'chunks'"
        (table,) = self.conn.execute(chunks_sql).fetchone()
        if "AUTOINCREMENT" not in table:  # added in schema 4; SQLite can't alter it in place
            self.conn.commit()
            # Older versions also kept a scan's chunk from before OCR next to the one from after.
            self.conn.executescript(
                f"""
                BEGIN;
                ALTER TABLE chunks RENAME TO old_chunks;
                {table.replace("PRIMARY KEY", "PRIMARY KEY AUTOINCREMENT", 1)};
                INSERT INTO chunks SELECT id, page_id, start, end FROM old_chunks c
                WHERE NOT EXISTS (
                    SELECT 1 FROM old_chunks later WHERE later.page_id = c.page_id
                    AND later.start = c.start AND later.id > c.id
                );
                DROP TABLE old_chunks;
                COMMIT;
                """
            )

    def text_model(self) -> str | None:
        """The model that made the chunk embeddings, if known."""
        row = self.conn.execute("SELECT value FROM meta WHERE key = 'text_model'").fetchone()
        return row[0] if row else None

    def set_text_model(self, name: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES ('text_model', ?)", (name,)
            )

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---------- files ----------

    def upsert_file(self, rec: FileRecord) -> int:
        self.upsert_files([rec])
        return self.conn.execute("SELECT id FROM files WHERE path = ?", (rec.path,)).fetchone()[0]

    def upsert_files(self, records: Iterable[FileRecord]) -> None:
        """Add or update files in one transaction, which is far quicker than one each."""
        with self.conn:
            self.conn.executemany(
                """
                INSERT INTO files(path, name, ext, size, mtime, folder)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    name = excluded.name, ext = excluded.ext, size = excluded.size,
                    mtime = excluded.mtime, folder = excluded.folder
                """,
                [(r.path, r.name, r.ext.lower(), r.size, r.mtime, r.folder) for r in records],
            )

    def get_file(self, path: str) -> FileRow | None:
        row = self.conn.execute(
            f"SELECT {_FILE_COLS} FROM files WHERE path = ?", (path,)
        ).fetchone()
        return FileRow(*row) if row else None

    def file_mtimes(self, paths: Sequence[str]) -> dict[str, float]:
        """Path -> last recorded mtime. Unknown paths are left out."""
        return dict(self._select_in("SELECT path, mtime FROM files WHERE path IN ({})", paths))

    def files_by_id(self, ids: Sequence[int]) -> dict[int, FileRow]:
        rows = self._select_in(f"SELECT {_FILE_COLS} FROM files WHERE id IN ({{}})", ids)
        return {r[0]: FileRow(*r) for r in rows}

    def paths_under(self, folder: str) -> list[str]:
        """Paths of every known file inside `folder` (any depth)."""
        root = folder.rstrip("/\\")
        return [
            r[0]
            for r in self.conn.execute(
                "SELECT path FROM files WHERE substr(path, 1, ?) IN (?, ?)",
                (len(root) + 1, root + "/", root + "\\"),
            )
        ]

    def mark_indexed(self, file_id: int, mtime: float) -> None:
        self.conn.execute("UPDATE files SET indexed_mtime = ? WHERE id = ?", (mtime, file_id))
        self.conn.commit()

    def mark_embedded(self, file_id: int, mtime: float | None) -> None:
        """Record the file version whose chunks are embedded; None means not embedded."""
        self.conn.execute("UPDATE files SET embedded_mtime = ? WHERE id = ?", (mtime, file_id))
        self.conn.commit()

    def delete_file(self, path: str) -> list[int]:
        """Delete a file and everything under it. Returns removed chunk ids."""
        row = self.conn.execute("SELECT id FROM files WHERE path = ?", (path,)).fetchone()
        if row is None:
            return []
        chunk_ids = self._chunk_ids_for_file(row[0])
        self.conn.execute("DELETE FROM files WHERE id = ?", (row[0],))
        self.conn.commit()
        return chunk_ids

    # ---------- pages and chunks ----------

    def replace_pages(
        self, file_id: int, pages: Iterable[PageRecord]
    ) -> tuple[list[int], list[int]]:
        """Replace all pages of a file. Returns (new page ids, removed chunk ids)."""
        removed = self._chunk_ids_for_file(file_id)
        with self.conn:
            self.conn.execute("DELETE FROM pages WHERE file_id = ?", (file_id,))
            page_ids = [
                self.conn.execute(
                    """
                    INSERT INTO pages(file_id, page_no, chapter, has_text_layer,
                                      width, height, text, words, image_boxes,
                                      needs_ocr)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
                    """,
                    (
                        file_id,
                        p.page_no,
                        p.chapter,
                        int(p.has_text_layer),
                        p.page_size[0],
                        p.page_size[1],
                        p.text,
                        _dump_words(p.words),
                        json.dumps([list(b) for b in p.image_boxes]),
                        int(not p.has_text_layer),
                    ),
                ).fetchone()[0]
                for p in pages
            ]
        return page_ids, removed

    def next_scan(self, file_id: int) -> tuple[int, int, tuple[float, float]] | None:
        """(page id, page number, page size) of the file's first page still waiting for OCR."""
        row = self.conn.execute(
            """
            SELECT id, page_no, width, height FROM pages
            WHERE file_id = ? AND needs_ocr = 1 AND has_text_layer = 0 ORDER BY page_no LIMIT 1
            """,
            (file_id,),
        ).fetchone()
        return (row[0], row[1], (row[2], row[3])) if row else None

    def count_scans(self, file_id: int) -> int:
        """Pages of the file still waiting for OCR."""
        return self.conn.execute(
            """
            SELECT COUNT(*) FROM pages
            WHERE file_id = ? AND needs_ocr = 1 AND has_text_layer = 0
            """,
            (file_id,),
        ).fetchone()[0]

    def set_ocr_text(self, page_id: int, text: str, words: Iterable[Word]) -> list[int]:
        """Store what OCR read. The page then needs embedding, and so does its file. Returns the
        removed chunk ids: a scanning app's stamp may have been embedded before."""
        with self.conn:
            removed = self.conn.execute(
                "DELETE FROM chunks WHERE page_id = ? RETURNING id", (page_id,)
            ).fetchall()
            self.conn.execute(
                "UPDATE pages SET text = ?, words = ?, needs_ocr = 0, embedded = 0 WHERE id = ?",
                (text, _dump_words(words), page_id),
            )
            self.conn.execute(
                """
                UPDATE files SET embedded_mtime = NULL
                WHERE id = (SELECT file_id FROM pages WHERE id = ?)
                """,
                (page_id,),
            )
        return [r[0] for r in removed]

    def unembedded_pages(self, file_id: int, limit: int) -> list[tuple[int, str]]:
        """Up to `limit` (page id, text) pairs not yet embedded, in page order."""
        return self.conn.execute(
            """
            SELECT id, text FROM pages WHERE file_id = ? AND embedded = 0
            ORDER BY page_no LIMIT ?
            """,
            (file_id, limit),
        ).fetchall()

    def count_unembedded(self, file_id: int) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM pages WHERE file_id = ? AND embedded = 0", (file_id,)
        ).fetchone()[0]

    def mark_pages_embedded(self, page_ids: Sequence[int]) -> None:
        if page_ids:
            with self.conn:
                self.conn.executemany(
                    "UPDATE pages SET embedded = 1 WHERE id = ?", [(i,) for i in page_ids]
                )

    def add_chunks(self, page_id: int, spans: Sequence[tuple[int, int]]) -> list[int]:
        with self.conn:
            return [
                self.conn.execute(
                    "INSERT INTO chunks(page_id, start, end) VALUES (?, ?, ?) RETURNING id",
                    (page_id, start, end),
                ).fetchone()[0]
                for start, end in spans
            ]

    def chunk_ids(self) -> np.ndarray:
        """Every chunk id."""
        rows = self.conn.execute("SELECT id FROM chunks")
        return np.fromiter((r[0] for r in rows), dtype=np.uint64)

    def reset_embedding(self, chunk_ids: Sequence[int]) -> tuple[int, list[int]]:
        """Mark the pages of these chunks, and their files, as not embedded, and delete all chunks
        of those pages. Returns (number of pages, deleted chunk ids)."""
        with self.conn:
            self.conn.execute("CREATE TEMP TABLE lost(page_id INTEGER PRIMARY KEY)")
            self.conn.executemany(
                "INSERT OR IGNORE INTO lost SELECT page_id FROM chunks WHERE id = ?",
                ((i,) for i in chunk_ids),
            )
            in_lost = "IN (SELECT page_id FROM lost)"
            pages = self.conn.execute(f"UPDATE pages SET embedded = 0 WHERE id {in_lost}").rowcount
            self.conn.execute(
                f"""
                UPDATE files SET embedded_mtime = NULL
                WHERE id IN (SELECT file_id FROM pages WHERE id {in_lost})
                """
            )
            deleted = self.conn.execute(
                f"DELETE FROM chunks WHERE page_id {in_lost} RETURNING id"
            ).fetchall()
            self.conn.execute("DROP TABLE lost")
        return pages, [r[0] for r in deleted]

    def add_figures(self, page_id: int, figures: Iterable[tuple[str, BBox]]) -> None:
        """Store the (caption, box) of each picture on a page."""
        with self.conn:
            self.conn.executemany(
                "INSERT INTO figures(page_id, caption, box) VALUES (?, ?, ?)",
                [(page_id, caption, json.dumps(box)) for caption, box in figures],
            )

    def page_figures(self, page_ids: Sequence[int]) -> dict[int, list[tuple[str, BBox]]]:
        """Page id -> the (caption, box) of each picture on it. Pages without any are left out."""
        rows = self._select_in(
            "SELECT page_id, caption, box FROM figures WHERE page_id IN ({}) ORDER BY id", page_ids
        )
        figures: dict[int, list[tuple[str, BBox]]] = {}
        for page_id, caption, box in rows:
            figures.setdefault(page_id, []).append((caption, tuple(json.loads(box))))
        return figures

    def chunk_pages(self, chunk_ids: Sequence[int]) -> dict[int, tuple[int, int, int]]:
        """Map chunk id -> (page id, start, end). Unknown ids are left out."""
        rows = self._select_in(
            "SELECT id, page_id, start, end FROM chunks WHERE id IN ({})", chunk_ids
        )
        return {r[0]: (r[1], r[2], r[3]) for r in rows}

    def chunk_ids_in(self, scope: Scope, limit: int) -> list[int]:
        """Up to `limit` chunk ids from the files in `scope`."""
        where, params = scope_filter(scope)
        rows = self.conn.execute(
            f"""
            SELECT c.id FROM files f JOIN pages p ON p.file_id = f.id
            JOIN chunks c ON c.page_id = p.id WHERE {where} LIMIT ?
            """,
            (*params, limit),
        )
        return [r[0] for r in rows]

    def page_rows(self, page_ids: Sequence[int]) -> dict[int, PageRow]:
        rows = self._select_in(
            """
            SELECT p.id, p.file_id, f.path, f.name, p.page_no, p.chapter, p.text,
                   p.width, p.height
            FROM pages p JOIN files f ON f.id = p.file_id
            WHERE p.id IN ({})
            """,
            page_ids,
        )
        return {r[0]: PageRow(*r) for r in rows}

    def page_layout(self, path: str, page_no: int) -> PageLayout | None:
        """Word boxes and page size of one page, or None if the page isn't indexed."""
        row = self.conn.execute(
            """
            SELECT p.id, p.words, p.width, p.height, p.has_text_layer
            FROM pages p JOIN files f ON f.id = p.file_id
            WHERE f.path = ? AND p.page_no = ?
            """,
            (path, page_no),
        ).fetchone()
        if row is None:
            return None
        words = [Word(w[0], (w[1], w[2], w[3], w[4])) for w in json.loads(row[1])]
        return PageLayout(row[0], words, (row[2], row[3]), bool(row[4]))

    # ---------- keyword search ----------

    def search_pages_fts(
        self, match: str, limit: int, scope: Scope | None = None
    ) -> list[tuple[int, float]]:
        """Pages matching an FTS5 expression, best first, as (page id, bm25)."""
        join = "JOIN pages p ON p.id = pages_fts.rowid JOIN files f ON f.id = p.file_id"
        return self._search_fts("pages_fts", "1.0, 0.5", join, match, limit, scope)

    def search_captions_fts(self, match: str, limit: int, scope: Scope | None = None) -> list[int]:
        """Pages with a figure whose caption matches, best first."""
        join = """
            JOIN figures g ON g.id = figures_fts.rowid
            JOIN pages p ON p.id = g.page_id JOIN files f ON f.id = p.file_id
        """
        hits = self._search_fts("figures_fts", "1.0", join, match, limit, scope)
        pages = self._select_in(
            "SELECT id, page_id FROM figures WHERE id IN ({})", [h[0] for h in hits]
        )
        page_of = dict(pages)
        return list(dict.fromkeys(page_of[figure_id] for figure_id, _ in hits))

    def search_files_fts(
        self, match: str, limit: int, scope: Scope | None = None
    ) -> list[tuple[int, float]]:
        """Files whose name or folder match, best first, as (file id, bm25)."""
        join = "JOIN files f ON f.id = files_fts.rowid"
        return self._search_fts("files_fts", "1.0, 0.3", join, match, limit, scope)

    def _search_fts(
        self, table: str, weights: str, join: str, match: str, limit: int, scope: Scope | None
    ) -> list[tuple[int, float]]:
        """`join` links a match to its file (as `f`) and is only paid for when there is a scope."""
        where, params = scope_filter(scope)
        return self.conn.execute(
            f"""
            SELECT {table}.rowid, bm25({table}, {weights}) AS score FROM {table}
            {join if scope else ""} WHERE {table} MATCH ? AND {where} ORDER BY score LIMIT ?
            """,
            (match, *params, limit),
        ).fetchall()

    # ---------- stats ----------

    def counts(self) -> dict[str, int]:
        """Row counts for the status endpoint."""
        one = lambda sql: self.conn.execute(sql).fetchone()[0]  # noqa: E731
        return {
            "files": one("SELECT COUNT(*) FROM files"),
            "indexed_files": one("SELECT COUNT(*) FROM files WHERE indexed_mtime IS NOT NULL"),
            "pages": one("SELECT COUNT(*) FROM pages"),
            "embedded_pages": one("SELECT COUNT(*) FROM pages WHERE embedded = 1"),
            "scanned_pages": one("SELECT COUNT(*) FROM pages WHERE has_text_layer = 0"),
            "unread_scans": one(
                "SELECT COUNT(*) FROM pages WHERE has_text_layer = 0 AND needs_ocr = 1"
            ),
            "chunks": one("SELECT COUNT(*) FROM chunks"),
        }

    def optimize(self) -> None:
        """Merge keyword-index segments and refresh query-planner stats. Run when idle."""
        with self.conn:
            self.conn.execute("INSERT INTO pages_fts(pages_fts) VALUES ('optimize')")
            self.conn.execute("INSERT INTO files_fts(files_fts) VALUES ('optimize')")
            self.conn.execute("INSERT INTO figures_fts(figures_fts) VALUES ('optimize')")
        self.conn.execute("PRAGMA optimize")

    # ---------- helpers ----------

    def _chunk_ids_for_file(self, file_id: int) -> list[int]:
        return [
            r[0]
            for r in self.conn.execute(
                "SELECT c.id FROM chunks c JOIN pages p ON p.id = c.page_id WHERE p.file_id = ?",
                (file_id,),
            )
        ]

    def _select_in(self, sql: str, ids: Sequence[int | str]) -> list[tuple]:
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        return self.conn.execute(sql.format(placeholders), tuple(ids)).fetchall()
