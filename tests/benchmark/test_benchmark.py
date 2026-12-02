"""Coverage benchmark runner test. Numbers in docs/STAGE6.md must match the runner output."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_benchmark as bench  # noqa: E402

DOC = Path(__file__).resolve().parents[2] / "docs" / "STAGE6.md"
BEGIN = "<!-- benchmark:begin -->"
END = "<!-- benchmark:end -->"


def test_corpus_has_eight_fixtures_and_is_left_untouched():
    before = bench.corpus_digest()
    results = bench.run()
    assert len(results) == 8
    assert all(r.before for r in results)
    assert bench.corpus_digest() == before


def test_revive_reduces_total_findings():
    results = bench.run()
    assert sum(len(r.after) for r in results) < sum(len(r.before) for r in results)


def test_runner_is_deterministic():
    assert bench.render(bench.run()) == bench.render(bench.run())


def test_doc_matches_runner_output():
    text = DOC.read_text(encoding="utf-8")
    block = text.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n") + "\n"
    assert block == bench.render(bench.run())
