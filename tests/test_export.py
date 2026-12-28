from datetime import date

from selfdev.cli import main
from selfdev.export import to_markdown

DAY = date(2026, 1, 10)


def test_empty_report():
    md = to_markdown({"habits": {}, "notes": []}, DAY)
    assert "_No habits yet._" in md and "_No notes yet._" in md


def test_report_contents():
    data = {
        "habits": {"code": ["2026-01-09", "2026-01-10"]},
        "notes": [{"date": "2026-01-10", "text": "hello"}],
    }
    md = to_markdown(data, DAY)
    assert "| code | 2 | 2 | 2 |" in md
    assert "- **2026-01-10** hello" in md


def test_export_to_file(tmp_path, capsys):
    d, out = tmp_path / "d.json", tmp_path / "r.md"
    main(["--data", str(d), "check", "code"], today=DAY)
    main(["--data", str(d), "export", "-o", str(out)], today=DAY)
    assert "| code | 1 | 1 | 1 |" in out.read_text(encoding="utf-8")


def test_table_cells_escape_pipes_and_stay_on_one_line():
    data = {"habits": {"a|b": [], "back\\|slash": [], "two\nlines": []}, "notes": []}
    rows = [line for line in to_markdown(data, DAY).splitlines() if line.startswith("| ")]
    assert rows[1:] == [
        "| a\\|b | 0 | 0 | 0 | 0 |",
        "| back\\\\\\|slash | 0 | 0 | 0 | 0 |",  # the backslash is escaped, then the pipe
        "| two lines | 0 | 0 | 0 | 0 |",
    ]


def test_multi_line_notes_stay_inside_their_list_item():
    data = {
        "habits": {},
        "notes": [
            {"date": "2026-01-09", "text": "line1\n## line2\r\n\r\nline4\n"},
            {"date": "2026-01-10", "text": "next"},
        ],
    }
    assert to_markdown(data, DAY).split("## Notes\n\n", 1)[1] == (
        "- **2026-01-09** line1\n"
        "  ## line2\n"
        "\n"
        "  line4\n"
        "- **2026-01-10** next\n"
    )
