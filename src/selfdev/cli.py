"""Command-line interface for selfdev."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import __version__, completion, csvio, habits, store
from .export import to_markdown


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="selfdev", description="Habit streaks and learning log")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--data", type=Path, help="data file (default: ~/.selfdev/data.json)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check in a habit (default: today)")
    c.add_argument("habit")
    c.add_argument("--date", help="backfill a past day, YYYY-MM-DD (default: today)")
    u = sub.add_parser("uncheck", help="undo a check-in (default: today)")
    u.add_argument("habit")
    u.add_argument("--date", help="day to undo, YYYY-MM-DD (default: today)")

    fz = sub.add_parser("freeze", help="freeze a missed day so it does not break the streak")
    fz.add_argument("habit")
    fz.add_argument("--date", help="day to freeze, YYYY-MM-DD (default: today)")

    du = sub.add_parser("due", help="list habits not yet checked in today")
    du.add_argument("--json", action="store_true", help="machine-readable output")

    uf = sub.add_parser("unfreeze", help="undo a freeze (default: today)")
    uf.add_argument("habit")
    uf.add_argument("--date", help="frozen day to undo, YYYY-MM-DD (default: today)")

    st = sub.add_parser("status", help="show streaks for all habits")
    st.add_argument("--json", action="store_true", help="machine-readable output")
    st.add_argument("--all", action="store_true", help="include archived habits")
    st.add_argument(
        "--sort",
        choices=["name", "current", "best", "total"],
        default="name",
        help="order habits by name (default) or by largest current/best/total first",
    )
    ar = sub.add_parser("archive", help="hide a habit from reports (history is kept)")
    ar.add_argument("habit")
    ua = sub.add_parser("unarchive", help="bring an archived habit back")
    ua.add_argument("habit")
    t = sub.add_parser("target", help="set a weekly goal for a habit (1-7)")
    t.add_argument("habit")
    t.add_argument("per_week", type=int)
    r = sub.add_parser("remove", help="delete a habit and its history")
    r.add_argument("habit")
    m = sub.add_parser("rename", help="rename a habit, keeping its history")
    m.add_argument("old")
    m.add_argument("new")
    mo = sub.add_parser("monthly", help="show check-ins for a calendar month")
    mo.add_argument("--month", help="YYYY-MM (default: current month)")
    mo.add_argument("--json", action="store_true", help="machine-readable output")
    wk = sub.add_parser("weekly", help="show check-ins for the last 7 days")
    wk.add_argument("--json", action="store_true", help="machine-readable output")

    hi = sub.add_parser("history", help="show a day-by-day strip for one habit")
    hi.add_argument("habit")
    hi.add_argument("-n", "--days", type=int, default=30, help="number of days (default: 30)")

    n = sub.add_parser("note", help="add a learning note")
    n.add_argument("text")
    n.add_argument("-t", "--tag", action="append", default=[], help="tag (repeatable)")

    ns = sub.add_parser("notes", help="list learning notes")
    ns.add_argument("-s", "--search", help="only notes containing this text (case-insensitive)")
    ns.add_argument("-t", "--tag", help="only notes with this tag")
    ns.add_argument("--since", help="only notes on or after this day, YYYY-MM-DD")
    ns.add_argument("--until", help="only notes on or before this day, YYYY-MM-DD")
    ns.add_argument("--json", action="store_true", help="machine-readable output")
    ns.add_argument("-n", "--numbers", action="store_true", help="show note numbers")
    ne = sub.add_parser("note-edit", help="change the text of a note (see notes -n)")
    ne.add_argument("number", type=int)
    ne.add_argument("text")
    nr = sub.add_parser("note-rm", help="delete a note (see notes -n)")
    nr.add_argument("number", type=int)

    e = sub.add_parser("export", help="export habits and notes as Markdown")
    e.add_argument("-o", "--output", type=Path, help="write to file instead of stdout")
    e.add_argument(
        "-f", "--format", choices=["md", "csv"], default="md", help="md report or csv check-ins"
    )
    sub.add_parser("restore", help="bring back the .bak copy of the data file")
    cp = sub.add_parser("completion", help="print a shell completion script")
    cp.add_argument("shell", choices=["bash", "zsh", "fish"])
    sub.add_parser("_habits", help=argparse.SUPPRESS)  # used by the completion scripts
    im = sub.add_parser("import", help="import check-ins from a CSV (habit,date)")
    im.add_argument("file", type=Path)
    im.add_argument(
        "--dry-run", action="store_true", help="show what would be imported without saving"
    )
    return p


def _sorted_habits(
    data: store.Data, shown: dict[str, list[str]], today: date, key: str
) -> list[tuple[str, list[str]]]:
    """Habits by name, or by the chosen figure (largest first, ties by name)."""
    items = sorted(shown.items())
    if key == "name":
        return items

    def figure(item: tuple[str, list[str]]) -> int:
        name, days = item
        frozen = habits.frozen_days(data, name)
        if key == "current":
            return habits.current_streak(days, today, frozen)
        if key == "best":
            return habits.longest_streak(days, frozen)
        return len(days)

    return sorted(items, key=lambda item: -figure(item))  # stable: ties stay by name


def main(argv: list[str] | None = None, today: date | None = None) -> int:
    """Run one command and return its exit code (0 ok, 2 error)."""
    try:
        return _run(argv, today)
    except store.SaveError as err:
        print(f"error: {err}", file=sys.stderr)
        print("Nothing was saved; your existing data is unchanged.", file=sys.stderr)
        return 2


def _run(argv: list[str] | None, today: date | None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    path = args.data or store.default_path()
    today = today or date.today()

    if args.cmd == "completion":
        print(completion.generate(parser, args.shell), end="")
        return 0
    if args.cmd == "restore":  # must work even when the data file itself is corrupt
        try:
            bak = store.restore(path)
        except store.DataFileError as err:
            print(f"error: {err}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 2
        except OSError as err:
            print(f"error: could not restore: {err.strerror}", file=sys.stderr)
            return 2
        print(f"Restored {path} from {bak}.")
        print("The version it replaced is now the backup; run restore again to undo.")
        return 0
    try:
        data = store.load(path)
    except store.DataFileError as err:
        print(f"error: {err}", file=sys.stderr)
        print("The file was left untouched. Fix it by hand or move it aside.", file=sys.stderr)
        return 2

    if args.cmd == "_habits":
        for name in sorted(data["habits"]):
            print(name)
    elif args.cmd == "check":
        if not args.habit.strip():
            print("error: habit name must not be empty", file=sys.stderr)
            return 2
        if args.habit in data["archived"]:
            print(
                f"error: '{args.habit}' is archived. Run: selfdev unarchive {args.habit}",
                file=sys.stderr,
            )
            return 2
        try:
            day = date.fromisoformat(args.date) if args.date else today
        except ValueError:
            print("error: --date must look like 2026-11-22", file=sys.stderr)
            return 2
        if day > today:
            print("error: --date cannot be in the future", file=sys.stderr)
            return 2
        when = "today" if day == today else day.isoformat()
        lookalike = habits.similar_habit(data, args.habit)
        already = "today" if day == today else f"on {when}"
        if habits.check_in(data, args.habit, day):
            store.save(path, data)
            streak = habits.current_streak(
                data["habits"][args.habit], today, habits.frozen_days(data, args.habit)
            )
            print(f"Checked in '{args.habit}' for {when}. Streak: {streak} day(s)")
            if lookalike:
                print(
                    f"note: '{args.habit}' is a new habit; did you mean '{lookalike}'? "
                    f"Undo with: selfdev remove '{args.habit}'",
                    file=sys.stderr,
                )
        else:
            print(f"'{args.habit}' is already checked in {already}.")
    elif args.cmd == "due":
        due = habits.due_today(data, today)
        if args.json:
            payload = [{"habit": n, "streak": s} for n, s in due]
            print(json.dumps(payload, ensure_ascii=False))
        elif not due:
            if data["habits"]:
                print("All done for today.")
            else:
                print("No habits yet. Try: selfdev check coding")
        else:
            for name, streak in due:
                risk = f"  (streak {streak} at risk)" if streak else ""
                print(f"{name}{risk}")
    elif args.cmd == "freeze":
        try:
            day = date.fromisoformat(args.date) if args.date else today
        except ValueError:
            print("error: --date must look like 2026-11-22", file=sys.stderr)
            return 2
        try:
            habits.freeze(data, args.habit, day, today)
        except KeyError:
            print(f"error: no such habit '{args.habit}'", file=sys.stderr)
            return 2
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Froze '{args.habit}' on {day.isoformat()}. Streak is protected for that day.")
    elif args.cmd == "unfreeze":
        try:
            day = date.fromisoformat(args.date) if args.date else today
        except ValueError:
            print("error: --date must look like 2026-11-22", file=sys.stderr)
            return 2
        if not habits.unfreeze(data, args.habit, day):
            print(f"error: '{args.habit}' is not frozen on {day.isoformat()}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Unfroze '{args.habit}' on {day.isoformat()}.")
    elif args.cmd == "uncheck":
        try:
            day = date.fromisoformat(args.date) if args.date else today
        except ValueError:
            print("error: --date must look like 2026-11-22", file=sys.stderr)
            return 2
        if not habits.uncheck(data, args.habit, day):
            print(f"error: '{args.habit}' has no check-in on {day.isoformat()}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Removed check-in for '{args.habit}' on {day.isoformat()}.")
    elif args.cmd == "archive":
        try:
            changed = habits.archive_habit(data, args.habit)
        except KeyError:
            print(f"error: no such habit '{args.habit}'", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Archived '{args.habit}'." if changed else f"'{args.habit}' is already archived.")
    elif args.cmd == "unarchive":
        if not habits.unarchive_habit(data, args.habit):
            print(f"error: '{args.habit}' is not archived", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Unarchived '{args.habit}'.")
    elif args.cmd == "status" and args.json:
        shown = data["habits"] if args.all else habits.active_habits(data)
        out = {
            name: {
                "current": habits.current_streak(days, today, habits.frozen_days(data, name)),
                "best": habits.longest_streak(days, habits.frozen_days(data, name)),
                "total": len(days),
                "frozen_days": habits.frozen_days(data, name),
            }
            for name, days in _sorted_habits(data, shown, today, args.sort)
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.cmd == "status":
        shown = data["habits"] if args.all else habits.active_habits(data)
        if not shown:
            print("No habits yet. Try: selfdev check coding")
        for name, days in _sorted_habits(data, shown, today, args.sort):
            frozen = habits.frozen_days(data, name)
            cur = habits.current_streak(days, today, frozen)
            best = habits.longest_streak(days, frozen)
            mark = " [archived]" if name in data["archived"] else ""
            icy = f" / frozen {len(frozen)}" if frozen else ""
            print(f"{name}: current {cur} / best {best} / total {len(days)}{icy}{mark}")
    elif args.cmd == "target":
        if args.habit not in data["habits"]:
            print(
                f"error: no such habit '{args.habit}'. Create it first: selfdev check {args.habit}",
                file=sys.stderr,
            )
            return 2
        try:
            habits.set_target(data, args.habit, args.per_week)
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Target for '{args.habit}': {args.per_week}/week")
    elif args.cmd == "remove":
        lost = len(data["habits"].get(args.habit, []))
        if not habits.remove_habit(data, args.habit):
            print(f"error: no such habit '{args.habit}'", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Removed '{args.habit}' and its {lost} check-in(s). Undo with: selfdev restore")
    elif args.cmd == "rename":
        try:
            habits.rename_habit(data, args.old, args.new)
        except KeyError:
            print(f"error: no such habit '{args.old}'", file=sys.stderr)
            return 2
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Renamed '{args.old}' -> '{args.new}'.")
    elif args.cmd == "monthly":
        try:
            year, month = (
                map(int, args.month.split("-")) if args.month else (today.year, today.month)
            )
            total = habits.days_in_month(year, month)
        except (ValueError, TypeError):
            print("error: --month must look like 2026-11", file=sys.stderr)
            return 2
        summary = habits.monthly_summary(data, year, month)
        if args.json:
            month_notes = sum(
                1 for n in data["notes"] if n["date"].startswith(f"{year:04d}-{month:02d}-")
            )
            report = {
                "month": f"{year:04d}-{month:02d}",
                "days": total,
                "habits": {
                    name: {"count": count, "percent": round(100 * count / total)}
                    for name, count in sorted(summary.items())
                },
                "notes": month_notes,
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        print(f"Report for {year:04d}-{month:02d} ({total} days)")
        if not summary:
            print("No habits yet. Try: selfdev check coding")
        for name, count in sorted(summary.items()):
            pct = round(100 * count / total)
            print(f"{name}: {count}/{total} ({pct}%)")
        notes = [n for n in data["notes"] if n["date"].startswith(f"{year:04d}-{month:02d}-")]
        print(f"Notes: {len(notes)}")
    elif args.cmd == "history":
        if args.habit not in data["habits"]:
            print(f"error: no such habit '{args.habit}'", file=sys.stderr)
            return 2
        if not 1 <= args.days <= 366:
            print("error: --days must be between 1 and 366", file=sys.stderr)
            return 2
        strip = habits.history_strip(data, args.habit, today, args.days)
        print(f"{args.habit}: {strip}")
        print(f"{strip.count('#')} checked, {strip.count('*')} frozen in {args.days} day(s)")
    elif args.cmd == "weekly" and args.json:
        summary = habits.weekly_summary(data, today)
        out = {
            name: {"count": count, "goal": data["targets"].get(name)}
            for name, count in sorted(summary.items())
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif args.cmd == "weekly":
        summary = habits.weekly_summary(data, today)
        if not summary:
            print("No habits yet. Try: selfdev check coding")
        for name, count in sorted(summary.items()):
            goal = data["targets"].get(name)
            suffix = ""
            if goal:
                suffix = f" (goal {goal}: {'met' if count >= goal else 'not yet'})"
            print(f"{name}: {'#' * count}{'.' * (7 - count)} {count}/7{suffix}")
        notes = [n for n in data["notes"] if (today - date.fromisoformat(n["date"])).days < 7]
        print(f"Notes this week: {len(notes)}")
    elif args.cmd == "note":
        if not args.text.strip():
            print("error: note text must not be empty", file=sys.stderr)
            return 2
        note = {"date": today.isoformat(), "text": args.text}
        tags = habits.normalize_tags(args.tag)
        if tags:
            note["tags"] = tags
        data["notes"].append(note)
        store.save(path, data)
        print(f"Note saved (number {len(data['notes'])}).")
    elif args.cmd == "export":
        text = csvio.to_csv(data) if args.format == "csv" else to_markdown(data, today)
        if args.output:
            try:
                args.output.write_text(text, encoding="utf-8")
            except OSError as err:
                print(f"error: cannot write {args.output}: {err.strerror}", file=sys.stderr)
                return 2
            print(f"Exported to {args.output}")
        else:
            print(text, end="")
    elif args.cmd == "import":
        try:
            text = args.file.read_text(encoding="utf-8-sig")
            rows = csvio.parse_csv(text, today=today)
        except OSError as err:
            print(f"error: cannot read {args.file}: {err.strerror}", file=sys.stderr)
            return 2
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        added = csvio.import_rows(data, rows)
        skipped = len(rows) - added
        if args.dry_run:
            print(f"Dry run: would import {added} new check-in(s), skip {skipped} existing.")
            return 0
        store.save(path, data)
        print(f"Imported {added} new check-in(s), skipped {skipped} existing.")
    elif args.cmd == "notes":
        shown = habits.search_notes(data, args.search) if args.search else data["notes"]
        if args.tag:
            shown = habits.filter_by_tag(shown, args.tag)
        try:
            since = date.fromisoformat(args.since) if args.since else None
            until = date.fromisoformat(args.until) if args.until else None
        except ValueError:
            print("error: --since/--until must look like 2026-11-22", file=sys.stderr)
            return 2
        if since or until:
            shown = habits.filter_by_dates(shown, since, until)
        numbers = {id(n): i for i, n in enumerate(data["notes"], start=1)}
        if args.json:
            payload = [
                {
                    "number": numbers[id(n)],
                    "date": n["date"],
                    "text": n["text"],
                    "tags": n.get("tags", []),
                }
                for n in shown
            ]
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if (args.search or args.tag or since or until) and not shown:
            print("No matching notes.")
        for item in shown:
            suffix = "".join(f" #{t}" for t in item.get("tags", []))
            prefix = f"{numbers[id(item)]:>3}. " if args.numbers else ""
            print(f"{prefix}{item['date']}  {item['text']}{suffix}")
    elif args.cmd == "note-edit":
        try:
            habits.edit_note(data, args.number, args.text)
        except IndexError:
            print(f"error: no note number {args.number} (see: selfdev notes -n)", file=sys.stderr)
            return 2
        except ValueError as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Updated note {args.number}.")
    elif args.cmd == "note-rm":
        try:
            removed = habits.delete_note(data, args.number)
        except IndexError:
            print(f"error: no note number {args.number} (see: selfdev notes -n)", file=sys.stderr)
            return 2
        store.save(path, data)
        print(f"Deleted note {args.number}: {removed['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
