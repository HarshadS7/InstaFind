import pytest

from engine.scan.walker import walk_files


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
    with pytest.raises(ValueError):
        list(walk_files(tmp_path / "does_not_exist"))