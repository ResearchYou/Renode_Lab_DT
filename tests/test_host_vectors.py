"""Every expected value in firmware/tests/test_pure.c is recomputed from trusted/model/panel.py."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))

import panel  # noqa: E402

SOURCE = ROOT / "firmware" / "tests" / "test_pure.c"


def parse_cases():
    lines = SOURCE.read_text(encoding="ascii").splitlines()
    cases = {"decode": [], "alarm": [], "debounce": [], "priority": []}
    for lineno, line in enumerate(lines, 1):
        m = re.match(r'\s*\{"(decode_[a-z0-9_]+)",\s*(\d+),\s*(\d+),\s*(-?\d+)\},$', line)
        if m:
            cases["decode"].append((lineno, m.group(1), int(m.group(2)),
                                    int(m.group(3)), int(m.group(4))))
            continue
        m = re.match(r'\s*\{"(alarm_[a-z0-9_]+)",\s*(\d+),\s*(\d+),\s*(\d+),'
                     r'\s*(\d+),\s*(\d+),\s*(true|false)\},$', line)
        if m:
            cases["alarm"].append((lineno, m.group(1), int(m.group(2)), int(m.group(3)),
                                   int(m.group(4)), int(m.group(5)), int(m.group(6)),
                                   m.group(7) == "true"))
            continue
        m = re.match(r'\s*\{"(debounce_[a-z0-9_]+)",\s*(\d+),\s*(\d+),\s*(\d+),'
                     r'\s*(\d+)\},$', line)
        if m:
            cases["debounce"].append((lineno, m.group(1), int(m.group(2)), int(m.group(3)),
                                      int(m.group(4)), int(m.group(5))))
            continue
        m = re.match(r'\s*\{"(priority_[a-z0-9_]+)",\s*(true|false),\s*(true|false),'
                     r'\s*(true|false),\s*(true|false),\s*(-?\d+)\},$', line)
        if m:
            cases["priority"].append((lineno, m.group(1),
                                      m.group(2) == "true", m.group(3) == "true",
                                      m.group(4) == "true", m.group(5) == "true",
                                      int(m.group(6))))
    return cases


def case_names(cases):
    names = []
    for rows in cases.values():
        for row in rows:
            if not names or names[-1] != row[1]:
                if row[1] not in names:
                    names.append(row[1])
    return names


def test_expected_values_match_the_model():
    cases = parse_cases()
    assert len(cases["decode"]) == 7
    assert len(cases["alarm"]) == 6
    assert len(cases["debounce"]) == 9
    assert len(cases["priority"]) == 6
    names = case_names(cases)
    assert len(names) == 21
    assert names == [
        "decode_cw_0_2", "decode_cw_2_3", "decode_cw_3_1", "decode_cw_1_0",
        "decode_ccw_2_0", "decode_none_0_3", "decode_none_1_1",
        "alarm_pressure_450", "alarm_pressure_449", "alarm_reservoir_30",
        "alarm_reservoir_31", "alarm_air_70", "alarm_battery_15",
        "debounce_held_30ms", "debounce_glitch_5ms",
        "priority_both_high", "priority_res_only", "priority_bat_only", "priority_none",
        "priority_air_over_res", "priority_res_over_bat",
    ]

    for lineno, name, prev, cur, want in cases["decode"]:
        got = panel.decode_step(prev, cur)
        assert want == got, f"test_pure.c:{lineno} {name}: expected {want}, model {got}"

    for lineno, name, cond, pressure, air, res, batt, want in cases["alarm"]:
        p = {"flow": 100, "res": res, "pressure": pressure, "air": air, "batt": batt}
        got = panel.alarm_raw(panel.CONDS[cond], p)
        assert want == got, f"test_pure.c:{lineno} {name}: expected {want}, model {got}"

    current, deb = None, None
    for lineno, name, now, raw, changed, out in cases["debounce"]:
        if name != current:
            current, deb = name, panel.Debounce(0, panel.DEBOUNCE)
        got_changed = deb.step(raw, now)
        assert changed == got_changed and out == deb.stable, (
            f"test_pure.c:{lineno} {name}: expected changed={changed} out={out}, "
            f"model changed={int(got_changed)} out={deb.stable} at t={now}")

    for lineno, name, a0, a1, a2, a3, want in cases["priority"]:
        got = panel.priority_idx([a0, a1, a2, a3])
        assert want == got, f"test_pure.c:{lineno} {name}: expected {want}, model {got}"
