"""The plan generator against meter.py's draw."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402

meter = gen_plan.meter


def lines(text, kind):
    return [x.split(" ")[1:] for x in text.splitlines() if x.split(" ")[0] == kind]


@pytest.mark.parametrize("seed,level", [(1, 1), (2, 1), (3, 2)])
def test_drawn_plan_is_the_draw(seed, level):
    p = meter.draw(seed, level)
    s = gen_plan.drawn(seed, level)
    assert s.startswith("METERPLAN 1\n") and s.endswith("\nEND\n")
    assert lines(s, "period_ms") == [[str(p.period_ms)]]
    assert [int(x[0]) for x in lines(s, "edge")] == [round(t) for t in p.edges]
    assert [int(v) for v in lines(s, "temp")[0]] == p.temps
    reqs = lines(s, "req")
    assert [int(x[1]) for x in reqs] == [round(r.t) for r in p.reqs]
    assert [bytes.fromhex("".join(x[2:])) for x in reqs] == [r.frame() for r in p.reqs]
    assert [(int(x[1]), int(x[2])) for x in lines(s, "win")] == [
        (round(a), round(b)) for a, b in p.windows]
    assert [int(x[3]) for x in lines(s, "bwin")] == [k for _, _, k in p.bursts]
