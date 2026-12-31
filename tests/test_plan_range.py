"""1000 seeds a level: every guarantee of SPEC section 4's table that the plan itself holds,
read from the plan's TEXT with a reader of this file's own, and every number within what
StagePlant.cs (int.Parse / long.Parse) can hold."""
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

stage = gen_plan.stage
SEEDS = range(1, 1001)
INT32_MIN, INT32_MAX = -(2 ** 31), 2 ** 31 - 1
STOPS = ("accel", "cruise", "decel")


def number(tok: str, bits=32) -> int:
    assert tok and tok.isascii(), tok
    body = tok[1:] if tok.startswith("-") else tok
    assert body and body.isdigit(), tok
    v = int(tok)
    if bits == 32:
        assert INT32_MIN <= v <= INT32_MAX, tok
    else:
        assert -(2 ** 63) <= v <= 2 ** 63 - 1, tok
    return v


def read(text: str):
    """Strict reader of an SSPLAN 1 text."""
    lines = text.split("\n")
    assert lines[-1] == "" and lines[0] == "SSPLAN 1"
    lines = lines[:-1]
    assert len(lines) >= 10 and lines[-1] == "END"
    got = {"ops": [], "level": None, "seed": None, "home_x": None, "home_y": None,
           "init_x": None, "init_y": None, "mark_steps": None, "slip_index": None}
    for line in lines[1:-1]:
        w = line.split(" ")
        assert all(x and " " not in x for x in w) and len(w) >= 2, line
        if w[0] == "op":
            assert len(w) == 8 and w[1] in ("move", "home"), line
            op = {"kind": w[1], "x": 0, "y": 0, "stop": "", "slip_us": 0, "slip_steps": 0,
                  "line": False}
            seen = set()
            for kv in w[2:]:
                k, _, v = kv.partition("=")
                assert "=" in kv and k not in seen, line
                seen.add(k)
                if k == "stop":
                    assert v == "-" or v in STOPS, line
                    op["stop"] = "" if v == "-" else v
                elif k == "slip_us":
                    op["slip_us"] = number(v, 64)
                elif k == "line":
                    assert v in ("0", "1"), line
                    op["line"] = v == "1"
                elif k in ("x", "y", "slip_steps"):
                    op[k] = number(v)
                else:
                    raise AssertionError(line)
            assert seen == {"x", "y", "stop", "slip_us", "slip_steps", "line"}, line
            got["ops"].append(op)
        else:
            assert len(w) == 2 and w[0] in got and w[0] not in ("ops",) \
                and got[w[0]] is None, line
            got[w[0]] = number(w[1])
    assert got["level"] in (1, 2) and got["seed"] is not None
    return got


def steps(um):
    return stage.um_to_steps(um)


def moves_directions(ops, level):
    """Changes of direction of the target deltas (stage.situations), per axis."""
    px = py = 0
    last = {"x": 0, "y": 0}
    changes = 0
    for op in ops:
        if op["kind"] == "home":
            last = {"x": 0, "y": 0}
            continue
        if abs(op["x"]) > stage.SOFT_UM or (level == 2 and abs(op["y"]) > stage.SOFT_UM):
            continue
        tx = steps(op["x"])
        ty = steps(op["y"]) if level == 2 else 0
        dx, dy = tx - px, (ty - py if level == 2 else 0)
        for ax, d in (("x", dx), ("y", dy)):
            if d:
                s = 1 if d > 0 else -1
                if last[ax] and s != last[ax]:
                    changes += 1
                last[ax] = s
        px, py = tx, ty
    return changes


def check(level, seed, note):
    text = gen_plan.text(stage.draw(level, seed))
    got = read(text)
    assert got["level"] == level and got["seed"] == seed
    ops = got["ops"]
    assert got["mark_steps"] == 578
    note("home_x", got["home_x"])
    note("home_y", got["home_y"])
    if level == 1:
        assert len(ops) == 22
        assert got["home_x"] == 0 and got["home_y"] == 0
        assert got["init_x"] == 0 and got["init_y"] == 0
        assert got["slip_index"] == -1
        assert all(o["kind"] == "move" and not o["stop"] and not o["slip_us"]
                   and not o["line"] for o in ops)
        prev = 0
        for i in range(15):
            dx = ops[i]["x"] - prev
            assert 9 <= dx <= 14, (seed, i, dx)
            note("small_move_um", dx)
            prev = ops[i]["x"]
        a_um = ops[15]["x"]
        assert 8000 <= a_um <= 12000, (seed, a_um)
        note("long_um", a_um)
        dx_short1 = steps(ops[16]["x"]) - steps(a_um)
        assert -110 <= dx_short1 <= -24, (seed, dx_short1)
        note("short_steps", abs(dx_short1))
        assert steps(ops[17]["x"]) - steps(ops[16]["x"]) == -200, seed
        b_um = -ops[18]["x"]
        assert 7000 <= b_um <= 11000, (seed, b_um)
        note("long_um", b_um)
        dx_short2 = steps(ops[19]["x"]) - steps(ops[18]["x"])
        assert 24 <= dx_short2 <= 110, (seed, dx_short2)
        note("short_steps", dx_short2)
        for i, sign in ((20, 1), (21, -1)):
            excess = sign * ops[i]["x"] - stage.SOFT_UM
            assert 300 <= excess <= 1499, (seed, i, excess)
            note("refused_excess_um", excess)
        assert moves_directions(ops, 1) == 2, seed
    else:
        assert len(ops) == 27
        assert -150 <= got["home_x"] <= 150 and -150 <= got["home_y"] <= 150
        note("home_x", got["home_x"])
        note("home_y", got["home_y"])
        for ax in ("x", "y"):
            off = got[f"init_{ax}"] - got[f"home_{ax}"]
            assert 170 <= off <= 289, (seed, ax, off)
            note("init_offset", off)
        assert got["slip_index"] == 1
        homes = [i for i, o in enumerate(ops) if o["kind"] == "home"]
        assert homes == [0, 2], (seed, homes)
        slip = ops[1]
        assert slip["kind"] == "move" and slip["slip_us"] == 80000
        assert -8 <= slip["slip_steps"] <= -4, seed
        note("slip_steps", slip["slip_steps"])
        assert sum(1 for o in ops if o["slip_us"]) == 1
        lines = [o for o in ops if o["line"]]
        assert len(lines) == 2 and ops[3]["line"] and ops[4]["line"]
        assert 4800 <= ops[3]["x"] <= 5500 and 2100 <= ops[3]["y"] <= 2800
        assert -4600 <= ops[4]["x"] <= -3800 and -2800 <= ops[4]["y"] <= -2100
        dx_short = steps(ops[5]["x"]) - steps(ops[4]["x"])
        assert 24 <= dx_short <= 90, (seed, dx_short)
        note("short_steps", dx_short)
        assert steps(ops[6]["x"]) - steps(ops[5]["x"]) == -200, seed
        assert ops[6]["y"] == ops[5]["y"] == ops[4]["y"]
        x_med = ops[6]["x"]
        prev_y = ops[6]["y"]
        for i in range(7, 22):
            assert ops[i]["x"] == x_med and ops[i]["kind"] == "move"
            dy = ops[i]["y"] - prev_y
            assert 9 <= dy <= 14, (seed, i, dy)
            note("small_move_um", dy)
            prev_y = ops[i]["y"]
        for i, sign in ((22, 1), (23, -1)):
            excess = sign * ops[i]["x"] - stage.SOFT_UM
            assert 300 <= excess <= 1499, (seed, i, excess)
            assert ops[i]["y"] == prev_y
            note("refused_excess_um", excess)
        stop_ops = [o for o in ops if o["stop"]]
        assert [o["stop"] for o in stop_ops] == list(STOPS), seed
        assert [o["x"] for o in stop_ops] == [11000, -11000, 11000]
        assert all(o["kind"] == "move" and not o["line"] for o in stop_ops)
        assert moves_directions(ops, 2) == 6, (seed, moves_directions(ops, 2))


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
    print(level, sorted(found.items()))


def test_the_reader_refuses_what_the_bench_would_not_hold():
    good = gen_plan.text(stage.draw(1, 1))
    read(good)
    for bad in (
        good.replace("SSPLAN 1", "SSPLAN 2"),
        good.replace("END\n", "spike 1\nEND\n"),
        good.replace("seed 1\n", "seed 2147483648\n"),
        good.replace("level 1\n", "level 3\n"),
        good + "mark_steps 578\n",
    ):
        with pytest.raises(AssertionError):
            read(bad)
