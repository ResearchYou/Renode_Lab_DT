"""The plan's text holds what cargo.draw drew (level 1, three seeds)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "tools"))
import gen_plan  # noqa: E402

cargo = gen_plan.cargo


def parse(text):
    lines = text.splitlines()
    assert lines[0] == "CLPLAN 1" and lines[-1] == "END"
    got = {"factory_bad": [], "op": [], "flip": {}, "cut_after": set(), "prog_cut": []}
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
        else:
            assert key == "prog_cut", line
            got[key].append((int(v[0]), int(v[1])))
    return got


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_text_against_draw(tmp_path, seed):
    assert gen_plan.main(["--seed", str(seed), "--out", str(tmp_path / "p")]) == 0
    got = parse((tmp_path / "p.txt").read_text(encoding="ascii"))
    plan = cargo.draw(1, seed)
    assert (got["level"], got["seed"]) == (1, seed)
    assert tuple(got["factory_bad"]) == plan.factory_bad
    assert got["op"] == plan.script
    assert got["flip"] == plan.flips
    assert got["cut_after"] == plan.cut_after
    assert got["prog_cut"] == plan.prog_cuts


def test_level_2_is_refused():
    with pytest.raises(ValueError):
        gen_plan.text(cargo.draw(2, 1))
