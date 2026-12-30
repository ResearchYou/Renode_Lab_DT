"""The trusted side of the host suite: the cases of a level and the values the rules give.

Expected values come from the grader's own model (common/vg_ref.py, vg_uds_ref.py), never from the
participant's process. Some inputs are drawn per run, next to the fixed nearest accepted and nearest
rejected value of every rule.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import vg_ref  # noqa: E402
import vg_uds_ref  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

RESULT = {"OK": 0, "DLC": 1, "CRC": 2, "COUNTER": 3}


class Group:
    """Cases that share one process and its state, in order."""

    def __init__(self, name: str, out: list[Case]) -> None:
        self.name, self.out, self.n = name, out, 0

    def add(self, call: str, args: tuple, expect: Any = (), show: str = "") -> None:
        self.n += 1
        self.out.append(Case(f"{self.name}-{self.n:02d}", call, args, expect, group=self.name, show=show))


def e2e_cases(rng: random.Random, out: list[Case]) -> None:
    for run, start in enumerate((1, rng.randrange(16))):
        g, model = Group(f"e2e-{run}", out), vg_ref.E2EState()
        g.add("e2e_init", ())

        def feed(counter: int, dlc: int = 8, crc: int = 0) -> None:
            data = bytearray(vg_ref.pack_101(counter & 15, rng.randrange(6000), 1, 1))
            data[7] ^= crc
            want = model.validate(dlc, 0x101, bytes(data))
            g.add("e2e_validate", (dlc, 0x101, bytes(data)), RESULT[want],
                  f"a frame with counter {counter & 15}, DLC {dlc}, {'a wrong' if crc else 'a right'} CRC")

        c = start
        feed(c)
        feed(c + 1, dlc=7)
        feed(c + 1, crc=1 << rng.randrange(8))
        for step in (1, 2, 0, 1, 3, 1, 2, 15, 1, 2, 2, 2, 2, 2, 2):
            c += step
            feed(c)
        g.add("e2e_drops", (), (model.drop_dlc, model.drop_crc, model.drop_counter), "drops: dlc, crc, counter")
        g.add("e2e_reset", ())
        model.reset()
        feed(c + 7)
        feed(c + 8)
        g.add("e2e_drops", (), (model.drop_dlc, model.drop_crc, model.drop_counter), "a reset keeps the drop counters")


def value_cases(rng: random.Random, out: list[Case]) -> None:
    drawn = [rng.randrange(6000) for _ in range(4)]
    out += [Case(f"speed-{v}", "speed", (v,), vg_ref.veh_to_disp_raw(v))
            for v in dict.fromkeys((0, 4, 5, 14, 15, 5005, 40944, 40945, 65535, *drawn))]
    out += [Case(f"soc-{v}", "soc", (v,), vg_ref.soc_x2_to_pct(v)) for v in (0, 1, 2, 19, 20, 155, 254, 255)]
    out += [Case(f"batt-low-{v}", "batt_low", (v,), vg_ref.batt_low(v)) for v in (0, 19, 20, 21, 200)]
    pairs = [(3500, -1800), (3500, 450), (2500, 20), (2500, -20), (2500, 19), (2500, -19), (2500, 60), (2500, -60),
             (3500, 32767), (3500, -32768), (0, -500), (rng.randrange(2000, 4500), rng.randrange(-2000, 2000))]
    out += [Case(f"power-{v}-{i}", "power", (v, i), vg_ref.pack_power_kw(v, i)) for v, i in dict.fromkeys(pairs)]


def cluster_cases(rng: random.Random, out: list[Case]) -> None:
    g, model = Group("cluster", out), vg_ref.ClusterModel()

    def build(t: int, show: str) -> None:
        fields, timed_out = model.build(t)
        g.add("cluster_build", (t,), (int(timed_out), fields["speed_valid"], fields["disp_speed_x10"], fields["soc_pct"],
                                      fields["batt_low"], fields["brake_warn"], fields["pack_power_kw"]),
              f"timed out, SpeedValid, DispSpeed, SoC, BattLow, BrakeWarn, PackPower {show}")

    def good(t: int, speed: int) -> None:
        if model.tick(t):
            pass
        model.on_101(t, speed)
        g.add("cluster_tick", (t,), lambda _values: True)
        g.add("cluster_101", (t, speed))

    g.add("cluster_init", ())
    build(0, "before any frame")
    speed = rng.randrange(1000, 6000)
    good(1000, speed)
    build(2000, "after one good frame")
    good(11000, speed)
    build(12000, "after two good frames")
    model.on_130(1)
    g.add("cluster_130", (1,))
    model.on_1a0(19, 2500, -60)
    g.add("cluster_1a0", (19, 2500, -60))
    build(41000, "30.000 ms after the last good frame")
    build(41001, "30.001 ms after the last good frame")
    good(60000, speed + 7)
    model.on_101_invalid()
    g.add("cluster_bad", ())
    good(70000, speed + 7)
    build(71000, "good, bad, good: one good frame since the bad one")
    good(80000, speed + 7)
    build(81000, "two good frames in a row")
    good(130000, speed)
    build(131000, "one good frame after a timeout")
    good(170000, speed)
    build(171000, "two good frames 40 ms apart: a timeout between them")
    good(180000, speed)
    build(181000, "two good frames 10 ms apart")


def door_cases(rng: random.Random, out: list[Case]) -> None:
    g = Group("doors", out)
    g.add("doors_init", ())
    counter, doors = 0, 0
    first = rng.randrange(1, 16)
    for value in (None, first, None, first, first ^ 8, 0, *[None] * 14):
        if value is not None:
            g.add("doors_set", (value,), int(value != doors), f"doors {doors:#x} then {value:#x}")
            doors = value
        counter = (counter + 1) & 15
        g.add("doors_next", (), (0, vg_ref.pack_210(counter, doors)), f"counter {counter}, doors {doors:#x}")


def uds_cases(rng: random.Random, out: list[Case], level: int) -> None:
    seed = rng.randrange(1, 1 << 32)
    drops = [rng.randrange(1 << 20) for _ in range(12)]
    g, model = Group("uds", out), vg_uds_ref.UdsServer(seed)
    g.add("uds_init", (seed,))
    g.add("uds_drops", tuple(drops))
    t = 1_000_000

    def ask(*request: int, wait_us: int = 20_000, show: str = "") -> bytes:
        nonlocal t
        t += wait_us
        want = model.handle(t, bytes(request), drops)
        g.add("uds_request", (t, bytes(request)), want, f"request {bytes(request).hex()}{show}")
        return want

    def key(wrong: int) -> None:
        seed_word = int.from_bytes(ask(0x27, 1)[2:], "big")
        ask(0x27, 2, *(vg_uds_ref.seed_key(seed_word) ^ wrong).to_bytes(4, "big"))

    ask(0x10, 3)
    ask(0x22, 0xF1, 0x95)
    ask(0x22, 0x12, 0x34)
    ask(0x22, 0xF1)
    ask(0x10, 4)
    ask(0x10, 3, 0)
    ask(0x10, 1)
    ask(0x99)
    if level >= 2:
        ask(0x22, 0xF1, 0x90)
        ask(0x22, 0xD0, 0x01)
        ask(0x22, 0xD0, 0x02)
    if level < 3:
        return
    ask(0x2E, 0xD0, 0x10, 0, 5, show=" in the default session")
    ask(0x10, 3)
    ask(0x2E, 0xD0, 0x10, 0, 5, show=" while locked")
    ask(0x27, 2, 1, 2, 3, 4, show=" without a seed")
    key(1)
    key(1 << rng.randrange(1, 32))
    key(0xA5A5A5A5)
    ask(0x27, 1, show=" 20 ms after the third wrong key")
    ask(0x27, 1, wait_us=1_960_000, show=" 1.98 s after the third wrong key")
    t += 40_000
    key(1)
    key(0)
    ask(0x2E, 0xD0, 0x10, 0, 5)
    ask(0x2E, 0xD0, 0x11, 0, 5)
    ask(0x2E, 0xD0, 0x10, 0)
    ask(0x2E, 0xD0, 0x10, 0, 6, wait_us=5_000_000, show=" exactly 5 s after the last request")
    ask(0x2E, 0xD0, 0x10, 0, 7, wait_us=5_000_001, show=" 5.000001 s after the last request")
    ask(0x10, 3)
    ask(0x2E, 0xD0, 0x10, 0, 5, show=" after a new session: locked again")


def isotp_cases(rng: random.Random, out: list[Case]) -> None:
    def send(name: str, length: int, flow: list[tuple[int, int, int]]) -> None:
        payload = rng.randbytes(length)
        g, model = Group(f"isotp-{name}", out), vg_uds_ref.IsotpTx(payload)
        g.add("tx_init", (payload,))
        flow = list(flow)
        while not model.done:
            if model.waiting_fc:
                status, bs, stmin = flow.pop(0) if flow else (0, 0, 0)
                fc = vg_uds_ref.encode_fc(bs, stmin, status)
                want = model.feed_fc(fc)
                g.add("tx_fc", (fc,), want if want >= 0 else (lambda v: v[0] < 0), f"flow control {fc[:3].hex()}")
                if model.waiting_fc:
                    g.add("tx_next", (), (0, b"", 1, 0), "nothing before the flow control allows it")
                continue
            frame = model.next_frame()
            if model.done:  # nothing is left to wait for: what a full last block leaves behind is not asked
                g.add("tx_next", (), lambda v, f=frame: (v[0], bytes(v[1]), v[3]) == (1, f, 1), "the last frame, done")
            else:
                g.add("tx_next", (), (1, frame, int(model.waiting_fc), 0), "frame, waits for flow control, done")

    for length in (1, 7, 8, 13, 14, 20, 51):
        send(f"{length}", length, [(0, 0, 5)])
    send("blocks", 51, [(1, 0, 0), (0, 2, 5), (0, 3, 0), (0, 2, 9)])
    send("overflow", 20, [(2, 0, 0)])
    send("long", 127, [(0, 0, 0)])  # 18 consecutive frames: the sequence number wraps from 15 to 0
    out += [Case(f"stmin-{v:#x}", "stmin", (v,), vg_uds_ref.stmin_us(v)) for v in (0, 1, 5, 0x7F, 0xF1, 0xF9)]


def cases(level: int, rng: random.Random | None = None) -> list[Case]:
    rng = rng or random.SystemRandom()
    out: list[Case] = []
    e2e_cases(rng, out)
    value_cases(rng, out)
    cluster_cases(rng, out)
    door_cases(rng, out)
    uds_cases(rng, out, level)
    if level >= 2:
        isotp_cases(rng, out)
    return out
