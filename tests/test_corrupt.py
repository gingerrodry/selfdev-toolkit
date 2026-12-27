"""A corrupt data file must produce a clear error and must never be overwritten."""
import json
from datetime import date

import pytest

from selfdev import store
from selfdev.cli import main

DAY = date(2026, 1, 10)

CORRUPT = {
    "truncated json": (b'{"habits": {"code": ["2026-01-0', "not valid JSON"),
    "empty file": (b"", "not valid JSON"),
    "plain text": (b"hello", "not valid JSON"),
    "top-level list": (b"[]", "JSON object at the top level"),
    "top-level string": (b'"x"', "JSON object at the top level"),
    "habits is a list": (b'{"habits": []}', "'habits' must be a JSON dict"),
    "notes is an object": (b'{"notes": {}}', "'notes' must be a JSON list"),
    "freezes is a list": (b'{"freezes": []}', "'freezes' must be a JSON dict"),
    "not utf-8": (b"\xff\xfe\x00bad", "not valid UTF-8"),
}


@pytest.mark.parametrize(("raw", "message"), CORRUPT.values(), ids=CORRUPT.keys())
def test_load_raises_a_readable_error(tmp_path, raw, message):
    path = tmp_path / "data.json"
    path.write_bytes(raw)
    with pytest.raises(store.DataFileError, match=message) as info:
        store.load(path)
    assert str(path) in str(info.value)  # tells the user which file


def test_json_error_reports_the_position(tmp_path):
    path = tmp_path / "data.json"
    path.write_text('{\n  "habits": {,\n}', encoding="utf-8")
    with pytest.raises(store.DataFileError, match=r"line 2, column"):
        store.load(path)


def test_unreadable_path_is_reported_not_crashed(tmp_path):
    with pytest.raises(store.DataFileError, match="cannot read"):
        store.load(tmp_path)  # a directory where a file is expected


@pytest.mark.parametrize(("raw", "message"), CORRUPT.values(), ids=CORRUPT.keys())
@pytest.mark.parametrize(
    "argv",
    [
        ["status"],
        ["due"],
        ["export"],
        ["notes"],
        ["weekly"],
        # write commands are the dangerous ones: they must not clobber the file
        ["check", "code"],
        ["note", "hello"],
        ["target", "code", "3"],
        ["freeze", "code"],
        ["archive", "code"],
        ["rename", "a", "b"],
        ["remove", "a"],
        ["note-rm", "1"],
    ],
)
def test_cli_fails_cleanly_and_leaves_the_file_untouched(tmp_path, capsys, raw, message, argv):
    path = tmp_path / "data.json"
    path.write_bytes(raw)
    assert main(["--data", str(path), *argv], today=DAY) == 2
    err = capsys.readouterr().err
    assert "error:" in err and "left untouched" in err
    assert "Traceback" not in err
    assert path.read_bytes() == raw  # byte-for-byte unchanged
    assert not list(tmp_path.glob("*.tmp"))  # no half-written temp file either


def test_commands_that_do_not_read_data_still_work(tmp_path, capsys):
    path = tmp_path / "data.json"
    path.write_bytes(b"{broken")
    assert main(["--data", str(path), "completion", "bash"], today=DAY) == 0
    assert "complete -F _selfdev selfdev" in capsys.readouterr().out


def test_fixing_the_file_restores_normal_operation(tmp_path, capsys):
    path = tmp_path / "data.json"
    path.write_bytes(b"{broken")
    assert main(["--data", str(path), "check", "code"], today=DAY) == 2
    path.write_text(json.dumps({"habits": {}, "notes": []}), encoding="utf-8")
    assert main(["--data", str(path), "check", "code"], today=DAY) == 0
    capsys.readouterr()
    assert json.loads(path.read_text(encoding="utf-8"))["habits"] == {"code": ["2026-01-10"]}


# valid JSON with a wrong value somewhere inside, as a hand edit might leave it
BAD_VALUES = {
    "days are not a list": (b'{"habits": {"run": "2026-01-01"}}', "habits['run']"),
    "day is a word": (b'{"habits": {"run": ["yesterday"]}}', "'yesterday'"),
    "day is a number": (b'{"habits": {"run": [20260101]}}', "20260101"),
    "day without dashes": (b'{"habits": {"run": ["20260101"]}}', "'20260101'"),
    "freezes are not a list": (b'{"freezes": {"run": "2026-01-01"}}', "freezes['run']"),
    "target is text": (b'{"targets": {"run": "3"}}', "targets['run']"),
    "archived name is a number": (b'{"archived": [1]}', "'archived'"),
    "note is text": (b'{"notes": ["hi"]}', "note 1"),
    "note has no date": (b'{"notes": [{"text": "x"}]}', "note 1"),
    "note has no text": (b'{"notes": [{"date": "2026-01-01"}]}', "note 1"),
    "tags are text": (b'{"notes": [{"date": "2026-01-01", "text": "x", "tags": "py"}]}', "note 1"),
}


@pytest.mark.parametrize(("raw", "where"), BAD_VALUES.values(), ids=BAD_VALUES.keys())
def test_load_names_the_bad_value(tmp_path, raw, where):
    path = tmp_path / "data.json"
    path.write_bytes(raw)
    with pytest.raises(store.DataFileError) as info:
        store.load(path)
    assert str(path) in str(info.value) and where in str(info.value)


@pytest.mark.parametrize("argv", [["status"], ["weekly"], ["check", "swim"], ["note", "hi"]])
def test_commands_stop_on_a_bad_value_without_touching_the_file(tmp_path, capsys, argv):
    path = tmp_path / "data.json"
    path.write_bytes(b'{"habits": {"run": ["yesterday"]}}')
    assert main(["--data", str(path), *argv], today=DAY) == 2
    cap = capsys.readouterr()
    assert cap.out == "" and "left untouched" in cap.err
    assert path.read_bytes() == b'{"habits": {"run": ["yesterday"]}}'
    assert list(tmp_path.iterdir()) == [path]  # no backup or temp file either


def test_odd_values_that_older_releases_could_write_still_load(tmp_path):
    """Blank names and notes, future dates and goals for unknown habits were accepted."""
    content = {
        "habits": {"": ["2026-01-01"], "  ": [], "run": ["2030-01-01"]},
        "notes": [{"date": "2026-01-01", "text": "   "}],
        "targets": {"ghost": 3},
        "archived": ["gone"],
        "freezes": {"run": []},
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert store.load(path) == content
    assert main(["--data", str(path), "status"], today=DAY) == 0
