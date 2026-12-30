"""1000 seeds a level: every guarantee of SPEC section 4's table that the plan itself holds,
read from the plan's TEXT with a reader of this file's own, and every number within what
CargoBench.cs's Number (int.Parse, NumberStyles.None) can hold.

Left out because a flight, not the plan, shows them: the count of requests with the read-backs
after cuts, the virtual time, and the read of all 96 pages after every cut and at the end (the
bench's sweep in cargo.fly). The plan's ranges that do vary are noted and returned by survey().
"""
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

cargo = gen_plan.cargo
SEEDS = range(1, 1001)
INT32_MAX = 2**31 - 1
FIELDS = ("lpn", "seq", "data", "data", "crc", "ecc")
FIELDS_ONE = ("lpn", "seq", "data", "crc", "ecc")
PREFIXES = (0, 4, 100, 200, 249, 256)
L2_PROG_CUT_BASES = (130, 230, 330, 430, 540, 640)
L2_LATE_BASES = (3, 13, 21)
L2_ERASE_BASES = (6, 16, 25)
L1_PROG_CUT_BASES = (12, 27, 42, 57, 72)


def number(tok: str) -> int:
    assert tok and tok.isascii() and tok.isdigit(), tok
    v = int(tok)
    assert 0 <= v <= INT32_MAX, tok
    return v


def read(text: str):
    """Strict reader of a CLPLAN 1 text, as CargoBench.LoadPlan reads it, and more."""
    lines = text.split("\n")
    assert lines[-1] == "" and lines[0] == "CLPLAN 1"
    lines = lines[:-1]
    assert len(lines) >= 4 and lines[-1] == "END"
    got = {"level": None, "seed": None, "factory_bad": [], "script": [], "flips": {},
           "cut_after": set(), "prog_cuts": [], "erase_cuts": [], "late_cuts": [],
           "prog_fail": 0, "erase_fail": 0}
    for line in lines[1:-1]:
        w = line.split(" ")
        assert all(" " not in x and x for x in w) and len(w) >= 2, line
        key = w[0]
        if key in ("level", "seed"):
            assert len(w) == 2 and got[key] is None, line
            got[key] = number(w[1])
        elif key == "factory_bad":
            assert len(w) == 2, line
            got[key].append(number(w[1]))
        elif key == "op":
            assert len(w) == 3 and w[1] in ("W", "R"), line
            got["script"].append((w[1], number(w[2])))
        elif key == "flip":
            assert len(w) == 5 and w[3] in ("1", "2") and w[4] in FIELDS_ONE + ("data",), line
            i = number(w[1])
            assert i not in got["flips"], line
            got["flips"][i] = (number(w[2]), int(w[3]), w[4])
        elif key == "cut_after":
            assert len(w) == 2, line
            i = number(w[1])
            assert i not in got["cut_after"], line
            got["cut_after"].add(i)
        elif key == "prog_cut":
            assert len(w) == 3, line
            got["prog_cuts"].append((number(w[1]), number(w[2])))
        elif key == "erase_cut":
            assert len(w) == 2, line
            got["erase_cuts"].append(number(w[1]))
        elif key == "late_cut":
            assert len(w) == 4, line
            got["late_cuts"].append((number(w[1]), number(w[2]), number(w[3])))
        elif key in ("prog_fail", "erase_fail"):
            assert len(w) == 2, line
            got[key] = number(w[1])
        else:
            raise AssertionError(line)
    assert got["level"] in (1, 2) and got["seed"] is not None
    return got


def check(level, seed, note):
    text = gen_plan.text(cargo.draw(level, seed))
    got = read(text)
    assert got["level"] == level and got["seed"] == seed
    script = got["script"]
    assert script
    writes = [lpn for op, lpn in script if op == "W"]
    assert all(0 <= lpn < 96 for _, lpn in script)
    n = len(script)
    for i in got["flips"]:
        assert 0 <= i < n
    for i in got["cut_after"]:
        assert 0 <= i < n

    bad = got["factory_bad"]
    for s in bad:
        note("factory_bad sector", s)
    if level == 1:
        assert len(bad) == 2 and len(set(bad)) == 2
        assert sum(s < 4 for s in bad) == 1 and sum(4 <= s < 16 for s in bad) == 1
        assert len(writes) == 124, len(writes)
        assert len(set(writes)) == 60
        assert 96 - len(set(writes)) == 36
        assert not got["erase_cuts"] and not got["late_cuts"]
        assert got["prog_fail"] == 0 and got["erase_fail"] == 0
    else:
        assert len(bad) == 1 and 0 <= bad[0] < 16
        assert len(writes) == 802, len(writes)
        assert 66 <= got["prog_fail"] <= 79
        assert 9 <= got["erase_fail"] <= 11
        note("prog_fail", got["prog_fail"])
        note("erase_fail", got["erase_fail"])

    flips = got["flips"]
    if level == 1:
        assert len(flips) == 6
        assert all(bits == 1 for _, bits, _ in flips.values())
        assert sorted(field for _, _, field in flips.values()) == sorted(FIELDS)
        assert len({lpn for lpn, _, _ in flips.values()}) == 6
        assert len(got["cut_after"]) == 1
        assert got["cut_after"].isdisjoint(flips)
        for i, (lpn, _, _) in flips.items():
            assert 0 <= lpn < 96
            assert script[i] == ("R", lpn), (seed, i, script[i])
    else:
        ones = {i: v for i, v in flips.items() if v[1] == 1}
        twos = {i: v for i, v in flips.items() if v[1] == 2}
        assert len(ones) == 6 and len(twos) == 4
        assert sorted(field for _, _, field in ones.values()) == sorted(FIELDS)
        assert all(field == "data" for _, _, field in twos.values())
        assert len(got["cut_after"]) == 2
        assert got["cut_after"] <= set(ones)
        assert len([i for i, v in ones.items() if v[1] == 1 and i in got["cut_after"]]) == 2
        for i, (lpn, _, _) in twos.items():
            assert 0 <= lpn < 96
            assert i + 1 < n and script[i] == ("R", lpn) and script[i + 1] == ("W", lpn)

    if level == 1:
        cuts = got["prog_cuts"]
        assert len(cuts) == 5
        assert sorted(p for _, p in cuts) == [4, 100, 200, 249, 256]
        assert [p for _, p in cuts] and set(p for _, p in cuts) == set(PREFIXES[1:])
        assert len({k for k, _ in cuts}) == 5
        for (k, _), base in zip(cuts, L1_PROG_CUT_BASES):
            assert base <= k < base + 8, (seed, k, base)
            note("prog_cut program number", k)
    else:
        cuts = got["prog_cuts"]
        assert len(cuts) == 6
        assert sorted(p for _, p in cuts) == list(PREFIXES)
        assert len({k for k, _ in cuts}) == 6
        for (k, _), base in zip(cuts, L2_PROG_CUT_BASES):
            assert base <= k < base + 20, (seed, k, base)
            note("prog_cut program number", k)
        assert len(got["erase_cuts"]) == 3
        for e, base in zip(got["erase_cuts"], L2_ERASE_BASES):
            assert base <= e < base + 2, (seed, e, base)
            note("erase_cut number", e)
        assert len(got["late_cuts"]) == 3
        for (e, k, p), base in zip(got["late_cuts"], L2_LATE_BASES):
            assert base <= e < base + 2 and k == 2 and p in PREFIXES
            note("late_cut erase number", e)
            note("late_cut prefix", p)
        assert len({p for _, _, p in got["late_cuts"]}) == 3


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
    assert len(SEEDS) == 1000 and found
    if level == 2:
        assert found["prog_fail"] == (66, 79)
        assert found["erase_fail"] == (9, 11)
    print(level, sorted(found.items()))


def test_the_reader_refuses_what_the_bench_would_not_hold():
    good = gen_plan.text(cargo.draw(1, 1))
    read(good)
    for bad in (
        good.replace("CLPLAN 1", "CLPLAN 2"),
        good.replace("END\n", "spike 1\nEND\n"),
        good.replace("seed 1\n", "seed 2147483648\n"),
        good.replace("level 1\n", "level 3\n"),
        good + "cut_after 1\n",
    ):
        with pytest.raises(AssertionError):
            read(bad)
