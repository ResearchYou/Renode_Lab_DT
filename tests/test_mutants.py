"""Every mutant patch applies to its level's reference and changes the student's files alone."""
import re
import subprocess
from pathlib import Path

import grade
import pytest

ROOT = Path(__file__).resolve().parents[1]
PATCHES = sorted((ROOT / "trusted/mutations").glob("l*/*.patch"))


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_a_mutant_patch_applies_and_changes_student_files_only(patch, tmp_path):
    level = int(patch.parent.name[1:])
    files = re.findall(r"^\+\+\+ b/(\S+)", patch.read_text(), flags=re.M)
    assert files and set(files) <= set(grade.STUDENT_FILES[level])
    for name in files:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes((ROOT / f"reference/firmware-l{level}" / name).read_bytes())
    # outside a repository, where git apply takes the paths as they are
    done = subprocess.run(["git", "apply", "--check", "-v", str(patch)], cwd=tmp_path, capture_output=True, text=True,
                          env={"GIT_CEILING_DIRECTORIES": str(tmp_path.parent), "PATH": "/usr/bin:/bin"})
    assert done.returncode == 0 and "Skipped" not in done.stderr, done.stderr


@pytest.mark.parametrize("level,extra", [
    (2, ["bad_crc_accepted_on_target", "jump_to_nowhere", "loop_late", "poll_yield", "reset_loop_late", "spin", "tick_changed"]),
    (3, ["jump_to_nowhere", "loop_late", "plan_offsets_rotated", "plan_offsets_rotated_on_target", "poll_yield", "reset_loop_late", "spin"])])
def test_every_mutant_of_a_level_has_a_patch_and_an_expected_line(level, extra):
    import corridor
    from labkit.matrix import parse_expected

    names = sorted([row[0] for row in corridor.MUTANTS[level]] + extra + ["grid_edge", "ranges_high", "ranges_low"])
    assert sorted(p.stem for p in (ROOT / f"trusted/mutations/l{level}").glob("*.patch")) == names
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(level))
    assert set(names) <= set(expected.mutants)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_pack_holds_every_row_of_expected(level, tmp_path):
    import pack
    from labkit.matrix import parse_expected

    count = pack.write_pack(level, tmp_path / "pack", (3,))
    rows = [line.split("\t") for line in (tmp_path / "pack/ROWS.tsv").read_text().splitlines()]
    assert len(rows) == count and all((tmp_path / "pack" / tree / "CMakeLists.txt").is_file() for _, tree, _ in rows)
    expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(level))
    assert {label.split("@")[0] for label, _, _ in rows} == set(expected.mutants) | {"reference"}
