#!/usr/bin/env python3
"""C-against-Python vectors for the R1-R3 gateway model (gw_e2e + gw_cluster)."""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "common"))

import vg_ref  # noqa: E402


@pytest.fixture(scope="module")
def gw_cli() -> Path:
    binary = TESTS / "gw_cli"
    subprocess.run(["make", "-C", str(TESTS), "-s", "gw_cli"], check=True)
    assert binary.is_file()
    return binary


def make_events() -> list[tuple[str, object]]:
    rng = random.Random(0x47573032)
    events: list[tuple[str, object]] = []
    events.append(("RESET", None))
    counters = {0x101: 0, 0x110: 0, 0x130: 0, 0x1A0: 0}
    t = 100_000
    for step in range(600):
        choice = rng.random()
        if choice < 0.10:
            t += rng.choice([0, 4000, 10_000, 20_000, 31_000, 50_000])
            events.append(("B", t))
            if rng.random() < 0.03:
                events.append(("RESET", None))
                counters = {0x101: 0, 0x110: 0, 0x130: 0, 0x1A0: 0}
            continue
        t += rng.choice([1_000, 5_000, 10_000, 20_000])
        msg = rng.choice([0x101, 0x101, 0x130, 0x1A0, 0x110])
        if rng.random() < 0.25:
            link = rng.choice(["ok", "dlc", "crc", "counter_repeat", "counter_jump", "counter_ok2"])
        else:
            link = "normal"
        if msg == 0x101:
            counters[msg] = (counters[msg] + 1) & 0x0F
            counter = counters[msg]
            speed = rng.randrange(0, 6000)
            data = bytes(vg_ref.pack_101(counter, speed, rng.randrange(8), rng.randrange(2)))
        elif msg == 0x110:
            counters[msg] = (counters[msg] + 1) & 0x0F
            counter = counters[msg]
            data = bytes(vg_ref.pack_110(counter, rng.randrange(4096), rng.randrange(4096),
                                         rng.randrange(4096), rng.randrange(4096)))
        elif msg == 0x130:
            counters[msg] = (counters[msg] + 1) & 0x0F
            counter = counters[msg]
            data = bytes(vg_ref.pack_130(counter, rng.randrange(2), rng.randrange(2)))
        else:
            counters[msg] = (counters[msg] + 1) & 0x0F
            counter = counters[msg]
            data = bytes(vg_ref.pack_1a0(counter, rng.randrange(256), rng.randrange(65536),
                                         rng.randrange(-3000, 3000)))
        dlc = 8
        if link == "dlc":
            dlc = rng.choice([0, 4, 7])
        elif link == "crc":
            data = bytearray(data)
            data[7] ^= rng.randrange(1, 256)
            data = bytes(data)
        elif link in ("counter_repeat", "counter_jump", "counter_ok2"):
            body = bytearray(data)
            body[7] = 0  # placeholder, CRC recomputed after counter change
            if msg == 0x101:
                current = vg_ref.unpack(0x101, data)["counter"]
                new_counter = (current + {"counter_repeat": 0, "counter_jump": rng.randrange(3, 15),
                                          "counter_ok2": 2}[link]) & 0x0F
                m = vg_ref.unpack(0x101, data)
                data = bytes(vg_ref.pack_101(new_counter, m["veh_speed_x100"], m["gear"],
                                             m["ready_to_drive"]))
            elif msg == 0x130:
                m = vg_ref.unpack(0x130, data)
                new_counter = (m["counter"] + {"counter_repeat": 0, "counter_jump": 5,
                                               "counter_ok2": 2}[link]) & 0x0F
                data = bytes(vg_ref.pack_130(new_counter, m["brake_fault"], m["abs_active"]))
            elif msg == 0x1A0:
                m = vg_ref.unpack(0x1A0, data)
                new_counter = (m["counter"] + {"counter_repeat": 0, "counter_jump": 7,
                                               "counter_ok2": 2}[link]) & 0x0F
                data = bytes(vg_ref.pack_1a0(new_counter, m["soc_x2"], m["packv_x10"],
                                             m["packi_x10"]))
            else:
                m = vg_ref.unpack(0x110, data)
                new_counter = (m["counter"] + {"counter_repeat": 0, "counter_jump": 3,
                                               "counter_ok2": 2}[link]) & 0x0F
                data = bytes(vg_ref.pack_110(new_counter, m["wheel_fl"], m["wheel_fr"],
                                             m["wheel_rl"], m["wheel_rr"]))
        events.append(("P", (msg, dlc, t, data)))
    return events


def test_c_against_python_gateway_model(gw_cli: Path) -> None:
    events = make_events()
    lines: list[str] = []
    commands: list[str] = []
    expected: list[str] = []
    model = vg_ref.GatewayModel()
    for kind, payload in events:
        if kind == "RESET":
            lines.append("RESET")
            model.reset()
        elif kind == "B":
            t_us = payload
            cmd = f"B {t_us}"
            lines.append(cmd)
            commands.append(cmd)
            out, timed_out = model.build(t_us)
            expected.append(
                f"B {out['speed_valid']} {out['disp_speed_x10']} {out['soc_pct']} "
                f"{out['batt_low']} {out['brake_warn']} {out['pack_power_kw']} {1 if timed_out else 0}")
        else:
            msg, dlc, t_us, data = payload
            name = f"{msg:03x}"
            cmd = f"P {name} {dlc} {t_us} {data.hex()}"
            lines.append(cmd)
            commands.append(cmd)
            result = model.on_pt(msg, dlc, t_us, data)
            state = model.e2e[msg]
            expected.append(
                f"P {name} {result} {1 if state.ref_valid else 0} {state.ref_counter} "
                f"{state.drop_dlc} {state.drop_crc} {state.drop_counter}")
    out = subprocess.run([str(gw_cli)], input="\n".join(lines) + "\n", capture_output=True,
                         text=True, check=True).stdout.splitlines()
    assert len(out) == len(expected)
    for line, exp, actual in zip(commands, expected, out):
        assert actual == exp, f"{line}: C {actual!r} Python {exp!r}"
    print(f"GW_VECTORS events={len(events)} builds={sum(1 for k, _ in events if k == 'B')} "
          f"frames={sum(1 for k, _ in events if k == 'P')} all_match=1")
