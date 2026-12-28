"""The host suite on the level 1 stubs and on both references (gcc, one compile at a time)."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def suite(source: Path, tmp_path):
    env = dict(os.environ, SW_SRC=str(source), TMPDIR=str(tmp_path))
    return subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh")], env=env, capture_output=True, text=True)


def test_the_stubs_are_red(tmp_path):
    got = suite(ROOT / "firmware/src/watch_pure.c", tmp_path)
    assert got.returncode == 1 and got.stdout.splitlines()[-1] == "2 of 22 cases right"


@pytest.mark.parametrize("level", [1, 2])
def test_the_reference_is_green(tmp_path, level):
    got = suite(ROOT / f"reference/firmware-l{level}/src/watch_pure.c", tmp_path)
    assert got.returncode == 0 and got.stdout.splitlines()[-1] == "22 of 22 cases right"
    assert not got.stderr


def test_the_harness_catches_an_overflow_by_the_sentinel():
    conf = (ROOT / "firmware/prj.conf").read_text().splitlines()
    assert "CONFIG_STACK_SENTINEL=y" in conf and "CONFIG_MPU_STACK_GUARD=n" in conf


def test_no_worker_has_the_kernels_variables_below_its_stack():
    jobs = (ROOT / "firmware/src/jobs.c").read_text()
    assert "stacks, 2 * SW_WORKERS, WORKER_STACK" in jobs and "stacks[2 * w + 1]" in jobs
