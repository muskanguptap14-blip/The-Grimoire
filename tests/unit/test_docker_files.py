"""Text-only checks of Grimoire's own Dockerfile. Docker is never built or run."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _lines(name: str) -> list[str]:
    return (ROOT / name).read_text(encoding="utf-8").splitlines()


def test_dockerfile_uses_slim_python_311_and_installs_package() -> None:
    lines = _lines("Dockerfile")
    assert lines[0] == "FROM python:3.11-slim"
    assert any(line.startswith("RUN pip install") and line.endswith(" .") for line in lines)
    for needed in ("COPY src ./src", "COPY samples ./samples", "COPY wheelhouse ./wheelhouse"):
        assert needed in lines


def test_dockerfile_serves_hosted_mode_with_bundled_samples() -> None:
    cmd = next(line for line in _lines("Dockerfile") if line.startswith("CMD "))
    for token in ('"grimoire"', '"serve"', '"0.0.0.0"', '"hosted"', '"--samples-dir"', '"--wheelhouse"'):
        assert token in cmd
    assert '"local"' not in cmd


def test_dockerignore_keeps_build_junk_out() -> None:
    lines = _lines(".dockerignore")
    for entry in (".git", "build", "dist", "*.egg-info", "__pycache__"):
        assert entry in lines
    assert "samples" not in lines and "wheelhouse" not in lines and "src" not in lines
