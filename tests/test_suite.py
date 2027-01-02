"""The grader's host-suite cases: the named corners, what is drawn anew, what a line says, and
what becomes of a function that crashes, never returns or writes past its arrays."""
import dataclasses
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(ROOT / "trusted" / "native"), str(ROOT / "tests"), str(KIT)]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402
from test_host_designs import PURE, build, judged  # noqa: E402

DRAWN = ("power-", "mean-drawn-", "track-", "ends-", "stage-")


def of(cases, call):
    return [c for c in cases if c.call == call]


def test_the_named_corners():
    for level in (1, 2):
        cases = suite.cases(random.Random(1), level)
        assert len({c.id for c in cases}) == len(cases)
        assert {c.args for c in of(cases, "counts")} == {
            (raw, full) for raw in (0, 1, 2, 1000, 2047, 2048, 3000, 4094, 4095)
            for full in (60000, 2000, 20000)}
        assert {c.args[2] for c in of(cases, "mean")} == {1, 2, 32, 64}
        stages = {c.args for c in of(cases, "stage")}
        assert {(0, 14399), (0, 14400), (1, 14200), (1, 14199)} <= stages
        assert {c.args[0] for c in of(cases, "stage")} == {0, 1}
        assert {c.args[4] for c in of(cases, "step")} >= {0, 950}
        for c in of(cases, "step"):
            assert c.args[5] in (1, -1) and 1 <= c.args[6] <= 10 and 0 <= c.args[4] <= 950


def test_one_row_per_group_at_most_eight():
    assert len(suite.GROUPS) <= 8
    cases = suite.cases(random.Random(1))
    assert {c.group for c in cases} == set(suite.GROUPS)


def test_both_rules_agree_on_every_track_case():
    for seed in range(30):
        for c in of(suite.cases(random.Random(seed)), "step"):
            v0, i0, v1, i1, _, last, _ = c.args
            power = v1 * i1 - v0 * i0
            slope = v1 * (i1 - i0) + i1 * (v1 - v0)
            assert power * slope > 0 and (v1 - v0) * last < 0 and abs(v1 - v0) >= 150


def test_drawn_cases_are_drawn_anew():
    a, b = suite.cases(), suite.cases()
    for prefix in DRAWN:
        assert [c.args for c in a if c.id.startswith(prefix)] != [
            c.args for c in b if c.id.startswith(prefix)], prefix
    assert [c.args for c in a if c.id.startswith("counts-")] == [
        c.args for c in b if c.id.startswith("counts-")]


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)


class Recorder:
    def check(self, id_, title, ok, **more):
        self.row = (id_, title, ok, more)
        return ok


def test_the_row_names_call_arguments_and_returned_value_and_no_expected_one(tmp_path):
    work = build(tmp_path, ROOT / "firmware/src/hc_pure.c")
    cases = suite.cases(random.Random(3))
    out = Recorder()
    assert suite.check(out, judged(work, cases), cases, "title") is False
    id_, title, ok, more = out.row
    assert (id_, title, ok, more["group"]) == ("host-tests", "title", False, "build")
    lines = more["evidence"]
    assert len(lines) == len(suite.GROUPS)
    for line in lines:
        assert "first: " in line and "returned " in line and "arguments " in line
        assert "expected" not in line


BAD = {
    "crash": ("\t\tuw += (int64_t)mv[k] * ma[k];\n",
              "\t\tuw += (int64_t)mv[k] * ma[k] + *(volatile int *)0;\n",
              "mean", "killed by signal 11"),
    "hang": ("\tfor (int k = 0; k < n; k++)\n", "\tfor (volatile int k = 0; k >= 0;)\n",
             "mean", "no answer in time"),
    "writes_past_mv": ("\treturn (int)((uw + 500LL * n)",
                       "\t((int *)mv)[n] = 0;\n\treturn (int)((uw + 500LL * n)",
                       "mean", "returned "),
    "writes_past_dir": ("\t\t*dir = -*dir;\n\tduty", "\t\t*dir = -*dir;\n\tdir[1] = 7;\n\tduty",
                        "track", "returned "),
}


@pytest.mark.parametrize("name", BAD)
def test_a_bad_function_fails_with_a_sentence(tmp_path, name):
    old, new, group, says = BAD[name]
    text = (PURE / "right_a.c").read_text()
    assert text.count(old) >= 1
    source = tmp_path / f"{name}.c"
    source.write_text(text.replace(old, new, 1))
    work = build(tmp_path, source, flags=())
    cases = [dataclasses.replace(c, timeout_s=0.5) for c in suite.cases(random.Random(4))]
    verdict = judged(work, cases)
    assert {r.id.split("-")[0] for r in verdict.failed} >= {group}
    line = next(x for x in suite.lines(verdict, cases) if x.startswith(suite.GROUPS[group]))
    assert says in line and "arguments " in line, line
