"""The C source of the bus node, run on the host (tests/host), against the SPEC and the twin."""

import re

import pytest

from cs_plan import T_ORBIT_MS, draw
from cs_twin import Twin, adcs_times, fly, report_times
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
    on = plan.t0_ms + T_ORBIT_MS + 8037
    sent = [switch(f["t_ms"], f["bits"]) for f in plan.smoke_frames]
    sent += [switch(on, 5), switch(on + 2510, 1), switch(on + 6020, 5), switch(on + 12000, 1)]
    rows, frames = eps_reports(run_node("bus", plan, sent, tmp_path))
    twin = fly(plan, frames, report_ms=[r["t"] for r in rows])
    assert [r["pay_w"] for r in rows] == [round(r.payload_w * 10) for r in twin]
    worst = max(abs(r["soc_mp"] / 1000 - t.soc) for r, t in zip(rows, twin, strict=True))
    assert worst <= 0.02, worst


def test_latch_up_comes_once_after_three_seconds_of_payload_in_total(tmp_path):
    """SPEC section 4: 2.0 s on, off, then on again: 5.6 W after 1.0 s more, and never again."""
    plan = draw(1, 2)
    sent = [switch(70000, 5), switch(72000, 1), switch(75000, 5), switch(76300, 1), switch(79000, 5),
            switch(90000, 1)]
    rows, _ = eps_reports(run_node("bus", plan, sent, tmp_path))
    twin = fly(plan, [(f[0], f[2][0]) for f in sent], report_ms=[r["t"] for r in rows])
    for name, latched in (("bus", [r["t"] for r in rows if r["pay_w"] == 56]),
                          ("twin", [r.t_ms for r in twin if r.payload_w == 5.6])):
        assert latched == [t for t in report_times(plan) if 76000 <= t < 76300], name


def test_no_latch_up_before_the_second_sun(tmp_path):
    """Five seconds of payload in sun 1 bring no latch-up; the next switch-on in sun 2 does."""
    plan = draw(1, 2)
    sun2 = plan.t0_ms + T_ORBIT_MS
    on = sun2 + 8037
    sent = [switch(20000, 5), switch(25000, 1), switch(on, 5), switch(on + 1000, 1)]
    rows, _ = eps_reports(run_node("bus", plan, sent, tmp_path))
    twin = fly(plan, [(f[0], f[2][0]) for f in sent], report_ms=[r["t"] for r in rows])
    for name, latched in (("bus", [r["t"] for r in rows if r["pay_w"] == 56]),
                          ("twin", [r.t_ms for r in twin if r.payload_w == 5.6])):
        assert latched == [t for t in report_times(plan) if on <= t < on + 1000], name


@pytest.mark.parametrize("seed", range(1, 41))
def test_no_latch_up_at_level_1(seed, tmp_path):
    """SPEC section 4: the bus injects the latch-up at level 2 only. Payload on for 20 s."""
    plan = draw(seed, 1)
    sent = [switch(30000, 5), switch(50000, 1)]
    rows, _ = eps_reports(run_node("bus", plan, sent, tmp_path))
    twin = fly(plan, [(f[0], f[2][0]) for f in sent], report_ms=[r["t"] for r in rows])
    assert {r["pay_w"] for r in rows} == {0, 45, 40, 32}
    assert {round(r.payload_w * 10) for r in twin} == {0, 45, 40, 32}


@pytest.mark.parametrize("off_ms, back", [(440, False), (450, True), (530, True), (1500, True)])
def test_adcs_comes_back_after_450_ms_without_power(off_ms, back, tmp_path):
    """SPEC section 4: silent until its switch has been off for 0.5 s; R15 tolerates 0.45 s."""
    plan = draw(1, 2)
    silence = next(e.t_ms for e in plan.events if e.name == "adcs_silence")
    for cut in range(silence + 600, silence + 700, 20):         # any place between two reports
        sent = [switch(20, 1), switch(cut, 0), switch(cut + off_ms, 1)]
        log = run_node("bus", plan, sent, tmp_path)
        rates = [int(x.split()[0]) for x in log if " RATE " in x]
        assert (max(rates) > cut + off_ms) == back, ("bus", cut)
        twin = Twin(plan)
        for f in sent:
            twin.switch(f[0], f[2][0])
        after = [twin.adcs(t) for t in adcs_times(plan) if t >= cut + off_ms]
        assert any(v is not None for v in after) == back, ("twin", cut)


@pytest.mark.parametrize("off_ms, released", [(1890, False), (1900, True)])
def test_latch_up_is_released_after_1900_ms_without_power(off_ms, released, tmp_path):
    """SPEC section 3, R14: off for at least 2 s, and the check tolerates 1.9 s."""
    plan = draw(1, 2)
    for off in range(74000, 74100, 20):                         # any place between two reports
        sent = [switch(70000, 5), switch(off, 1), switch(off + off_ms, 5)]
        rows, _ = eps_reports(run_node("bus", plan, sent, tmp_path))
        twin = fly(plan, [(f[0], f[2][0]) for f in sent], report_ms=[r["t"] for r in rows])
        again = off + off_ms
        assert any(r["pay_w"] == 56 for r in rows if r["t"] < off)
        assert any(r["pay_w"] == 56 for r in rows if r["t"] > again) != released, ("bus", off)
        assert any(r.payload_w == 5.6 for r in twin if r.t_ms > again) != released, ("twin", off)


def test_every_foreign_frame_is_logged_as_a_violation(tmp_path):
    """SPEC section 5, bus-discipline: only 0x200, 0x310 and 0x311 may come from the computer."""
    plan, data = draw(1, 1), bytes(8)
    log = run_node("bus", plan, [(20, 0x100, data), (21, 0x123, data), (22, 0x7FF, data), (23, 0, data),
                                 (24, 0x12345, data, 1), (25, 0x310, data), (26, 0x200, data[:3])], tmp_path)
    assert [x[:15] for x in log if x.endswith("violation=1")] == [
        "20 RX id=0x100 ", "21 RX id=0x123 ", "22 RX id=0x7ff ", "23 RX id=0x000 "]
    assert [x[:14] for x in log if " RXERR " in x] == ["24 RXERR id=0x", "26 RXERR id=0x"]
    assert "rx_bad=2 violation=4" in log[-1]


def test_a_switch_frame_during_a_report_is_in_the_log_in_the_order_it_took_effect(tmp_path):
    plan = draw(1, 1)
    due = 5000 + plan.phases["eps_ms"]                          # the time of a report
    late = 4
    log = run_node("bus", plan, [(due, 0x200, bytes([7] + [0] * 7), late)], tmp_path)
    at = [x for x in log if x.startswith(f"{due} ") and (" EPS " in x or " id=0x200 " in x)]
    assert len(at) == 2
    frame_first = " id=0x200 " in at[0]
    assert ("payload=1" in at[1 if frame_first else 0]) == frame_first, at
