"""Collection must succeed for both the console script and python -m."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUARD = "GRIMOIRE_COLLECT_GUARD"


def _commands():
    cmds = [[sys.executable, "-m", "pytest"]]
    script = shutil.which("pytest", path=str(Path(sys.executable).parent))
    if script:
        cmds.append([script])
    return cmds


@pytest.mark.skipif(os.environ.get(GUARD) == "1", reason="avoid recursive collection")
@pytest.mark.parametrize("cmd", _commands(), ids=lambda c: Path(c[0]).name + (" -m" if "-m" in c else ""))
def test_collect_only_has_no_errors(cmd):
    env = dict(os.environ, **{GUARD: "1"})
    env.pop("PYTHONPATH", None)
    r = subprocess.run(cmd + ["--collect-only", "-q"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "error" not in r.stdout.lower().splitlines()[-1]
