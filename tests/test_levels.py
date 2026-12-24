"""The three levels: starters, solutions, sizes and what is judged."""

from __future__ import annotations

import difflib
import shutil
from pathlib import Path

import pytest

from host_twin import REFERENCE, ROOT, failed_checks, run_twin

LEVELS = ROOT / "firmware_levels"
SOLUTION = REFERENCE / "ghost_protocol.c"
CASES = {
    1: (LEVELS / "level1.c", ROOT / "reference/level1/ghost_protocol.c", 7),
    2: (LEVELS / "level2.c", SOLUTION, 10),
    3: (ROOT / "firmware/ghost_protocol.c", SOLUTION, 10),
}
README = (LEVELS / "README.md").read_text(encoding="utf-8")


def tree(source: Path, target: Path) -> Path:
    shutil.copytree(REFERENCE, target)
    shutil.copy2(source, target / "ghost_protocol.c")
    return target


@pytest.mark.parametrize("level", CASES)
def test_solution_passes_and_starter_fails(level: int, tmp_path: Path) -> None:
    starter, solution, checks = CASES[level]
    good = run_twin(tree(solution, tmp_path / "good"), tmp_path / "a", level=level)
    assert failed_checks(good) == []
    assert len(good["checks"]) == checks
    bad = run_twin(tree(starter, tmp_path / "bad"), tmp_path / "b", level=level)
    assert "protocol_persistence_and_endurance_suite" in failed_checks(bad)
    assert bad["void"] is False


@pytest.mark.parametrize("level", CASES)
def test_size_is_the_one_in_the_readme(level: int) -> None:
    starter, solution, _ = CASES[level]
    diff = difflib.unified_diff(
        starter.read_text().splitlines(), solution.read_text().splitlines(), n=0
    )
    added = sum(line.startswith("+") and not line.startswith("+++") for line in diff)
    row = next(line for line in README.splitlines() if line.startswith(f"| {level} |"))
    assert row.rstrip(" |").endswith(f"| {added}")
    assert level == 3 or added <= 250


def test_images_take_the_level_as_a_build_argument() -> None:
    for name in ("Dockerfile", "Dockerfile.ide"):
        text = (ROOT / "docker" / name).read_text(encoding="utf-8")
        assert "ARG GHOSTTAG_LEVEL=3" in text
        assert "level${GHOSTTAG_LEVEL}.c" in text
