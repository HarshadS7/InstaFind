import pytest

from engine.scan.walker import is_skipped, walk_files


def test_finds_files_in_subfolders(tmp_path):
    (tmp_path / "a.txt").write_text("hi")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.pdf").write_bytes(b"x")

    names = {r.name for r in walk_files(tmp_path)}
    assert names == {"a.txt", "b.pdf"}


def test_extension_is_lowercase_without_dot(tmp_path):
    (tmp_path / "Report.PDF").write_bytes(b"x")
    (tmp_path / "noext").write_text("hi")

    records = {r.name: r for r in walk_files(tmp_path)}
    assert records["Report.PDF"].ext == "pdf"
    assert records["noext"].ext == ""


def test_skips_folders(tmp_path):
    (tmp_path / "emptydir").mkdir()
    assert list(walk_files(tmp_path)) == []


def test_invalid_folder_raises(tmp_path):
    with pytest.raises(NotADirectoryError):
        list(walk_files(tmp_path / "does_not_exist"))


def test_leaves_out_what_users_never_search_for(tmp_path):
    for skipped in (".git", "node_modules", "AppData"):
        (tmp_path / skipped).mkdir()
        (tmp_path / skipped / "x.txt").write_text("hi")
    (tmp_path / "~$essay.docx").write_text("lock file")
    (tmp_path / "essay.docx").write_text("hi")
    assert [r.name for r in walk_files(tmp_path)] == ["essay.docx"]


def test_is_skipped_judges_only_the_part_below_the_root(tmp_path):
    root = str(tmp_path / "AppData" / "mine")
    assert not is_skipped(str(tmp_path / "AppData" / "mine" / "a.txt"), root)
    assert is_skipped(str(tmp_path / "AppData" / "mine" / "node_modules" / "a.txt"), root)
