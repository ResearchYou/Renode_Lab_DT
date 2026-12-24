"""docker/scripts/entrypoint.sh in a sandbox with stub build, run and grader scripts."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("bwrap"), reason="bwrap not available")
WRITES = "import sys; open('/workspace/output/results.json', 'w').write('{}'); sys.exit(%d)\n"


def run(tmp_path: Path, grader: str) -> subprocess.CompletedProcess:
    for name in ("scripts", "harness", "output"):
        (tmp_path / name).mkdir()
    shutil.copy(ROOT / "docker/scripts/entrypoint.sh", tmp_path / "scripts")
    for name in ("build_firmware.sh", "run_test.sh"):
        (tmp_path / "scripts" / name).write_text("#!/bin/sh\necho stub \"$@\"\n")
        (tmp_path / "scripts" / name).chmod(0o755)
    (tmp_path / "harness/lab_results.py").write_text(grader)
    (tmp_path / "output/results.json").write_text("left over from the last run")
    return subprocess.run(
        ["bwrap", "--tmpfs", "/", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
         "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--dev", "/dev",
         "--proc", "/proc", "--bind", str(tmp_path), "/workspace", "--setenv", "YK_SEED", "42",
         "/bin/bash", "/workspace/scripts/entrypoint.sh"], capture_output=True, text=True, check=False)


@pytest.mark.parametrize("code", [0, 1, 3])
def test_the_exit_code_is_the_graders(tmp_path, code):
    done = run(tmp_path, WRITES % code)
    assert done.returncode == code and "stub 42" in done.stdout


def test_a_grader_that_dies_is_a_void_run_and_not_a_fail(tmp_path):
    done = run(tmp_path, "1 / 0\n")
    assert done.returncode == 3 and "COULD NOT JUDGE" in done.stdout
