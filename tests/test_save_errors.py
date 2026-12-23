"""A failed save is reported clearly and leaves the data file and its backup as they were."""
import errno
import json
from datetime import date

import pytest

from selfdev import store
from selfdev.cli import main

DAY = date(2026, 1, 10)


@pytest.fixture
def full_disk(monkeypatch):
    """Make json.dump fail half-way, like a disk that fills up during the write."""

    def install():
        def dump(_data, f, **_kwargs):
            f.write('{"habits": {')
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(json, "dump", dump)

    return install


def test_full_disk_keeps_data_and_backup_and_leaves_no_temp_file(tmp_path, capsys, full_disk):
    path = tmp_path / "data.json"
    d = ["--data", str(path)]
    main([*d, "check", "one"], today=DAY)
    main([*d, "check", "two"], today=DAY)
    before, bak_before = path.read_bytes(), store.backup_path(path).read_bytes()
    assert before != bak_before
    capsys.readouterr()

    full_disk()
    assert main([*d, "check", "three"], today=DAY) == 2

    cap = capsys.readouterr()
    assert cap.out == ""  # no "Checked in" message for something that was not saved
    assert "No space left on device" in cap.err and str(path) in cap.err
    assert "Nothing was saved" in cap.err
    assert path.read_bytes() == before
    assert store.backup_path(path).read_bytes() == bak_before  # `restore` still undoes "two"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data.json", "data.json.bak"]


def test_data_directory_that_cannot_be_created(tmp_path, capsys):
    (tmp_path / "file").write_text("not a directory", encoding="utf-8")
    path = tmp_path / "file" / "data.json"
    assert main(["--data", str(path), "check", "code"], today=DAY) == 2
    cap = capsys.readouterr()
    assert cap.out == ""
    assert cap.err.startswith("error: cannot write")
    assert (tmp_path / "file").read_text(encoding="utf-8") == "not a directory"


@pytest.mark.parametrize(
    "command",
    [
        ["uncheck", "code"],
        ["freeze", "code", "--date", "2026-01-09"],
        ["archive", "code"],
        ["target", "code", "3"],
        ["rename", "code", "coding"],
        ["remove", "code"],
        ["note", "hello"],
        ["note-edit", "1", "changed"],
        ["note-rm", "1"],
    ],
)
def test_every_writing_command_reports_a_failed_save(tmp_path, capsys, full_disk, command):
    path = tmp_path / "data.json"
    d = ["--data", str(path)]
    main([*d, "check", "code"], today=DAY)
    main([*d, "note", "first"], today=DAY)
    before = path.read_bytes()
    capsys.readouterr()
    full_disk()
    assert main([*d, *command], today=DAY) == 2
    cap = capsys.readouterr()
    assert cap.out == "" and "Nothing was saved" in cap.err
    assert path.read_bytes() == before


def test_save_raises_save_error(tmp_path, full_disk):
    full_disk()
    with pytest.raises(store.SaveError, match="No space left"):
        store.save(tmp_path / "data.json", {"habits": {}})
    assert list(tmp_path.iterdir()) == []
