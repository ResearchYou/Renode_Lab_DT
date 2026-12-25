"""The C source of the bus node, run on the host (tests/host), against the SPEC and the twin."""

import re

import pytest

from cs_plan import draw
from cs_twin import fly
from hostnode import run_node, switch


def eps_reports(log):
    """One dict per EPS line, with its time as "t" and the frames logged before it as "frames"."""
    rows, frames = [], []
    for line in log:
        t, kind = line.split()[:2]
        if kind == "EPS":
            fields = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)(?= |$)", line)}
            rows.append({"t": int(t), **fields})
        elif " id=0x200 " in line:
            frames.append({"t_ms": int(t), "bits": int(line.split("data=")[1][:2], 16),
                           "after_reports": len(rows)})
    return rows, frames


@pytest.mark.parametrize("seed", range(1, 11))
def test_battery_follows_the_twin_within_a_fifth_of_the_void_limit(seed, tmp_path):
    """SPEC section 5: a difference above 0.1 points voids the run. Payload on twice, in sun 2."""
    plan = draw(seed, 2)
    on = plan.t0_ms + 57000 + 20037
    sent = [switch(f["t_ms"], f["bits"]) for f in plan.smoke_frames]
    sent += [switch(on, 5), switch(on + 2510, 1), switch(on + 6020, 5), switch(on + 12000, 1)]
    rows, frames = eps_reports(run_node("bus", plan, sent, tmp_path))
    twin = fly(plan, frames, report_ms=[r["t"] for r in rows])
    assert [r["pay_w"] for r in rows] == [round(r.payload_w * 10) for r in twin]
    worst = max(abs(r["soc_mp"] / 1000 - t.soc) for r, t in zip(rows, twin, strict=True))
    assert worst <= 0.02, worst
