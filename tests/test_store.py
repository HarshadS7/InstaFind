from engine.contracts import BBox, PageRecord, Word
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
