"""The MedPanel host-suite cases: every expectation agrees with trusted/model/panel.py, the
counts and required shapes, and each run draws fresh random values."""
import random
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))

import panel  # noqa: E402
import suite  # noqa: E402


def all_cases():
    return suite.cases(random.SystemRandom())


def test_expected_values_match_model():
    cases = all_cases()
    debounce = {}
    for case in cases:
        if case.call == "mp_decode_step":
            assert case.expect == panel.decode_step(*case.args), case.id
        elif case.call == "mp_priority":
            flags = [bool(x) for x in case.args]
            assert case.expect == panel.priority_idx(flags), case.id
        elif case.call == "mp_alarm_true":
            cond, flow, res, pressure, air, batt = case.args
            p = {"flow": flow, "res": res, "pressure": pressure, "air": air, "batt": batt}
            assert case.expect == int(panel.alarm_raw(panel.CONDS[cond], p)), case.id
        elif case.call == "debounce_init":
            assert case.args == () and case.expect == ()
            debounce[case.group] = panel.Debounce()
        elif case.call == "debounce_step":
            d = debounce[case.group]
            raw, now = case.args
            changed = d.step(raw, now)
            assert case.expect == (int(changed), int(d.stable)), case.id
        else:
            raise AssertionError(case.call)


def test_counts_and_argument_products():
    cases = all_cases()
    by_call = defaultdict(list)
    for c in cases:
        by_call[c.call].append(c)
    assert len({c.id for c in cases}) == len(cases)

    assert len(by_call["mp_decode_step"]) == 16
    assert {c.args for c in by_call["mp_decode_step"]} == {(a, b) for a in range(4) for b in range(4)}

    assert len(by_call["mp_priority"]) == 16
    assert {c.args for c in by_call["mp_priority"]} == {
        (a, b, c, d) for a in (0, 1) for b in (0, 1) for c in (0, 1) for d in (0, 1)}

    alarm = by_call["mp_alarm_true"]
    assert len(alarm) == 4 * 8
    positions = {"OCCL": 2, "AIR": 3, "RES": 1, "BAT": 4}  # index in args[1:]
    for cond in range(4):
        rows = [c for c in alarm if c.args[0] == cond]
        assert len(rows) == 8
        trip = panel.TRIP[panel.CONDS[cond]]
        col = positions[panel.CONDS[cond]]
        vals = [row.args[1:][col] for row in rows]
        assert trip - 1 in vals and trip in vals and trip + 1 in vals
        assert all(0 <= v <= {"OCCL": 500, "AIR": 120, "RES": 500, "BAT": 100}[panel.CONDS[cond]]
                   for v in vals)
        for other in panel.CONDS:
            if other == cond:
                continue
            oc = positions[other]
            others = [row.args[1:][oc] for row in rows]
            otrip = panel.TRIP[other]
            active = [v >= otrip if panel.DIRN[other] == "high" else v <= otrip for v in others]
            assert any(active) and not all(active), (cond, other)

    debounce_groups = defaultdict(list)
    for c in by_call["debounce_step"]:
        debounce_groups[c.group].append(c)
    assert len(debounce_groups) == 12
    assert len(by_call["debounce_init"]) == 12
    assert {c.group for c in by_call["debounce_init"]} == set(debounce_groups)

    exact30000 = exact29999 = bounce = 0
    for name, rows in debounce_groups.items():
        assert 8 <= len(rows) <= 20, name
        times = [c.args[1] for c in rows]
        assert times == sorted(times) and len(set(times)) == len(times), name
        assert all(0 <= t < 2**32 for t in times), name
        values = [(c.args[0], c.args[1], c.expect) for c in rows]
        changes = [i for i in range(len(values))
                   if values[i][0] != (values[i - 1][0] if i else 0)]
        if any(values[i][0] != (values[i - 1][0] if i else 0)
               and any(values[j][1] - values[i][1] == 30000
                       and values[j][0] == values[i][0] and values[j][2] == (1, values[i][0])
                       for j in range(i + 1, len(values)))
               for i in range(len(values))):
            exact30000 += 1
        for a, b in zip(changes, changes[1:]):
            if (values[b][1] - values[a][1] == 29999
                    and all(values[k][2][0] == 0 for k in range(a, b + 1))):
                exact29999 += 1
                break
        change_gaps = [values[b][1] - values[a][1] for a, b in zip(changes, changes[1:])]
        if sum(1 for g in change_gaps if 5000 <= g <= 20000) >= 5:
            bounce += 1
    assert exact30000 >= 3, exact30000
    assert exact29999 >= 3, exact29999
    assert bounce >= 3, bounce


def test_fresh_draw_per_call():
    a = all_cases()
    b = all_cases()
    ra = [c.args for c in a if c.call == "mp_alarm_true"]
    rb = [c.args for c in b if c.call == "mp_alarm_true"]
    assert ra != rb


def test_worked_examples_literals():
    assert panel.decode_step(0, 2) == 1
    assert panel.decode_step(2, 3) == 1
    assert panel.decode_step(3, 1) == 1
    assert panel.decode_step(1, 0) == 1
    assert panel.decode_step(2, 0) == -1
    assert panel.decode_step(0, 3) == 0
    assert panel.decode_step(1, 1) == 0
    p = {"flow": 60, "res": 500, "pressure": 450, "air": 0, "batt": 100}
    assert panel.alarm_raw("OCCL", p) is True
    p["pressure"] = 449
    assert panel.alarm_raw("OCCL", p) is False
    p = {"flow": 60, "res": 30, "pressure": 200, "air": 0, "batt": 100}
    assert panel.alarm_raw("RES", p) is True
    p["res"] = 31
    assert panel.alarm_raw("RES", p) is False
    p = {"flow": 60, "res": 500, "pressure": 200, "air": 70, "batt": 100}
    assert panel.alarm_raw("AIR", p) is True
    p = {"flow": 60, "res": 500, "pressure": 200, "air": 0, "batt": 15}
    assert panel.alarm_raw("BAT", p) is True
    assert panel.priority_idx([True, True, False, False]) == 0
    assert panel.priority_idx([False, False, True, False]) == 2
    assert panel.priority_idx([False, False, False, True]) == 3
    assert panel.priority_idx([False, False, False, False]) == -1
    assert panel.priority_idx([False, True, True, False]) == 1
    assert panel.priority_idx([False, False, True, True]) == 2
    d = panel.Debounce()
    assert d.step(1, 100_000) is False
    assert d.step(1, 129_999) is False
    assert d.step(1, 130_000) is True and d.stable == 1


def test_levels_share_the_same_cases():
    a = suite.cases(random.SystemRandom(), 1)
    b = suite.cases(random.SystemRandom(), 2)
    assert {c.call for c in a} == {c.call for c in b}
    for cases in (a, b):
        calls = defaultdict(int)
        for c in cases:
            calls[c.call] += 1
        assert calls["mp_decode_step"] == 16 and calls["mp_priority"] == 16
        assert calls["mp_alarm_true"] == 32 and calls["debounce_init"] == 12
        groups = {c.group for c in cases if c.call == "debounce_init"}
        assert len(groups) == 12
        for kind in ("exact30000", "exact29999", "bounce", "mixed"):
            assert sum(1 for g in groups if g.startswith(f"debounce-{kind}-")) == 3
    with pytest.raises(ValueError):
        suite.cases(random.SystemRandom(), 3)