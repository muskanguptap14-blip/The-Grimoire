"""Windows branches of verify.py, exercised on any platform by mocking the platform check."""
from __future__ import annotations

import ntpath
import os
import subprocess
from types import SimpleNamespace

import pytest

from grimoire import verify


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "_is_windows", lambda: True)
    monkeypatch.setattr(verify.os.path, "join", ntpath.join)
    monkeypatch.setattr(verify.os, "pathsep", ";")
    monkeypatch.setenv("SYSTEMROOT", r"C:\\Windows")


def test_venv_python_posix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "_is_windows", lambda: False)
    assert verify.venv_python("/v") == os.path.join("/v", "bin", "python")


def test_venv_python_windows(windows: None) -> None:
    assert verify.venv_python(r"C:\v") == r"C:\v\Scripts\python.exe"


def test_minimal_env_posix_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(verify, "_is_windows", lambda: False)
    env = verify._minimal_env("/h", "/v")
    assert env["HOME"] == "/h" and env["LANG"] == "C.UTF-8"
    assert env["PATH"].endswith("/usr/bin:/bin") and "SYSTEMROOT" not in env


def test_minimal_env_windows(windows: None) -> None:
    env = verify._minimal_env(r"C:\t\home", r"C:\t\venv")
    assert env["SYSTEMROOT"] == r"C:\\Windows"
    assert env["TEMP"] == env["TMP"] == r"C:\t\home"
    assert env["PATH"].split(";")[0] == r"C:\t\venv\Scripts"
    assert r"C:\\Windows\System32" in env["PATH"]
    assert "HOME" not in env and "LANG" not in env and "/usr/bin" not in env["PATH"]


def test_kill_group_windows_uses_taskkill_tree(windows: None, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(verify.subprocess, "run", lambda argv, **kw: calls.append(argv))
    killed: list[bool] = []
    proc = SimpleNamespace(pid=42, kill=lambda: killed.append(True))
    verify._kill_group(proc)  # type: ignore[arg-type]
    assert calls == [["taskkill", "/T", "/F", "/PID", "42"]]
    assert killed == [True]


def test_run_windows_uses_new_process_group(windows: None, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    class FakePopen:
        returncode = 0
        stdout = SimpleNamespace(readline=lambda n: b"")

        def __init__(self, argv: list[str], **kw: object) -> None:
            seen.update(kw)

        def wait(self, timeout: float | None = None) -> int:
            return 0

    monkeypatch.setattr(verify.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(verify, "_kill_group", lambda proc: None)
    assert verify._run(["x"], ".", {}, 1.0) == (0, "", False)
    assert seen["creationflags"] == getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
    assert "start_new_session" not in seen


def test_error_summary_has_class_and_no_paths() -> None:
    from grimoire.dashboard.server import _error_summary

    msg = _error_summary(KeyError("missing /home/u/secret/x.py and C:\\Users\\u\\y.py"))
    assert msg.startswith("internal error: KeyError: ")
    assert "/home" not in msg and "Users" not in msg and "<path>" in msg
    assert len(_error_summary(ValueError("a" * 500))) < 160
