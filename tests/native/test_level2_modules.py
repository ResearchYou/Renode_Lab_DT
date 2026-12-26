"""The three level 2 modules of the reference, compiled with gcc: planner.c at the corners of the
energy ranges, record.c with damaged and half-written copies, fault.c at the nearest cases that
must not make it act."""

import ctypes
import itertools
import shutil
import sys
from ctypes import c_bool, c_uint32
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "trusted/native"))

import flight  # noqa: E402
from cs_plan import ADCS, BASE, DT, HEATER, MRAM, PAYLOAD, SPEED, T_ECL_MS, T_ORBIT_MS, T_SUN_MS  # noqa: E402
from test_modules import Inputs, Planner  # noqa: E402


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return flight.build(tmp_path_factory.mktemp("level2"), level=2)


@pytest.fixture
def obc(lib, tmp_path):
    """A computer of its own: fresh statics and an MRAM of zeros."""
    copy = tmp_path / "obc.so"
    shutil.copyfile(lib, copy)
    c = ctypes.CDLL(str(copy))
    c.planner_payload.restype = c_bool
    c.record_load.restype = c_bool
    c.crc32.restype = c_uint32
    return c


# ---- planner ------------------------------------------------------------------------------------

def orbits(obc, p_sun, cap, load, bias, soc=75.0):
    """Two orbits from the start of a sun, in NOMINAL: (lowest true charge, seconds of payload)."""
    planner, lowest, on_ms, pay = Planner(), soc, 0, False
    for t in range(0, 2 * T_ORBIT_MS, 100):
        phase = t % T_ORBIT_MS
        sun = phase < T_SUN_MS
        entry_ms = T_SUN_MS - phase if sun else T_ORBIT_MS - phase + T_SUN_MS
        pay = obc.planner_payload(ctypes.byref(planner), ctypes.byref(Inputs(
            soc=round((soc + bias) * 2), sun=sun, eclipse_entry_ds=(entry_ms + 50) // 100)))
        watts = BASE + ADCS + (0 if sun else HEATER) + (PAYLOAD if pay else 0)
        soc = min(100.0, soc + ((p_sun if sun else 0) - watts * load) * DT * SPEED / cap * 100)
        lowest = min(lowest, soc)
        on_ms += 100 * pay
    assert T_ECL_MS == T_ORBIT_MS - T_SUN_MS
    return lowest, on_ms / 1000


@pytest.mark.parametrize("p_sun, cap", list(itertools.product((4.2, 4.8), (7.6, 8.4))))
def test_planner_keeps_the_floor_at_a_corner_of_the_energy_ranges(obc, p_sun, cap):
    """Array and battery at a corner, loads 4 % high and a gauge that reads 1 point high."""
    lowest, payload = orbits(obc, p_sun, cap, load=1.04, bias=1.0)
    assert lowest >= 51.5, lowest
    assert payload > 3.0
    assert orbits(obc, p_sun, cap, load=0.96, bias=-1.0)[1] > 3.0


def test_planner_switches_at_its_reserve(obc):
    def wants(soc, sun=True, entry_ds=0, on=False):
        return obc.planner_payload(ctypes.byref(Planner(on=on)), ctypes.byref(
            Inputs(soc=soc, sun=sun, eclipse_entry_ds=entry_ds)))

    assert wants(162) and not wants(161)                    # 46 + 14 + 20 %, and 1 % of hysteresis
    assert wants(160, on=True) and not wants(159, on=True)
    assert not wants(200, sun=False)
    # 19 s of sun left to use: 0.1845 half-percents in each tenth of a second at 110:1
    assert wants(162 - 35, entry_ds=200) and not wants(161 - 35, entry_ds=200)


# ---- record -------------------------------------------------------------------------------------

class Record(ctypes.Structure):
    _fields_ = [("generation", c_uint32), ("counter", c_uint32), ("seq", ctypes.c_uint16),
                ("mode", ctypes.c_uint8), ("reserved", ctypes.c_uint8), ("crc", c_uint32)]


SIZE = ctypes.sizeof(Record)
AT = {"A": MRAM["copy_a"] - MRAM["cfg"], "B": MRAM["copy_b"] - MRAM["cfg"]}


def mram(obc):
    return (ctypes.c_uint8 * 0x2000).in_dll(obc, "host_mram")


def store(obc, counter, seq=1, mode=2):
    obc.record_store(ctypes.byref(Record(counter=counter, seq=seq, mode=mode)))


def load(obc):
    r = Record()
    return (r.counter, r.seq, r.mode) if obc.record_load(ctypes.byref(r)) else None


def copies(obc):
    return {k: bytes(mram(obc)[at:at + SIZE]) for k, at in AT.items()}


def test_nothing_is_loaded_at_the_first_boot(obc):
    assert load(obc) is None
    ctypes.memset(mram(obc), 0xFF, 0x80)
    assert load(obc) is None


def test_both_copies_hold_the_newest_state(obc):
    store(obc, 100, seq=16383, mode=0)
    store(obc, 101, seq=0, mode=1)
    now = copies(obc)
    assert now["A"] == now["B"]
    r = Record.from_buffer_copy(now["A"])
    assert (r.generation, r.counter, r.seq, r.mode, r.reserved) == (2, 101, 0, 1, 0)
    assert load(obc) == (101, 0, 1)
    store(obc, 102)
    assert Record.from_buffer_copy(copies(obc)["A"]).generation == 3


@pytest.mark.parametrize("copy", ["A", "B"])
@pytest.mark.parametrize("field", [name for name, _ in Record._fields_])
def test_one_flipped_bit_in_one_copy_loses_nothing(obc, copy, field):
    store(obc, 100, seq=5)
    store(obc, 101, seq=6)
    mram(obc)[AT[copy] + getattr(Record, field).offset] ^= 1
    assert load(obc) == (101, 6, 2)


def test_two_damaged_copies_are_not_loaded(obc):
    store(obc, 100)
    for at in AT.values():
        mram(obc)[at + Record.counter.offset] ^= 1
    assert load(obc) is None


@pytest.mark.parametrize("copy, words", [(c, w) for c in "AB" for w in (1, 2, 3)])
def test_an_interrupted_write_leaves_the_old_or_the_new_state(obc, copy, words):
    """The power goes after `words` words of one copy: before that, A was written completely."""
    store(obc, 100, seq=5, mode=1)
    old = copies(obc)
    store(obc, 101, seq=6, mode=2)
    half = copies(obc)[copy][:4 * words] + old[copy][4 * words:]
    want = {"A": old["A"], "B": old["B"]} if copy == "A" else {"A": copies(obc)["A"], "B": old["B"]}
    want[copy] = half
    for k, at in AT.items():
        mram(obc)[at:at + SIZE] = want[k]
    assert load(obc) == ((100, 5, 1) if copy == "A" else (101, 6, 2))


# ---- faults -------------------------------------------------------------------------------------

class Fault(ctypes.Structure):
    _fields_ = [("spare", c_uint32 * 16)]


class FaultOut(ctypes.Structure):
    _fields_ = [("payload_off", c_bool), ("adcs_off", c_bool)]


class Bench:
    """fault_step every 50 ms, with the reports that are due, as main.c calls it."""

    def __init__(self, obc):
        self.obc, self.state, self.t = obc, Fault(), 1000
        obc.fault_step.restype = FaultOut

    def step(self, **inputs):
        inputs.setdefault("switches", 7)
        out = self.obc.fault_step(ctypes.byref(self.state), ctypes.byref(Inputs(**inputs)), self.t)
        return out.payload_off, out.adcs_off

    def power(self, reports):
        """One EPS report every 100 ms with these powers in 0.1 W; payload held off after each."""
        held = []
        for w10 in reports:
            held.append(self.step(eps_new=True, payload_w10=w10)[0])
            self.t += 50
            self.step(payload_w10=w10)
            self.t += 50
        return held

    def quiet(self, ms, **inputs):
        """`ms` without a rate report: (time since the start of it, ADCS held off) every 50 ms."""
        seen = []
        for at in range(50, ms + 50, 50):
            self.t += 50
            seen.append((at, self.step(**inputs)[1]))
        return seen


def test_two_reports_of_4_5_watt_are_inrush(obc):
    assert not any(Bench(obc).power([32, 32, 45, 45, 32, 45, 45, 32]))


def test_ten_reports_of_exactly_4_watt_are_normal(obc):
    assert not any(Bench(obc).power([32, 45, 45] + [40] * 10 + [32]))


def test_three_reports_above_4_watt_keep_the_payload_off_for_2_s(obc):
    bench = Bench(obc)
    assert bench.power([32, 41, 41]) == [False] * 3
    third = bench.t
    assert bench.power([41]) == [True]
    held = bench.power([0] * 25)
    assert held == [True] * 19 + [False] * 6
    assert bench.t - third >= 2000


def test_a_gap_of_400_ms_is_no_silence(obc):
    bench = Bench(obc)
    bench.step(rate_new=True)
    for _ in range(5):
        assert not any(off for _, off in bench.quiet(350))
        bench.t += 50
        assert not bench.step(rate_new=True)[1]           # the report after 400 ms


def test_500_ms_of_silence_switch_the_adcs_off_for_0_5_to_1_5_s(obc):
    bench = Bench(obc)
    bench.step(rate_new=True)
    seen = bench.quiet(2000)
    first = next(at for at, held in seen if held)
    back = next(at for at, held in seen if at > first and not held)
    assert first == 500 and 500 <= back - first <= 1500


def test_no_silence_without_a_rate_report_before_or_with_the_adcs_off(obc):
    assert not any(off for _, off in Bench(obc).quiet(2000))
    bench = Bench(obc)
    bench.step(rate_new=True, switches=2)
    assert not any(off for _, off in bench.quiet(2000, switches=2))
