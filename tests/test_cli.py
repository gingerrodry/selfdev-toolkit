import json
from datetime import date

from selfdev.cli import main

DAY = date(2026, 1, 10)


def run(tmp_path, *argv, today=DAY):
    return main(["--data", str(tmp_path / "d.json"), *argv], today=today)


def test_check_then_status(tmp_path, capsys):
    run(tmp_path, "check", "coding")
    run(tmp_path, "check", "coding", today=date(2026, 1, 11))
    capsys.readouterr()
    run(tmp_path, "status", today=date(2026, 1, 11))
    assert "coding: current 2 / best 2 / total 2" in capsys.readouterr().out


def test_duplicate_check_in(tmp_path, capsys):
    run(tmp_path, "check", "coding")
    run(tmp_path, "check", "coding")
    assert "already checked in" in capsys.readouterr().out


def test_notes(tmp_path, capsys):
    run(tmp_path, "note", "learned argparse subcommands")
    capsys.readouterr()
    run(tmp_path, "notes")
    assert "2026-01-10  learned argparse subcommands" in capsys.readouterr().out


def test_weekly_report(tmp_path, capsys):
    run(tmp_path, "check", "coding", today=date(2026, 1, 9))
    run(tmp_path, "check", "coding")
    run(tmp_path, "note", "weekly test")
    capsys.readouterr()
    run(tmp_path, "weekly")
    out = capsys.readouterr().out
    assert "coding: ##..... 2/7" in out
    assert "Notes this week: 1" in out


def test_target_shown_in_weekly(tmp_path, capsys):
    run(tmp_path, "check", "coding")
    run(tmp_path, "target", "coding", "1")
    capsys.readouterr()
    run(tmp_path, "weekly")
    assert "(goal 1: met)" in capsys.readouterr().out
    run(tmp_path, "target", "coding", "3")
    capsys.readouterr()
    run(tmp_path, "weekly")
    assert "(goal 3: not yet)" in capsys.readouterr().out


def test_target_rejects_out_of_range(tmp_path, capsys):
    run(tmp_path, "check", "coding")
    capsys.readouterr()
    assert run(tmp_path, "target", "coding", "9") == 2
    assert "between 1 and 7" in capsys.readouterr().err


def test_rename_and_remove_via_cli(tmp_path, capsys):
    run(tmp_path, "check", "old")
    assert run(tmp_path, "rename", "old", "new") == 0
    assert run(tmp_path, "rename", "old", "x") == 2
    capsys.readouterr()
    run(tmp_path, "status")
    assert "new: current 1" in capsys.readouterr().out
    assert run(tmp_path, "remove", "new") == 0
    assert run(tmp_path, "remove", "new") == 2


def test_status_json(tmp_path, capsys):
    import json

    run(tmp_path, "check", "日本語")
    capsys.readouterr()
    run(tmp_path, "status", "--json")
    assert json.loads(capsys.readouterr().out) == {
        "日本語": {"current": 1, "best": 1, "total": 1, "frozen_days": []}
    }


def test_weekly_json_includes_goal(tmp_path, capsys):
    import json

    run(tmp_path, "check", "code")
    run(tmp_path, "target", "code", "3")
    capsys.readouterr()
    run(tmp_path, "weekly", "--json")
    assert json.loads(capsys.readouterr().out) == {"code": {"count": 1, "goal": 3}}


def test_monthly_report(tmp_path, capsys):
    run(tmp_path, "check", "code", today=date(2026, 1, 3))
    run(tmp_path, "check", "code", today=date(2026, 1, 4))
    capsys.readouterr()
    run(tmp_path, "monthly")
    out = capsys.readouterr().out
    assert "Report for 2026-01 (31 days)" in out
    assert "code: 2/31 (6%)" in out
    run(tmp_path, "monthly", "--month", "2025-12")
    assert "code: 0/31 (0%)" in capsys.readouterr().out


def test_monthly_rejects_bad_month(tmp_path, capsys):
    assert run(tmp_path, "monthly", "--month", "nope") == 2
    assert run(tmp_path, "monthly", "--month", "2026-13") == 2
    assert "2026-11" in capsys.readouterr().err


def test_notes_search(tmp_path, capsys):
    run(tmp_path, "note", "learned argparse")
    run(tmp_path, "note", "pytest fixtures")
    capsys.readouterr()
    run(tmp_path, "notes", "--search", "PYTEST")
    out = capsys.readouterr().out
    assert "pytest fixtures" in out and "argparse" not in out
    run(tmp_path, "notes", "-s", "nothing")
    assert "No matching notes." in capsys.readouterr().out


def test_note_tags_and_filter(tmp_path, capsys):
    run(tmp_path, "note", "learned argparse", "-t", "Python", "--tag", "#cli", "-t", "python")
    run(tmp_path, "note", "old untagged note")
    capsys.readouterr()
    run(tmp_path, "notes")
    out = capsys.readouterr().out
    assert "learned argparse #python #cli" in out
    assert "old untagged note\n" in out
    run(tmp_path, "notes", "--tag", "CLI")
    out = capsys.readouterr().out
    assert "learned argparse" in out and "untagged" not in out
    run(tmp_path, "notes", "-t", "missing")
    assert "No matching notes." in capsys.readouterr().out


def test_archive_flow(tmp_path, capsys):
    run(tmp_path, "check", "old")
    run(tmp_path, "check", "keep")
    assert run(tmp_path, "archive", "old") == 0
    assert run(tmp_path, "archive", "ghost") == 2
    capsys.readouterr()
    run(tmp_path, "status")
    out = capsys.readouterr().out
    assert "keep:" in out and "old:" not in out
    run(tmp_path, "status", "--all")
    assert "old: current 1 / best 1 / total 1 [archived]" in capsys.readouterr().out
    # archived habits cannot be checked in until restored
    assert run(tmp_path, "check", "old", today=date(2026, 1, 11)) == 2
    assert "unarchive" in capsys.readouterr().err
    assert run(tmp_path, "unarchive", "old") == 0
    assert run(tmp_path, "unarchive", "old") == 2
    assert run(tmp_path, "check", "old", today=date(2026, 1, 11)) == 0


def test_archived_habit_hidden_from_export_and_json(tmp_path, capsys):
    import json

    run(tmp_path, "check", "old")
    run(tmp_path, "archive", "old")
    capsys.readouterr()
    run(tmp_path, "export")
    assert "old" not in capsys.readouterr().out
    run(tmp_path, "status", "--json")
    assert json.loads(capsys.readouterr().out) == {}
    run(tmp_path, "status", "--json", "--all")
    assert "old" in json.loads(capsys.readouterr().out)


def test_uncheck_today_and_specific_date(tmp_path, capsys):
    run(tmp_path, "check", "code", today=date(2026, 1, 9))
    run(tmp_path, "check", "code")
    capsys.readouterr()
    assert run(tmp_path, "uncheck", "code") == 0
    assert "Removed check-in for 'code' on 2026-01-10." in capsys.readouterr().out
    assert run(tmp_path, "uncheck", "code") == 2  # today is already undone
    assert "no check-in on 2026-01-10" in capsys.readouterr().err
    assert run(tmp_path, "uncheck", "code", "--date", "2026-01-09") == 0
    run(tmp_path, "status")
    assert "code: current 0 / best 0 / total 0" in capsys.readouterr().out


def test_uncheck_rejects_bad_date_and_unknown_habit(tmp_path, capsys):
    assert run(tmp_path, "uncheck", "ghost") == 2
    assert run(tmp_path, "uncheck", "ghost", "--date", "yesterday") == 2
    assert "--date must look like" in capsys.readouterr().err


def test_notes_numbers_refer_to_full_list_even_when_filtered(tmp_path, capsys):
    run(tmp_path, "note", "alpha one")
    run(tmp_path, "note", "beta two")
    run(tmp_path, "note", "alpha three")
    capsys.readouterr()
    run(tmp_path, "notes", "-n", "-s", "alpha")
    out = capsys.readouterr().out
    assert "  1. 2026-01-10  alpha one" in out
    assert "  3. 2026-01-10  alpha three" in out and "beta" not in out


def test_note_edit_and_rm_via_cli(tmp_path, capsys):
    run(tmp_path, "note", "keep me", "-t", "x")
    run(tmp_path, "note", "typo nte")
    capsys.readouterr()
    assert run(tmp_path, "note-edit", "2", "typo note") == 0
    assert run(tmp_path, "note-rm", "1") == 0
    capsys.readouterr()
    run(tmp_path, "notes", "-n")
    out = capsys.readouterr().out
    assert "  1. 2026-01-10  typo note" in out and "keep me" not in out


def test_note_edit_and_rm_errors(tmp_path, capsys):
    run(tmp_path, "note", "only")
    capsys.readouterr()
    assert run(tmp_path, "note-edit", "5", "x") == 2
    assert run(tmp_path, "note-rm", "0") == 2
    assert "no note number" in capsys.readouterr().err
    assert run(tmp_path, "note-edit", "1", "  ") == 2
    assert "must not be empty" in capsys.readouterr().err
    run(tmp_path, "notes")
    assert "only" in capsys.readouterr().out  # unchanged


def test_check_backfills_a_past_day(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    main(["--data", d, "check", "run", "--date", "2026-11-20"], today=date(2026, 11, 22))
    assert "for 2026-11-20" in capsys.readouterr().out
    again = main(["--data", d, "check", "run", "--date", "2026-11-20"], today=date(2026, 11, 22))
    assert again == 0
    assert "already checked in on 2026-11-20" in capsys.readouterr().out
    main(["--data", d, "check", "run", "--date", "2026-11-21"], today=date(2026, 11, 22))
    main(["--data", d, "check", "run"], today=date(2026, 11, 22))
    out = capsys.readouterr().out
    assert "Streak: 3 day(s)" in out  # the backfilled days join today's streak


def test_check_rejects_future_and_malformed_dates(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    today = date(2026, 11, 22)
    assert main(["--data", d, "check", "run", "--date", "2026-11-23"], today=today) == 2
    assert "future" in capsys.readouterr().err
    assert main(["--data", d, "check", "run", "--date", "nope"], today=today) == 2
    assert "--date must look like" in capsys.readouterr().err
    assert not (tmp_path / "d.json").exists()


def test_history_strip_shows_checked_frozen_and_missed(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    today = date(2026, 11, 22)
    main(["--data", d, "check", "run", "--date", "2026-11-20"], today=today)
    main(["--data", d, "check", "run"], today=today)
    main(["--data", d, "freeze", "run", "--date", "2026-11-21"], today=today)
    capsys.readouterr()
    assert main(["--data", d, "history", "run", "-n", "5"], today=today) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "run: ..#*#"
    assert out[1] == "2 checked, 1 frozen in 5 day(s)"


def test_history_errors(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    assert main(["--data", d, "history", "nope"], today=DAY) == 2
    assert "no such habit" in capsys.readouterr().err
    main(["--data", d, "check", "run"], today=DAY)
    assert main(["--data", d, "history", "run", "-n", "0"], today=DAY) == 2
    assert "--days" in capsys.readouterr().err


def test_notes_since_until(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    for day, text in [(5, "old"), (10, "mid"), (15, "new")]:
        main(["--data", d, "note", text], today=date(2026, 1, day))
    capsys.readouterr()

    def listed(*opts: str) -> list[str]:
        main(["--data", d, "notes", *opts], today=date(2026, 1, 20))
        lines = capsys.readouterr().out.splitlines()
        return [ln.split("  ")[1] for ln in lines if ln != "No matching notes."]

    assert listed("--since", "2026-01-10") == ["mid", "new"]
    assert listed("--until", "2026-01-10") == ["old", "mid"]
    assert listed("--since", "2026-01-10", "--until", "2026-01-10") == ["mid"]
    assert listed("--since", "2026-02-01") == []  # prints "No matching notes."
    assert main(["--data", d, "notes", "--since", "x"], today=DAY) == 2
    assert "must look like" in capsys.readouterr().err


def test_status_sort_orders_by_figure_then_name(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    today = date(2026, 11, 22)
    for day in ("2026-11-20", "2026-11-21", "2026-11-22"):
        main(["--data", d, "check", "beta", "--date", day], today=today)
    for day in ("2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-22"):
        main(["--data", d, "check", "alpha", "--date", day], today=today)
    main(["--data", d, "check", "gamma", "--date", "2026-11-22"], today=today)
    capsys.readouterr()

    def order(sort: str) -> list[str]:
        main(["--data", d, "status", "--sort", sort], today=today)
        return [ln.split(":")[0] for ln in capsys.readouterr().out.splitlines()]

    assert order("name") == ["alpha", "beta", "gamma"]
    assert order("current") == ["beta", "alpha", "gamma"]  # 3, then 1/1 tie by name
    assert order("best") == ["alpha", "beta", "gamma"]  # 4, 3, 1
    assert order("total") == ["alpha", "beta", "gamma"]  # 5, 3, 1
    main(["--data", d, "status", "--json", "--sort", "current"], today=today)
    assert list(json.loads(capsys.readouterr().out)) == ["beta", "alpha", "gamma"]


def test_notes_json_keeps_original_numbers_and_tags(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    main(["--data", d, "note", "first"], today=date(2026, 1, 5))
    main(["--data", d, "note", "second ünï", "-t", "Python"], today=date(2026, 1, 6))
    capsys.readouterr()
    assert main(["--data", d, "notes", "--json", "-s", "second"], today=DAY) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == [{"number": 2, "date": "2026-01-06", "text": "second ünï", "tags": ["python"]}]
    # no match: still valid JSON, and no human-readable message mixed in
    main(["--data", d, "notes", "--json", "-s", "zzz"], today=DAY)
    assert json.loads(capsys.readouterr().out) == []
    main(["--data", d, "notes", "--json"], today=DAY)
    assert [n["tags"] for n in json.loads(capsys.readouterr().out)] == [[], ["python"]]


def test_monthly_json(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    today = date(2026, 2, 20)
    for day in ("2026-02-01", "2026-02-02", "2026-02-03", "2026-02-04", "2026-01-31"):
        main(["--data", d, "check", "run", "--date", day], today=today)
    main(["--data", d, "note", "feb"], today=date(2026, 2, 10))
    main(["--data", d, "note", "jan"], today=date(2026, 1, 10))
    capsys.readouterr()
    assert main(["--data", d, "monthly", "--json", "--month", "2026-02"], today=today) == 0
    assert json.loads(capsys.readouterr().out) == {
        "month": "2026-02",
        "days": 28,
        "habits": {"run": {"count": 4, "percent": 14}},
        "notes": 1,
    }
    assert main(["--data", d, "monthly", "--json", "--month", "2026-13"], today=today) == 2
    assert "--month must look like" in capsys.readouterr().err
    # default month is the current one
    main(["--data", d, "monthly", "--json"], today=today)
    assert json.loads(capsys.readouterr().out)["month"] == "2026-02"


def test_export_to_unwritable_path_is_a_clean_error(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    main(["--data", d, "check", "run"], today=DAY)
    capsys.readouterr()
    bad = tmp_path / "missing-dir" / "out.md"
    assert main(["--data", d, "export", "-o", str(bad)], today=DAY) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: cannot write") and "missing-dir" in err
    assert not bad.exists()
    # the data file is untouched by a failed export
    assert main(["--data", d, "status"], today=DAY) == 0
    assert "run: current 1" in capsys.readouterr().out


def test_check_warns_about_a_likely_typo_but_still_records(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    main(["--data", d, "check", "meditation"], today=DAY)
    capsys.readouterr()
    assert main(["--data", d, "check", "meditaton"], today=DAY) == 0  # typo
    cap = capsys.readouterr()
    assert "Checked in 'meditaton'" in cap.out
    assert "did you mean 'meditation'?" in cap.err
    assert "selfdev remove 'meditaton'" in cap.err
    # an existing habit, or a clearly different new one, gets no hint
    main(["--data", d, "check", "meditation", "--date", "2026-01-09"], today=DAY)
    main(["--data", d, "check", "swimming"], today=DAY)
    assert capsys.readouterr().err == ""
    # and the hint only appears once: the typo is a real habit now
    main(["--data", d, "check", "meditaton", "--date", "2026-01-09"], today=DAY)
    assert capsys.readouterr().err == ""


def test_remove_reports_lost_checkins_and_restore_undoes_it(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    for day in ("2026-01-08", "2026-01-09", "2026-01-10"):
        main(["--data", d, "check", "run", "--date", day], today=DAY)
    main(["--data", d, "check", "swim"], today=DAY)
    capsys.readouterr()
    assert main(["--data", d, "remove", "run"], today=DAY) == 0
    out = capsys.readouterr().out
    assert "Removed 'run' and its 3 check-in(s)." in out
    assert "selfdev restore" in out
    # the advertised undo really brings the habit back
    assert main(["--data", d, "restore"], today=DAY) == 0
    capsys.readouterr()
    main(["--data", d, "status"], today=DAY)
    assert "run: current 3" in capsys.readouterr().out


def test_target_for_unknown_habit_is_an_error_and_saves_nothing(tmp_path, capsys):
    assert run(tmp_path, "target", "ghost", "3") == 2
    err = capsys.readouterr().err
    assert "no such habit 'ghost'" in err and "selfdev check ghost" in err
    assert not (tmp_path / "d.json").exists()


def test_note_rejects_blank_text_and_reports_its_number(tmp_path, capsys):
    assert run(tmp_path, "note", "   ") == 2
    assert "must not be empty" in capsys.readouterr().err
    assert not (tmp_path / "d.json").exists()
    run(tmp_path, "note", "first")
    assert "Note saved (number 1)." in capsys.readouterr().out
    run(tmp_path, "note", "second")
    assert "Note saved (number 2)." in capsys.readouterr().out


def test_blank_habit_names_are_rejected(tmp_path, capsys):
    assert run(tmp_path, "check", "") == 2
    assert run(tmp_path, "check", "   ") == 2
    assert "must not be empty" in capsys.readouterr().err
    assert not (tmp_path / "d.json").exists()
    run(tmp_path, "check", "run")
    capsys.readouterr()
    assert run(tmp_path, "rename", "run", "  ") == 2
    assert "must not be empty" in capsys.readouterr().err
    run(tmp_path, "status")
    assert capsys.readouterr().out.startswith("run: current 1")  # rename changed nothing
