"""The plan's text holds what cargo.draw drew (both levels, three seeds); the model's copy."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "tools"))
import gen_plan  # noqa: E402

cargo = gen_plan.cargo


def parse(text):
    lines = text.splitlines()
    assert lines[0] == "CLPLAN 1" and lines[-1] == "END"
    got = {"factory_bad": [], "op": [], "flip": {}, "cut_after": set(), "prog_cut": [],
           "erase_cut": [], "late_cut": [], "prog_fail": 0, "erase_fail": 0}
    for line in lines[1:-1]:
        key, *v = line.split(" ")
        if key in ("level", "seed"):
            got[key] = int(v[0])
        elif key == "factory_bad":
            got[key].append(int(v[0]))
        elif key == "op":
            got[key].append((v[0], int(v[1])))
        elif key == "flip":
            got[key][int(v[0])] = (int(v[1]), int(v[2]), v[3])
        elif key == "cut_after":
            got[key].add(int(v[0]))
        elif key == "prog_cut":
            got[key].append((int(v[0]), int(v[1])))
        elif key == "erase_cut":
            got[key].append(int(v[0]))
        elif key == "late_cut":
            got[key].append((int(v[0]), int(v[1]), int(v[2])))
        else:
            assert key in ("prog_fail", "erase_fail"), line
            got[key] = int(v[0])
    return got


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_text_against_draw(tmp_path, seed, level):
    args = ["--level", str(level), "--seed", str(seed), "--out", str(tmp_path / "p")]
    assert gen_plan.main(args) == 0
    got = parse((tmp_path / "p.txt").read_text(encoding="ascii"))
    plan = cargo.draw(level, seed)
    assert (got["level"], got["seed"]) == (level, seed)
    assert tuple(got["factory_bad"]) == plan.factory_bad
    assert got["op"] == plan.script
    assert got["flip"] == plan.flips
    assert got["cut_after"] == plan.cut_after
    assert got["prog_cut"] == plan.prog_cuts
    assert got["erase_cut"] == plan.erase_cuts
    assert got["late_cut"] == plan.late_cuts
    assert (got["prog_fail"], got["erase_fail"]) == (plan.prog_fail, plan.erase_fail)
    if level == 2:
        assert plan.erase_cuts and plan.late_cuts and plan.prog_fail and plan.erase_fail
        assert {bits for _, bits, _ in got["flip"].values()} == {1, 2}


HUB = Path.home() / "Renode_Lab_DT-factory/factory/plans/cargolog/cargo.py"


@pytest.mark.skipif(not HUB.exists(), reason="no factory hub on this machine")
def test_model_copy_equals_the_hubs():
    copy = Path(__file__).resolve().parents[1] / "trusted" / "model" / "cargo.py"
    assert copy.read_bytes() == HUB.read_bytes()
