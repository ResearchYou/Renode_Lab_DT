"""The starter of each level: how much is left to write, and what it already passes."""

from __future__ import annotations

import difflib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_phase import load_gen_resc, renode_run

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "reference/tools"))
import make_level  # noqa: E402

STARTER, REFERENCE = REPO / "firmware", REPO / "reference/firmware"


def changed_lines(starter: Path) -> int:
    total = 0
    for path in sorted(REFERENCE.glob("src/*.[ch]")):
        diff = difflib.unified_diff((starter / "src" / path.name).read_text().splitlines(),
                                    path.read_text().splitlines(), n=0, lineterm="")
        total += sum(line[0] in "+-" and line[:3] not in ("+++", "---") for line in diff)
    return total


def test_level_1_leaves_at_most_250_lines_in_one_file(tmp_path: Path) -> None:
    make_level.make(1, STARTER, REFERENCE, tmp_path / "l1")
    assert 100 < changed_lines(tmp_path / "l1") <= 250
    differ = [p.name for p in REFERENCE.glob("src/*.[ch]") if p.read_text() != (tmp_path / "l1/src" / p.name).read_text()]
    assert sorted(differ) == ["bms.c", "proto.c"]  # bms.c: its first comment line only
    text = (tmp_path / "l1/src/proto.c").read_text()
    assert [n for n in (5, 6, 7, 8) if f"/* TODO {n}: " in text] == [5, 6, 7]


def test_level_2_is_the_starter_as_it_is(tmp_path: Path) -> None:
    make_level.make(2, STARTER, REFERENCE, tmp_path / "l2")
    for path in STARTER.rglob("*.[ch]"):
        assert (tmp_path / "l2" / path.relative_to(STARTER)).read_bytes() == path.read_bytes()


@pytest.mark.parametrize("level", [1, 2])
def test_the_baseline_is_what_the_starter_passes_in_the_twin(tmp_path: Path, level: int) -> None:
    if shutil.which("cc") is None:
        pytest.skip("no C compiler on this host")
    load_gen_resc()  # puts the host labkit tree on sys.path
    import lab_results

    make_level.make(level, STARTER, REFERENCE, tmp_path / "fw")
    done = subprocess.run(["sh", REPO / "trusted/tools/host_twin/twin.sh", tmp_path / "fw", "50000", tmp_path / "logs"],
                          capture_output=True, text=True, check=False)
    passed = [line.split(":")[0] for line in done.stdout.splitlines() if ": PASS" in line]
    assert passed == lab_results.STARTER_BASELINE[level][1:], done.stdout + done.stderr
    # the first of the baseline: with the starter every trusted node logs to the end of the run
    ending = json.loads(Path(renode_run(tmp_path, planned_seconds=41.05)).read_text())
    assert lab_results.completion.judge(ending, lab_results.trusted_logs(tmp_path / "logs")).complete


def test_both_images_take_the_starter_of_the_level() -> None:
    for name in ("Dockerfile", "Dockerfile.ide"):
        text = (REPO / "docker" / name).read_text()
        final = text[text.index("AS starter"):].split("\nFROM ")[1]
        assert "make_level.py" in text and "--from=starter" in final and "reference" not in final.replace(
            "The reference solution is\n# not copied", "")
