import os
import shlex
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from selfdev import completion
from selfdev.cli import build_parser, main

DAY = date(2026, 1, 10)

# CI installs fish, so there a missing fish is a failure rather than a silent skip
needs_fish = pytest.mark.skipif(
    shutil.which("fish") is None and not os.environ.get("CI"), reason="fish not available"
)

# every public subcommand (update when adding a command)
PUBLIC_COMMANDS = {
    "archive", "check", "completion", "due", "export", "freeze", "history", "import", "monthly",
    "note", "note-edit", "note-rm", "notes", "remove", "rename", "restore", "status",
    "target",
    "unarchive", "uncheck", "unfreeze", "weekly",
}  # fmt: skip

# commands whose first argument is an existing habit name (update when adding such a command)
HABIT_COMMANDS = {
    "archive",
    "check",
    "freeze",
    "history",
    "remove",
    "rename",
    "target",
    "unarchive",
    "uncheck",
    "unfreeze",
}


def test_generate_lists_public_commands_only():
    script = completion.generate(build_parser(), "bash")
    offered = set(script.split('compgen -W "')[2].split('"')[0].split())
    assert offered == PUBLIC_COMMANDS  # hidden commands such as _habits are not offered
    assert "status) opts=\"--json --all --sort\"" in script
    habit_line = next(ln for ln in script.splitlines() if ln.strip().endswith(")") and "|" in ln)
    assert set(habit_line.strip().rstrip(")").split("|")) == HABIT_COMMANDS


def test_script_strips_backslashes_not_slashes():
    script = completion.generate(build_parser(), "bash")
    assert 'cur="${cur//\\\\/}"' in script
    assert "local IFS=$'\\n'" in script


def test_zsh_prelude_and_unknown_shell():
    assert completion.generate(build_parser(), "zsh").startswith("autoload -U +X bashcompinit")
    assert not completion.generate(build_parser(), "bash").startswith("autoload")
    with pytest.raises(ValueError, match="tcsh"):
        completion.generate(build_parser(), "tcsh")


def test_cli_completion_and_hidden_habits(tmp_path, capsys):
    d = str(tmp_path / "d.json")
    assert main(["completion", "bash"], today=DAY) == 0
    assert "complete -F _selfdev selfdev" in capsys.readouterr().out
    main(["--data", d, "check", "zeta"], today=DAY)
    main(["--data", d, "check", "alpha"], today=DAY)
    capsys.readouterr()
    main(["--data", d, "_habits"], today=DAY)
    assert capsys.readouterr().out == "alpha\nzeta\n"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_generated_script_completes_in_real_bash(tmp_path):
    script = tmp_path / "comp.sh"
    script.write_text(completion.generate(build_parser(), "bash"), encoding="utf-8")
    # stub `selfdev` so the script's habit lookup does not need an installed entry point
    stub = tmp_path / "selfdev"
    habits = "alpha\\nbeta\\ndeep work\\nread/write\\n"
    stub.write_text(f"#!/bin/sh\nprintf '{habits}'\n", encoding="utf-8")
    stub.chmod(0o755)

    def complete(words: list[str], index: int) -> list[str]:
        arr = " ".join(f"'{w}'" for w in words)
        cmd = (
            f"export PATH={tmp_path}:$PATH; source {script}; "
            f"COMP_WORDS=({arr}); COMP_CWORD={index}; _selfdev; "
            'printf "%s\\n" "${COMPREPLY[@]}"'
        )
        out = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, check=True)
        return [line for line in out.stdout.splitlines() if line]

    assert complete(["selfdev", "wee"], 1) == ["weekly"]
    assert complete(["selfdev", "status", "--j"], 2) == ["--json"]
    assert complete(["selfdev", "check", "a"], 2) == ["alpha"]
    assert complete(["selfdev", "rename", "b"], 2) == ["beta"]
    assert complete(["selfdev", "note", ""], 2) == []
    # names with spaces are offered shell-escaped, and an escaped prefix still matches
    assert complete(["selfdev", "check", "de"], 2) == ["deep\\ work"]
    assert complete(["selfdev", "check", "deep\\ w"], 2) == ["deep\\ work"]
    assert complete(["selfdev", "archive", ""], 2) == [
        "alpha",
        "beta",
        "deep\\ work",
        "read/write",
    ]
    # a slash in the typed prefix must be kept (only backslashes are stripped)
    assert complete(["selfdev", "check", "read/"], 2) == ["read/write"]
    assert complete(["selfdev", "check", "/"], 2) == []


def test_fish_script_has_commands_options_and_habit_lookup():
    script = completion.generate(build_parser(), "fish")
    assert script.startswith("complete -c selfdev -f\n")
    # subcommands carry their real help text, and hidden ones are not offered
    assert "-a check -d 'check in a habit (default: today)'" in script
    assert "-a _habits" not in script
    # options: long/short flags, value-taking (-r) vs boolean flags, and choices
    assert "from export' -s f -l format -x -a 'md csv'" in script  # no file names offered
    assert "from export' -s o -l output -r " in script  # a path: files are offered
    assert "from monthly' -l month -x " in script
    assert "from status' -l json -d" in script and "from status' -l json -r" not in script
    assert "from completion' -a 'bash zsh fish'" in script
    # habit names come from the same hidden command as bash/zsh
    seen = next(ln for ln in script.splitlines() if "(selfdev _habits" in ln)
    listed = seen.split("__fish_seen_subcommand_from ")[1].split("'")[0].split()
    assert set(listed) == HABIT_COMMANDS
    assert "(selfdev _habits 2>/dev/null)" in script


def test_fish_quotes_apostrophes():
    assert completion._fish_quote("it's") == "'it\\'s'"


@needs_fish
def test_fish_script_parses(tmp_path):
    script = tmp_path / "selfdev.fish"
    script.write_text(completion.generate(build_parser(), "fish"), encoding="utf-8")
    subprocess.run(["fish", "--no-execute", str(script)], check=True)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_data_option_completes_paths_and_is_passed_to_habit_lookup(tmp_path):
    script = tmp_path / "comp.sh"
    script.write_text(completion.generate(build_parser(), "bash"), encoding="utf-8")
    stub = tmp_path / "selfdev"
    # the stub echoes the arguments it receives, so we can see that --data is forwarded
    stub.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n', encoding="utf-8")
    stub.chmod(0o755)
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "mydata.json").write_text("{}", encoding="utf-8")
    (tmp_path / "files" / "sub").mkdir()

    def complete(words: list[str], index: int) -> list[str]:
        arr = " ".join(f"'{w}'" for w in words)
        cmd = (
            f"export PATH={tmp_path}:$PATH; cd {tmp_path}; source {script}; "
            f"COMP_WORDS=({arr}); COMP_CWORD={index}; _selfdev; "
            'printf "%s\\n" "${COMPREPLY[@]}"'
        )
        out = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, check=True)
        return [line for line in out.stdout.splitlines() if line]

    assert complete(["selfdev", "--data", "files/my"], 2) == ["files/mydata.json"]
    assert complete(["selfdev", "--data", "files/s"], 2) == ["files/sub/"]
    # subcommand and options are still found after --data FILE
    assert complete(["selfdev", "--data", "x.json", "wee"], 3) == ["weekly"]
    assert complete(["selfdev", "--data", "x.json", "status", "--j"], 4) == ["--json"]
    assert complete(["selfdev", "--da"], 1) == ["--data"]
    assert complete(["selfdev", "--data", "x.json", ""], 3)[0] == "archive"
    # the habit lookup receives the same --data file (stub prints its arguments)
    words = ["selfdev", "--data", "x.json", "check", ""]
    assert complete(words, 4) == ["--data\\ x.json\\ _habits"]
    assert complete(["selfdev", "check", ""], 2) == ["_habits"]


def test_fish_data_option_offers_files():
    script = completion.generate(build_parser(), "fish")
    assert "complete -c selfdev -l data -r -d" in script


@needs_fish
def test_generated_script_completes_in_real_fish(tmp_path):
    script = tmp_path / "selfdev.fish"
    script.write_text(completion.generate(build_parser(), "fish"), encoding="utf-8")
    data = tmp_path / "data.json"
    for habit in ("alpha", "beta", "deep work"):
        main(["--data", str(data), "check", habit], today=DAY)
    # a `selfdev` on PATH that runs this source tree, so the habit lookup is the real one
    launcher = tmp_path / "selfdev"
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m selfdev.cli "$@"\n', "utf-8")
    launcher.chmod(0o755)
    env = {
        **os.environ,
        "HOME": str(tmp_path),  # keep the developer's own fish files out of it
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(Path(completion.__file__).resolve().parents[1]),
        "SELFDEV_DATA": str(data),
    }

    def complete(line: str) -> list[str]:
        """What pressing Tab at the end of `line` would offer."""
        cmd = f"source {shlex.quote(str(script))}; complete -C {shlex.quote(line)}"
        out = subprocess.run(
            ["fish", "--no-config", "-c", cmd],
            cwd=tmp_path, env=env, capture_output=True, text=True, check=True,
        )
        assert out.stderr == ""
        return sorted(row.split("\t")[0] for row in out.stdout.splitlines())

    assert complete("selfdev wee") == ["weekly"]
    assert complete("selfdev status --j") == ["--json"]
    assert complete("selfdev check ") == ["alpha", "beta", "deep work"]
    assert complete("selfdev rename b") == ["beta"]
    assert complete("selfdev completion ") == ["bash", "fish", "zsh"]
    assert complete("selfdev note ") == []  # free text: neither habits nor file names
    assert "data.json" in complete("selfdev --data ")
