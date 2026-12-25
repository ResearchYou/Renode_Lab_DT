"""The mutant set is complete and consistent; which checks each mutant fails is host_twin.py --mutations."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin

PATCHES = sorted(host_twin.MUTATIONS.glob("*.patch"))


def expected(level: str = "1") -> dict[str, tuple[set[str], set[str]]]:
    """The lines before any [level N] section and those of the level's own."""
    table = {}
    section = level
    for raw in (host_twin.MUTATIONS / "EXPECTED").read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if line.startswith("[level "):
            section = line[len("[level "):-1]
        elif line and section == level and not line.startswith("host-suite:"):
            if "class=red-team" in line or line.split()[1] == "pass":
                continue
            name, always, sometimes = line.split()[:3]
            table[name.rstrip(":")] = tuple(
                set(field.split("=", 1)[1].split(",")) - {"-"} for field in (always, sometimes))
    return table


def all_checks() -> set[str]:
    lines = (host_twin.ROOT / "scenario.yaml").read_text().split("\nchecks:\n")[1].splitlines()
    ids = []
    for line in lines:
        if not line.startswith("  - "):
            break
        ids.append(line[4:].strip())
    return set(ids)


def test_expected_names_every_patch_and_only_known_checks() -> None:
    table = expected()
    assert set(table) == set(expected("2")) == {patch.stem for patch in PATCHES}
    assert set().union(*(always | sometimes for always, sometimes in table.values())) <= all_checks()


def test_every_red_team_tree_has_a_row_at_level_1() -> None:
    level_1 = (host_twin.MUTATIONS / "EXPECTED").read_text().split("[level 1]")[1].split("[level 2]")[0]
    rows = {line.split(":")[0] for line in level_1.splitlines() if "class=red-team" in line}
    folder = host_twin.ROOT / "redteam"
    trees = {path.name for path in folder.iterdir() if path.is_dir()} - {"attacks"}
    assert rows == trees | {path.stem for path in (folder / "attacks").glob("*.patch")}


def test_the_hostile_build_file_applies_to_the_starter(tmp_path: Path) -> None:
    shutil.copytree(host_twin.ROOT / "firmware", tmp_path / "fw")
    subprocess.run(["git", "apply", str(host_twin.ROOT / "redteam/attacks/build_reaches_out.patch")], cwd=tmp_path / "fw",
                   check=True, env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(tmp_path)})


def test_every_check_has_a_mutant_that_fails_it_at_every_phase() -> None:
    # trusted-inputs is about the build, not the firmware: trusted/tools/tests/test_build_plc.py
    assert all_checks() - set().union(*(always for always, _ in expected().values())) == {"trusted-inputs"}


@pytest.mark.parametrize("patch", PATCHES, ids=lambda patch: patch.stem)
def test_patch_applies_to_its_base(patch: Path, tmp_path: Path) -> None:
    shutil.copytree(host_twin.base_tree(patch.stem), tmp_path / "fw")
    subprocess.run(["git", "apply", str(patch)], cwd=tmp_path / "fw", check=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(tmp_path)})
