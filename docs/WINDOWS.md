# Windows support for `prove`

## Problem
On Windows the dashboard run ended with "Resurrection failed (FAILURE): internal error while running the pipeline" at the `[prove]` stage, because `src/grimoire/verify.py` assumed POSIX.

## Change
- `venv_python()` returns `Scripts\python.exe` on Windows and `bin/python` elsewhere.
- `_minimal_env` on Windows passes `SYSTEMROOT`, `TEMP`, `TMP` (the private temp dir), `USERPROFILE`, and a `PATH` of the venv `Scripts` dir plus `System32` and the Windows dir. POSIX values are unchanged.
- Child processes start with `CREATE_NEW_PROCESS_GROUP` on Windows and are killed with `taskkill /T /F` (then `proc.kill()`). POSIX still uses `start_new_session` and `os.killpg`.
- The dashboard `error` event now reads `internal error: <ExceptionClass>: <short message>` (absolute paths replaced by `<path>`, truncated to 120 characters). The full traceback still goes to stderr.
- CI runs on a matrix of `ubuntu-latest` and `windows-latest` (`fail-fast: false`), with `shell: bash` for steps.
- `.gitattributes` keeps `tests/golden` and `samples` as LF so byte-exact fixtures match under `autocrlf`.
- Symlink tests skip when the OS refuses to create symlinks.

## Verification status
- Linux: the full pytest suite passes, including new mocked-platform tests of the Windows branches (`tests/unit/test_verify_windows.py`).
- Windows: not verified locally. Only the `windows-latest` CI job can show whether the suite and an end-to-end prove pass. See the pull request for its results.
