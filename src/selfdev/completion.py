"""Shell completion script generation (bash and zsh), derived from the argparse parser."""
from __future__ import annotations

import argparse
from pathlib import Path

HABIT_ARGS = {"habit", "old"}  # positional names that take an existing habit


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return {n: p for n, p in action.choices.items() if not n.startswith("_")}
    return {}


def _options(sub: argparse.ArgumentParser) -> list[str]:
    opts: list[str] = []
    for action in sub._actions:
        opts += [o for o in action.option_strings if o not in ("-h", "--help")]
    return opts


def _takes_habit(sub: argparse.ArgumentParser) -> bool:
    positionals = [a.dest for a in sub._actions if not a.option_strings]
    return bool(positionals) and positionals[0] in HABIT_ARGS


def _zsh_wrapper(path_values: str, path_commands: str) -> str:
    """Let zsh complete paths itself: it handles ~/, quoting and directories better
    than its bash emulation does. Everything else goes through the bash function."""
    return f"""_selfdev_zsh() {{
  local cmd i
  for ((i = 2; i < CURRENT; i++)); do
    case ${{words[i]}} in
      --data) ((i++));;
      -*) ;;
      *) cmd=${{words[i]}}; break;;
    esac
  done
  case "$cmd:${{words[CURRENT-1]}}" in
    *:--data|{path_values}) _files; return;;
  esac
  case "$cmd" in
    {path_commands}) [[ ${{words[CURRENT]}} != -* ]] && {{ _files; return; }};;
  esac
  _bash_complete -F _selfdev
}}
compdef _selfdev_zsh selfdev
"""


def _takes_path(sub: argparse.ArgumentParser) -> bool:
    positionals = [a for a in sub._actions if not a.option_strings]
    return bool(positionals) and positionals[0].type is Path


def _path_patterns(subs: dict[str, argparse.ArgumentParser]) -> tuple[str, str]:
    """Shell `case` patterns for file arguments: `command:option`, and whole commands."""
    values = [
        f"{name}:{option}"
        for name, sub in sorted(subs.items())
        for action in sub._actions
        if action.type is Path
        for option in action.option_strings
    ]
    return "|".join(values), "|".join(sorted(n for n, s in subs.items() if _takes_path(s)))


def _fish_quote(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _subcommand_help(parser: argparse.ArgumentParser) -> dict[str, str]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return {a.dest: a.help or a.dest for a in action._get_subactions()}
    return {}


_FISH_HELPERS = """\
function __selfdev_needs_command  # __fish_use_subcommand would take the --data value for one
    set -l words (commandline -opc)
    set -e words[1]
    while set -q words[1]
        switch $words[1]
            case '--data'
                set -e words[1]
            case '-*'
            case '*'
                return 1
        end
        set -e words[1]
    end
    return 0
end
function __selfdev_habits  # from the data file the command line points at
    set -l words (commandline -opc)
    set -l data (string replace -f -r '^--data=' '' -- $words)
    if set -l at (contains -i -- --data $words)
        set data $words[(math $at + 1)]
    end
    if set -q data[1]
        selfdev --data (string replace -r '^~/' "$HOME/" -- $data[-1]) _habits 2>/dev/null
    else
        selfdev _habits 2>/dev/null
    end
end"""


def _generate_fish(
    parser: argparse.ArgumentParser, subs: dict[str, argparse.ArgumentParser]
) -> str:
    helps = _subcommand_help(parser)
    lines = ["complete -c selfdev -f", _FISH_HELPERS]
    for action in parser._actions:
        if action.option_strings and "-h" not in action.option_strings and action.nargs != 0:
            flags = " ".join(f"-l {o[2:]}" for o in action.option_strings if o.startswith("--"))
            kind = " -r" if action.type is Path else " -x"
            desc = f" -d {_fish_quote(action.help)}" if action.help else ""
            lines.append(f"complete -c selfdev {flags}{kind}{desc}")
    for name in sorted(subs):
        lines.append(
            f"complete -c selfdev -n __selfdev_needs_command -a {name}"
            f" -d {_fish_quote(helps[name])}"
        )
    for name, sub in sorted(subs.items()):
        cond = f"-n '__fish_seen_subcommand_from {name}'"
        for action in sub._actions:
            if action.option_strings:
                if "-h" in action.option_strings:
                    continue
                flags = " ".join(
                    f"-l {o[2:]}" if o.startswith("--") else f"-s {o[1:]}"
                    for o in action.option_strings
                )
                # -r: value is a path, so files may be offered; -x: value is not a file
                if action.nargs == 0:
                    needs_value = ""
                else:
                    needs_value = " -r" if action.type is Path else " -x"
                values = f" -a '{' '.join(action.choices)}'" if action.choices else ""
                desc = f" -d {_fish_quote(action.help)}" if action.help else ""
                lines.append(f"complete -c selfdev {cond} {flags}{needs_value}{values}{desc}")
            elif action.choices:
                lines.append(f"complete -c selfdev {cond} -a '{' '.join(action.choices)}'")
            elif action.type is Path:
                lines.append(f"complete -c selfdev {cond} -F")
    habit_cmds = " ".join(sorted(n for n, s in subs.items() if _takes_habit(s)))
    lines.append(
        f"complete -c selfdev -n '__fish_seen_subcommand_from {habit_cmds}'"
        " -a '(__selfdev_habits)'"
    )
    return "\n".join(lines) + "\n"


def generate(parser: argparse.ArgumentParser, shell: str) -> str:
    """Return a completion script. `shell` is 'bash', 'zsh' or 'fish'."""
    if shell not in ("bash", "zsh", "fish"):
        raise ValueError(f"unsupported shell: {shell}")
    subs = _subcommands(parser)
    if shell == "fish":
        return _generate_fish(parser, subs)
    names = " ".join(sorted(subs))
    option_cases = "\n".join(
        f"      {name}) opts=\"{' '.join(_options(sub))}\";;"
        for name, sub in sorted(subs.items())
        if _options(sub)
    )
    habit_cmds = "|".join(sorted(n for n, s in subs.items() if _takes_habit(s)))
    prelude = "autoload -U +X bashcompinit && bashcompinit\n" if shell == "zsh" else ""
    path_values, path_commands = _path_patterns(subs)
    epilogue = _zsh_wrapper(path_values, path_commands) if shell == "zsh" else ""
    global_opts = " ".join(
        o for a in parser._actions for o in a.option_strings if o not in ("-h", "--help")
    )
    return f"""{prelude}_selfdev_paths() {{  # file names (directories get a trailing slash)
  local IFS=$'\\n' i name head
  COMPREPLY=($(compgen -f -- "$1"))
  for i in "${{!COMPREPLY[@]}}"; do
    name="${{COMPREPLY[$i]}}"
    head=""  # a leading ~/ stays unquoted, or it would not mean the home directory
    case "$name" in "~/"?*) head="~/"; name="${{name#??}}";; esac
    [ -d "${{head:+$HOME/}}$name" ] && name="$name/"
    COMPREPLY[$i]="$head$(printf '%q' "$name")"
  done
  compopt -o nospace 2>/dev/null
}}
_selfdev() {{
  local cur cmd opts data="" i pos=0 name found
  cur="${{COMP_WORDS[COMP_CWORD]}}"
  # value of --data
  if [ "$COMP_CWORD" -ge 2 ] && [ "${{COMP_WORDS[COMP_CWORD-1]}}" = "--data" ]; then
    _selfdev_paths "$cur"
    return
  fi
  # the subcommand is the first word that is not a global option (or its value)
  for ((i = 1; i < COMP_CWORD; i++)); do
    if [ "${{COMP_WORDS[i]}}" = "--data" ]; then
      data="${{COMP_WORDS[i+1]}}"
      i=$((i + 1))
    elif [[ "${{COMP_WORDS[i]}}" != -* ]]; then
      cmd="${{COMP_WORDS[i]}}"
      pos=$i
      break
    fi
  done
  if [ -z "$cmd" ]; then
    if [[ "$cur" == -* ]]; then
      COMPREPLY=($(compgen -W "{global_opts}" -- "$cur"))
    else
      COMPREPLY=($(compgen -W "{names}" -- "$cur"))
    fi
    return
  fi
  if [[ "$cur" == -* ]]; then
    case "$cmd" in
{option_cases}
    esac
    COMPREPLY=($(compgen -W "$opts" -- "$cur"))
    return
  fi
  case "$cmd:${{COMP_WORDS[COMP_CWORD-1]}}" in
    {path_values}) _selfdev_paths "$cur"; return;;
  esac
  case "$cmd" in
    {path_commands}) _selfdev_paths "$cur";;
    {habit_cmds})
      if [ "$COMP_CWORD" -eq $((pos + 1)) ]; then
        cur="${{cur//\\\\/}}"
        # --data as typed: drop the escapes and let a leading ~/ mean the home directory
        data="${{data//\\\\/}}"
        case "$data" in "~/"*) data="$HOME/${{data#??}}";; esac
        # Habit names are data, so match them by hand: `compgen -W` would run any
        # $(...) inside them.
        found=()
        while IFS= read -r name; do
          case "$name" in "$cur"*) found+=("$(printf '%q' "$name")");; esac
        done < <(
          if [ -n "$data" ]; then selfdev --data "$data" _habits
          else selfdev _habits
          fi 2>/dev/null
        )
        COMPREPLY=("${{found[@]}}")
      fi;;
  esac
}}
complete -F _selfdev selfdev
{epilogue}"""
