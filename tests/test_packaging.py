"""Guards for the release metadata (the package is never published from tests)."""
from __future__ import annotations

import re
from pathlib import Path

import selfdev

ROOT = Path(__file__).resolve().parent.parent


def test_version_is_single_sourced_and_valid() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^dynamic = \["version"\]', text, re.M)
    assert 'version = { attr = "selfdev.__version__" }' in text
    assert re.fullmatch(r"\d+\.\d+\.\d+", selfdev.__version__)


def test_metadata_has_urls_and_classifiers() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[project.urls]" in text
    assert "License :: OSI Approved :: MIT License" in text


def test_release_workflow_uses_trusted_publishing_without_secrets() -> None:
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "id-token: write" in text
    assert "release:" in text and "tags:" not in text
    assert "secrets." not in text and "password" not in text
