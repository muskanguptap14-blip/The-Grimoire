"""Verification: the only place Grimoire runs code from the repository.

Runs inside a temporary venv with no index access (``pip --no-index``). Dependencies
that cannot be installed offline yield UNVERIFIED, never ALIVE.
"""

from __future__ import annotations

import ast
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from . import requirements, scan
from .models import ProofResult

OUTPUT_CAP = 1024 * 1024  # 1 MiB of captured output
READ_CHUNK = 64 * 1024  # max bytes read from the child per call
DEFAULT_TIMEOUT = 30.0
SETUP_TIMEOUT = 300.0


def copy_tree(src: str, dst: str) -> None:
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in scan.IGNORED_DIRS and not os.path.islink(os.path.join(dirpath, d)))
        rel = os.path.relpath(dirpath, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if not os.path.islink(full):
                shutil.copyfile(full, os.path.join(target, name))


def compile_check(root: str | os.PathLike[str]) -> list[str]:
    """ast-parse every Python file under root; returns failure descriptions (empty = all valid)."""
    failures: list[str] = []
    scanned = scan.scan_repo(root)
    for path in scanned.paths("python"):
        src, err = scan.read_source(root, path)
        if src is None:
            failures.append(f"{path}: {err.reason if err else 'unreadable'}")
            continue
        try:
            ast.parse(src.text, filename=path)
        except (SyntaxError, ValueError, RecursionError) as exc:
            failures.append(f"{path}:{getattr(exc, 'lineno', 0) or 0}: {exc}")
    return failures


def _is_windows() -> bool:
    """Single indirection for the platform check so tests can monkeypatch it."""
    return sys.platform == "win32"


def _venv_bin_dir(venv: str) -> str:
    return os.path.join(venv, "Scripts" if _is_windows() else "bin")


def venv_python(venv: str) -> str:
    """Path of the interpreter inside a venv (Scripts\\python.exe on Windows)."""
    return os.path.join(_venv_bin_dir(venv), "python.exe" if _is_windows() else "python")


def _minimal_env(home: str, venv: str | None) -> dict[str, str]:
    bin_dir = _venv_bin_dir(venv) if venv else ""
    if _is_windows():
        root = os.environ.get("SYSTEMROOT") or os.environ.get("SystemRoot") or r"C:\Windows"
        system_dirs = os.pathsep.join([os.path.join(root, "System32"), root])
        return {
            "PATH": (bin_dir + os.pathsep if bin_dir else "") + system_dirs,
            "SYSTEMROOT": root,
            "TEMP": home,
            "TMP": home,
            "USERPROFILE": home,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PIP_NO_INPUT": "1",
        }
    return {
        "PATH": (bin_dir + os.pathsep if bin_dir else "") + "/usr/bin:/bin",
        "HOME": home,
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_NO_INPUT": "1",
    }


def _kill_group(proc: subprocess.Popen) -> None:
    if _is_windows():
        # Kill the whole process tree; fall back to killing just the child.
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _run(
    argv: list[str],
    cwd: str,
    env: dict[str, str],
    timeout: float,
    on_line: Callable[[bytes], None] | None = None,
) -> tuple[int | None, str, bool]:
    """Run argv without a shell. Returns (exit_code, capped output, timed_out)."""
    group_opts: dict[str, object]
    if _is_windows():
        group_opts = {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)}
    else:
        group_opts = {"start_new_session": True}
    proc = subprocess.Popen(
        argv,
        shell=False,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        **group_opts,  # type: ignore[arg-type]
    )
    chunks: list[bytes] = []

    def reader() -> None:
        size = 0
        assert proc.stdout is not None
        # Bounded read: one unbounded line must not be held in memory before the cap applies.
        for block in iter(lambda: proc.stdout.readline(READ_CHUNK), b""):
            if size < OUTPUT_CAP:
                chunks.append(block[: OUTPUT_CAP - size])
            size += len(block)
            if on_line is not None:
                try:
                    on_line(block)
                except Exception:  # a broken observer must never break the run
                    pass

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        _kill_group(proc)  # also reaps stray children of the process group
        proc.wait()
    thread.join(timeout=5)
    out = b"".join(chunks).decode("utf-8", errors="replace")
    return (None if timed_out else proc.returncode), out, timed_out


def _log_lines(text: str, *scrub: str) -> tuple[str, ...]:
    for s in scrub:
        text = text.replace(s, "<tmp>")
    return tuple(line.rstrip() for line in text.splitlines())


def verify(
    root: str | os.PathLike[str],
    entry: str | None,
    *,
    wheelhouse: str | os.PathLike[str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    on_line: Callable[[str], None] | None = None,
) -> ProofResult:
    """Prove that the project runs. Never raises for project problems; returns a status.

    ``on_line`` (optional) receives each output line of the entry run as it is produced,
    with temp paths scrubbed. It does not change the returned result.
    """
    root_s = os.fspath(root)
    failures = compile_check(root_s)
    if failures:
        return ProofResult("STILL_DEAD", None, tuple(f"does not compile: {f}" for f in failures))
    if entry is None:
        return ProofResult("UNVERIFIED", None, ("no entry point found; nothing was run",))

    req_names: list[str] = []
    req_path = os.path.join(root_s, "requirements.txt")
    if os.path.isfile(req_path):
        src, _err = scan.read_source(root_s, "requirements.txt")
        if src is not None:
            req_names = sorted(requirements.declared_names(src.text))
    if req_names and wheelhouse is None:
        return ProofResult(
            "UNVERIFIED",
            None,
            ("dependencies cannot be installed offline without a wheelhouse: " + ", ".join(req_names),),
        )

    tmp = tempfile.mkdtemp(prefix="grimoire-verify-")
    try:
        work = os.path.join(tmp, "work")
        venv = os.path.join(tmp, "venv")
        home = os.path.join(tmp, "home")
        os.makedirs(home)
        copy_tree(root_s, work)
        venv_cmd = [sys.executable, "-m", "venv"]
        if not req_names:
            venv_cmd.append("--without-pip")
        code, out, timed_out = _run(venv_cmd + [venv], tmp, _minimal_env(home, None), SETUP_TIMEOUT)
        if code != 0:
            return ProofResult("UNVERIFIED", code, ("virtual environment could not be created",) + _log_lines(out, tmp))
        python = venv_python(venv)
        env = _minimal_env(home, venv)
        if req_names:
            assert wheelhouse is not None
            wheels = str(Path(wheelhouse).resolve())
            code, out, timed_out = _run(
                [python, "-m", "pip", "install", "--no-index", "--find-links", wheels, "-r", "requirements.txt"],
                work,
                env,
                SETUP_TIMEOUT,
            )
            if code != 0:
                return ProofResult(
                    "UNVERIFIED",
                    code,
                    ("dependencies could not be installed offline from the wheelhouse",) + _log_lines(out, tmp),
                )
        forward = None
        if on_line is not None:
            def forward(block: bytes) -> None:
                on_line(_log_lines(block.decode("utf-8", errors="replace"), tmp)[0] if block.strip(b"\r\n") else "")

        code, out, timed_out = _run([python, entry], work, env, timeout, forward)
        lines = _log_lines(out, tmp)
        if timed_out:
            return ProofResult("TIMED_OUT", None, lines + (f"killed after {timeout:g}s timeout",))
        return ProofResult("ALIVE" if code == 0 else "STILL_DEAD", code, lines)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
