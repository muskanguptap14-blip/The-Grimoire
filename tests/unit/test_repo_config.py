"""Checks for plain repository files: wheelhouse checksums, pytest.ini, save hook."""
import configparser
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_wheelhouse_checksums_match():
    wheelhouse = ROOT / "wheelhouse"
    entries = {}
    for line in (wheelhouse / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(None, 1)
        entries[name.strip().lstrip("*")] = digest
    wheels = {p.name for p in wheelhouse.glob("*.whl")}
    assert wheels and set(entries) == wheels
    for name, digest in entries.items():
        assert hashlib.sha256((wheelhouse / name).read_bytes()).hexdigest() == digest, name


def test_pytest_ini_excludes_samples():
    cfg = configparser.ConfigParser()
    cfg.read(ROOT / "pytest.ini")
    assert cfg["pytest"]["testpaths"].strip() == "tests"
    assert "samples" in cfg["pytest"]["norecursedirs"].split()


def test_pytest_on_save_hook_config():
    hook = json.loads((ROOT / ".kiro/hooks/pytest-on-save.json").read_text())["hooks"][0]
    assert hook["trigger"] == "PostFileSave"
    assert hook["action"]["command"] == "python -m pytest -q -x"
    matcher = re.compile(hook["matcher"])
    for path in ("src/grimoire/cli.py", "tests/unit/test_x.py", "tests\\unit\\test_x.py"):
        assert matcher.search(path), path
    for path in ("samples/sample-legacy-1/main.py", "README.md", "src/grimoire/data/x.json"):
        assert not matcher.search(path), path


def _hook_command():
    hook = json.loads((ROOT / ".kiro/hooks/pytest-on-save.json").read_text())["hooks"][0]
    return hook["action"]["command"]


def test_hook_command_does_not_suppress_failures():
    command = _hook_command()
    for forbidden in ("|| true", "||true", "/dev/null", "> ", ">>", "2>", "&>", "| tee", "--exitfirst=0", "--no-header -qq", "-qq", "--co", "--collect-only"):
        assert forbidden not in command, forbidden
    assert command.split()[:3] == ["python", "-m", "pytest"]


def test_failing_pytest_run_is_not_hidden_by_hook_flags(tmp_path):
    """Offline check: the hook's own command, run on a failing project, exits non-zero
    and prints the failure text. Does not exercise the Kiro IDE hook panel."""
    (tmp_path / "test_fail.py").write_text("def test_boom():\n    assert 1 == 2, 'HOOK_VISIBLE_MARKER'\n")
    args = [sys.executable if a == "python" else a for a in _hook_command().split()]
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "HOOK_VISIBLE_MARKER" in output
    assert "1 failed" in output
