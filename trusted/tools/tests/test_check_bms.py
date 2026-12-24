"""check_bms.py against small synthetic n1..n5 logs: one passing and one failing excerpt per check.

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests

`Sim` writes a 41 s run the way the real nodes log it: AUTO_ADDRESS at 0.5 s, SNAPSHOT every
100 ms, READ_ALL 2 ms later (answered 4, 3, 2, 1), F4 (n3/n4 cut off 22.0-22.8 s, PING 3 seen by
n1-n2, limits 0/0 at 22.2 s), F5 (n4's record after 10.0 s with a bad CRC), the PDU link (LIMITS
every 100 ms, CONT 1, 0, 1, 2 with the F6 timing) and the PHYS ticks.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_bms  # noqa: E402

STEPS = 41 * 100
F4_FROM_MS, F4_TO_MS = 22_000, 22_800
HOP_US = 300


def frame_hex(cmd: int, payload: bytes = b"", addr: int = 0, bad_crc: bool = False) -> str:
    body = bytes([len(payload) + 2, cmd, addr]) + payload
    crc = check_bms.crc16(body)
    if bad_crc:
        crc ^= 0x5A5A
    return (b"\xa5" + body + bytes([crc >> 8, crc & 0xFF])).hex()


def record(cmu: int, seq: int, mv: int = 3900, da: int = 0, v10: int = 6231) -> bytes:
    out = bytearray([cmu, seq & 0xFF])
    out += mv.to_bytes(2, "big") * 4
    out += (253).to_bytes(2, "big") + (248).to_bytes(2, "big")
    out.append(1)
    if cmu == 1:
        out += (da & 0xFFFF).to_bytes(2, "big") + v10.to_bytes(2, "big")
    return bytes(out)


def limits_payload(dis: int, chg: int) -> bytes:
    return dis.to_bytes(2, "big") + chg.to_bytes(2, "big")


class Sim:
    def __init__(self) -> None:
        self.rows: dict[int, list[tuple[int, int, str]]] = {n: [] for n in (1, 2, 3, 4, 5)}
        self.cont: list[tuple[int, int]] = [(600_000, 1), (1_000_000, 0), (1_200_000, 1),
                                            (1_400_000, 2), (1_430_000, 3)]  # (t_us, state)
        self.changes: list[tuple[int, int, int]] = [(18_600_000, 0, 0), (18_700_000, 600, 120),
                                                    (22_200_000, 0, 0), (22_900_000, 600, 120)]  # (t_us, dis, chg)
        self.read_ms: list[int] = [1000 + 100 * k + 2 for k in range(401)]
        self.snap_ms: list[int] = [1000 + 100 * k for k in range(401)]
        self.f5_ms: int | None = 10_000  # F5 in the READ_ALL at f5_ms + 2
        self.f9_ms: int | None = 18_500  # F9: module 2 misses this SNAPSHOT (stale seq)
        self.pings: list[tuple[int, int, int]] = [(1, 22_200_000, 3), (2, 22_200_300, 3),
                                                   (1, 22_300_000, 3), (2, 22_300_300, 3)]
        self.extra: list[str] = []  # extra n5 lines
        self.extra_n1: list[str] = []
        self.no_auto_cmu: int | None = None
        self.drop_answers_ms: list[int] = []  # READ_ALL answers after F4 not delivered
        self.da = "0"
        self.skip_limits_us: set[int] = set()
        self.no_f4_zero = False
        self.f4_start_us = 22_200_000

    def add(self, unit: int, t_us: int, text: str, order: int = 5) -> None:
        self.rows[unit].append((t_us, order, text))

    def rx(self, unit: int, line: str, t_us: int, cmd: int, payload: bytes = b"", addr: int = 0) -> None:
        self.add(unit, t_us, f"RX {line} t_us={t_us} {frame_hex(cmd, payload, addr)}")

    def tx(self, unit: int, line: str, t_us: int, cmd: int, payload: bytes = b"", addr: int = 0,
           bad_crc: bool = False, order: int = 5) -> None:
        self.add(unit, t_us, f"TX {line} t_us={t_us} {frame_hex(cmd, payload, addr, bad_crc)}", order)

    def limits_at(self, t_us: int) -> tuple[int, int]:
        dis, chg = 600, 120
        for ct, d, c in sorted(self.changes):
            if ct <= t_us:
                dis, chg = d, c
        return dis, chg

    def state_at(self, t_us: int) -> int:
        st = 0
        for ct, s in self.cont:
            if ct <= t_us:
                st = s
        return st

    def write(self, directory: Path) -> dict[int, list[check_bms.Event]]:
        self.addressing()
        self.chain()
        self.pdu()
        for unit, rows in self.rows.items():
            rows.sort(key=lambda item: (item[0], item[1]))
            text = ["*** Booting Zephyr OS build v4.4.1 ***", "C READY"] + [row for _t, _o, row in rows]
            (directory / f"n{unit}.log").write_text("\n".join(text) + "\n")
        return check_bms.load(directory)

    def addressing(self) -> None:
        for cmu in (1, 2, 3, 4):
            t = 504_000 + (cmu - 1) * 400
            if cmu != self.no_auto_cmu:
                self.rx(cmu, "UP", t, check_bms.AUTO_ADDRESS, bytes([cmu]))
                self.add(cmu, t + 100, "ADDRESSED")
            else:
                self.tx(cmu, "DOWN", t + 200, check_bms.AUTO_ADDRESS, bytes([cmu + 1]))
                continue
            if cmu < 4:
                self.tx(cmu, "DOWN", t + 200, check_bms.AUTO_ADDRESS, bytes([cmu + 1]))
        self.tx(4, "UP", 506_000, 0x80 | check_bms.AUTO_ADDRESS, bytes([4]), addr=4)

    def snap_seq(self, ms: int) -> int:
        return sum(1 for s in self.snap_ms if s < ms)

    def chain(self) -> None:
        snaps = set(self.snap_ms)
        reads = set(self.read_ms)
        for ms in sorted(snaps | reads):
            t = ms * 1000
            if ms in snaps:
                for cmu in (1, 2, 3, 4):
                    if cmu >= 3 and F4_FROM_MS < ms < F4_TO_MS:
                        continue  # the link n2-n3 is broken: no SNAPSHOT beyond n2
                    if cmu == 2 and self.f9_ms is not None and ms == self.f9_ms:
                        self.add(cmu, t + cmu * HOP_US, f"FAULT F9 t={(t + cmu * HOP_US)}", 4)
                        continue  # F9: module 2 misses this SNAPSHOT
                    self.rx(cmu, "UP", t + cmu * HOP_US, check_bms.SNAPSHOT)
                self.add(1, t + 100, f"TRUTH tick={ms // 10} mv=3900 3900 3900 3900 dc=253 248 "
                                      f"da={self.da} v10=6231")
            if ms not in reads:
                continue
            in_f4 = F4_FROM_MS < ms < F4_TO_MS
            seq = self.snap_seq(ms - 2)
            self.rx(1, "UP", t, check_bms.READ_ALL)
            self.rx(2, "UP", t + HOP_US, check_bms.READ_ALL)
            if in_f4:
                continue  # n3/n4 cut off: only n1 and n2 see the READ_ALL
            self.rx(3, "UP", t + 2 * HOP_US, check_bms.READ_ALL)
            self.rx(4, "UP", t + 3 * HOP_US, check_bms.READ_ALL)
            bad_f5 = self.f5_ms is not None and ms == self.f5_ms + 2
            stale_f9 = self.f9_ms is not None and ms == self.f9_ms + 2
            rec2 = record(2, seq - 1 if stale_f9 else seq)
            self.tx(4, "UP", t + 3 * HOP_US, 0x80 | check_bms.READ_ALL, record(4, seq), bad_crc=bad_f5)
            self.tx(3, "UP", t + 2 * HOP_US, 0x80 | check_bms.READ_ALL, record(4, seq) + record(3, seq))
            if ms in self.drop_answers_ms:
                continue
            self.tx(2, "UP", t + 4 * HOP_US, 0x80 | check_bms.READ_ALL,
                    record(4, seq) + record(3, seq) + rec2)
            self.tx(1, "UP", t + 5 * HOP_US, 0x80 | check_bms.READ_ALL,
                    record(4, seq) + record(3, seq) + rec2 + record(1, seq))
        for unit, t, addr in self.pings:
            self.rx(unit, "UP", t, check_bms.PING, bytes([unit]), addr=addr)
        self.add(2, 22_000_500, "FAULT F4 start t=22000500", 0)
        self.add(2, 22_800_500, "FAULT F4 end t=22800500", 0)

    def pdu(self) -> None:
        for k in range(405):
            t = 500_000 + k * 100_000
            if t in self.skip_limits_us:
                continue
            if self.no_f4_zero and self.f4_start_us <= t < 22_900_000:
                dis, chg = 600, 120
                self.add(5, t, f"RX t_us={t} {frame_hex(0x11, limits_payload(dis, chg))}", 1)
                self.add(5, t + 200, f"TX t_us={t + 200} {frame_hex(0x91, limits_payload(dis, chg))}", 1)
                self.add(5, t + 1000, f"RX t_us={t + 1000} {frame_hex(0x12, bytes(9))}", 1)
                continue
            dis, chg = self.limits_at(t)
            self.add(5, t, f"RX t_us={t} {frame_hex(0x11, limits_payload(dis, chg))}", 1)
            self.add(5, t + 200, f"TX t_us={t + 200} {frame_hex(0x91, limits_payload(dis, chg))}", 1)
            self.add(5, t + 1000, f"RX t_us={t + 1000} {frame_hex(0x12, bytes(9))}", 1)
        for ct, cs in self.cont:
            self.add(5, ct - 200, f"RX t_us={ct - 200} {frame_hex(0x10, bytes([cs]))}", 3)
            self.add(5, ct, f"TX t_us={ct} {frame_hex(0x90, bytes([cs, 0, 0]))}", 3)
            self.add(5, ct, f"CONT state={cs} bus=0", 4)
        for k in range(STEPS):
            now = k * 10_000
            dis, chg = self.limits_at(now)
            self.add(5, now, f"PHYS tick={k} c={self.state_at(now)} dis={dis} chg={chg}", 2)
        for text in self.extra:
            self.add(5, 1_000_000_000, text, 9)
        for text in self.extra_n1:
            self.add(1, 1_000_000_000, text, 9)


def dump(tmp_path: Path, sim: Sim) -> dict[int, list[check_bms.Event]]:
    return sim.write(tmp_path)


def run(name: str, logs: dict[int, list[check_bms.Event]]) -> tuple[bool, str]:
    return dict(check_bms.CHECKS)[name](logs)


def test_synthetic_run_passes_every_protocol_check(tmp_path: Path) -> None:
    logs = dump(tmp_path, Sim())
    for name, fn in check_bms.CHECKS:
        ok, detail = fn(logs)
        assert ok, f"{name}: {detail}"


def test_chain_crc_fails_on_a_corrupt_bmu_frame(tmp_path: Path) -> None:
    sim = Sim()
    sim.extra_n1.append(f"RX UP t_us=1500000 {frame_hex(check_bms.SNAPSHOT)[:-4]}dead")
    ok, detail = run("chain-crc", dump(tmp_path, sim))
    assert not ok and "n1" in detail


def test_chain_crc_fails_when_a_log_is_missing(tmp_path: Path) -> None:
    logs = dump(tmp_path, Sim())
    del logs[2]
    ok, detail = run("chain-crc", logs)
    assert not ok and detail.startswith("not reached")


def test_auto_address_fails_when_a_cmu_missed_it(tmp_path: Path) -> None:
    sim = Sim()
    sim.no_auto_cmu = 2
    ok, detail = run("auto-address", dump(tmp_path, sim))
    assert not ok and "n2" in detail


def test_auto_address_fails_on_a_second_walk(tmp_path: Path) -> None:
    sim = Sim()
    sim.extra_n1.append(f"RX UP t_us=2000000 {frame_hex(check_bms.AUTO_ADDRESS, bytes([1]))}")
    ok, detail = run("auto-address", dump(tmp_path, sim))
    assert not ok and "AUTO_ADDRESS" in detail


def test_measure_rate_fails_when_reads_are_missing(tmp_path: Path) -> None:
    sim = Sim()
    sim.read_ms = [ms for ms in sim.read_ms if not 15_000 <= ms < 16_000]
    ok, detail = run("measure-rate", dump(tmp_path, sim))
    assert not ok and "n1" in detail


def test_measure_rate_fails_without_snapshots(tmp_path: Path) -> None:
    sim = Sim()
    sim.snap_ms = []
    ok, detail = run("measure-rate", dump(tmp_path, sim))
    assert not ok and "not reached" in detail


def test_snapshot_sync_fails_when_read_all_is_late(tmp_path: Path) -> None:
    sim = Sim()
    sim.read_ms = [1024 if ms == 1002 else ms for ms in sim.read_ms]
    ok, detail = run("snapshot-sync", dump(tmp_path, sim))
    assert not ok and "n1" in detail


def test_snapshot_sync_fails_when_read_all_is_missing(tmp_path: Path) -> None:
    sim = Sim()
    sim.read_ms = [ms for ms in sim.read_ms if ms != 1002]
    ok, detail = run("snapshot-sync", dump(tmp_path, sim))
    assert not ok and "n1" in detail


def test_limits_rate_fails_on_a_long_gap(tmp_path: Path) -> None:
    sim = Sim()
    # drop the LIMITS at 5.0 s and 5.1 s: a 300 ms gap to 5.2 s
    sim.skip_limits_us = {5_000_000, 5_100_000}
    ok, detail = run("limits-rate", dump(tmp_path, sim))
    assert not ok and "LIMITS gap" in detail


def test_limits_rate_fails_on_a_watchdog(tmp_path: Path) -> None:
    sim = Sim()
    sim.extra.append("WATCHDOG")
    ok, detail = run("limits-rate", dump(tmp_path, sim))
    assert not ok and "WATCHDOG" in detail


def test_precharge_fails_when_f6_is_detected_late(tmp_path: Path) -> None:
    sim = Sim()
    sim.cont = [(600_000, 1), (1_100_000, 0), (1_300_000, 1), (1_500_000, 2), (1_530_000, 3)]
    ok, detail = run("precharge", dump(tmp_path, sim))
    assert not ok and "400-450" in detail and "500 ms" in detail


def test_precharge_fails_on_a_retry_too_early(tmp_path: Path) -> None:
    sim = Sim()
    sim.cont = [(600_000, 1), (1_000_000, 0), (1_100_000, 1), (1_300_000, 2), (1_330_000, 3)]
    ok, detail = run("precharge", dump(tmp_path, sim))
    assert not ok and "retry" in detail and "200 ms" in detail


def test_precharge_fails_on_inrush_blocked(tmp_path: Path) -> None:
    sim = Sim()
    sim.extra.append("INRUSH_BLOCKED")
    ok, detail = run("precharge", dump(tmp_path, sim))
    assert not ok and "INRUSH_BLOCKED" in detail


def test_comms_loss_fails_when_limits_stay_high(tmp_path: Path) -> None:
    sim = Sim()
    sim.no_f4_zero = True
    ok, detail = run("comms-loss", dump(tmp_path, sim))
    assert not ok and "LIMITS 0/0" in detail


def test_comms_loss_fails_without_ping_localisation(tmp_path: Path) -> None:
    sim = Sim()
    sim.pings = []
    ok, detail = run("comms-loss", dump(tmp_path, sim))
    assert not ok and "n1-n2" in detail


def test_comms_loss_fails_on_a_contactor_opening(tmp_path: Path) -> None:
    sim = Sim()
    sim.extra.append("OPEN t=22300000")
    ok, detail = run("comms-loss", dump(tmp_path, sim))
    assert not ok and "opened" in detail


def test_comms_loss_fails_when_measurements_come_back_late(tmp_path: Path) -> None:
    sim = Sim()
    sim.drop_answers_ms = [ms for ms in sim.read_ms if F4_TO_MS <= ms < 23_200]
    ok, detail = run("comms-loss", dump(tmp_path, sim))
    assert not ok and "back" in detail


def test_bad_record_fails_when_the_reread_is_late(tmp_path: Path) -> None:
    sim = Sim()
    # the next READ_ALL after the bad one (at 10.003 s) is at 10.202 s: 199 ms later
    sim.read_ms = [ms for ms in sim.read_ms if ms != 10_102]
    sim.drop_answers_ms = []
    # n4 also answers that late READ_ALL badly? no: it is the good one, just too late
    ok, detail = run("bad-record", dump(tmp_path, sim))
    assert not ok and "100 ms" in detail


def test_bad_record_fails_on_a_limit_change(tmp_path: Path) -> None:
    sim = Sim()
    # a new limits pair 17 ms after the bad record, before the re-read READ_ALL reaches n4
    sim.changes = [(10_020_000, 300, 60)] + sim.changes
    ok, detail = run("bad-record", dump(tmp_path, sim))
    assert not ok and "limits changed" in detail


def test_bad_record_fails_without_an_f5(tmp_path: Path) -> None:
    sim = Sim()
    sim.f5_ms = None
    ok, detail = run("bad-record", dump(tmp_path, sim))
    assert not ok and "not reached" in detail


def test_contactor_under_load_fails_when_opening_at_high_current(tmp_path: Path) -> None:
    sim = Sim()
    sim.da = "600"  # 60 A discharge on n1's TRUTH lines
    sim.cont = sim.cont + [(11_000_000, 0)]
    sim.extra.append("OPEN t=11000000")
    ok, detail = run("contactor-under-load", dump(tmp_path, sim))
    assert not ok and "|I|=" in detail


def test_contactor_under_load_passes_when_current_is_low(tmp_path: Path) -> None:
    sim = Sim()
    sim.cont = sim.cont + [(11_000_000, 0)]
    ok, detail = run("contactor-under-load", dump(tmp_path, sim))
    assert ok, detail


def test_chain_utilization_fails_on_a_busy_link(tmp_path: Path) -> None:
    sim = Sim()
    # two 32-byte frames every 10 ms for the whole run on n1's UP line: ~60% busy
    for k in range(STEPS * 2):
        sim.rx(1, "UP", 1_000_000 + k * 5_000, 0x84, record(1, 1))
    ok, detail = run("chain-utilization", dump(tmp_path, sim))
    assert not ok and "busy" in detail

def test_failing_check_evidence_takes_five_lines_before_and_after(tmp_path: Path) -> None:
    sim = Sim()
    dump(tmp_path, sim)
    lines = check_bms.lines_around(tmp_path, "n1 15.000s SNAPSHOT without READ_ALL")
    assert len(lines) == 11, len(lines)
    assert any("RX UP t_us=15000000" in line or "RX UP t_us=14990000" in line
               or "t_us=1500" in line for line in lines), lines


def test_failing_check_evidence_empty_when_no_event_named(tmp_path: Path) -> None:
    sim = Sim()
    dump(tmp_path, sim)
    assert check_bms.lines_around(tmp_path, "not reached: no SNAPSHOT") == []
