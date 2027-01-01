# selfdev-toolkit

![CI](https://github.com/gingerrodry/selfdev-toolkit/actions/workflows/ci.yml/badge.svg)

Python CLI toolkit for developer self-improvement: track daily habits with streaks and keep a learning log. Zero runtime dependencies, data stored in a single JSON file.

## Install

```bash
pip install -e ".[dev]"
```

## Usage

```bash
selfdev check coding            # check in a habit for today
selfdev check coding --date 2026-11-20   # backfill a forgotten day
selfdev history coding -n 14    # strip of the last 14 days: # checked, * frozen, . missed
selfdev due                     # habits not yet checked in today, with streaks at risk (--json too)
selfdev freeze coding           # protect a missed day (--date YYYY-MM-DD; max 2 per habit per month)
selfdev unfreeze coding         # undo a freeze (gives the monthly slot back)
selfdev restore                 # bring back the .bak copy of the data file (run again to undo)
selfdev uncheck coding          # undo today's check-in (--date YYYY-MM-DD for another day)
selfdev status                  # current / best streak and totals
selfdev status --sort current   # order by current streak (also: best, total)
selfdev status --json          # machine-readable (also: weekly --json)
selfdev note "learned argparse subcommands" -t python -t cli
selfdev notes                   # list learning notes
selfdev notes -s argparse       # search notes (case-insensitive)
selfdev notes -t python         # only notes with a tag
selfdev notes -n                # show note numbers
selfdev notes --json            # machine-readable (number, date, text, tags)
selfdev notes --since 2026-11-01 --until 2026-11-30   # notes in a date range
selfdev note-edit 2 "new text"  # change a note (date and tags are kept)
selfdev note-rm 2               # delete a note (numbers are positions in the full list)
selfdev weekly                  # check-ins over the last 7 days
selfdev monthly --month 2026-11 # per-habit monthly completion rate (add --json)
selfdev target coding 3         # weekly goal; shown in `weekly`
selfdev rename coding dev      # rename a habit (history kept)
selfdev remove dev              # delete a habit
selfdev archive dev             # hide from reports, keep history (status --all shows it)
selfdev unarchive dev           # bring it back
selfdev export -o report.md    # Markdown report (stdout if -o omitted)
selfdev export -f csv -o c.csv # check-ins as CSV (habit,date)
selfdev import c.csv           # merge check-ins from CSV; existing ones are skipped,
                               # and a future date rejects the whole file
selfdev import c.csv --dry-run # preview the import without saving
```

### Shell completion

```bash
echo 'eval "$(selfdev completion bash)"' >> ~/.bashrc   # bash
echo 'eval "$(selfdev completion zsh)"' >> ~/.zshrc     # zsh
selfdev completion fish > ~/.config/fish/completions/selfdev.fish   # fish
```

Completes subcommands, options, existing habit names (names with spaces are shell-escaped), and file names for `--data`, `export -o` and `import`. Habit names are looked up in the `--data` file when it precedes the subcommand (bash and zsh understand `--data FILE`, not yet `--data=FILE`). The scripts are tested in real bash, zsh and fish (CI installs zsh and fish).

**If you installed bash completion before 2026-12-30, update:** pressing Tab could run a command hidden in a habit name (such as `$(...)` in an imported CSV). Update selfdev and open a new shell (with the `eval` line above the script is regenerated); if you saved the script to a file, generate it again.

Data lives in `~/.selfdev/data.json`. If that file is corrupt (invalid JSON, or a value of the wrong kind such as a date that is not `YYYY-MM-DD`), commands stop with an error naming the problem and exit code 2 and never overwrite it, so you can fix it by hand. If a save fails (full disk, unwritable directory), the command says so, exits with code 2, and leaves both the data file and its backup as they were. Before every write, the previous version is kept as `data.json.bak` (one generation, best effort), so a mistake such as removing the wrong habit can be undone with `selfdev restore`. Restoring swaps the two versions (the one it replaces becomes the new backup), so running it again undoes the restore; it also works when the data file itself is corrupt or missing, and refuses to use a backup that is itself unusable. Override with `--data PATH` or the `SELFDEV_DATA` environment variable.

## Design

- `store.py`: JSON load/save with atomic writes (temp file + replace)
- `habits.py`: pure functions for check-ins and streaks; today's date is injected, so logic is deterministic to test
- `cli.py`: thin argparse layer over the above

A streak stays alive if you haven't checked in yet today but did yesterday. A frozen day keeps a streak alive but does not add to it (and is not counted in the total); each habit can freeze at most 2 days per month, and only past or current days without a check-in.

## Development

```bash
pip install -e ".[dev]"
ruff check .
mypy src
pytest
```

CI runs ruff, mypy (strict) and the tests on Python 3.10 and 3.12.

## Roadmap

- [x] Weekly summary report (`selfdev weekly`)
- [x] Export notes to Markdown (`selfdev export`)
- [x] Per-habit weekly targets (`selfdev target`)
- [x] Remove and rename habits (`selfdev remove`, `selfdev rename`)
- [x] `--json` output for status and weekly
- [x] Monthly report (`selfdev monthly`)
- [x] Type hints and lint (ruff, mypy --strict) in CI
- [x] Search notes (`selfdev notes --search`)
- [x] Tags for notes (`selfdev note -t`, `selfdev notes -t`)
- [x] CSV import/export (`selfdev export -f csv`, `selfdev import`)
- [x] Habit archive (`selfdev archive`, `selfdev unarchive`)
- [x] Shell completion (`selfdev completion bash|zsh|fish`)
- [x] Fish completion (`selfdev completion fish`)
- [x] Undo a check-in (`selfdev uncheck`)
- [x] Edit or delete a note (`selfdev note-edit`, `selfdev note-rm`)
- [x] Streak freeze (`selfdev freeze`)
- [x] Show frozen days in `status` (when any), `status --json` (`frozen_days`) and the Markdown export (`Frozen` column)
- [x] `selfdev unfreeze` to undo a freeze
- [x] List habits not yet checked in today (`selfdev due`)
- [x] Tests for the data-migration path of old data files (`tests/test_migration.py`)
- [x] Friendly error (instead of a traceback) when the data file is corrupt or not valid JSON
- [x] Keep a `.bak` copy of the data file before each write
- [x] `selfdev restore` to bring back the `.bak` copy without using `cp`
- [x] Shell completion for `--data` file paths
- [x] PyPI publish preparation: metadata, single-sourced version, trusted-publishing release workflow (not published yet; needs the owner's PyPI setup)
- [x] Habit-name completion for names containing spaces or slashes
- [x] Backfill a forgotten day (`selfdev check --date YYYY-MM-DD`)
- [x] Per-habit day-by-day strip (`selfdev history`)
- [x] `selfdev import` rejects future dates, like `check --date`
- [x] Check the values inside the data file, not just its top level (no traceback after a bad hand edit)
- [x] Markdown export: escape `|` in habit names and keep multi-line notes inside their list item
- [x] Run the fish completion tests in CI, checking what Tab actually offers
- [x] Completion never runs code from a habit name; zsh completion and the bash `--data` habit lookup, which did not work, are fixed
- [x] Completion offers file names for `import FILE` and `export -o`
- [ ] Completion (bash and zsh): offer the choices of `completion`, `export -f` and `status --sort`, as fish does
- [x] Fish completion: respect `--data FILE` (complete the subcommand after it, take habit names from that file)
- [ ] Completion (bash and zsh): understand the `--data=FILE` spelling
- [x] Clean error when the data file cannot be saved; data and `.bak` stay as they were
- [x] Blank habit names are rejected by `check` and `rename`
- [x] `note` rejects blank text and prints the new note's number (for `note-edit`/`note-rm`)
- [x] A check-in on a frozen day replaces the freeze (no double count in `status`)
- [x] `target` rejects habits that do not exist instead of storing an orphan goal
- [x] `remove` reports how many check-ins it deleted and points to `selfdev restore`
- [x] Hint when `check` creates a habit whose name is close to an existing one (typo guard)
- [x] `selfdev import --dry-run` to preview a CSV import
- [x] Clean error (no traceback) when `export -o` cannot write the file
- [x] `selfdev monthly --json`
- [x] `selfdev notes --json`
- [x] Sort `status` by streak/total (`selfdev status --sort current|best|total`)
- [x] Filter notes by date range (`selfdev notes --since/--until`)

## Releasing (owner only)

`.github/workflows/release.yml` builds, checks (`twine check --strict`) and publishes to PyPI when a GitHub Release is published. It uses PyPI trusted publishing, so no token is stored. One-time setup: add this repository and workflow as a trusted publisher on PyPI and create a `pypi` environment on GitHub. Bump `__version__` in `src/selfdev/__init__.py` before each release.

## License

MIT
