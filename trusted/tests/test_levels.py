"""The size of the task, the patches and the table of what they fail."""
import difflib
import re
import subprocess
from pathlib import Path

import pytest

from labkit import matrix

ROOT = Path(__file__).resolve().parents[2]
AGENT = "src/ota_agent.c"
PATCHES = sorted([*ROOT.glob("trusted/mutations/*.patch"), *ROOT.glob("redteam/*.patch"), *ROOT.glob("accepted/*.patch")])
EXPECTED = ROOT / "trusted/mutations/EXPECTED"


def test_level_1_is_at_most_250_typed_lines() -> None:
    starter, reference = ((ROOT / tree / AGENT).read_text().splitlines() for tree in ("firmware", "reference/firmware"))
    diff = list(difflib.unified_diff(starter, reference, n=0, lineterm=""))[2:]
    assert 0 < sum(1 for line in diff if line[0] in "+-" and line[1:].strip()) <= 250


def test_starter_differs_from_the_reference_in_the_agent_only() -> None:
    files = {tree: {p.relative_to(ROOT / tree) for p in (ROOT / tree).rglob("*") if p.is_file()} for tree in ("firmware", "reference/firmware")}
    assert files["firmware"] == files["reference/firmware"] == {Path(AGENT)}


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: p.stem)
def test_patch_applies_to_the_reference(patch: Path, tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / AGENT).write_bytes((ROOT / "reference/firmware" / AGENT).read_bytes())
    done = subprocess.run(["patch", "-p1", "--fuzz=0", "-i", str(patch)], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_every_patch_has_a_row_and_every_row_a_patch() -> None:
    rows = matrix.parse_expected(EXPECTED.read_text(), "1").mutants
    assert {p.stem for p in PATCHES} == set(rows) - {"reference", "starter"}
    assert all(rows[p.stem].declared == "red-team" for p in PATCHES if p.parent.name == "redteam")
    assert all(rows[p.stem].declared == "solution" for p in PATCHES if p.parent.name == "accepted")


def test_checks_have_the_same_names_everywhere() -> None:
    import check_skypatch
    import yaml

    table = re.findall(r'^    "([a-z-]+)": \("', (ROOT / "trusted/harness/grade.py").read_text(), re.M)
    scenario = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    statement = re.findall(r"^\| `([a-z-]+)` \| \d", (ROOT / "ide/problem/problem.md").read_text(), re.M)
    assert table == scenario["checks"] == statement
    assert [c.__name__.replace("_", "-") for c in check_skypatch.CHECKS] == table[3:]
    rows = matrix.parse_expected(EXPECTED.read_text(), "1").mutants
    assert set().union(*(r.always | r.sometimes for r in rows.values())) <= set(table)
    assert set(table) - rows["starter"].always == set(scenario["baseline"][1])
