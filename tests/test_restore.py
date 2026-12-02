"""`selfdev restore` brings back the .bak copy, safely and reversibly."""
import json
from datetime import date

import pytest

from selfdev import store
from selfdev.cli import main

DAY = date(2026, 1, 10)


def habits_of(path):
    return set(json.loads(path.read_text(encoding="utf-8"))["habits"])


@pytest.fixture
def files(tmp_path):
    """data.json has habits {read}; its .bak has {code, read} (code was removed by mistake)."""
    path = tmp_path / "data.json"
    d = ["--data", str(path)]
    main([*d, "check", "code"], today=DAY)
    main([*d, "check", "read"], today=DAY)
    main([*d, "remove", "code"], today=DAY)
    assert habits_of(path) == {"read"}
    assert habits_of(store.backup_path(path)) == {"code", "read"}
    return path, d


def test_restore_brings_back_the_previous_version(files, capsys):
    path, d = files
    assert main([*d, "restore"], today=DAY) == 0
    assert habits_of(path) == {"code", "read"}
    out = capsys.readouterr().out
    assert "Restored" in out and "run restore again to undo" in out


def test_restore_is_reversible_by_running_it_again(files):
    path, d = files
    main([*d, "restore"], today=DAY)
    assert habits_of(path) == {"code", "read"}
    assert habits_of(store.backup_path(path)) == {"read"}  # the replaced version is kept
    main([*d, "restore"], today=DAY)
    assert habits_of(path) == {"read"}  # back to how it was before the first restore
    assert habits_of(store.backup_path(path)) == {"code", "read"}


def test_restore_works_when_the_data_file_is_corrupt(files, capsys):
    path, d = files
    path.write_bytes(b"{broken")
    assert main([*d, "status"], today=DAY) == 2  # normal commands refuse
    capsys.readouterr()
    assert main([*d, "restore"], today=DAY) == 0  # but restore is exactly the way out
    assert habits_of(path) == {"code", "read"}
    assert store.backup_path(path).read_bytes() == b"{broken"  # the corrupt file is kept, not lost
    assert main([*d, "status"], today=DAY) == 0


def test_restore_works_when_the_data_file_is_missing(files):
    path, d = files
    path.unlink()
    assert main([*d, "restore"], today=DAY) == 0
    assert habits_of(path) == {"code", "read"}
    assert habits_of(store.backup_path(path)) == {"code", "read"}  # backup is left in place


def test_restore_without_a_backup_fails_and_changes_nothing(tmp_path, capsys):
    path = tmp_path / "data.json"
    main(["--data", str(path), "check", "code"], today=DAY)  # first write: no backup yet
    before = path.read_bytes()
    capsys.readouterr()
    assert main(["--data", str(path), "restore"], today=DAY) == 2
    err = capsys.readouterr().err
    assert "no backup found" in err and "Nothing was changed" in err
    assert path.read_bytes() == before


@pytest.mark.parametrize("bad", [b"{broken", b"[]", b"", b'{"habits": []}'])
def test_a_corrupt_backup_is_never_restored(files, capsys, bad):
    path, d = files
    store.backup_path(path).write_bytes(bad)
    good = path.read_bytes()
    capsys.readouterr()
    assert main([*d, "restore"], today=DAY) == 2
    assert "Nothing was changed" in capsys.readouterr().err
    assert path.read_bytes() == good  # the good data file is untouched
    assert store.backup_path(path).read_bytes() == bad  # and so is the backup


def test_no_temporary_files_are_left_behind(files):
    path, d = files
    main([*d, "restore"], today=DAY)
    main([*d, "restore"], today=DAY)
    assert sorted(p.name for p in path.parent.iterdir()) == ["data.json", "data.json.bak"]


def test_restore_returns_the_backup_path(files):
    path, _ = files
    assert store.restore(path) == store.backup_path(path)
