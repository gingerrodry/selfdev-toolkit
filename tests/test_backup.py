"""store.save keeps the previous version as <file>.bak."""
import json
import shutil
from datetime import date

from selfdev import store
from selfdev.cli import main

DAY = date(2026, 1, 10)


def data_with(*names):
    return {
        "habits": {n: [] for n in names},
        "notes": [],
        "targets": {},
        "archived": [],
        "freezes": {},
    }


def test_first_save_has_nothing_to_back_up(tmp_path):
    path = tmp_path / "data.json"
    store.save(path, data_with("a"))
    assert path.exists() and not store.backup_path(path).exists()


def test_backup_holds_the_state_before_the_latest_write(tmp_path):
    path = tmp_path / "data.json"
    store.save(path, data_with("a"))
    store.save(path, data_with("a", "b"))
    assert set(store.load(path)["habits"]) == {"a", "b"}
    assert set(store.load(store.backup_path(path))["habits"]) == {"a"}
    store.save(path, data_with("a", "b", "c"))  # only one generation is kept
    assert set(store.load(store.backup_path(path))["habits"]) == {"a", "b"}


def test_backup_path_naming(tmp_path):
    assert store.backup_path(tmp_path / "data.json").name == "data.json.bak"
    assert store.backup_path(tmp_path / "mine").name == "mine.bak"


def test_no_temp_files_are_left_behind(tmp_path):
    path = tmp_path / "data.json"
    for names in (("a",), ("a", "b"), ("a", "b", "c")):
        store.save(path, data_with(*names))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data.json", "data.json.bak"]


def test_a_failing_backup_never_blocks_the_real_save(tmp_path, monkeypatch):
    path = tmp_path / "data.json"
    store.save(path, data_with("a"))

    def broken_copy(*_args, **_kwargs):
        raise OSError("disk says no")

    monkeypatch.setattr(shutil, "copy2", broken_copy)
    store.save(path, data_with("a", "b"))  # must not raise
    assert set(store.load(path)["habits"]) == {"a", "b"}  # the new data was saved
    assert not list(tmp_path.glob("*.tmp"))  # and no half-written backup temp remains


def test_backup_is_a_byte_for_byte_copy(tmp_path):
    path = tmp_path / "data.json"
    store.save(path, data_with("日本語"))
    before = path.read_bytes()
    store.save(path, data_with("日本語", "b"))
    assert store.backup_path(path).read_bytes() == before


def test_cli_write_commands_leave_a_backup_and_read_commands_do_not(tmp_path, capsys):
    path = tmp_path / "data.json"
    d = ["--data", str(path)]
    main([*d, "check", "code"], today=DAY)
    assert not store.backup_path(path).exists()  # first write: nothing to copy
    main([*d, "status"], today=DAY)
    main([*d, "due"], today=DAY)
    assert not store.backup_path(path).exists()  # reading never creates a backup
    main([*d, "note", "hello"], today=DAY)
    bak = json.loads(store.backup_path(path).read_text(encoding="utf-8"))
    assert bak["habits"] == {"code": ["2026-01-10"]} and bak["notes"] == []
    capsys.readouterr()


def test_a_backup_can_restore_the_file_after_a_mistake(tmp_path, capsys):
    path = tmp_path / "data.json"
    d = ["--data", str(path)]
    main([*d, "check", "code"], today=DAY)
    main([*d, "check", "read"], today=DAY)
    main([*d, "remove", "code"], today=DAY)  # oops
    assert "code" not in json.loads(path.read_text(encoding="utf-8"))["habits"]
    shutil.copy2(store.backup_path(path), path)  # the documented manual restore
    capsys.readouterr()
    main([*d, "status"], today=DAY)
    assert "code: current 1" in capsys.readouterr().out
