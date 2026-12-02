"""Pins the commands in the CI workflow (stdlib only, no YAML parser)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
BADGE = "https://github.com/muskanguptap14-blip/The-Grimoire/actions/workflows/ci.yml/badge.svg"


def test_workflow_runs_the_documented_commands() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'python-version: "3.11"' in text
    assert "run: pip install -e '.[dev]'" in text
    assert "run: python -m pytest -q" in text
    assert "run: node --test tests/frontend/" in text


def test_readme_shows_status_badge() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert BADGE in readme


def test_workflow_matrix_covers_linux_and_windows() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "fail-fast: false" in text
    assert "os: [ubuntu-latest, windows-latest]" in text
    assert "runs-on: ${{ matrix.os }}" in text
