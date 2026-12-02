"""Coverage benchmark: revive every fixture under corpus/ and print a deterministic table.

Reproduce with: python tests/benchmark/run_benchmark.py

Each fixture is copied to a temporary directory first, so the corpus is never touched.
All numbers come from the real engine: Report.before_findings versus Report.findings.
Node support is enabled for every fixture (package.json analysis is on).
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "corpus"
sys.path.insert(0, str(HERE.parents[1] / "src"))

from grimoire.models import Finding  # noqa: E402
from grimoire.revive import revive  # noqa: E402


@dataclass(frozen=True)
class Result:
    name: str
    before: tuple[Finding, ...]
    after: tuple[Finding, ...]

    @property
    def remaining(self) -> tuple[Finding, ...]:
        """Findings that still block (everything except INFO)."""
        return tuple(f for f in self.after if f.severity != "INFO")


def corpus_digest(root: Path = CORPUS) -> str:
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(path.relative_to(root).as_posix().encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def run(root: Path = CORPUS) -> list[Result]:
    results: list[Result] = []
    for fixture in sorted(p for p in root.iterdir() if p.is_dir()):
        tmp = tempfile.mkdtemp(prefix="grimoire-bench-")
        try:
            work = os.path.join(tmp, fixture.name)
            shutil.copytree(fixture, work)
            report = revive(work, node=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        results.append(Result(fixture.name, report.before_findings, report.findings))
    return results


def _classes(findings: tuple[Finding, ...]) -> str:
    auto = sum(1 for f in findings if f.repair_class == "AUTOMATIC")
    return f"{auto}/{len(findings) - auto}"


def render(results: list[Result]) -> str:
    """Markdown tables. This exact text is pasted into docs/STAGE6.md."""
    lines = [
        "| Fixture | Findings before | Findings after | Non-INFO after | Before AUTOMATIC/MANUAL | After AUTOMATIC/MANUAL |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        lines.append(
            f"| {r.name} | {len(r.before)} | {len(r.after)} | {len(r.remaining)} | "
            f"{_classes(r.before)} | {_classes(r.after)} |"
        )
    before = sum(len(r.before) for r in results)
    after = sum(len(r.after) for r in results)
    remaining = sum(len(r.remaining) for r in results)
    zero = sum(1 for r in results if not r.remaining)
    lines.append(f"| **Total** | {before} | {after} | {remaining} | | |")
    lines += ["", f"Fixtures with zero non-INFO findings after revive: {zero} of {len(results)}.", ""]
    lines.append("Findings left after revive:")
    lines.append("")
    lines.append("| Fixture | Rule | Severity | Class | Location | Reason |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for r in results:
        for f in r.after:
            reason = f.reason.replace("|", "\\|")
            lines.append(f"| {r.name} | {f.rule_id} | {f.severity} | {f.repair_class} | {f.file}:{f.line} | {reason} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(run()))
