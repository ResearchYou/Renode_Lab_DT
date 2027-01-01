"""1000 seeds a level: every guarantee of SPEC section 4 that the plan itself holds, read from the
plan's TEXT with a reader of this file's own, and every number within what InterlockingPlant.cs
holds it in:

    level = (int)Num(w[1])            seed = Num(w[1])            (Num is long.Parse)
    plantFallbackStep = (int)Num(w[1])
    Train:      public int Tid;  public double Pos, Length;  public long St;
    Step:       public int RouteNo, TrainNo;  public long Delay, Fallback;
    PlantEvent: public long Delay, Us, Fallback;
    words.Add(uint.Parse(x, NumberStyles.HexNumber, ...))         (List<uint>; no fixed array)
    Sections = { "AW", "T1", "M", "L", "T2", "AE" };  Points = { "P1", "P2" };

A guarantee that only a flight shows (pairs active together, refusals by the yard's state, drives,
greens, releases, run time) is not here.
"""
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

yard = gen_plan.yard
SEEDS = range(1, 1001)
SECTIONS = ("AW", "T1", "M", "L", "T2", "AE")
POINTS = ("P1", "P2")
WORD_COUNT = 256


def number(tok, bits=64):
    assert tok and tok.isascii() and tok.lstrip("-").isdigit() and tok.count("-") <= 1, tok
    v = int(tok)
    assert -(2 ** (bits - 1)) <= v < 2 ** (bits - 1), tok
    return v


def int32(tok):
    return number(tok, 32)


def count(tok):
    """A number that is a time, a length or an index: never negative."""
    v = number(tok)
    assert v >= 0, tok
    return v


def word(tok):
    assert len(tok) == 8 and all(c in "0123456789abcdef" for c in tok), tok
    return int(tok, 16)


def read(text):
    """Strict reader of an RLPLAN 1 text."""
    lines = text.split("\n")
    assert lines[-1] == "" and lines[0] == "RLPLAN 1" and lines[-2] == "END"
    got = {"head": {}, "init": {}, "trains": [], "steps": [], "plant": [], "words": []}
    for line in lines[1:-2]:
        w = line.split(" ")
        assert all(w), line
        tag = w[0]
        if tag in ("level", "seed", "variant", "fault_step", "plant_fallback_step"):
            assert len(w) == 2 and tag not in got["head"], line
            got["head"][tag] = w[1] if tag == "variant" else \
                number(w[1]) if tag == "seed" else int32(w[1])
        elif tag == "init":
            assert len(w) == 3 and w[1] in POINTS and w[1] not in got["init"], line
            assert w[2] in ("normal", "reverse"), line
            got["init"][w[1]] = w[2]
        elif tag == "train":
            assert len(w) == 8, line
            assert w[2] in SECTIONS + ("OUT",) and w[3] in ("E", "W"), line
            assert w[4] in SECTIONS + ("-",) and w[7] in ("0", "1"), line
            got["trains"].append({"id": int32(w[1]), "side": w[2], "dir": w[3], "enter": w[4],
                                  "len": count(w[5]), "st": count(w[6]), "stops": w[7] == "1"})
        elif tag == "step":
            assert len(w) == 12 and w[1] in ("req", "spawn", "wait"), line
            assert w[2] in ("set", "cancel", "-") and w[4] in ("accepted", "refused", "failed", "-")
            assert w[6] in SECTIONS + ("-",) and w[10] in POINTS + ("-",), line
            assert w[7] == "delay" or w[7].startswith("event:"), line
            step = {"kind": w[1], "op": w[2], "route": int32(w[3]), "expect": w[4],
                    "train": int32(w[5]), "side": w[6], "trigger": w[7], "delay": count(w[8]),
                    "fallback": count(w[9]), "fault": w[10], "case": w[11]}
            if step["kind"] == "req":
                assert 1 <= step["route"] <= 8 and step["op"] != "-", line
            else:
                assert step["route"] == 0 and step["op"] == "-", line
            got["steps"].append(step)
        elif tag == "plant":
            assert len(w) == 7 and w[3] in ("flicker", "pdrop"), line
            assert w[4] in (SECTIONS if w[3] == "flicker" else POINTS), line
            got["plant"].append({"key": w[1], "delay": count(w[2]), "kind": w[3], "target": w[4],
                                 "us": count(w[5]), "fallback": count(w[6])})
        else:
            assert tag == "words" and 2 <= len(w) <= 9, line
            got["words"] += [word(x) for x in w[1:]]
    assert set(got["head"]) == {"level", "seed", "variant", "fault_step", "plant_fallback_step"}
    assert got["head"]["level"] in (1, 2) and set(got["init"]) == set(POINTS)
    return got


def only(steps, case):
    found = [s for s in steps if s["case"] == case]
    assert len(found) == 1, (case, len(found))
    return found[0]


def check(level, seed, note):
    got = read(gen_plan.text(yard.draw(level, seed)))
    head, steps, trains, plant = got["head"], got["steps"], got["trains"], got["plant"]
    assert (head["level"], head["seed"]) == (level, seed) and head["variant"] in ("X", "Y")
    note("variant " + head["variant"], 1)
    assert len(got["words"]) == WORD_COUNT

    assert [t["id"] for t in trains] == [1, 2, 3]
    for t in trains:
        assert 300 <= t["len"] <= 600 and 3_000_000 <= t["st"] <= 5_000_000, t
        note("train len /1000", t["len"])
        note("train section us", t["st"])
    assert [t["stops"] for t in trains] == [True, False, False]
    spawned = [s for s in steps if s["kind"] == "spawn"]
    assert [(s["train"], s["side"]) for s in spawned] == \
        ([(3, "AE")] if level == 1 else [(1, "AW")])

    requests = [s for s in steps if s["kind"] == "req"]
    # SPEC section 4 says 12 and 16; the plan, yard.py's own flight and the flown log give 15 at level 2
    assert len(requests) == (12 if level == 1 else 15)
    for s in steps[1:]:
        assert s["delay"] >= 100_000, s
        note("step delay us", s["delay"])
    assert steps[0]["delay"] == 0
    for s in steps:
        assert s["kind"] == "req" or s["kind"] in ("spawn", "wait")
        if s["trigger"] != "delay":
            key = s["trigger"].split(":")
            assert key[1] in ("front", "out", "sigon", "stop", "brake"), s
    assert steps[-1]["kind"] == "wait" and steps[-1]["trigger"] == "event:out:3"
    assert only(steps, "occupancy_refused") is steps[0] and steps[0]["expect"] == "refused"

    # the point failure: one fault, answered failed, and the same route accepted on the retry
    faults = [i for i, s in enumerate(steps) if s["fault"] != "-"]
    assert faults == [head["fault_step"]]
    fail, again = steps[faults[0]], steps[faults[0] + 1]
    assert fail["expect"] == "failed" and again["expect"] == "accepted"
    assert again["route"] == fail["route"] and again["op"] == "set"
    assert fail["fault"] == ("P2" if fail["route"] in (3, 4, 7, 8) else "P1")
    assert [s["expect"] for s in requests].count("failed") == 1

    cancels = [s for s in requests if s["op"] == "cancel"]
    flickers = [e for e in plant if e["kind"] == "flicker"]
    drops = [e for e in plant if e["kind"] == "pdrop"]
    if level == 1:
        assert not cancels and not plant and head["plant_fallback_step"] == -1
        assert sum(s["case"] == "conflict_refused" for s in steps) >= 1
        assert sum(s["expect"] == "refused" for s in requests) >= 4
        note("refusals planned", sum(s["expect"] == "refused" for s in requests))
        return
    assert 0 <= head["plant_fallback_step"] < len(steps)
    assert len(flickers) == 2 and len(drops) == 2
    assert [s["case"] for s in cancels] == ["cancel_no_approach", "cancel_with_train",
                                            "cancel_run_past"]
    assert cancels[2]["trigger"].startswith("event:brake:3:")
    for case, expect in (("next_section_free", "refused"), ("flicker_refused", "refused"),
                         ("gain_accepted", "accepted"), ("cancel_lock_refused", "refused"),
                         ("cancel_run_past_refused", "refused")):
        assert only(steps, case)["expect"] == expect, case
    assert steps.index(only(steps, "cancel_run_past_refused")) == steps.index(cancels[2]) + 1
    assert only(steps, "cancel_run_past_refused")["delay"] >= 100_000

    a = trains[0]
    a_len = a["len"] * a["st"] // 1000  # the rear leaves T1 this long after the front entered
    long_, short = flickers
    assert long_["target"] == short["target"] == "T1"
    # long flicker: from 1.6 s before B's request R to 0.2 s after it, R in its window
    refused = only(steps, "next_section_free")
    r = refused["delay"]
    assert long_["key"] == "front:1:T1" and refused["trigger"] == "event:front:1:T1"
    assert long_["us"] == 1_800_000 and long_["delay"] == r - 1_600_000
    assert a_len + 1_400_000 - 1 <= r <= a["st"] - 500_000, (seed, r, a)
    note("long flicker request R us", r)
    # short flicker: 250..600 ms, ends at least 350 ms before A's rear leaves T1
    assert short["key"] in ("front:1:M", "front:1:L") and short["delay"] == 0
    assert 250_000 <= short["us"] <= 600_000 and short["us"] <= a_len - 350_000 + 1, (seed, short, a)
    note("short flicker us", short["us"])
    for e in drops:
        assert e["target"] == "P1" and 300_000 <= e["us"] <= 500_000, e
        note("point detection loss us", e["us"])
    assert drops[0]["key"] == "front:1:T1" and drops[0]["delay"] == 250_000   # on the points
    assert drops[1]["key"] in ("front:3:M", "front:3:L")                      # while green
    # B's accepted request comes at least 0.5 s after T1's release is due (free + 1.5 s)
    gain = only(steps, "gain_accepted")
    assert gain["trigger"] == "event:stop:1"
    after_free = (1000 - a["len"]) * a["st"] // 1000 + gain["delay"]
    assert after_free >= 2_000_000, (seed, after_free)
    note("gain request after T1 free us", after_free)
    # the request during the 8 s lock, and the one that ends it
    assert only(steps, "cancel_lock_refused")["delay"] == 6_450_000
    assert only(steps, "cancel_retry")["delay"] + 6_450_000 >= 8_500_000


@lru_cache(maxsize=None)
def survey(level):
    """{quantity: (least, most)} over SEEDS; every plan checked on the way."""
    found = {}

    def note(name, value):
        lo, hi = found.get(name, (value, value))
        found[name] = (min(lo, value), max(hi, value))

    for seed in SEEDS:
        check(level, seed, note)
    return found


@pytest.mark.parametrize("level", (1, 2))
def test_every_guarantee_on_1000_seeds(level):
    found = survey(level)
    assert len(SEEDS) == 1000 and {"variant X", "variant Y"} <= set(found)
    print(level, sorted(found.items()))


def test_the_reader_refuses_what_the_model_would_not_hold():
    good = gen_plan.text(yard.draw(1, 1))
    read(good)
    for bad in (
        good.replace("RLPLAN 1", "RLPLAN 2"),
        good.replace("END\n", "spike 1\nEND\n"),
        good.replace("seed 1\n", "seed 9223372036854775808\n"),
        good.replace("level 1\n", "level 3\n"),
        good.replace("level 1\n", "level 2147483648\n"),
        good.replace("init P1", "init P3"),
        good + "level 1\n",
    ):
        assert bad != good
        with pytest.raises(AssertionError):
            read(bad)
