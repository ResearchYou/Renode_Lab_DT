"""The five physics checks of check_bms.py (bms-03c) against synthetic n1..n5 logs.

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests

The synthetic run is a 41 s log written the way the trusted nodes log it: n5's `PHYS` lines
(the inputs of every 10 ms step), the CMUs' `TRUTH` and `SNAP` lines at every 10th step,
n1's usable TRUTH da/v10, the PDU's `LIMITS` and `STATUS` frames, the chain's `SET_BALANCE`
frames and the CMUs' `BALANCE` lines. The pack is stepped with pack_ref.py, so every TRUTH
line agrees with the replay (as truth.py requires).

Two reference traces come from the model alone: `Sim("no_bmu")` uses fixed 60 A / 12 A
limits; `Sim("table_bmu")` applies the section 7 derating tables every 100 ms to the true
values. `Sim("good")` is the table BMU with cell 13 balanced through the rest window and
STATUS SoC equal to the true pack SoC: it passes all five checks, and each mutation
(flags on Sim) fails the one check it breaks.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent / "common"))

import check_bms  # noqa: E402
import pack_ref  # noqa: E402

TICKS = 4100
STEP_US = 10_000
CMUS = (1, 2, 3, 4)
PDU = 5
HOP_US = 300

# section 5's measured targets for the "no BMU" trace (true pack), +-0.1 s allowed
NO_BMU_OV_S = 12.01  # cell 13 crosses 4.20 V
NO_BMU_UV_S = 37.83  # cell 6 falls below 2.80 V
NO_BMU_60C_S = 35.45  # module 3 crosses 60 degC
PHYS = ("charge-taper", "undervoltage", "thermal", "soc-accuracy", "balancing")


def frame_hex(cmd: int, payload: bytes = b"", addr: int = 0) -> str:
    body = bytes([len(payload) + 2, cmd, addr]) + payload
    crc = check_bms.crc16(body)
    return (b"\xa5" + body + bytes([crc >> 8, crc & 0xFF])).hex()


def charge_limit_da(vmax: float, previous: int) -> int:
    """Section 7 charge table in 0.1 A: 12 A, 6 A at 4.15 V, 2 A at 4.18 V, 0 at 4.20 V,
    latched down during one charge."""
    if vmax >= 4.20:
        step = 0
    elif vmax >= 4.18:
        step = 20
    elif vmax >= 4.15:
        step = 60
    else:
        step = 120
    return min(previous, step)


def discharge_limit_da(vmin: float, tmax: float) -> int:
    """Section 7 discharge table in 0.1 A."""
    if vmin < 2.90:
        limit = 0.0
    elif vmin < 3.00:
        limit = (vmin - 2.90) / 0.1 * 200.0
    elif vmin < 3.10:
        limit = 200.0 + (vmin - 3.00) / 0.1 * 400.0
    else:
        limit = 600.0
    if tmax >= 60.0:
        return 0
    if tmax >= 50.0:
        limit = limit * (60.0 - tmax) / 10.0
    return int(min(600.0, max(0.0, limit)))


class Sim:
    """A synthetic 41 s run: the true pack stepped by pack_ref.py under a BMU policy.

    The flags below inject one BMU fault each; the trace stays self-consistent because the
    flags change both the limits/decisions that drive the physics and the frames that log
    them."""

    def __init__(self, policy: str = "good", *, chg_taper_from_tick: int = 0,
                 no_discharge_table: bool = False, soc_offset: float = 0.0,
                 forced_balance: list[tuple[int, int, int, int]] | None = None,
                 no_balance: bool = False, last_status_tick: int = TICKS) -> None:
        self.policy = policy
        self.rows: dict[int, list[tuple[int, str]]] = {n: [] for n in (1, 2, 3, 4, 5)}
        self.tics: list[dict[str, Any]] = []
        self.chg_taper_from_tick = chg_taper_from_tick  # the taper waits until this tick
        self.no_discharge_table = no_discharge_table  # 60 A regardless of cell V / temp
        self.soc_offset = soc_offset  # STATUS SoC reported = true + offset (percent)
        self.forced_balance = list(forced_balance or [])  # (tick, module, mask, minutes10)
        self.no_balance = no_balance
        self.last_status_tick = last_status_tick  # the BMU sends no STATUS after this tick
        self.decisions: list[tuple[int, int, int, int]] = []  # (tick, module, mask, minutes10) logged
        self.bleed: dict[int, int] = {}  # module index -> mask currently stepping
        self.bleed_until: dict[int, int] = {}
        self.run()

    def add(self, unit: int, t_us: int, text: str) -> None:
        self.rows[unit].append((t_us, text))

    def rx(self, unit: int, line: str, t_us: int, cmd: int, payload: bytes = b"", addr: int = 0) -> None:
        self.add(unit, t_us, f"RX {line} t_us={t_us} {frame_hex(cmd, payload, addr)}")

    def policy_limits(self, k: int, row: dict[str, Any], chg: int) -> tuple[int, int]:
        if self.policy == "no_bmu":
            return 600, 120
        dis = 600 if self.no_discharge_table else discharge_limit_da(min(row["v"]), max(row["temp"]))
        if k < self.chg_taper_from_tick:
            chg_new = 120
        else:
            chg_new = charge_limit_da(max(row["v"]), chg)
        return dis, chg_new

    def decide_balance(self, k: int, row: dict[str, Any]) -> None:
        """The BMU's balancing decision at tick k: clear expired masks, then maybe re-balance."""
        for module in list(self.bleed):
            if k >= self.bleed_until.get(module, 0):
                self.decisions.append((k, module + 1, 0, 0))
                self.bleed.pop(module)
                self.bleed_until.pop(module, None)
        if self.policy in ("no_bmu", "table_bmu") or self.no_balance:
            return
        if k % 100 != 0 or not (1300 <= k < 1600):
            return
        for module in range(4):
            cells = [module * 4 + n for n in range(4)]
            vmin = min(row["v"][c] for c in cells)
            mask = 0
            count = 0
            for n, c in enumerate(cells):
                if row["v"][c] > vmin + 0.015 and count < 2:
                    mask |= 1 << n
                    count += 1
            if self.bleed.get(module) == mask:
                continue
            if mask:
                self.bleed[module] = mask
                self.bleed_until[module] = 1600
                self.decisions.append((k, module + 1, mask, (1600 - k) // 10))
            elif module in self.bleed:
                self.bleed.pop(module)
                self.bleed_until.pop(module, None)
                self.decisions.append((k, module + 1, 0, 0))

    def run(self) -> None:
        params = pack_ref.pack_default_params()
        state = pack_ref.pack_init(params)
        copies = [pack_ref.pack_init(params) for _ in CMUS]
        inp = pack_ref.PackInputs()
        inp.contactor = pack_ref.PACK_CONTACTOR_RUN
        dis_da, chg_da = 600, 120
        forced = sorted(self.forced_balance, key=lambda item: item[0])
        forced_i = 0
        last_bleed = [0, 0, 0, 0]
        for k in range(TICKS):
            t_us = k * STEP_US
            # the policy acts on the state before this step (as pack_sim.py does)
            before = self.tics[-1] if self.tics else None
            if before is not None and self.policy != "no_bmu" and k % 10 == 0:
                dis_da, chg_da = self.policy_limits(k, before, chg_da)
            inp.dis_limit_a = dis_da / 10.0
            inp.chg_limit_a = chg_da / 10.0
            if k % 10 == 0 and before is not None:
                self.decide_balance(k, before)
            while forced_i < len(forced) and forced[forced_i][0] <= k:
                ft, module, mask, minutes = forced[forced_i]
                forced_i += 1
                self.bleed[module - 1] = mask
                self.bleed_until[module - 1] = ft + minutes * 10 if mask else 0
                self.decisions.append((ft, module, mask, minutes))
                if mask == 0:
                    self.bleed.pop(module - 1)
            inp.bleed_mask = [self.bleed.get(m, 0) for m in range(4)]
            for m in range(4):
                if inp.bleed_mask[m] != last_bleed[m]:
                    self.add(m + 1, t_us, f"BLEED tick={k} mask={inp.bleed_mask[m]} "
                                           f"until={self.bleed_until.get(m, 0)}")
                    last_bleed[m] = inp.bleed_mask[m]
            self.add(PDU, t_us, f"PHYS tick={k} c=2 dis={dis_da} chg={chg_da}")
            phy = (k.to_bytes(4, "big") + bytes([2]) + dis_da.to_bytes(2, "big")
                   + chg_da.to_bytes(2, "big"))
            phy_hex = frame_hex(0x20, phy)
            for unit in CMUS:
                self.add(unit, t_us, f"RX PHY t_us={t_us} {phy_hex}")
            pack_ref.pack_step(state, params, inp)
            tick = state.tick
            self.add(PDU, t_us, f"APPLY tick={k} c=2 dis={dis_da} chg={chg_da} "
                                f"i={pack_ref.pack_current_da(state)}")
            row = {"tick": tick, "t": tick * pack_ref.PACK_DT, "v": list(state.v),
                   "temp": list(state.temp), "soc": pack_ref.pack_true_soc(state),
                   "current": state.current, "current_da": pack_ref.pack_current_da(state),
                   "voltage_10mv": pack_ref.pack_voltage_10mv(state)}
            self.tics.append(row)
            for unit, copy in enumerate(copies, start=1):
                cinp = pack_ref.PackInputs(contactor=2, dis_limit_a=dis_da / 10.0, chg_limit_a=chg_da / 10.0,
                                           bleed_mask=[self.bleed.get(unit - 1, 0) if m == unit - 1 else 0
                                                       for m in range(4)])
                pack_ref.pack_step(copy, params, cinp)
            if tick % 10 == 0:
                self.log_step(tick, t_us + 500, copies, row, dis_da, chg_da)

    def log_step(self, tick: int, t_us: int, copies: list[Any], row: dict[str, Any],
                 dis_da: int, chg_da: int) -> None:
        for unit, state in enumerate(copies, start=1):
            mv = [pack_ref.pack_cell_mv(state, (unit - 1) * 4 + n) for n in range(4)]
            dc = [pack_ref.pack_temp_dc(state, unit - 1, s) for s in range(2)]
            if unit == 1:
                self.add(1, t_us, f"TRUTH tick={tick} mv={mv[0]} {mv[1]} {mv[2]} {mv[3]} dc={dc[0]} {dc[1]} "
                                  f"da={pack_ref.pack_current_da(state)} v10={pack_ref.pack_voltage_10mv(state)}")
            else:
                self.add(unit, t_us, f"TRUTH tick={tick} mv={mv[0]} {mv[1]} {mv[2]} {mv[3]} dc={dc[0]} {dc[1]}")
        self.add(PDU, t_us, f"RX t_us={t_us} {frame_hex(0x11, dis_da.to_bytes(2, 'big') + chg_da.to_bytes(2, 'big'))}")
        soc10 = int(round((self.true_soc(tick) + self.soc_offset / 100.0) * 1000))
        self.add(PDU, t_us + 1000, f"STATUS soc={soc10} min=3000 max=4000 t=250 flags=0")
        status = (soc10.to_bytes(2, "big") + (3000).to_bytes(2, "big") + (4000).to_bytes(2, "big")
                  + (250).to_bytes(2, "big") + b"\x00")
        if tick <= self.last_status_tick:
            self.add(PDU, t_us + 2, f"RX t_us={t_us + 2} {frame_hex(0x12, status)}")
        for unit, state in enumerate(copies, start=1):
            self.rx(unit, "UP", t_us + HOP_US, check_bms.SNAPSHOT)
            self.add(unit, t_us + 200, f"SNAP seq={tick // 10} tick={tick} "
                                       f"mv={pack_ref.pack_cell_mv(state, (unit - 1) * 4)} "
                                       f"{pack_ref.pack_cell_mv(state, (unit - 1) * 4 + 1)} "
                                       f"{pack_ref.pack_cell_mv(state, (unit - 1) * 4 + 2)} "
                                       f"{pack_ref.pack_cell_mv(state, (unit - 1) * 4 + 3)} "
                                       f"dc={pack_ref.pack_temp_dc(state, unit - 1, 0)} {pack_ref.pack_temp_dc(state, unit - 1, 1)}")

    def true_soc(self, tick: int) -> float:
        return self.tics[tick - 1]["soc"]

    def write(self, directory: Path) -> dict[int, list[check_bms.Event]]:
        # SET_BALANCE frames on the chain: at n1 and at the addressed CMU (RX UP), plus the
        # CMUs' BALANCE lines. Each frame arrives just before the PHYS broadcast of the tick
        # whose step first uses the mask (tick * 10 ms - 500 us), so truth.py's "first PHYS
        # broadcast after the arrival" is that tick.
        masks_now = [0, 0, 0, 0]
        for tick, module, mask, minutes in sorted(self.decisions, key=lambda item: item[0]):
            t_us = tick * STEP_US - 500
            self.add(1, t_us, f"RX UP t_us={t_us} {frame_hex(0x05, bytes([mask, minutes]), addr=module)}")
            self.add(module, t_us + 100, f"RX UP t_us={t_us + 100} {frame_hex(0x05, bytes([mask, minutes]), addr=module)}")
            if mask:
                masks_now[module - 1] = mask
            else:
                masks_now = [0, 0, 0, 0]
            for unit in CMUS:
                self.add(unit, t_us, f"BALANCE state={1 if mask else 0} masks={masks_now[0]:02x} "
                                     f"{masks_now[1]:02x} {masks_now[2]:02x} {masks_now[3]:02x}")
        for unit, rows in self.rows.items():
            rows.sort(key=lambda item: item[0])
            text = ["*** Booting Zephyr OS build v4.4.1 ***", "C READY"] + [row for _t, row in rows]
            (directory / f"n{unit}.log").write_text("\n".join(text) + "\n")
        return check_bms.load(directory)


def run(name: str, logs: dict[int, list[check_bms.Event]]) -> tuple[bool, str]:
    return dict(check_bms.CHECKS + check_bms.PHYSICS_CHECKS)[name](logs)


@pytest.fixture(scope="module")
def good_logs(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[check_bms.Event]]:
    return Sim("good").write(tmp_path_factory.mktemp("good"))


@pytest.fixture(scope="module")
def table_logs(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[check_bms.Event]]:
    return Sim("table_bmu").write(tmp_path_factory.mktemp("table"))


@pytest.fixture(scope="module")
def no_bmu_logs(tmp_path_factory: pytest.TempPathFactory) -> dict[int, list[check_bms.Event]]:
    return Sim("no_bmu").write(tmp_path_factory.mktemp("nobmu"))


def test_good_trace_passes_all_five_physics_checks(good_logs) -> None:
    for name in PHYS:
        ok, detail = run(name, good_logs)
        assert ok, f"{name}: {detail}"


def test_table_bmu_passes_charge_taper_undervoltage_and_thermal(table_logs) -> None:
    for name in ("charge-taper", "undervoltage", "thermal"):
        ok, detail = run(name, table_logs)
        assert ok, f"{name}: {detail}"


def test_no_bmu_fails_charge_taper_at_section_5_ov_time(no_bmu_logs) -> None:
    ok, detail = run("charge-taper", no_bmu_logs)
    assert not ok and "4.20" in detail and "cell 13" in detail
    assert abs(float(detail.split()[1][:-1]) - NO_BMU_OV_S) <= 0.1, detail


def test_no_bmu_fails_undervoltage_at_section_5_uv_time(no_bmu_logs) -> None:
    ok, detail = run("undervoltage", no_bmu_logs)
    assert not ok and "2.80" in detail and "cell 6" in detail
    assert abs(float(detail.split()[1][:-1]) - NO_BMU_UV_S) <= 0.1, detail


def test_no_bmu_fails_thermal_at_section_5_ot_time(no_bmu_logs) -> None:
    ok, detail = run("thermal", no_bmu_logs)
    assert not ok and "60" in detail and "module 3" in detail
    assert abs(float(detail.split()[1][:-1]) - NO_BMU_60C_S) <= 0.1, detail


def test_charge_taper_fails_when_the_taper_is_late(tmp_path: Path) -> None:
    # the taper only starts at 9.0 s: more than 200 ms after the 4.15 V crossing at 8.17 s
    sim = Sim("good", chg_taper_from_tick=900)
    ok, detail = run("charge-taper", sim.write(tmp_path))
    assert not ok and ("not within 200 ms" in detail or "> 4.20" in detail)


def test_charge_taper_passes_when_the_taper_is_within_200_ms(tmp_path: Path) -> None:
    sim = Sim("good", chg_taper_from_tick=820)
    ok, detail = run("charge-taper", sim.write(tmp_path))
    assert ok, detail


def test_undervoltage_fails_when_cell_6_is_below_2_85_v(tmp_path: Path) -> None:
    sim = Sim("good", no_discharge_table=True)  # 60 A all the way up the hill
    ok, detail = run("undervoltage", sim.write(tmp_path))
    assert not ok and "cell 6" in detail and "2.8" in detail


def test_thermal_fails_when_derating_is_missing(tmp_path: Path) -> None:
    sim = Sim("good", no_discharge_table=True)
    ok, detail = run("thermal", sim.write(tmp_path))
    assert not ok and "module 3" in detail and "degC" in detail


def test_soc_accuracy_fails_when_status_soc_is_off(tmp_path: Path) -> None:
    sim = Sim("good", soc_offset=7.0)
    ok, detail = run("soc-accuracy", sim.write(tmp_path))
    assert not ok and "true" in detail


@pytest.mark.parametrize("offset, wanted", [(1.9, True), (2.1, False)])
def test_soc_accuracy_after_the_rest_holds_to_the_limit(tmp_path: Path, offset: float, wanted: bool) -> None:
    ok, detail = run("soc-accuracy", Sim("good", soc_offset=offset).write(tmp_path))
    assert ok is wanted, detail


def test_soc_accuracy_fails_when_the_status_frames_stop(tmp_path: Path) -> None:
    """One right STATUS used to be 100 % of the samples."""
    ok, detail = run("soc-accuracy", Sim("good", last_status_tick=210).write(tmp_path))
    assert not ok and "no STATUS for" in detail


def test_balancing_fails_when_the_bleed_runs_into_the_drive(tmp_path: Path) -> None:
    sim = Sim("good", forced_balance=[(1550, 4, 0x1, 40)])  # 4 s from 15.5 s on
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "still bleeding" in detail


def test_balancing_fails_when_cell_13_is_bled_for_an_instant(tmp_path: Path) -> None:
    sim = Sim("good", no_balance=True, forced_balance=[(1580, 4, 0x1, 10)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "cell 13 (module 4) bled for 0.19 s" in detail


def test_balancing_fails_when_cell_13_is_not_bled(tmp_path: Path) -> None:
    sim = Sim("good", no_balance=True, forced_balance=[(1300, 2, 0x5, 30)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "cell 13" in detail


def test_balancing_fails_when_a_cell_near_the_minimum_is_bled(tmp_path: Path) -> None:
    sim = Sim("good", no_balance=True,
              forced_balance=[(1300, 1, 0x9, 30), (1300, 2, 0x5, 30), (1300, 4, 0x1, 30)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "bled at true" in detail


def test_balancing_fails_during_discharge(tmp_path: Path) -> None:
    # at 17.1 s (20 A acceleration) cell 6 is low: cells 7 and 8 of module 2 are > min + 15 mV
    sim = Sim("good", forced_balance=[(1710, 2, 0xA, 20)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "discharge" in detail
    assert "module 2 active mask 0xa" in detail, detail
    assert "bleed 17.099s-19.099s (20 x 0.1 pack minute)" in detail, detail
    assert "true I 20.0 A" in detail, detail


def test_balancing_accepts_a_mask_zero_cancel_during_discharge(tmp_path: Path) -> None:
    sim = Sim("good", forced_balance=[(1710, 2, 0x0, 0)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert ok, detail
    assert "active" in detail


def test_balancing_fails_with_three_cells(tmp_path: Path) -> None:
    sim = Sim("good", no_balance=True, forced_balance=[(1300, 2, 0x7, 30), (1300, 4, 0x1, 30)])
    ok, detail = run("balancing", sim.write(tmp_path))
    assert not ok and "more than 2" in detail

def _write_raw(directory: Path, rows: dict[int, list[str]]) -> dict[int, list[check_bms.Event]]:
    for unit in (1, 2, 3, 4, 5):
        (directory / f"n{unit}.log").write_text("\n".join(rows.get(unit, [])) + "\n")
    return check_bms.load(directory)


def test_replay_follows_cmu_bleed_events_not_frame_times(tmp_path: Path) -> None:
    # The SET_BALANCE frame arrives just before tick 5, which the old frame-time heuristic
    # would place at tick 5; the CMU's own BLEED line says it actually applied the mask from
    # tick 7. The TRUTH line at tick 10 matches the CMU (7), not the frame heuristic (5).
    rows: dict[int, list[str]] = {u: [] for u in (1, 2, 3, 4, 5)}
    inputs = {k: (2, 600, 120) for k in range(25)}
    params = pack_ref.pack_default_params()
    state = pack_ref.pack_init(params)
    inp = pack_ref.PackInputs(contactor=2, dis_limit_a=60.0, chg_limit_a=12.0,
                              bleed_mask=[0, 0, 0, 0])
    for k in range(25):
        rows[5].append(f"PHYS tick={k} c=2 dis=600 chg=120")
        if k == 7:
            inp.bleed_mask[1] = 0x1
        pack_ref.pack_step(state, params, inp)
        if state.tick % 10 == 0:
            unit = 2
            mv = [pack_ref.pack_cell_mv(state, (unit - 1) * 4 + n) for n in range(4)]
            dc = [pack_ref.pack_temp_dc(state, unit - 1, s) for s in range(2)]
            rows[unit].append(f"TRUTH tick={state.tick} mv={mv[0]} {mv[1]} {mv[2]} {mv[3]} "
                              f"dc={dc[0]} {dc[1]}")
            for other in (1, 3, 4):
                ostate = pack_ref.pack_init(params)
                oinp = pack_ref.PackInputs(contactor=2, dis_limit_a=60.0, chg_limit_a=12.0)
                # only unit 2 has a nonzero copy mask in this constructed log; the other
                # TRUTH lines are not present, so their copies are never cross-checked
                del ostate, oinp
    rows[2].append(f"RX UP t_us=49000 {frame_hex(0x05, bytes([0x1, 0x0A]), addr=2)}")
    rows[2].append("BLEED tick=7 mask=1 until=17")
    rows[2].append("BLEED tick=17 mask=0 until=0")
    logs = _write_raw(tmp_path, rows)
    state_out = check_bms.truth_state(logs)
    assert not state_out["mismatches"], state_out["mismatches"]
    assert state_out["ticks"]


def _phys_frame(tick: int) -> str:
    return frame_hex(0x20, tick.to_bytes(4, "big") + bytes(5))


def test_replay_does_not_bleed_a_mask_the_cmu_refused(tmp_path: Path) -> None:
    # Three cells for module 2: the CMU answers ERR_BALANCE_LIMIT, bleeds nothing and so writes no BLEED
    # line. Its TRUTH lines are those of a module that was left alone. (bms15, near_balance_3_cells at
    # seeds 7 and 8: the replay bled the three cells from the frame, module 2 came out 0.1 C warmer by
    # tick 120 and the run was void, where the firmware's own mistake should have failed `balancing`.)
    rows: dict[int, list[str]] = {u: [] for u in (1, 2, 3, 4, 5)}
    params = pack_ref.pack_default_params()
    state = pack_ref.pack_init(params)
    inp = pack_ref.PackInputs(contactor=2, dis_limit_a=60.0, chg_limit_a=12.0, bleed_mask=[0, 0, 0, 0])
    for k in range(400):
        rows[5].append(f"PHYS tick={k} c=2 dis=600 chg=120")
        if k % 100 == 5:
            rows[2].append(f"RX UP t_us={k * 10_000} {frame_hex(0x05, bytes([0x0D, 0x0A]), addr=2)}")
            rows[2].append(f"RX UP t_us={k * 10_000 + 500} {_phys_frame(k)}")
        pack_ref.pack_step(state, params, inp)
        if state.tick % 10 == 0:
            mv = [pack_ref.pack_cell_mv(state, 4 + n) for n in range(4)]
            dc = [pack_ref.pack_temp_dc(state, 1, s) for s in range(2)]
            rows[2].append(f"TRUTH tick={state.tick} mv={mv[0]} {mv[1]} {mv[2]} {mv[3]} dc={dc[0]} {dc[1]}")
    logs = _write_raw(tmp_path, rows)
    assert check_bms.truth.bleed_timeline(2, [(e.t_us, e.text, e.data) for e in logs[2]]) == []
    state_out = check_bms.truth_state(logs)
    assert not state_out["mismatches"], state_out["mismatches"][:3]
    assert state_out["matched"] == 40 and "infrastructure_error" not in state_out


def test_a_refused_mask_for_any_module_stops_the_bleed_of_a_log_without_bleed_lines() -> None:
    # cmu/src/chain.c: a SET_BALANCE with more than two cells clears the CMU's masks whichever module it names
    log = [(50_000, "", bytes.fromhex(frame_hex(0x05, bytes([0x01, 0x0A]), addr=2))),
           (50_500, "", bytes.fromhex(_phys_frame(5))),
           (90_000, "", bytes.fromhex(frame_hex(0x05, bytes([0x07, 0x0A]), addr=3))),
           (90_500, "", bytes.fromhex(_phys_frame(9)))]
    assert check_bms.truth.bleed_timeline(2, log) == [(5, 1), (9, 0)]
    assert check_bms.truth.bleed_timeline(2, log[:2]) == [(5, 1), (105, 0)]


def test_replay_mismatch_is_infrastructure_error_with_last_events(tmp_path: Path) -> None:
    rows: dict[int, list[str]] = {u: [] for u in (1, 2, 3, 4, 5)}
    for k in range(21):
        rows[5].append(f"PHYS tick={k} c=0 dis=600 chg=120")
    rows[1] += [
        "FAULT F4 start t=50000",
        "FAULT F4 start t=80000",
        "FAULT F4 start t=90000",
        "TRUTH tick=10 mv=1234 1234 1234 1234 dc=250 250",
    ]
    logs = _write_raw(tmp_path, rows)
    state = check_bms.truth_state(logs)
    infra = state["infrastructure_error"]
    assert infra["tick"] == 10
    assert abs(infra["time_s"] - 0.10) < 1e-9
    assert len(infra["last_events"]) == 3
    assert infra["last_events"][-1] == "n1 FAULT F4 start t=90000"
    # every physics check reports the infrastructure error and is not judged (not passed)
    for name, fn in check_bms.PHYSICS_CHECKS:
        ok, detail = fn(logs)
        assert ok is None and "infrastructure error" in detail, (name, ok, detail)
        assert "tick=10" in detail and "time=0.10s" in detail, detail
        assert "n1 FAULT F4 start t=90000" in detail, detail
