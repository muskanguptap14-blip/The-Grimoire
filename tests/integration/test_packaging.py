"""Builds the wheel offline and checks its contents."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "grimoire"

if importlib.util.find_spec("setuptools") is None:
    pytest.skip("setuptools is not installed, cannot build the wheel offline", allow_module_level=True)


@pytest.fixture(scope="module")
def wheel_names(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[str], str]:
    tmp = tmp_path_factory.mktemp("pkg")
    # Build from a copy so no build/ or egg-info directory lands in the checkout.
    work = tmp / "src"
    work.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy2(ROOT / name, work / name)
    shutil.copytree(ROOT / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    out = tmp / "out"
    out.mkdir()
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "-w", str(out)],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    wheels = sorted(out.glob("grimoire-*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as zf:
        names = zf.namelist()
        entry = next(n for n in names if n.endswith(".dist-info/entry_points.txt"))
        return names, zf.read(entry).decode("utf-8")


def test_wheel_contains_data_tables(wheel_names: tuple[list[str], str]) -> None:
    names, _ = wheel_names
    expected = sorted(p.name for p in (SRC / "data").glob("*.json"))
    assert expected
    for name in expected:
        assert f"grimoire/data/{name}" in names


def test_wheel_contains_dashboard_static(wheel_names: tuple[list[str], str]) -> None:
    names, _ = wheel_names
    static = SRC / "dashboard" / "static"
    expected = sorted(p.relative_to(static).as_posix() for p in static.rglob("*") if p.is_file())
    assert expected
    assert "fonts/creepster.woff2" in expected and "fonts/OFL.txt" in expected
    for name in expected:
        assert f"grimoire/dashboard/static/{name}" in names


def test_wheel_exposes_grimoire_command(wheel_names: tuple[list[str], str]) -> None:
    _, entry_points = wheel_names
    assert "[console_scripts]" in entry_points
    assert "grimoire = grimoire.cli:main" in entry_points
