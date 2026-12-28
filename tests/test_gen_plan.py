"""The plan BusPeer.cs reads says what bus.draw drew."""
import pytest

import gen_plan
from hub import bus

INTS = {"point", "seq", "gap", "cut", "who", "dst", "chain"}


def read_model_text(text):
    head, *rows = text.splitlines()
    assert head == "TKPLAN 1"
    plan = {"think": {}, "events": [], "masters": []}
    for row in rows:
        w = row.split()
        if w[0] == "ev":
            e = {"t": int(w[1]), "kind": w[2]}
            for kv in w[3:]:
                k, v = kv.split("=")
                e[k] = int(v) if k in INTS else list(bytes.fromhex(v)) if k == "data" else v
            plan["events"].append(e)
        elif w[0] == "think":
            plan["think"][w[1]] = int(w[2])
        elif w[0] == "masters":
            plan["masters"] = [int(x) for x in w[1:]]
        else:
            plan[w[0]] = int(w[1])
    return plan


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("seed", (1, 7, 50001))
def test_text_plan_is_the_draw(level, seed, tmp_path):
    drawn = bus.draw(level, seed)
    gen_plan.main(["--level", str(level), "--seed", str(seed), "--out", str(tmp_path / "p")])
    got = read_model_text((tmp_path / "p.txt").read_text())
    for key in ("level", "seed", "ts", "ns", "end", "masters", "think"):
        assert got[key] == drawn[key], key
    want = [{k: int(v) if k == "chain" else v for k, v in e.items()} for e in drawn["events"]]
    assert got["events"] == want
    assert bus.load_plan(tmp_path / "p.json") == drawn
