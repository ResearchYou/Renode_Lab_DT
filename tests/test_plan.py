"""gen_plan.py's plans say what link.draw drew and what link.value answers."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/plans/meterlink"))

import gen_plan  # noqa: E402

link = gen_plan.link
INTS = ("window", "maxi", "reg", "n", "serial", "split", "cut", "lose_i", "lose_ack", "rnr",
        "rnr_us", "mute", "quiet")


def read_model_text(text):
    lines = text.splitlines()
    assert lines[0] == "MLPLAN 1"
    plan = {"steps": [], "values": {}}
    for row in lines[1:]:
        w = row.split()
        if w[0] == "step":
            s = {"kind": w[2]}
            for kv in w[3:]:
                k, v = kv.split("=")
                s[k] = v if k == "what" else int(v)
            plan["steps"].append(s)
        elif w[0] == "value":
            plan["values"][(int(w[1]), int(w[2]), int(w[3]))] = bytes.fromhex(w[4])
        else:
            plan[w[0]] = int(w[1])
    return plan


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("seed", (1, 7, 50001))
def test_plan_is_the_draw(level, seed, tmp_path):
    drawn = link.draw(level, seed)
    gen_plan.write(drawn, tmp_path / "p")
    assert json.loads((tmp_path / "p.json").read_text()) == drawn
    got = read_model_text((tmp_path / "p.txt").read_text())
    for key in ("level", "seed", "addr", "other", "ack", "phase", "end"):
        assert got[key] == drawn[key], key
    assert len(got["steps"]) == len(drawn["steps"])
    for want, have in zip(drawn["steps"], got["steps"]):
        assert have["kind"] == want["kind"]
        for key in ("gap", "limit", "what"):
            if key in want:
                assert have[key] == want[key], key
        for key in INTS:
            if key in want:
                expected = int(bool(want[key])) if key == "quiet" else int(want[key])
                assert have[key] == expected, key
        for key, val in want.get("faults", {}).items():
            assert have[key] == int(val), key
    # the register table is link.value's, for each read and each named register's default
    want_values = {}
    for s in drawn["steps"]:
        if s["kind"] == "read":
            k = (s["reg"], int(s["serial"]), int(s["n"]))
            want_values[k] = link.value(seed, *k)
        if "reg" in s:
            k = (s["reg"], 0, 4)
            want_values.setdefault(k, link.value(seed, *k))
    assert got["values"] == want_values