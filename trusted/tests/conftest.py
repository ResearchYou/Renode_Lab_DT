"""Paths of the grader's modules, and shifts of the host twin that several tests read."""
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = os.environ.get("LABKIT_DIR") or next((str(p) for p in (
    ROOT / "factory/kit", Path.home() / "Renode_Lab_DT-factory/factory/kit", Path("/opt/labkit")) if p.is_dir()), "")
sys.path[:0] = [KIT, *(str(ROOT / "trusted" / part) for part in ("harness", "tools", "common", "native", "twin"))]

import host_matrix  # noqa: E402
import host_twin  # noqa: E402


@pytest.fixture(scope="session")
def shifts(tmp_path_factory):
    """shifts(level, tree=None, seed=11): the logs of a shift, made once; do not change them."""
    made = {}

    def get(level, tree=None, seed=11):
        key = (level, tree or host_matrix.TREES[level], seed)
        if key not in made:
            made[key] = host_twin.simulate(ROOT / key[1], tmp_path_factory.mktemp("shift") / "logs", seed, level)
        return made[key]
    return get


@pytest.fixture
def shift(shifts, tmp_path):
    """A level 3 shift of the reference that the test may change."""
    return Path(shutil.copytree(shifts(3), tmp_path / "logs"))
