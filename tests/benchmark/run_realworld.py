"""Optional, developer-only real-world trial. Never run by CI or pytest.

Reproduce with: python tests/benchmark/run_realworld.py

Fetches three public Python 2 repositories at pinned commits into a temporary directory,
runs the engine on them and prints the same tables as docs/REALWORLD.md (the "After"
columns, measured on the current engine). This script needs the network; the engine does
not. When the sources cannot be fetched it prints a message and exits 0.

Sources are fetched with git (init, remote add, shallow fetch of the SHA, checkout) and,
if git fails, from a codeload.github.com tarball of the same commit. Nothing is written
inside this repository, and the fetched sources are never modified.
"""

from __future__ import annotations

import collections
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

REPOS = (
    ("Programming-Collective-Intelligence", "arthur-e", "569521d6b5b7a5b41950cca165920cc2732a4018"),
    ("Mining-the-Social-Web", "ptwobrussell", "994a6d5c48e90d6c9c6ea942d775d823722fef88"),
    ("pycrypto", "dlitz", "65b43bd4ffe2a48bdedae986b1a291f5a2cc7df7"),
)
GIT_TIMEOUT = 300
RUN_TIMEOUT = 1800


def _git(args: list[str], cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, timeout=GIT_TIMEOUT,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def fetch_git(owner: str, name: str, sha: str, dest: Path) -> None:
    dest.mkdir(parents=True)
    _git(["init", "-q"], dest)
    _git(["remote", "add", "origin", f"https://github.com/{owner}/{name}"], dest)
    _git(["fetch", "-q", "--depth", "1", "origin", sha], dest)
    _git(["checkout", "-q", "FETCH_HEAD"], dest)


def fetch_tarball(owner: str, name: str, sha: str, dest: Path) -> None:
    url = f"https://codeload.github.com/{owner}/{name}/tar.gz/{sha}"
    archive = dest.parent / f"{name}.tar.gz"
    with urllib.request.urlopen(url, timeout=120) as resp, open(archive, "wb") as fh:  # noqa: S310
        shutil.copyfileobj(resp, fh)
    extract = dest.parent / f"{name}-extract"
    with tarfile.open(archive) as tar:
        tar.extractall(extract, filter="data")
    (top,) = list(extract.iterdir())
    top.rename(dest)


def fetch(owner: str, name: str, sha: str, dest: Path) -> bool:
    try:
        fetch_git(owner, name, sha, dest)
        return True
    except (OSError, subprocess.SubprocessError):
        shutil.rmtree(dest, ignore_errors=True)
    try:
        fetch_tarball(owner, name, sha, dest)
        return True
    except (OSError, ValueError, tarfile.TarError):
        shutil.rmtree(dest, ignore_errors=True)
        return False


def grimoire_json(args: list[str]) -> dict:
    proc = subprocess.run([sys.executable, "-m", "grimoire", *args, "--json"], cwd=ROOT,
                          capture_output=True, text=True, timeout=RUN_TIMEOUT,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    return json.loads(proc.stdout)


def compile_counts(out: Path) -> tuple[int, int]:
    total = sum(1 for p in out.rglob("*.py") if ".grimoire-backup" not in p.relative_to(out).parts)
    proc = subprocess.run([sys.executable, "-m", "compileall", "-q", "-x", r"\.grimoire-backup", str(out)],
                          capture_output=True, text=True, timeout=RUN_TIMEOUT)
    bad = sum(1 for line in (proc.stdout + proc.stderr).splitlines() if line.startswith("*** Error"))
    return total - bad, total


def rule_counts(report: dict) -> collections.Counter:
    return collections.Counter(f["rule_id"] for f in report["findings"])


def measure(name: str, src: Path, work: Path) -> dict:
    out = work / f"{name}-out"
    pre = grimoire_json(["autopsy", str(src)])
    grimoire_json(["revive", str(src), "--output", str(out)])
    post = grimoire_json(["autopsy", str(out)])
    ok, total = compile_counts(out)
    return {"name": name, "pre": rule_counts(pre), "post": rule_counts(post), "ok": ok, "total": total}


def render(results: list[dict]) -> str:
    lines = [
        "| Repository | After pre -> post | Compiles after |",
        "|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['name']} | {sum(r['pre'].values())} -> {sum(r['post'].values())} "
                     f"| {r['ok']}/{r['total']} |")
    lines += ["", "### Per-rule counts (pre -> post)"]
    for r in results:
        lines += ["", r["name"], "", "| Rule | After |", "|---|---|"]
        for rule in sorted(r["pre"], key=lambda k: (-r["pre"][k], k)):
            lines.append(f"| {rule} | {r['pre'][rule]} -> {r['post'].get(rule, 0)} |")
    return "\n".join(lines)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="grimoire-realworld-") as tmp:
        work = Path(tmp)
        sources: list[tuple[str, Path]] = []
        for name, owner, sha in REPOS:
            dest = work / name
            if not fetch(owner, name, sha, dest):
                print(f"skipped: could not fetch {owner}/{name} (no network?)")
                return 0
            sources.append((name, dest))
        print(render([measure(name, src, work) for name, src in sources]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
