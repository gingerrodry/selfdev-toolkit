from datetime import date

import pytest

from selfdev import csvio
from selfdev.cli import main

DAY = date(2026, 1, 10)


def make_data():
    return {
        "habits": {"b": ["2026-01-02", "2026-01-01"], "a": ["2026-01-05"], "old": ["2026-01-03"]},
        "notes": [],
        "targets": {},
        "archived": ["old"],
    }


def test_to_csv_sorted_and_skips_archived():
    assert csvio.to_csv(make_data()) == (
        "habit,date\na,2026-01-05\nb,2026-01-01\nb,2026-01-02\n"
    )


def test_roundtrip_with_commas_and_unicode():
    data = {"habits": {"読書, 30分": ["2026-01-01"]}, "notes": [], "targets": {}, "archived": []}
    rows = csvio.parse_csv(csvio.to_csv(data))
    assert rows == [("読書, 30分", "2026-01-01")]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "header"),
        ("name,when\n", "header"),
        ("habit,date\ncode\n", "line 2"),
        ("habit,date\ncode,2026-13-01\n", "invalid date"),
        ("habit,date\n,2026-01-01\n", "line 2"),
    ],
)
def test_parse_rejects_bad_input(text, message):
    with pytest.raises(ValueError, match=message):
        csvio.parse_csv(text)


def test_import_rows_skips_duplicates():
    data = {"habits": {}, "notes": [], "targets": {}, "archived": []}
    rows = [("a", "2026-01-01"), ("a", "2026-01-01"), ("a", "2026-01-02")]
    assert csvio.import_rows(data, rows) == 2
    assert data["habits"]["a"] == ["2026-01-01", "2026-01-02"]


def test_cli_export_import_roundtrip(tmp_path, capsys):
    src, dst, out = tmp_path / "s.json", tmp_path / "d.json", tmp_path / "x.csv"
    main(["--data", str(src), "check", "code"], today=DAY)
    main(["--data", str(src), "export", "-f", "csv", "-o", str(out)], today=DAY)
    capsys.readouterr()
    assert main(["--data", str(dst), "import", str(out)], today=DAY) == 0
    assert "Imported 1 new check-in(s), skipped 0 existing." in capsys.readouterr().out
    main(["--data", str(dst), "import", str(out)], today=DAY)
    assert "Imported 0 new check-in(s), skipped 1 existing." in capsys.readouterr().out


def test_cli_import_errors_do_not_modify_data(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("habit,date\ncode,not-a-date\n", encoding="utf-8")
    d = tmp_path / "d.json"
    assert main(["--data", str(d), "import", str(bad)], today=DAY) == 2
    assert "invalid date" in capsys.readouterr().err
    assert not d.exists()
    assert main(["--data", str(d), "import", str(tmp_path / "missing.csv")], today=DAY) == 2


def test_import_dry_run_reports_but_does_not_save(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    src = tmp_path / "in.csv"
    src.write_text("habit,date\nrun,2026-01-01\nrun,2026-01-02\n", encoding="utf-8")
    today = date(2026, 1, 10)
    main(["--data", d, "check", "run", "--date", "2026-01-01"], today=today)
    capsys.readouterr()
    before = (tmp_path / "d.json").read_text(encoding="utf-8")
    assert main(["--data", d, "import", str(src), "--dry-run"], today=today) == 0
    assert "Dry run: would import 1 new check-in(s), skip 1 existing." in capsys.readouterr().out
    assert (tmp_path / "d.json").read_text(encoding="utf-8") == before
    assert not (tmp_path / "d.json.bak").exists()
    # without the flag the same file really imports
    main(["--data", d, "import", str(src)], today=today)
    assert "Imported 1 new check-in(s)" in capsys.readouterr().out
    # a dry run on a fresh data file does not create it
    fresh = tmp_path / "fresh.json"
    main(["--data", str(fresh), "import", str(src), "--dry-run"], today=today)
    assert not fresh.exists()


def test_parse_rejects_future_dates_when_today_is_given():
    text = "habit,date\nrun,2026-01-10\nrun,2026-01-11\n"
    with pytest.raises(ValueError, match="line 3: date '2026-01-11' is in the future"):
        csvio.parse_csv(text, today=DAY)
    # today itself is fine
    assert csvio.parse_csv("habit,date\nrun,2026-01-10\n", today=DAY) == [("run", "2026-01-10")]


@pytest.mark.parametrize("extra", [[], ["--dry-run"]])
def test_cli_import_rejects_future_dates_without_changing_anything(tmp_path, capsys, extra):
    data_file = tmp_path / "d.json"
    src = tmp_path / "in.csv"
    src.write_text("habit,date\nrun,2026-01-09\nrun,2027-05-01\n", encoding="utf-8")
    main(["--data", str(data_file), "check", "swim"], today=DAY)
    before = data_file.read_bytes()
    capsys.readouterr()

    assert main(["--data", str(data_file), "import", str(src), *extra], today=DAY) == 2

    cap = capsys.readouterr()
    assert "line 3: date '2027-05-01' is in the future" in cap.err
    assert cap.out == ""
    assert data_file.read_bytes() == before  # the valid first row is not imported either
    assert not (tmp_path / "d.json.bak").exists()
