"""Data files written by older releases must keep working with the current code.

Each fixture is the exact JSON shape an earlier release wrote. Every later release added
new top-level keys (targets, archived, freezes); `store.load` has to fill them in so no
command crashes on an old file, and saving must not lose what the old file contained.
"""
import json
from datetime import date

import pytest

from selfdev import store
from selfdev.cli import main

DAY = date(2026, 1, 10)

# release 0.1: habits + notes only
V1 = {
    "habits": {"code": ["2026-01-08", "2026-01-09"]},
    "notes": [{"date": "2026-01-09", "text": "learned argparse"}],
}
# after targets were added: no archived / freezes yet
V2 = {**V1, "targets": {"code": 3}}
# after archive was added: no freezes yet
V3 = {**V2, "archived": []}
# notes written by old releases have no tags key
V_PARTIAL = {"habits": {}, "notes": []}

OLD_FILES = {"v1": V1, "v2": V2, "v3": V3}
CURRENT_KEYS = {"habits", "notes", "targets", "archived", "freezes"}


def write(tmp_path, content):
    path = tmp_path / "data.json"
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.mark.parametrize("name", OLD_FILES)
def test_load_fills_every_missing_key(tmp_path, name):
    data = store.load(write(tmp_path, OLD_FILES[name]))
    assert set(data) == CURRENT_KEYS
    assert data["habits"] == V1["habits"] and data["notes"] == V1["notes"]
    assert data["archived"] == [] and data["freezes"] == {}


def test_load_keeps_values_the_old_file_already_had(tmp_path):
    assert store.load(write(tmp_path, V2))["targets"] == {"code": 3}


@pytest.mark.parametrize("name", OLD_FILES)
@pytest.mark.parametrize(
    "argv",
    [
        ["status"],
        ["status", "--json"],
        ["status", "--all"],
        ["weekly"],
        ["weekly", "--json"],
        ["monthly"],
        ["due"],
        ["due", "--json"],
        ["export"],
        ["export", "-f", "csv"],
        ["notes"],
        ["notes", "-n", "-t", "x"],
        ["notes", "-s", "argparse"],
    ],
)
def test_read_only_commands_work_on_old_files(tmp_path, capsys, name, argv):
    path = write(tmp_path, OLD_FILES[name])
    before = path.read_text(encoding="utf-8")
    assert main(["--data", str(path), *argv], today=DAY) == 0
    capsys.readouterr()
    assert path.read_text(encoding="utf-8") == before  # reading never rewrites the file


@pytest.mark.parametrize("name", OLD_FILES)
def test_write_commands_upgrade_the_file_without_losing_data(tmp_path, name):
    path = write(tmp_path, OLD_FILES[name])
    d = ["--data", str(path)]
    assert main([*d, "check", "code"], today=DAY) == 0
    assert main([*d, "freeze", "code", "--date", "2026-01-07"], today=DAY) == 0
    assert main([*d, "archive", "code"], today=DAY) == 0
    assert main([*d, "unarchive", "code"], today=DAY) == 0
    assert main([*d, "note", "new note", "-t", "x"], today=DAY) == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert set(saved) == CURRENT_KEYS
    assert saved["habits"]["code"] == ["2026-01-08", "2026-01-09", "2026-01-10"]
    assert saved["freezes"] == {"code": ["2026-01-07"]}
    assert [n["text"] for n in saved["notes"]] == ["learned argparse", "new note"]
    assert saved["notes"][1]["tags"] == ["x"] and "tags" not in saved["notes"][0]


def test_old_streaks_are_computed_the_same_as_before(tmp_path, capsys):
    path = write(tmp_path, V1)  # checked in on 01-08 and 01-09, not yet on 01-10
    main(["--data", str(path), "status"], today=DAY)
    assert "code: current 2 / best 2 / total 2\n" in capsys.readouterr().out


def test_rename_and_remove_work_on_a_v1_file(tmp_path):
    path = write(tmp_path, V1)
    d = ["--data", str(path)]
    assert main([*d, "rename", "code", "dev"], today=DAY) == 0
    assert main([*d, "target", "dev", "2"], today=DAY) == 0
    assert main([*d, "remove", "dev"], today=DAY) == 0
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["habits"] == {} and saved["targets"] == {} and saved["freezes"] == {}
