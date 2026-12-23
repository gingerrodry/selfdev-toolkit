"""JSON-file persistence for habits and learning notes."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

Data = dict[str, Any]
"""Shape: {'habits': {name: [iso dates]}, 'notes': [...], 'targets': {name: int}}."""


def default_path() -> Path:
    """Data file location; override with the SELFDEV_DATA environment variable."""
    env = os.environ.get("SELFDEV_DATA")
    return Path(env) if env else Path.home() / ".selfdev" / "data.json"


class DataFileError(Exception):
    """The data file exists but cannot be used. It is never modified in that case."""


class SaveError(Exception):
    """The data file could not be written. The previous version is still in place."""


# top-level key -> required JSON type
_SHAPE: dict[str, type] = {
    "habits": dict,
    "notes": list,
    "targets": dict,
    "archived": list,
    "freezes": dict,
}


def load(path: Path) -> Data:
    """Read the data file, filling in keys added by newer releases.

    Raises DataFileError (with a message safe to show the user) if the file cannot be
    read, is not valid JSON, or does not have the expected structure.
    """
    if not path.exists():
        return {"habits": {}, "notes": [], "targets": {}, "archived": [], "freezes": {}}
    try:
        with path.open(encoding="utf-8") as f:
            data: Data = json.load(f)
    except OSError as err:
        raise DataFileError(f"cannot read {path}: {err.strerror}") from err
    except UnicodeDecodeError as err:
        raise DataFileError(f"{path} is not valid UTF-8 text") from err
    except json.JSONDecodeError as err:
        raise DataFileError(
            f"{path} is not valid JSON (line {err.lineno}, column {err.colno}: {err.msg})"
        ) from err
    if not isinstance(data, dict):
        raise DataFileError(f"{path} must contain a JSON object at the top level")
    for key, expected in _SHAPE.items():
        if key in data and not isinstance(data[key], expected):
            raise DataFileError(f"{path}: '{key}' must be a JSON {expected.__name__}")
    data.setdefault("habits", {})
    data.setdefault("notes", [])
    data.setdefault("targets", {})
    data.setdefault("archived", [])
    data.setdefault("freezes", {})
    return data


def backup_path(path: Path) -> Path:
    """Where the copy of the previous version lives: data.json -> data.json.bak."""
    return path.with_name(path.name + ".bak")


def _backup(path: Path) -> None:
    """Copy the current file aside (best effort) before it is replaced.

    The backup is a safety net, so a failure here must never stop the real save: being
    unable to record a check-in is worse than lacking a backup.
    """
    if not path.exists():
        return
    bak = backup_path(path)
    tmp = bak.with_name(bak.name + ".tmp")
    try:
        shutil.copy2(path, tmp)
        tmp.replace(bak)
    except OSError:
        tmp.unlink(missing_ok=True)


def save(path: Path, data: Data) -> None:
    """Write the data file atomically, keeping the previous version as `<name>.bak`.

    The new version is written out in full before the backup is touched, so a write that
    fails (for example on a full disk) leaves both the data file and the backup as they
    were. Raises SaveError in that case.
    """
    tmp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        _backup(path)
        tmp.replace(path)
    except OSError as err:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise SaveError(f"cannot write {path}: {err.strerror or err}") from err


def restore(path: Path) -> Path:
    """Bring back the `.bak` copy as the data file and return the backup's path.

    The backup is validated first, so a bad backup never replaces a good file. The
    version being replaced becomes the new backup, which makes restoring reversible:
    running it twice swaps the two versions back. Works even if the data file itself is
    corrupt or missing, which is when it is needed most.

    Raises DataFileError if there is no backup or the backup is unusable; nothing is
    modified in that case.
    """
    bak = backup_path(path)
    if not bak.exists():
        raise DataFileError(f"no backup found at {bak}")
    load(bak)  # raises DataFileError if the backup itself is unusable
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = bak.with_name(bak.name + ".swap")
    incoming = path.with_name(path.name + ".restoring")
    try:
        had_current = path.exists()
        if had_current:
            shutil.copy2(path, previous)
        shutil.copy2(bak, incoming)
        incoming.replace(path)
        if had_current:
            previous.replace(bak)
    finally:
        incoming.unlink(missing_ok=True)
        previous.unlink(missing_ok=True)
    return bak
