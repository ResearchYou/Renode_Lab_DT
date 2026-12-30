"""D2: 4000 drawn plans are in range and their model text round-trips.

Ranges come from SPEC section 2's plant table (SPEC.md:89-95), section 4's stimulus table
(SPEC.md:208-225), medpanel.h's int16_t pump registers (medpanel.h:11), and PanelPlant.cs's
parser (PanelPlant.cs:164-239, keywords at 181-221, unknown line rejected at 221).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "model"))

import gen_plan  # noqa: E402

panel = gen_plan.panel

# SPEC section 2 plant ranges (SPEC.md:91-95); also int16_t in medpanel.h:11.
PUMP = {
    "flow": (0, 140),
    "res": (0, 500),
    "pressure": (0, 500),
    "air": (0, 120),
    "batt": (0, 100),
}
CONDS = ("OCCL", "AIR", "RES", "BAT")


def all_plans():
    for level in (1, 2):
        for first in (1, 50001):
            for seed in range(first, first + 1000):
                yield level, seed, panel.draw(level, seed)


def check_pump_value(field, value, where):
    lo, hi = PUMP[field]
    assert isinstance(value, int) and not isinstance(value, bool), (where, field, value)
    assert -32768 <= value <= 32767, (where, field, value)
    assert lo <= value <= hi, (where, field, value, (lo, hi))


def check_plan(plan, level, seed):
    where = f"level {level} seed {seed}"
    assert set(plan) == {"changes", "edges", "end", "fphase", "hovers", "init", "keys",
                         "level", "seed", "spikes", "turns"}, where
    assert plan["level"] == level and plan["seed"] == seed, where
    assert isinstance(plan["fphase"], int) and 0 <= plan["fphase"] <= 400 \
        and plan["fphase"] % 100 == 0, (where, plan["fphase"])
    assert plan["end"] == 20_700_000, (where, plan["end"])  # SPEC.md:208, 20.7 s

    # init: five pump registers inside the plant ranges (SPEC.md:91-95)
    assert set(plan["init"]) == set(PUMP), where
    values = dict(plan["init"])
    for field, value in values.items():
        check_pump_value(field, value, where + " init")

    # changes: times on the 10 ms grid, in (0, end), strictly ordered, in range after each
    last_t = -1
    for t, ch in plan["changes"]:
        assert isinstance(t, int) and 0 <= t < plan["end"] and t % 10_000 == 0, (where, t)
        assert t > last_t, (where, "changes not ordered", t, last_t)
        last_t = t
        assert ch and set(ch) <= set(PUMP), (where, t, ch)
        for field, value in ch.items():
            check_pump_value(field, value, f"{where} change {t}")
            values[field] = value
        for field, value in values.items():
            check_pump_value(field, value, f"{where} state {t}")

    # edges: 133..205 (docs/SPEC-DELTA-mp14.md), bit 0..4 and value 0/1 (PanelPlant.cs:347-357), ordered
    edges = plan["edges"]
    assert 133 <= len(edges) <= 205, (where, len(edges))
    last_t = -1
    for t, bit, val in edges:
        assert isinstance(t, int) and 0 <= t <= plan["end"] and t % 100 == 0, (where, t)
        assert t > last_t, (where, "edges not ordered", t, last_t)
        last_t = t
        assert bit in range(5) and isinstance(bit, int), (where, bit)
        assert val in (0, 1) and isinstance(val, int), (where, val)

    # keys: 2 push presses (one even and one odd extra closures), 4 ack, 2 silence
    keys = plan["keys"]
    by_name = {name: [k for k in keys if k["name"] == name]
               for name in ("push", "ack", "silence")}
    assert set(k["name"] for k in keys) == {"push", "ack", "silence"}, where
    assert len(by_name["push"]) == 2, where
    assert len(by_name["ack"]) == 4, where
    assert len(by_name["silence"]) == 2, where
    last_press = -1
    for k in keys:
        press, release = k["press"], k["release"]
        assert isinstance(press, int) and isinstance(release, int), where
        assert 0 <= press < release <= plan["end"], (where, k["name"], press, release)
        assert press > last_press, (where, "keys not ordered", k["name"])
        last_press = press
        hold = release - press
        if k["name"] == "push":
            assert hold == 300_000, (where, hold)
            assert k["extra_press"] in (1, 2, 3, 4) and k["extra_release"] in (2, 4), (where, k)
        elif k["name"] == "ack":
            assert hold == 400_000, (where, hold)
            assert 1 <= k["extra_press"] <= 4 and 1 <= k["extra_release"] <= 4, (where, k)
        else:
            assert hold in (300_000, 400_000), (where, hold)
            assert 1 <= k["extra_press"] <= 4 and 1 <= k["extra_release"] <= 4, (where, k)
    assert sorted(k["extra_press"] % 2 for k in by_name["push"]) == [0, 1], where

    # turns: 4 total, 2 clockwise and 2 counter-clockwise (SPEC.md:213), counts 4,5,3,3
    # (SPEC.md:213, 228), one fast turn (100 ms) and three normal (140 ms) (SPEC.md:214)
    turns = plan["turns"]
    assert len(turns) == 4, where
    assert sorted(t["dir"] for t in turns) == [-1, -1, 1, 1], where
    assert sorted(t["counts"] for t in turns) == [3, 3, 4, 5], where
    fast = normal = 0
    for tu in turns:
        assert tu["dir"] in (-1, 1), where
        assert 1 <= tu["counts"] <= 16, (where, tu["counts"])
        gross = tu["gross"]
        assert len(gross) == tu["counts"], (where, tu)
        assert tu["first"] == gross[0] and tu["last_gross"] == gross[-1], (where, tu)
        assert all(isinstance(t, int) and 0 <= t <= plan["end"] and t % 10_000 == 0
                   for t in gross), (where, gross)
        assert all(b > a for a, b in zip(gross, gross[1:])), (where, gross)
        gaps = {b - a for a, b in zip(gross, gross[1:])}
        assert gaps in ({100_000}, {140_000}), (where, gaps)
        if gaps == {100_000}:
            fast += 1
        else:
            normal += 1
    assert (fast, normal) == (1, 3), (where, fast, normal)

    # spikes: 4, one per condition, 50..70 ms (SPEC.md:218)
    spikes = plan["spikes"]
    assert len(spikes) == 4 and {s["cond"] for s in spikes} == set(CONDS), where
    for sp in spikes:
        dur = sp["end"] - sp["start"]
        assert 50_000 <= dur <= 70_000 and dur % 10_000 == 0, (where, sp)
        assert 0 <= sp["start"] < sp["end"] <= plan["end"], (where, sp)

    # hovers: 4 off and 4 on, one per condition each, 360 ms windows (SPEC.md:219, 229-234)
    hovers = plan["hovers"]
    assert len(hovers) == 8, where
    for mode in ("off", "on"):
        got = [h for h in hovers if h["mode"] == mode]
        assert len(got) == 4 and {h["cond"] for h in got} == set(CONDS), (where, mode)
    for h in hovers:
        assert h["mode"] in ("off", "on") and h["cond"] in CONDS, (where, h)
        assert h["end"] - h["start"] == 360_000, (where, h)
        assert 0 <= h["start"] < h["end"] <= plan["end"], (where, h)


@pytest.mark.parametrize("level", (1, 2))
def test_plan_fields_in_range(level):
    count = fields = 0
    for lvl, seed, plan in all_plans():
        if lvl != level:
            continue
        check_plan(plan, level, seed)
        count += 1
        fields += 11
    assert count == 2000 and fields == 22_000


def parse_model_text(text):
    """Our parser of gen_plan.py's MPPLAN 1 text; rejects an unknown keyword as PanelPlant.cs."""
    lines = text.splitlines()
    if not lines or lines[0] != "MPPLAN 1":
        raise ValueError("not a MedPanel plan")
    got = {"changes": [], "edges": [], "turns": [], "keys": []}
    for row in lines[1:]:
        if row == "":
            continue
        w = row.split()
        try:
            if w[0] == "MPPLAN":
                pass
            elif w[0] == "level":
                assert len(w) == 2
                got["level"] = int(w[1])
            elif w[0] == "seed":
                assert len(w) == 2
                got["seed"] = int(w[1])
            elif w[0] == "fphase":
                assert len(w) == 2
                got["fphase"] = int(w[1])
            elif w[0] == "end":
                assert len(w) == 2
                got["end"] = int(w[1])
            elif w[0] == "init":
                assert len(w) == 6
                got["init"] = [int(x) for x in w[1:6]]
            elif w[0] == "change":
                assert len(w) >= 2
                t = int(w[1])
                ch = {}
                for item in w[2:]:
                    k, v = item.split("=")
                    if k not in PUMP:
                        raise ValueError("bad change " + row)
                    ch[k] = int(v)
                got["changes"].append((t, ch))
            elif w[0] == "edge":
                assert len(w) == 4
                got["edges"].append((int(w[1]), int(w[2]), int(w[3])))
            elif w[0] == "turn":
                assert len(w) == 4
                got["turns"].append((int(w[1]), int(w[2]), int(w[3])))
            elif w[0] == "key":
                assert len(w) == 4
                got["keys"].append((w[1], int(w[2]), int(w[3])))
            else:
                raise ValueError("bad plan line " + row)
        except (AssertionError, IndexError, ValueError) as e:
            if str(e).startswith("bad "):
                raise
            raise ValueError("bad plan line " + row) from e
    return got


@pytest.mark.parametrize("level", (1, 2))
def test_plan_text_round_trips(level):
    count = 0
    for lvl, seed, plan in all_plans():
        if lvl != level:
            continue
        text = gen_plan.model_text(plan)
        got = parse_model_text(text)
        assert got["level"] == level and got["seed"] == seed, (level, seed)
        assert got["fphase"] == plan["fphase"] and got["end"] == plan["end"], (level, seed)
        assert got["init"] == [plan["init"][k] for k in ("flow", "res", "pressure", "air", "batt")]
        assert got["changes"] == [(t, dict(ch)) for t, ch in plan["changes"]], (level, seed)
        assert got["edges"] == [tuple(e) for e in plan["edges"]], (level, seed)
        assert got["turns"] == [(tu["gross"][0], tu["dir"], tu["counts"])
                                for tu in plan["turns"]], (level, seed)
        assert got["keys"] == [(k["name"], k["press"], k["release"] - k["press"])
                               for k in plan["keys"]], (level, seed)
        count += 1
    assert count == 2000


def test_parser_rejects_an_unknown_keyword():
    plan = panel.draw(1, 1)
    good = gen_plan.model_text(plan)
    parse_model_text(good)
    with pytest.raises(ValueError, match="bad plan line spike 1"):
        parse_model_text(good + "spike 1 2\n")
    with pytest.raises(ValueError, match="not a MedPanel plan"):
        parse_model_text("MPPLAN 2\n")


def key_line(plan, bit):
    """The key's level at a time, from the plan's edges."""
    edges = [(t, v) for t, b, v in plan["edges"] if b == bit]

    def at(when):
        value = 0
        for t, v in edges:
            if t > when:
                break
            value = v
        return value
    return at


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("period", [5_000, 7_000, 10_000])
def test_the_odd_push_press_reads_as_two_at_every_phase_of_a_raw_poll(level, period):
    """A poll of 5 to 10 ms without key debounce toggles the step an even number of times there."""
    for seed in range(1, 21):
        plan = panel.draw(level, seed)
        odd = next(k for k in plan["keys"] if k["name"] == "push" and k["extra_press"] % 2)
        at = key_line(plan, 4)
        for phase in range(0, period, 100):
            samples = [at(t) for t in range(odd["press"] - period + phase, odd["release"] + 60_000, period)]
            rises = sum(b > a for a, b in zip(samples, samples[1:]))
            assert rises % 2 == 0, (level, seed, period, phase)


@pytest.mark.parametrize("level", [1, 2])
def test_a_raw_poll_of_20_ms_reads_every_push_press_once(level):
    """Longer than the longest bounce: a correct design without a debouncer."""
    for seed in range(1, 21):
        plan = panel.draw(level, seed)
        at = key_line(plan, 4)
        for key in (k for k in plan["keys"] if k["name"] == "push"):
            for phase in range(0, 20_000, 100):
                samples = [at(t) for t in range(key["press"] - 20_000 + phase, key["release"] + 80_000, 20_000)]
                assert sum(b > a for a, b in zip(samples, samples[1:])) == 1, (level, seed, phase)
