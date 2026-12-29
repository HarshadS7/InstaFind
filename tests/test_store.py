from engine.contracts import BBox, PageRecord, Word
from engine.store.db import Store
from tests.helpers import make_file, make_page


def test_upsert_file_is_idempotent_and_updates(store):
    first = store.upsert_file(make_file("C:/docs/os.pdf", mtime=1.0))
    second = store.upsert_file(make_file("C:/docs/os.pdf", mtime=2.0))
    assert first == second
    assert store.get_file("C:/docs/os.pdf").mtime == 2.0


def test_replace_pages_and_keyword_search(store):
    fid = store.upsert_file(make_file("C:/docs/os.pdf"))
    page_ids, removed = store.replace_pages(
        fid,
        [
            make_page("C:/docs/os.pdf", 1, "Processes and threads", chapter="Intro"),
            make_page("C:/docs/os.pdf", 2, "Deadlock happens when processes wait forever"),
        ],
    )
    assert len(page_ids) == 2 and removed == []
    hits = store.search_pages_fts('"deadlock"', 10)
    assert [pid for pid, _ in hits] == [page_ids[1]]
    # porter stemming: "waiting" matches "wait"
    assert store.search_pages_fts('"waiting"', 10)[0][0] == page_ids[1]


def test_replace_pages_removes_old_pages_and_reports_chunks(store):
    fid = store.upsert_file(make_file("C:/docs/os.pdf"))
    (pid,), _ = store.replace_pages(fid, [make_page("C:/docs/os.pdf", 1, "old text")])
    chunk_ids = store.add_chunks(pid, [(0, 3), (4, 8)])
    _, removed = store.replace_pages(fid, [make_page("C:/docs/os.pdf", 1, "new text")])
    assert sorted(removed) == sorted(chunk_ids)
    assert store.search_pages_fts('"old"', 10) == []
    assert store.chunk_pages(chunk_ids) == {}


def test_delete_file_cascades(store):
    fid = store.upsert_file(make_file("C:/docs/os.pdf"))
    (pid,), _ = store.replace_pages(fid, [make_page("C:/docs/os.pdf", 1, "deadlock")])
    chunk_ids = store.add_chunks(pid, [(0, 8)])
    assert store.delete_file("C:/docs/os.pdf") == chunk_ids
    assert store.get_file("C:/docs/os.pdf") is None
    assert store.search_pages_fts('"deadlock"', 10) == []
    assert store.search_files_fts('"os"', 10) == []


def test_file_name_search_with_prefix(store):
    fid = store.upsert_file(make_file("C:/notes/operating_systems.pdf"))
    store.upsert_file(make_file("C:/notes/biology.pdf"))
    assert store.search_files_fts('"operat"*', 10)[0][0] == fid


def test_page_rows_join_file_and_keep_words(store):
    fid = store.upsert_file(make_file("C:/docs/os.pdf"))
    box: BBox = (1.0, 2.0, 3.0, 4.0)
    page = PageRecord(
        doc_path="C:/docs/os.pdf",
        page_no=7,
        text="hi",
        page_size=(10.0, 20.0),
        words=(Word("hi", box),),
        chapter="Ch 2",
    )
    (pid,), _ = store.replace_pages(fid, [page])
    row = store.page_rows([pid])[pid]
    assert (row.name, row.page_no, row.chapter, row.width, row.height) == (
        "os.pdf",
        7,
        "Ch 2",
        10.0,
        20.0,
    )


def test_embedding_state_per_file_and_page(store):
    fid = store.upsert_file(make_file("C:/docs/os.pdf"))
    p1, p2 = store.replace_pages(
        fid, [make_page("C:/docs/os.pdf", 1, "one"), make_page("C:/docs/os.pdf", 2, "two")]
    )[0]
    assert store.get_file("C:/docs/os.pdf").embedded_mtime is None
    assert store.unembedded_pages(fid, limit=1) == [(p1, "one")]
    store.mark_pages_embedded([p1])
    assert store.unembedded_pages(fid, limit=5) == [(p2, "two")]
    assert store.count_unembedded(fid) == 1
    store.mark_embedded(fid, 1.0)
    assert store.get_file("C:/docs/os.pdf").embedded_mtime == 1.0


def test_paths_under_matches_whole_folder_names(store):
    for path in ("C:/notes/a.pdf", "C:/notes/sub/b.pdf", "C:/notesX/c.pdf", "C:\\notes\\d.pdf"):
        store.upsert_file(make_file(path))
    assert sorted(store.paths_under("C:/notes/")) == ["C:/notes/a.pdf", "C:/notes/sub/b.pdf"]
    assert store.paths_under("C:\\notes") == ["C:\\notes\\d.pdf"]


def test_optimize_runs(store):
    store.upsert_file(make_file("C:/a.pdf"))
    store.optimize()


def test_migrates_schema_1_database(tmp_path):
    import sqlite3

    from engine.store.db import SCHEMA_VERSION, Store

    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE files (id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, name TEXT NOT NULL,"
        " ext TEXT NOT NULL, size INTEGER NOT NULL, mtime REAL NOT NULL, folder TEXT NOT NULL,"
        " indexed_mtime REAL)"
    )
    conn.execute(
        "CREATE TABLE pages (id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL, page_no INTEGER,"
        " chapter TEXT, has_text_layer INTEGER, width REAL, height REAL, text TEXT,"
        " words TEXT DEFAULT '[]', image_boxes TEXT DEFAULT '[]')"
    )
    conn.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, page_id INTEGER, start, end)")
    conn.execute("INSERT INTO files VALUES (1, 'C:/a.pdf', 'a.pdf', 'pdf', 1, 1.0, 'C:', 1.0)")
    conn.execute("INSERT INTO pages VALUES (1, 1, 1, NULL, 1, 1, 1, 'x', '[]', '[]')")
    conn.execute("INSERT INTO pages VALUES (2, 1, 2, NULL, 1, 1, 1, 'y', '[]', '[]')")
    conn.execute("INSERT INTO chunks VALUES (1, 1, 0, 1)")
    conn.commit()
    conn.close()
    with Store(path) as s:
        row = s.get_file("C:/a.pdf")
        assert (row.indexed_mtime, row.embedded_mtime) == (1.0, None)
        assert s.unembedded_pages(1, limit=5) == [(2, "y")]  # page with chunks counts as done
        version = s.conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        assert version == (str(SCHEMA_VERSION),)


def test_migration_stops_chunk_ids_from_being_reused(tmp_path):
    path = tmp_path / "v3.sqlite"
    with Store(path) as old:
        fid = old.upsert_file(make_file("C:/a.pdf"))
        (page,), _ = old.replace_pages(fid, [make_page("C:/a.pdf", 1, "x")])
        old.conn.executescript(
            """
            DROP TABLE chunks;
            CREATE TABLE chunks (
                id INTEGER PRIMARY KEY,
                page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
                start INTEGER NOT NULL, end INTEGER NOT NULL
            );
            """
        )
        old.add_chunks(page, [(0, 3), (0, 1), (1, 2)])  # the first is from before OCR
    with Store(path) as store:
        assert list(store.chunk_ids()) == [2, 3]
        store.conn.execute("DELETE FROM chunks")
        assert store.add_chunks(page, [(0, 1)]) == [4]
