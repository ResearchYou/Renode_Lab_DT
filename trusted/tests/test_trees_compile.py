"""Every firmware tree type-checks natively against the Zephyr stubs in zstub/.

This host has no Arm toolchain, so this is the only compile a mutant or a red-team tree gets
before a cluster run. It finds a wrong name, type or bracket; it does not link and it says
nothing about timing.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parents[1]
sys.path.insert(0, str(REPO / "trusted/tools"))
import matrix_rows  # noqa: E402
import mutant_tree  # noqa: E402

ROWS = list(matrix_rows.parse_expected(matrix_rows.EXPECTED.read_text()))
WHOLE = sorted(str(p.parent.relative_to(REPO)) for d in ("redteam", "accepted")
               for p in (REPO / d).glob("*/prj.conf"))
CC = shutil.which("cc")
pytestmark = pytest.mark.skipif(CC is None, reason="no native C compiler")


def type_check(tree: Path) -> None:
    for level in (1, 2):
        done = subprocess.run(
            [CC, "-std=gnu11", "-fsyntax-only", "-Wall", "-Werror", "-Wno-unused-function",
             "-Wno-unused-const-variable", f"-I{TESTS / 'zstub'}", f"-I{tree / 'include'}",
             f"-I{tree / 'src'}", f"-DCONFIG_HALO_LEVEL={level}",
             *map(str, sorted((tree / "src").glob("*.c")))], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("name", ROWS)
def test_mutant_tree_type_checks(name: str, tmp_path: Path) -> None:
    mutant_tree.make_tree(REPO, name, tmp_path / "fw")
    type_check(tmp_path / "fw")


@pytest.mark.parametrize("name", WHOLE)
def test_whole_tree_type_checks(name: str) -> None:
    type_check(REPO / name)


@pytest.mark.parametrize("name", WHOLE)
def test_whole_tree_keeps_the_wire_contract(name: str) -> None:
    """halo.h may lose a prototype; the frame layouts, ops and limits stay as shipped."""
    def contract(path: Path) -> list[str]:
        text = path.read_text().partition("/* frame.c */")[0]
        return [line for line in text.splitlines() if line.strip()]

    assert contract(REPO / name / "include/halo.h") == contract(
        REPO / "firmware/include/halo.h")
