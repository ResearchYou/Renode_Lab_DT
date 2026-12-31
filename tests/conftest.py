import gzip
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / part) for part in ("trusted/tools", "trusted/model", "trusted/native")] + [str(KIT)]

import bus  # noqa: E402

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session")
def excerpt():
    """The first 3.8 s of a flown log (bn03-q1a, l1s1-plain) and its plan cut to that length."""
    with gzip.open(DATA / "l1s1-excerpt.bus.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, bus.load_plan(DATA / "l1s1-excerpt.plan.json")
