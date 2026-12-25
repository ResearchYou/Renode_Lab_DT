"""The mutation set is whole: every patch applies to the reference and has its row in EXPECTED."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
MUTATIONS = REPO / "trusted/mutations"
sys.path.insert(0, str(REPO / "trusted/tools"))
import check_bms  # noqa: E402

ROW = re.compile(r"^(\w+): always=(\S+) sometimes=(\S+)$", re.M)
ROWS = {name: (always, sometimes) for name, always, sometimes in ROW.findall((MUTATIONS / "EXPECTED").read_text())}
SURVIVORS = {"near_balance_5mv", "near_open_current_52a"}  # docs/INSTRUCTOR.md, "What no run offers"


def ids(cell: str) -> list[str]:
    return [] if cell == "-" else cell.split(",")


def test_every_patch_has_its_row() -> None:
    assert set(ROWS) == {p.stem for p in MUTATIONS.glob("*.patch")}


def test_rows_name_real_checks_and_only_the_known_survivors_survive() -> None:
    known = {"run-completes"} | {name for name, _fn in check_bms.CHECKS + check_bms.PHYSICS_CHECKS}
    assert {c for row in ROWS.values() for cell in row for c in ids(cell)} == known, "a check no mutant fails"
    assert {name for name, (always, _s) in ROWS.items() if not ids(always)} == SURVIVORS


@pytest.mark.parametrize("patch", sorted(MUTATIONS.glob("*.patch")), ids=lambda p: p.stem)
def test_patch_applies_to_the_reference(patch: Path, tmp_path: Path) -> None:
    if shutil.which("patch") is None:
        pytest.skip("no patch on this host")
    shutil.copytree(REPO / "reference/firmware", tmp_path / "fw")
    done = subprocess.run(["patch", "-s", "-p1", "-F0"], stdin=patch.open(), cwd=tmp_path / "fw",
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
