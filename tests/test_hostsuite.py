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
def test_every_failing_case_line_says_expected_and_got(level):
    v = local_suite.verdict(STARTER[level], level, seed=2)
    assert v.failed
    for result in v.failed:
        assert result.detail.startswith("expected "), (level, result.id, result.detail)
        assert ", got " in result.detail, (level, result.id, result.detail)


def test_callable_and_tuple_expected_texts():
    import sys
    sys.path.insert(0, str(ROOT / "trusted/native"))
    import suite
    from labkit.hostjudge import CaseResult, Verdict
    cases = {c.id: c for c in suite.cases(2, random.Random(2))}
    shaped = suite._shape([cases["planner-high-charge-on"], cases["planner-eclipse-off"]],
                          Verdict([CaseResult("planner-high-charge-on", False, "planner returned 0, 1", (0, 1)),
                                   CaseResult("planner-eclipse-off", False, "planner returned 1, 1", (1, 1))]))
    assert shaped.results[0].detail == "expected 1, 1, got 0, 1"
    assert shaped.results[1].detail == "expected 0, 0, got 1, 1"
    l1 = {c.id: c for c in suite.cases(1, random.Random(2))}
    shaped = suite._shape([l1["parse-short"], l1["tc-bad-length-tiny"]],
                          Verdict([CaseResult("parse-short", False, "parse returned 0", (0,)),
                                   CaseResult("tc-bad-length-tiny", False, "tc returned 1, 0, 0, 0, 0", (1, 0, 0, 0, 0))]))
    assert shaped.results[0].detail == "expected six bytes are not a packet, got 0"
    assert shaped.results[1].detail.startswith("expected code 1 and the last accepted counter unchanged")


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
# level 1 has no planner: a patch that changes it is a level 2 design
ACCEPTED_L1 = [name for name in ACCEPTED if "src/planner.c" not in (ROOT / "accepted" / f"{name}.patch").read_text()]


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


# The three families the statement names (levels/2/problem/problem.md, "Energy planning"): each member
# changes only the reserve of the reference or of accepted/forward_planner.patch, or the threshold
# pair of accepted/gate_planner.patch.
FAMILY = {
    "forward_reserve_4": ("forward", {"#define RESERVE_U8 40": "#define RESERVE_U8 8"}),
    "forward_reserve_12": ("forward", {"#define RESERVE_U8 40": "#define RESERVE_U8 24"}),
    "forward_reserve_20": ("forward", {}),
    "forward_reserve_20_no_hysteresis": ("forward", {"#define HYSTERESIS_U8 2": "#define HYSTERESIS_U8 0"}),
    "forward_reserve_20_small_battery": ("forward", {"* 76 / 10000": "* 80 / 10000", "LOADS_W10 56": "LOADS_W10 58"}),
    "predictive_reserve_8": ("reference", {"#define RESERVE_U8 40": "#define RESERVE_U8 16"}),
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
    if design != "reference":
        subprocess.run(["patch", "-s", "-p1", "-d", str(tree),
                        "-i", str(ROOT / f"accepted/{design}_planner.patch")], check=True)
    source = tree / "src/planner.c"
    text = source.read_text()
    for old, new in replacements.items():
        assert old in text, (member, old)
        text = text.replace(old, new, 1)
    source.write_text(text)
    for seed in (2, 3, 4):
        verdict = local_suite.verdict(tree, 2, seed=seed)
        assert verdict.ok, (member, seed, [f"{r.id}: {r.detail}" for r in verdict.failed])


@pytest.mark.parametrize("copies, right", [("AB", True), ("A", False), ("B", False)])
def test_a_store_after_both_copies_were_lost_may_count_from_one_again(tmp_path, copies, right):
    """Three of six personas on cs15 took two damaged copies for a first boot, as the header says, and
    stored generation 1; the suite wanted 3. A repair of one copy only is still wrong."""
    tree = local_suite.reference_tree(2, tmp_path)
    source = tree / "src/record.c"
    text = source.read_text()
    for old, new in {"		return false;": "	{\n\t\tgeneration = 0;\n\t\treturn false;\n\t}",
                     **{f"	mram_write(MRAM_COPY_{c}, &out);\n": "" for c in "AB" if c not in copies}}.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    source.write_text(text)
    failed = {r.id for r in local_suite.verdict(tree, 2, seed=2).failed}
    assert ("record-repair-store" in failed) is not right
    assert (not failed) is right, failed


def test_no_planner_case_uses_a_charge_the_gauge_cannot_report():
    """The drawn charges, over the whole range they come from: 0 to 200 (100.0 %), and a low one so low
    that no planner with 8 points of reserve or more says yes, whatever it adds for 20 s of sun."""
    lows, highs = set(), set()
    for seed in range(2000):
        cases = {c.id: c.args for c in local_suite.suite.cases(2, random.Random(seed)) if c.call == "planner"}
        assert all(0 <= args[1] <= 200 for args in cases.values())
        lows.add(cases["planner-random-low-with-sun"][1])
        highs.add(cases["planner-random-high-on"][1])
    assert (min(lows), max(lows)) == (30, 85) and (min(highs), max(highs)) == (181, 200)
    gain = (4.5 - 1.6) * 20 * 110 / (8.0 * 3600) * 200      # nominal array, loads and battery, payload off, in u8
    assert max(lows) + gain < 92 + 28.8 + 16
