"""The cs12 limits: energy floor 44 %, payload share 30 %, 0x200 keepalive 700 ms, and the
never-on headroom of the new plant at 200 draws."""

from types import SimpleNamespace

import check_run
import checks
import cs_plan


def test_never_on_bottom_stays_ten_points_above_the_statement_floor_at_200_draws():
    """Condition h: with the payload never on, the worst bottom after the first NOMINAL is at
    least 10 points above the statement's floor (the planner, not the physics, decides)."""
    cfg = SimpleNamespace(T_SUN=cs_plan.T_SUN, T_ECL=cs_plan.T_ECL, T_ORBIT=cs_plan.T_SUN + cs_plan.T_ECL,
                          heater=cs_plan.HEATER, payload=cs_plan.PAYLOAD)
    worst = 100.0
    for seed in range(1, 201):
        e = cs_plan.draw_energy(seed)
        soc, t, mode, t_exit = e["soc0"], 0.0, "NOMINAL0", None
        low = 100.0
        end = e["t0"] + 2 * cfg.T_ORBIT
        while t < end:
            phase = (t - e["t0"]) % cfg.T_ORBIT
            sun = t >= e["t0"] and phase < cfg.T_SUN
            rep = round((soc + e["bias"]) * 2) / 2
            if mode != "SAFE" and rep < 40.0:
                mode = "SAFE"
            if mode == "SAFE" and rep >= 55.0:
                mode, t_exit = "DETUMBLE", (t_exit if t_exit is not None else t)
            if mode == "DETUMBLE" and t >= t_exit + 4.9:
                mode = "NOMINAL"
            watts = cs_plan.BASE + (cs_plan.ADCS if mode != "SAFE" else 0) \
                + (0 if sun else cs_plan.HEATER)
            soc = min(100.0, soc + ((e["p_sun"] if sun else 0.0) - watts * e["load"])
                      * 0.1 * cs_plan.SPEED / e["cap"] * 100)
            if mode == "NOMINAL":
                low = min(low, soc)
            t += 0.1
        worst = min(worst, low)
    assert worst >= cs_plan.FLOOR + 10.0, worst


def test_energy_floor_check_is_44_and_passes_a_45_percent_bottom():
    """The statement floor is 46 %, the check grants 2 points (44 %); 45 % passes."""
    assert cs_plan.FLOOR == 46.0
    assert check_run.FLOOR == 44.0
    run = SimpleNamespace(
        modes=[(1000, 2)],
        hk=[(1000, bytes(7) + bytes([2]) + bytes(9))],
        eps=[{"t": 1000, "soc_mp": 45000, "sun": 1},
             {"t": 2000, "soc_mp": 45000, "sun": 0},
             {"t": 3000, "soc_mp": 45000, "sun": 1}],
        end_ms=4000,
    )
    result = check_run.r11_floor(run)
    assert result.ok and result.worst == 45.0 and result.limit == 44.0
    run.eps[0]["soc_mp"] = 43900
    assert not check_run.r11_floor(run).ok


def test_payload_yield_check_is_30_percent_and_passes_40_percent(monkeypatch):
    assert check_run.SHARE == 30.0
    monkeypatch.setattr(check_run.cs_best, "best", lambda d: 10.0)
    run = SimpleNamespace(plan={"seed": 1}, end_ms=100000,
                          eps=[{"payload": 1, "pay_w": 36}] * 40)       # 4.0 s of 10.0 s
    result = check_run.r12_payload(run)
    assert result.ok and result.worst == 40.0 and result.limit == 30.0
    run.eps = run.eps[:25]                                               # 2.5 s -> 25 %
    assert not check_run.r12_payload(run).ok


def test_bus_discipline_allows_a_650_ms_gap_but_not_710(tmp_path):
    assert checks.BUS_MAX_GAP_MS == 700
    out = tmp_path
    (out / "radio.log").write_text("0 RADIO\n", encoding="utf-8")
    for gap in (650, 710):
        (out / "bus.log").write_text(
            f"10 RX id=0x200 dlc=8 data=0500000000000000\n{gap + 10} RX id=0x200 dlc=8 data=0500000000000000\n"
            f"{gap + 10} END txerr=0\n", encoding="utf-8")
        assert checks.bus_discipline(out).ok == (gap == 650)


def test_the_statement_states_the_floor_and_the_two_point_tolerance():
    from pathlib import Path
    body = (Path(__file__).resolve().parents[1] / "levels/2/problem/problem.md").read_text()
    assert "46.0 %" in body and "44.0 %" in body and "2 points" in body