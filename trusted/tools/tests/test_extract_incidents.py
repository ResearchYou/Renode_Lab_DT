#!/usr/bin/env python3
"""Synthetic-log tests for tools/extract_incidents.py.

usage:
    python3 -m pytest -q trusted/tools/tests/test_extract_incidents.py
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))
import extract_incidents  # noqa: E402


def sync_line(t_us: int, frame: int) -> str:
    return f"HALO_EV t={t_us} sync frame={frame}"


def hk_line(t_us: int, frame: int, lat_us: int) -> str:
    return (
        f"HALO_EV t={t_us} hk frame={frame} lat={lat_us} seq=1 mt={t_us // 1000} p=1 tc=1 "
        f"chk=ok backlog=0 cmds=0 pcrc=0000"
    )


def build_log() -> str:
    lines: list[tuple[int, str]] = []  # (t_us, line), emitted in time order
    # 10 ms SYNC grid from 0.1 s (frame 1 at 100 ms); HK with 0.3 ms latency unless overridden.
    # Frame 302 (3.11 s) is the first late HK in the plan's 3.0 s CAL window (frames 300-309).
    late = {302: 20_600, 642: 14_200}
    missing = {700, 701, 702}
    for frame in range(1, 800):
        t = 100_000 + (frame - 1) * 10_000
        lines.append((t, sync_line(t, frame)))
        if frame in missing:
            continue
        lat = late.get(frame, 300)
        lines.append((t + lat, hk_line(t + lat, frame, lat)))
    lines.append((3_005_000, "HALO_EV t=3005000 cmd id=1 op=2 arg=00000000 t_us=3005000"))
    lines.append((3_006_000, "HALO_EV t=3006000 ack id=1 status=0 crc=0123 want=0123 t_us=3006000"))
    for i in range(4):
        t = 6_509_000 + i * 41
        lines.append((t, f"HALO_EV t={t} cmd id={i + 1} op=1 arg=01000001 t_us={t}"))
        lines.append((t + 900, f"HALO_EV t={t + 900} ack id={i + 1} status=0 crc=0123 want=0123 t_us={t + 900}"))
    lines.append((7_000_000, "HALO_EV t=7000000 req op=3 t_us=7000000"))
    for part in range(3):
        t = 7_000_000 + part * 40_000
        lines.append((t, f"HALO_EV t={t} log part={part} last=0 len=200 t_us={t}"))
    lines.sort(key=lambda item: item[0])
    return "\n".join(line for _, line in lines) + "\n"


def test_b1_is_the_first_late_hk_in_a_cal_window() -> None:
    files = extract_incidents.extract(build_log())
    lines = files["b1-cal.txt"]
    assert lines[0] == "window: CAL at 3.0 s"
    assert lines[1] == "plan time: 3.00 s"
    assert lines[2] == "check id: hk-deadline"
    body = lines[3:]
    first = hk_line(3_110_000 + 20_600, 302, 20_600)
    assert body[0] == sync_line(2_940_000, 285)
    assert first in body
    times = [int(line.split()[1].split("=")[1]) for line in body]
    assert all(t_us >= 2_930_600 for t_us in times)
    assert all(t_us <= 3_130_600 + 300_000 for t_us in times)


def test_b2_is_the_dump_that_never_ends_with_the_missed_hks() -> None:
    files = extract_incidents.extract(build_log())
    lines = files["b2-dump.txt"]
    assert lines[0] == "window: DUMP_LOG at 7.0 s"
    assert lines[2] == "check id: dump-log"
    body = lines[3:]
    assert any("req op=3 t_us=7000000" in line for line in body)
    assert any("log part=0 last=0" in line for line in body)
    assert sync_line(7_090_000, 700) in body


def test_b3_is_the_script_with_late_hks_and_acks() -> None:
    files = extract_incidents.extract(build_log())
    lines = files["b3-uplink.txt"]
    assert lines[0] == "window: command script from 6.5 s"
    assert lines[2] == "check id: hk-deadline"
    body = lines[3:]
    # Frame 642 (6.51 s) is the first late HK of the script: its HK is at 6 524 200 us. The
    # excerpt starts 20 ms before, so the block sent at 6.509 s is in it.
    assert hk_line(6_510_000 + 14_200, 642, 14_200) in body
    assert int(body[0].split()[1].split("=")[1]) >= 6_504_200
    assert any("cmd id=1 " in line for line in body)
    assert any("ack id=1 " in line for line in body)


def test_each_excerpt_is_at_most_80_lines_and_has_no_cause_text() -> None:
    files = extract_incidents.extract(build_log())
    for name, lines in files.items():
        assert len(lines) <= 83, name
        joined = "\n".join(lines).lower()
        for word in ("waits for", "blocked in", "stuck in", "handler"):
            assert word not in joined, (name, word)


def test_excerpt_stays_inside_the_time_window() -> None:
    files = extract_incidents.extract(build_log())
    # Frame 302 is the first late HK of the plan's 3.0 s CAL window; its HK arrives at
    # 3 130 600 us.
    body = files["b1-cal.txt"][3:]
    times = [int(line.split()[1].split("=")[1]) for line in body]
    assert min(times) >= 3_130_600 - 200_000
    assert max(times) <= 3_130_600 + 300_000