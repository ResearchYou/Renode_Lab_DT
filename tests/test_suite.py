"""The grader's host-suite cases: every expectation agrees with the model, what is enumerated,
what is drawn anew, and the lines of results.json."""
import random
import sys
from collections import Counter
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]

import suite  # noqa: E402
import yard  # noqa: E402
from labkit import hostjudge  # noqa: E402

LEVELS = (1, 2)


def of(cases, call):
    return [c for c in cases if c.call == call]


def free(mask):
    return {s: bool(mask & yard.SEC_BIT[s]) for s in yard.SECTIONS}


def agrees(case, value):
    """Does the case accept `value`?"""
    return case.expect((value,)) if callable(case.expect) else value == case.expect


@pytest.mark.parametrize("level", LEVELS)
def test_conflict_need_and_admits_are_enumerated(level):
    cases = suite.cases(random.Random(1), level)
    assert len({c.id for c in cases}) == len(cases)
    assert [c.args for c in of(cases, "conflict")] == list(product(range(1, 9), repeat=2))
    for c in of(cases, "conflict"):
        want = yard.conflict(*c.args)
        assert agrees(c, int(want)) and not agrees(c, int(not want))
        assert agrees(c, 0x40) == want          # any nonzero value is yes
    assert [c.args for c in of(cases, "points_need")] == list(product(range(1, 9), (0, 1)))
    for c in of(cases, "points_need"):
        want = yard.points_need(c.args[0], yard.POINTS[c.args[1]])
        assert [v for v in range(4) if agrees(c, v)] == [want]
    assert [c.args for c in of(cases, "admits")] == list(product(range(1, 9), range(64)))
    for c in of(cases, "admits"):
        want = yard.admits(c.args[0], free(c.args[1]))
        assert agrees(c, 2) == want and agrees(c, 0) != want


@pytest.mark.parametrize("level", LEVELS)
def test_aspect_cases(level):
    cases = of(suite.cases(random.Random(2), level), "aspect")
    for c in cases:
        route, n1, r1, n2, r2, mask = c.args
        assert 0 <= route <= 8 and 0 <= mask <= 63
        assert (n1, r1) in suite.HONEST and (n2, r2) in suite.HONEST
        want = yard.aspect(route, {"P1": (n1, r1), "P2": (n2, r2)}, free(mask)) != 0
        assert agrees(c, 1) == want and agrees(c, 0) != want
    fixed = {c.args for c in cases if not c.id.startswith("aspect_drawn")}
    for route in range(1, 9):
        owned = sum(yard.SEC_BIT[s] for s in yard.ROUTE_SECTIONS[route])
        for p1, p2 in product(suite.HONEST, repeat=2):
            for mask in [63, owned] + [63 & ~(1 << s) for s in range(6)]:
                assert (route, *p1, *p2, mask) in fixed
    for p1, p2 in product(suite.HONEST, repeat=2):
        assert (0, *p1, *p2, 63) in fixed
    count = Counter(c.id.split("-")[0] for c in cases)
    assert count["aspect_drawn"] == 200 and count["aspect_route0"] == 9
    assert count["aspect_free"] == 8 * 9 * 2
    assert count["aspect_own"] == 8 * 9 * 2 and count["aspect_other"] == 8 * 9 * 4


@pytest.mark.parametrize("level", LEVELS)
def test_each_run_draws_anew_and_only_the_drawn_cases(level):
    a, b = suite.cases(level=level), suite.cases(level=level)
    differ = {x.id.split("-")[0] for x, y in zip(a, b) if x.args != y.args}
    assert differ == {"aspect_drawn"}
    green = [c for c in a if c.id.startswith("aspect_drawn") and c.expect((1,))]
    assert green and len(green) < 100


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)


class Recorder:
    def __init__(self):
        self.rows = []

    def check(self, id_, title, ok, **more):
        self.rows.append((id_, title, ok, more))
        return ok


def verdict(values):
    """The suite judged on the answers of `values(case)`, without a process."""
    cases = suite.cases(random.Random(3), 1)
    return hostjudge.Verdict([hostjudge._judge_values(c, (values(c),)) for c in cases])


def test_at_most_twelve_rows_that_name_call_arguments_and_returned_value():
    out = Recorder()
    assert suite.check(out, verdict(lambda c: 7), "title") is False
    (id_, title, ok, more), = out.rows
    assert (id_, title, ok, more["group"]) == ("host-tests", "title", False, "build")
    lines = more["evidence"]
    assert len(suite.GROUPS) <= 12 and len(lines) == len(suite.GROUPS)
    need = next(x for x in lines if x.startswith("rl_points_need"))
    assert need == ("rl_points_need, every route and point: 0 of 16 right; first: points_need "
                    "returned 7, arguments route 1, point P1")
    for line in lines:
        assert "expect" not in line
        if "first:" in line:
            assert "returned 7, arguments " in line


def test_a_right_answer_everywhere_gives_rows_without_a_failure():
    def right(case):
        if case.call == "points_need":
            return case.expect
        return 1 if case.expect((1,)) else 0

    out = Recorder()
    assert suite.check(out, verdict(right), "title") is True
    assert not any("first:" in x for x in out.rows[0][3]["evidence"])
