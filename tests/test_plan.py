"""gen_plan.py's plans say what panel.draw drew and what PanelPlant.cs reads."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

panel = gen_plan.panel


def read_model_text(text):
    lines = text.splitlines()
    assert lines[0] == "MPPLAN 1"
    got = {"changes": [], "edges": [], "turns": [], "keys": []}
    for row in lines[1:]:
        w = row.split()
        if w[0] == "init":
            got["init"] = [int(x) for x in w[1:]]
        elif w[0] == "change":
            got["changes"].append((int(w[1]), {k: int(v) for k, v in (x.split("=") for x in w[2:])}))
        elif w[0] == "edge":
            got["edges"].append(tuple(int(x) for x in w[1:4]))
        elif w[0] == "turn":
            got["turns"].append(tuple(int(x) for x in w[1:4]))
        elif w[0] == "key":
            got["keys"].append((w[1], int(w[2]), int(w[3])))
        else:
            got[w[0]] = int(w[1])
    return got


@pytest.mark.parametrize("level", (1, 2))
@pytest.mark.parametrize("seed", (1, 7, 50001))
def test_plan_is_the_draw(level, seed, tmp_path):
    drawn = panel.draw(level, seed)
    gen_plan.write(drawn, tmp_path / "p")
    assert json.loads((tmp_path / "p.json").read_text()) == json.loads(json.dumps(drawn))
    got = read_model_text((tmp_path / "p.txt").read_text())
    for key in ("level", "seed", "fphase", "end"):
        assert got[key] == drawn[key], key
    assert got["init"] == [drawn["init"][k] for k in ("flow", "res", "pressure", "air", "batt")]
    assert got["changes"] == [(t, ch) for t, ch in drawn["changes"]]
    assert got["edges"] == [tuple(e) for e in drawn["edges"]]
    assert got["turns"] == [(tu["gross"][0], tu["dir"], tu["counts"]) for tu in drawn["turns"]]
    assert got["keys"] == [(k["name"], k["press"], k["release"] - k["press"]) for k in drawn["keys"]]
