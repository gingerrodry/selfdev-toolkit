"""JSON-file persistence for habits and learning notes."""
from __future__ import annotations

import json
import os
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


def save(path: Path, data: Data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
    tmp.replace(path)
