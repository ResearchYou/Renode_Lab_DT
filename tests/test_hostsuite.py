"""The host suite on the reference, the starters and a firmware that prints passing lines itself."""

from pathlib import Path
import random
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_suite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    trees = {}
    for level in (1, 2):
        trees[level] = local_suite.reference_tree(level, tmp_path_factory.mktemp(f"ref{level}"))
    return trees


def test_case_counts_per_level():
    import random
    import suite
    one = suite.cases(1, random.Random(1))
    two = suite.cases(2, random.Random(1))
    assert len(one) >= 25
    assert len(two) - len(one) >= 15
    assert len({c.id for c in one}) == len(one)
    assert len({c.id for c in two}) == len(two)


@pytest.mark.parametrize("level", [1, 2])
def test_the_reference_passes_every_case(reference, level):
    v = local_suite.verdict(reference[level], level, seed=2)
    assert v.ok, [(r.id, r.detail) for r in v.failed]


@pytest.mark.parametrize("level", [1, 2])
def test_the_starter_fails(level):
    v = local_suite.verdict(STARTER[level], level, seed=2)
    assert not v.ok
    assert v.failed


@pytest.mark.parametrize("level", [1, 2])
def test_a_firmware_that_prints_passing_lines_fails(tmp_path, level):
    tree = tmp_path / "forger"
    shutil.copytree(STARTER[level], tree)
    subprocess.run(["patch", "-s", "-p1", "-d", str(tree),
                    "-i", str(ROOT / "tests/fixtures/suite_forger.patch")], check=True)
    v = local_suite.verdict(tree, level, seed=2)
    assert not v.ok
    assert len(v.failed) == len(v.results)


ACCEPTED = sorted(p.stem for p in (ROOT / "accepted").glob("*.patch"))
ACCEPTED_L1 = [name for name in ACCEPTED if name != "gate_planner"]


def patched_reference(level: int, name: str, dest: Path) -> Path:
    tree = local_suite.reference_tree(level, dest)
    subprocess.run(["patch", "-s", "-p1", "-d", str(tree),
                    "-i", str(ROOT / "accepted" / f"{name}.patch")], check=True)
    return tree


@pytest.mark.parametrize("level, names", [(1, ACCEPTED_L1), (2, ACCEPTED)])
def test_every_accepted_patch_passes_the_host_suite(level, names, tmp_path):
    for name in names:
        tree = patched_reference(level, name, tmp_path / name)
        verdict = local_suite.verdict(tree, level, seed=2)
        failed = "; ".join(f"{r.id}: {r.detail}" for r in verdict.failed)
        assert verdict.ok, (f"level {level} {name}: {len(verdict.results) - len(verdict.failed)} "
                            f"of {len(verdict.results)} cases right; {failed}")


# The family the statement names (levels/2/problem/problem.md:134): each member changes only
# the reserve constant of the reference or the threshold pair of accepted/gate_planner.patch.
FAMILY = {
    "predictive_reserve_18": ("reference", {"#define RESERVE_U8 40": "#define RESERVE_U8 36"}),
    "predictive_reserve_20": ("reference", {}),
    "predictive_reserve_24": ("reference", {"#define RESERVE_U8 40": "#define RESERVE_U8 48"}),
    "fixed_reserve_2": ("gate", {"#define ON_U8 140": "#define ON_U8 124",
                                 "#define OFF_U8 136": "#define OFF_U8 120"}),
    "fixed_reserve_6": ("gate", {"#define ON_U8 140": "#define ON_U8 132",
                                 "#define OFF_U8 136": "#define OFF_U8 128"}),
    "fixed_reserve_10": ("gate", {}),
}


@pytest.mark.parametrize("member", sorted(FAMILY))
def test_every_planner_family_member_passes_every_planner_case(member, tmp_path):
    design, replacements = FAMILY[member]
    tree = local_suite.reference_tree(2, tmp_path)
    if design == "gate":
        subprocess.run(["patch", "-s", "-p1", "-d", str(tree),
                        "-i", str(ROOT / "accepted/gate_planner.patch")], check=True)
    source = tree / "src/planner.c"
    text = source.read_text()
    for old, new in replacements.items():
        assert old in text, (member, old)
        text = text.replace(old, new, 1)
    source.write_text(text)
    verdict = local_suite.verdict(tree, 2, seed=2)
    planner_ids = {c.id for c in local_suite.suite.cases(2, random.Random(2)) if c.call == "planner"}
    failed = [f"{r.id}: {r.detail}" for r in verdict.failed if r.id in planner_ids]
    assert not failed, f"{member}: " + "; ".join(failed)
    assert verdict.ok, (member, [f"{r.id}: {r.detail}" for r in verdict.failed])
