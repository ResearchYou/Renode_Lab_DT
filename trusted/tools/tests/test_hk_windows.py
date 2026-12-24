#!/usr/bin/env python3
"""Synthetic-log tests for tools/hk_windows.py.

usage:
    python3 -m pytest -q trusted/tools/tests/test_hk_windows.py
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))
import hk_windows  # noqa: E402


def sync_line(frame: int) -> str:
    return f"HALO_EV t={frame * 10_000} sync frame={frame}"


def hk_line(frame: int, lat_us: int) -> str:
    t_us = frame * 10_000 + lat_us
    return (
        f"HALO_EV t={t_us} hk frame={frame} lat={lat_us} seq=1 mt={t_us // 1000} p=1 tc=1 "
        f"chk=ok backlog=0 cmds=0 pcrc=0000"
    )


def log_lines(frames: list[int], lat: int = 300) -> str:
    out = []
    for frame in frames:
        out.append(sync_line(frame))
        out.append(hk_line(frame, lat))
    return "\n".join(out) + "\n"


def by_name(text: str) -> dict[str, dict]:
    return {st["name"]: st for st in hk_windows.windows(text)}


def test_window_names_and_order_match_section_5() -> None:
    names = [st["name"] for st in hk_windows.windows("")]
    assert names == [
        "nominal", "science1", "cal-3.0", "cal-3.5", "cal-4.0", "script", "after-script",
        "dump-7.0", "science2", "end",
    ]


def test_level1_report_windows_have_no_dump_window() -> None:
    names = [st["name"] for st in hk_windows.windows("", level=1)]
    assert "dump-7.0" not in names
    assert names == [
        "nominal", "science1", "cal-3.0", "cal-3.5", "cal-4.0", "script", "after-script",
        "science2", "end",
    ]


def test_nominal_window_counts_hk_and_zero_late() -> None:
    st = by_name(log_lines([50, 100, 199]))["nominal"]
    assert st["hk"] == 3 and st["late"] == 0 and st["missing"] == 0
    assert st["p99_ms"] == 0.3 and st["max_ms"] == 0.3


def test_hk_over_two_ms_is_counted_late() -> None:
    text = log_lines([300, 301], lat=2500)
    st = by_name(text)["cal-3.0"]
    assert st["hk"] == 2 and st["late"] == 2 and st["max_ms"] == 2.5


def test_hk_at_exactly_two_ms_is_not_late() -> None:
    text = log_lines([300], lat=2000)
    assert by_name(text)["cal-3.0"]["late"] == 0


def test_missing_hk_counted_from_sync_frames() -> None:
    text = sync_line(700) + "\n" + sync_line(701) + "\n" + hk_line(701, 300) + "\n"
    st = by_name(text)["dump-7.0"]
    assert st["hk"] == 1 and st["missing"] == 1 and st["late"] == 0


def test_science1_covers_both_frame_ranges() -> None:
    text = log_lines([200, 299, 410, 599])
    st = by_name(text)["science1"]
    assert st["hk"] == 4
    assert st["frames"] == "200-299,410-599"


def test_frames_outside_every_window_are_ignored() -> None:
    st = by_name(log_lines([1, 20, 50, 999]))["nominal"]
    assert st["hk"] == 1 and st["frames"] == "50-199"


def test_p99_is_nearest_rank() -> None:
    # 100 frames: 99 at 300 us and one at 1900 us -> p99 is 1900 us (second largest is 300).
    lines = []
    for frame in range(641, 646):  # 5 frames in the script window
        lines += [sync_line(frame), hk_line(frame, 300)]
    lines += [sync_line(646), hk_line(646, 1900)]
    st = by_name("\n".join(lines) + "\n")["script"]
    assert st["hk"] == 6
    assert st["max_ms"] == 1.9
    # p99 index = ceil(99*6/100)-1 = 5 -> largest value = 1900
    assert st["p99_ms"] == 1.9


def test_line_format_matches_contract() -> None:
    st = hk_windows.windows(log_lines([50]))[0]
    assert hk_windows.format_line(st) == (
        "win=nominal frames=50-199 hk=1 late=0 missing=0 p99_ms=0.3 max_ms=0.3"
    )


def test_duplicate_hk_lines_are_both_counted() -> None:
    text = sync_line(645) + "\n" + hk_line(645, 300) + "\n" + hk_line(645, 2500) + "\n"
    st = by_name(text)["script"]
    assert st["hk"] == 2 and st["late"] == 1 and st["missing"] == 0