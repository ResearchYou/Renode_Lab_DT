#!/usr/bin/env python3
"""Synthetic log tests for tools/halo_check.py, one passing and one failing excerpt per check.

usage:
    python3 -m pytest -q trusted/tools/tests/test_halo_check.py
"""

from __future__ import annotations

import sys
from pathlib import Path
TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))
sys.path.insert(0, str(TOOLS_DIR.parent / "common"))
import halo_check  # noqa: E402
import halo_ref  # noqa: E402

N = halo_ref.BLOCK_SAMPLES
OK_BYTES = int(0.42 * N * 2)  # 42 % of raw, inside the 60 % bound
BAD_BYTES = int(0.75 * N * 2)  # 75 % of raw, over the 60 % bound


def hk_line(frame: int, t_us: int, lat_us: int, mt_ms: int | None = None, chk: str = "ok",
            p: int | None = None, tc: int | None = None) -> str:
    """One BC HK line. Defaults: a snapshot taken 10 ms before the SYNC is sent."""
    if mt_ms is None:
        mt_ms = (t_us - lat_us) // 1000 - 10
    if p is None:
        p = halo_ref.pressure_view(mt_ms / 1000.0)
    if tc is None:
        tc = halo_ref.temp_cdeg_view(mt_ms / 1000.0)
    return (
        f"HALO_EV t={t_us} hk frame={frame} lat={lat_us} seq=1 mt={mt_ms} p={p} tc={tc} "
        f"chk={chk} backlog=0 cmds=0 pcrc=0000"
    )


def sync_line(frame: int, t_us: int) -> str:
    return f"HALO_EV t={t_us} sync frame={frame}"


def sci_line(block: int, lat_us: int = 10000, ok: int = 1, err: int = 0,
             nbytes: int = OK_BYTES) -> str:
    return (
        f"HALO_EV t={block * 20000 + 600000 + lat_us} sci-out block={block} lat={lat_us} "
        f"nbits={nbytes * 8} bytes={nbytes} ok={ok} err={err}"
    )


def plan_line(count: int) -> str:
    return f"HALO_EV t=1234 plan sci={count}"


def end_line(t_us: int = 10_050_000) -> str:
    return (
        f"HALO_EV t={t_us} end frames=990 hk=989 crc_errors=0 len_errors=0 sync_skips=0 "
        f"link_crc_errors=0 link_len_errors=0 link_sync_skips=0 link_drops=0"
    )


def frames(lines: list[str]) -> str:
    return "\n".join(lines) + "\n"


def base(planned: int = 2, lat_us: int = 300) -> list[str]:
    """The minimal well-formed log: frames 50 and 51 answered at 300 us, both blocks ok."""
    return [
        plan_line(planned),
        sync_line(50, 590_000),
        hk_line(50, 590_000 + lat_us, lat_us),
        sync_line(51, 600_000),
        hk_line(51, 600_000 + lat_us, lat_us),
        sci_line(0),
        sci_line(1),
        end_line(),
    ]


def run(lines: list[str]) -> dict[str, tuple[bool, str]]:
    return {cid: (ok, detail) for cid, ok, detail in halo_check.run_checks(frames(lines))}


# ---- boot ------------------------------------------------------------------------------

def test_boot_passes_for_hk_at_300_ms() -> None:
    ok, detail = run([sync_line(20, 290_000), hk_line(20, 290_300, 300)])["boot"]
    assert ok
    assert "290.3 ms" in detail


def test_boot_fails_for_hk_after_500_ms() -> None:
    ok, detail = run([sync_line(60, 690_000), hk_line(60, 690_300, 300)])["boot"]
    assert not ok
    assert "690.3 ms" in detail and "500.0 ms" in detail


# ---- meteo-fresh, exact age ------------------------------------------------------------

def test_meteo_fresh_passes_at_exactly_250_ms() -> None:
    # latency 300 us and mt = t_us // 1000: age is exactly 250 ms.
    ok, detail = run(base(lat_us=300))["meteo-fresh"]
    assert ok
    assert "2/2" in detail


# ---- hk-deadline -----------------------------------------------------------------------

def test_hk_deadline_passes_at_exactly_2_ms() -> None:
    ok, detail = run(base())["hk-deadline"]
    assert ok
    assert "frames 50-999" in detail


def test_hk_deadline_names_late_frames() -> None:
    lines = base()
    lines[2] = hk_line(50, 594_100, 4100)
    lines[4] = hk_line(51, 602_200, 2200)
    ok, detail = run(lines)["hk-deadline"]
    assert not ok
    assert "50 by 4.1 ms" not in detail
    assert "50 at 0.59 s, CAL request at 3.00 s, by 4.1 ms" in detail
    assert "51 at 0.60 s, CAL request at 3.00 s, by 2.2 ms" in detail


def test_hk_deadline_names_the_trace_request_near_frame_941() -> None:
    lines = base()
    # Frame 941 is at 9.50 s; a 2.5 ms HK there is late and nearest the 9.50 s TRACE request.
    lines.append(sync_line(941, 9_500_000))
    lines.append(hk_line(941, 9_502_500, 2500))
    ok, detail = run(lines)["hk-deadline"]
    assert not ok
    assert "941 at 9.50 s, TRACE request at 9.50 s, by 2.5 ms" in detail


def test_hk_deadline_fails_on_missing_hk() -> None:
    lines = base()
    del lines[4]  # frame 51 gets no HK
    ok, detail = run(lines)["hk-deadline"]
    assert not ok
    assert "missing HK for frames 51" in detail


# ---- hk-latency ------------------------------------------------------------------------

def test_hk_latency_passes_at_the_limits() -> None:
    # 100 frames: one at 1.0 ms (p99 = 1.0 ms) and one at 1.8 ms (max), the rest at 0.1 ms.
    lines = []
    for frame in range(50, 150):
        lines += [sync_line(frame, frame * 10_000), hk_line(frame, frame * 10_000 + 100, 100)]
    lines[-1] = hk_line(149, 1_490_000 + 1800, 1800)
    lines[-3] = hk_line(148, 1_480_000 + 1000, 1000)
    ok, detail = run(lines)["hk-latency"]
    assert ok
    assert "p99=1.0 ms max=1.8 ms" in detail


def test_hk_latency_fails_over_max() -> None:
    lines = [sync_line(50, 590_000), hk_line(50, 590_300, 300),
             sync_line(51, 600_000), hk_line(51, 601_900, 1900)]
    ok, detail = run(lines)["hk-latency"]
    assert not ok
    assert "max=1.9 ms" in detail


def test_hk_latency_fails_over_p99() -> None:
    lines = []
    for frame in range(50, 250):  # 200 frames, so p99 is the second largest
        lines += [sync_line(frame, frame * 10_000), hk_line(frame, frame * 10_000 + 100, 100)]
    lines[-1] = hk_line(249, 2_490_000 + 1200, 1200)
    lines[-3] = hk_line(248, 2_480_000 + 1100, 1100)
    lines[-5] = hk_line(247, 2_470_000 + 1050, 1050)  # 3 of 200 over 1.0 ms: p99 is 1050 us
    lines[-7] = hk_line(246, 2_460_000 + 1010, 1010)
    ok, detail = run(lines)["hk-latency"]
    assert not ok
    assert "p99=1.0 ms max=1.2 ms" in detail or "p99=1.1 ms max=1.2 ms" in detail
    assert "limits p99 <= 1.0 ms, max <= 1.8 ms" in detail


# ---- hk-consistent ---------------------------------------------------------------------

def test_hk_consistent_passes_for_valid_chk() -> None:
    ok, detail = run(base())["hk-consistent"]
    assert ok
    assert "2/2" in detail


def test_hk_consistent_names_frame_with_bad_chk() -> None:
    lines = base()
    lines[2] = hk_line(50, 590_300, 300, chk="bad")
    ok, detail = run(lines)["hk-consistent"]
    assert not ok
    assert "frame 50 chk=bad" in detail





# ---- meteo-fresh -----------------------------------------------------------------------

def test_meteo_fresh_passes_for_fresh_snapshot() -> None:
    ok, detail = run(base())["meteo-fresh"]
    assert ok
    assert "2/2" in detail


def test_meteo_fresh_fails_for_stale_snapshot() -> None:
    # Frame 50: HK at 600.300 ms, lat 300 us, mt = 400 ms -> age 200 ms, fresh.
    # Frame 51: HK at 600.300 ms, lat 300 us, mt = 300 ms -> age 300 ms, stale.
    lines = [plan_line(2), sync_line(50, 600_000), hk_line(50, 600_300, 300, mt_ms=400),
             sync_line(51, 600_000), hk_line(51, 600_300, 300, mt_ms=300),
             sci_line(0), sci_line(1), end_line()]
    checks = run(lines)
    ok, detail = checks["meteo-fresh"]
    assert not ok, detail
    assert "frame 51 age 300000 us" in detail and "stale" in detail


def test_meteo_fresh_fails_outside_the_model() -> None:
    lines = base()
    lines[2] = hk_line(50, 590_300, 300, p=6000, tc=-5470)
    ok, detail = run(lines)["meteo-fresh"]
    assert not ok
    assert "frame 50" in detail and "0.5 % model" in detail


def test_meteo_fresh_fails_on_missing_field_without_guessing() -> None:
    lines = base()
    lines[2] = " ".join(
        part for part in lines[2].split() if not part.startswith("mt=")
    )
    ok, detail = run(lines)["meteo-fresh"]
    assert not ok
    assert "missing mt" in detail


# ---- science ---------------------------------------------------------------------------

def test_science_passes_for_well_formed_blocks() -> None:
    ok, detail = run(base())["science"]
    assert ok
    assert "2/2" in detail


def test_science_names_a_failing_block_only() -> None:
    lines = base()
    lines[6] = sci_line(1, ok=0, err=-3)
    ok, detail = run(lines)["science"]
    assert not ok
    assert "block 1 ok=0 err=-3" in detail
    assert "block 0" not in detail


def test_science_fails_over_the_size_bound() -> None:
    lines = base()
    lines[5] = sci_line(0, nbytes=BAD_BYTES)
    ok, detail = run(lines)["science"]
    assert not ok
    assert "block 0 bytes=" in detail and "over 60 %" in detail


def test_science_fails_on_late_block_and_missing_block() -> None:
    lines = base(planned=3)
    lines[5] = sci_line(0, lat_us=350_000)
    ok, detail = run(lines)["science"]
    assert not ok
    assert "block 0 lat over 300 ms" in detail and "missing blocks 2" in detail


# ---- no-safe-mode ----------------------------------------------------------------------

def test_no_safe_mode_passes_with_two_missed_in_a_row() -> None:
    lines = [sync_line(f, f * 10_000) for f in range(50, 54)]
    lines += [hk_line(50, 500_300, 300), hk_line(53, 530_300, 300)]
    ok, detail = run(lines)["no-safe-mode"]
    assert ok
    assert "frames 50-53" in detail


def test_no_safe_mode_fails_on_three_missed_in_a_row() -> None:
    lines = [sync_line(f, f * 10_000) for f in range(50, 55)]
    lines += [hk_line(50, 500_300, 300), hk_line(54, 540_300, 300)]
    ok, detail = run(lines)["no-safe-mode"]
    assert not ok
    assert "3 missed HK in a row at frames 51" in detail


# ---- uplink ----------------------------------------------------------------------------

def cmd_line(cid: int, op: int, arg: int, t_us: int) -> str:
    return f"HALO_EV t={t_us} cmd id={cid} op={op} arg={arg:08x} t_us={t_us}"


def ack_line(cid: int, status: int, crc: int, want: int, t_us: int) -> str:
    return f"HALO_EV t={t_us} ack id={cid} status={status} crc={crc:04x} want={want:04x} t_us={t_us}"


def hk_pcrc_line(frame: int, t_us: int, lat_us: int, pcrc: int) -> str:
    line = hk_line(frame, t_us, lat_us)
    return line.replace("pcrc=0000", f"pcrc={pcrc:04x}")


def uplink_log(cmd_crc_wrong: int | None = None) -> list[str]:
    """Two CMDs (a PARAM_SET id 1 and a CAL id 2), both acked with the right table CRC."""
    table = halo_ref.params_init()
    cal = halo_ref.cal_init()
    crc0 = halo_ref.params_crc(table, cal)
    arg1 = (1 << 24) | 0x123456
    halo_ref.params_set(table, arg1)
    crc1 = halo_ref.params_crc(table, cal)
    lines = [
        sync_line(50, 590_000),
        hk_pcrc_line(50, 590_300, 300, crc0),
        cmd_line(1, halo_ref.OP_PARAM_SET, arg1, 600_000),
        ack_line(1, 0, crc1, crc1, 600_300),
        cmd_line(2, halo_ref.OP_CAL, 0, 610_000),
        ack_line(2, 0, crc1, crc1, 610_300),
        sync_line(51, 620_000),
        hk_pcrc_line(51, 620_300, 300, crc1),
    ]
    if cmd_crc_wrong is not None:
        lines[3] = ack_line(1, 0, cmd_crc_wrong, crc1, 600_300)
    return lines


def cal_uplink_log(ack_new: bool = False, hk_grace_new: bool = False,
                   hk_late_new: bool = True) -> list[str]:
    """A CAL id 1 at 3.0 s with correction -212 Pa; HKs before, within grace and after 250 ms."""
    table = halo_ref.params_init()
    old_crc = halo_ref.params_crc(table, halo_ref.cal_init())
    new_crc = halo_ref.params_crc(table, halo_ref.cal_table(-212))
    arg = (-212) & 0xFFFFFFFF
    lines = [
        sync_line(50, 590_000),
        hk_pcrc_line(50, 590_300, 300, old_crc),
        cmd_line(1, halo_ref.OP_CAL, arg, 3_000_000),
        ack_line(1, 0, new_crc if ack_new else old_crc, new_crc, 3_000_300),
        sync_line(51, 3_100_000),
        hk_pcrc_line(51, 3_100_300, 300, new_crc if hk_grace_new else old_crc),
        sync_line(52, 3_300_000),
        hk_pcrc_line(52, 3_300_300, 300, new_crc if hk_late_new else old_crc),
    ]
    return lines


def test_uplink_accepts_cal_ack_before_or_after_and_hk_within_250_ms() -> None:
    for ack_new in (False, True):
        for hk_grace_new in (False, True):
            ok, detail = run(cal_uplink_log(ack_new, hk_grace_new))["uplink"]
            assert ok, (ack_new, hk_grace_new, detail)


def test_uplink_fails_hk_with_old_crc_after_250_ms_and_names_the_cal() -> None:
    ok, detail = run(cal_uplink_log(hk_late_new=False))["uplink"]
    assert not ok
    assert "HK 52: param_crc 0x1634, expected 0x0CF9 after CAL id 1 (correction -212 Pa)" in detail


def test_uplink_fails_when_the_cal_table_is_not_in_the_crc() -> None:
    # The old parameter-only CRC (0x41e8) omits the 256 zero calibration bytes even at boot.
    lines = uplink_log()
    lines[1] = hk_pcrc_line(50, 590_300, 300, 0x41E8)
    ok, detail = run(lines)["uplink"]
    assert not ok
    assert "HK 50: param_crc 0x41E8, expected 0x1634" in detail


def test_uplink_passes_when_every_cmd_is_acked_in_order_with_matching_crc() -> None:
    ok, detail = run(uplink_log())["uplink"]
    assert ok, detail
    assert "2 CMD" in detail


def test_ack_uses_arrival_time_for_hk_ordering_not_the_cmd_stamp() -> None:
    # A CMD sent before an HK but acked after it: the HK may still carry the previous table,
    # because the BC had not received the ACK when the HK was built. The ACK line's prefix t=
    # is the arrival and its trailing t_us= is the CMD's send stamp.
    table = halo_ref.params_init()
    cal = halo_ref.cal_init()
    crc0 = halo_ref.params_crc(table, cal)
    arg1 = (1 << 24) | 0x123456
    halo_ref.params_set(table, arg1)
    crc1 = halo_ref.params_crc(table, cal)
    lines = [
        sync_line(50, 590_000),
        hk_pcrc_line(50, 590_300, 300, crc0),
        cmd_line(1, halo_ref.OP_PARAM_SET, arg1, 600_000),
        f"HALO_EV t=600_900 ack id=1 status=0 crc={crc1:04x} want={crc1:04x} t_us=600_000",
        sync_line(51, 600_000),
        hk_pcrc_line(51, 600_300, 300, crc0),
    ]
    ok, detail = run(lines)["uplink"]
    assert ok, detail


def test_uplink_fails_on_a_wrong_ack_crc_naming_the_id() -> None:
    ok, detail = run(uplink_log(cmd_crc_wrong=0x1234))["uplink"]
    assert not ok
    assert "id 1 crc=1234" in detail
    assert "id 2" not in detail


def test_every_section_7_id_has_a_line_in_order() -> None:
    ids = [cid for cid, _, _ in halo_check.run_checks("")]
    assert ids == [
        "boot", "hk-deadline", "hk-latency", "hk-consistent", "meteo-fresh", "science",
        "uplink", "dump-log", "no-safe-mode", "trace",
    ]


def test_weights_match_section_7() -> None:
    weights = {cid: w for cid, w, _, _ in halo_check.CHECKS}
    assert weights == {
        "boot": 2, "hk-deadline": 25, "hk-latency": 10, "hk-consistent": 10,
        "meteo-fresh": 8, "science": 15, "uplink": 10, "dump-log": 8,
        "no-safe-mode": 10, "trace": 2,
    }


# ---- dump-log --------------------------------------------------------------------------

def dump_log_excerpt(missing_last: bool = False, wrong_part: bool = False,
                     part_len: int = 50, late_us: int = 20_000) -> list[str]:
    """A DUMP_LOG at 7.0 s answered with 5 parts 0..4, last on part 4, all within 1.0 s."""
    lines = [f"HALO_EV t=7000000 req op={halo_ref.OP_DUMP_LOG} t_us=7000000"]
    for part in range(5):
        last = 1 if part == 4 else 0
        if missing_last and part == 4:
            last = 0
        num = part + 100 if wrong_part and part == 2 else part
        t = 7_000_000 + late_us + part * 1_000
        lines.append(f"HALO_EV t={t} log part={num} last={last} len={part_len} t_us={t}")
    lines += [sync_line(701, 7_010_000), hk_pcrc_line(701, 7_010_300, 300,
                                                      halo_ref.params_crc(halo_ref.params_init()))]
    return lines


def test_dump_log_passes_for_all_parts_within_a_second() -> None:
    ok, detail = run(dump_log_excerpt())["dump-log"]
    assert ok, detail
    assert "all parts 0..last" in detail


def test_dump_log_fails_when_last_is_not_set() -> None:
    ok, detail = run(dump_log_excerpt(missing_last=True))["dump-log"]
    assert not ok
    assert "last flag not set" in detail


def test_dump_log_fails_on_a_missing_part() -> None:
    ok, detail = run(dump_log_excerpt(wrong_part=True))["dump-log"]
    assert not ok
    assert "parts [0, 1, 102, 3, 4]" in detail


def test_dump_log_fails_over_the_text_limit() -> None:
    ok, detail = run(dump_log_excerpt(part_len=250))["dump-log"]
    assert not ok
    assert "over 200 bytes" in detail


def test_dump_log_fails_when_answer_is_late() -> None:
    ok, detail = run(dump_log_excerpt(late_us=1_100_000))["dump-log"]
    assert not ok
    assert "last part after 1104.0 ms" in detail


# ---- trace -----------------------------------------------------------------------------

def trace_events(kind: int = 0, thread: int = 0, first_t: int = 1_000_000,
                 bad_pair: bool = False) -> list[tuple[int, int, int, int]]:
    events = []
    for i in range(64):
        k = halo_ref.KIND_SWITCH_IN if i % 2 == 0 else halo_ref.KIND_SWITCH_OUT
        th = [1, 2, 3, 4, 5][(i // 2) % 5]
        if i == 10:
            k = halo_ref.KIND_ISR_ENTER if not bad_pair else halo_ref.KIND_ISR_EXIT
        if i == 11:
            k = halo_ref.KIND_ISR_EXIT if not bad_pair else halo_ref.KIND_ISR_ENTER
        if kind and i == 20:
            k = kind
        if thread and i == 21:
            th = thread
        events.append((first_t + i * 10, k, th, 0))
    return events


def trace_line(events: list[tuple[int, int, int, int]]) -> str:
    # ev= is the raw 8-byte event in wire order (little-endian fields), as the BC hex-dumps it.
    ev = " ".join(
        halo_ref.trace_event_pack(halo_ref.TraceEvent(*e)).hex() for e in events
    )
    cmd = cmd_line(1, halo_ref.OP_TRACE, 0, 9_500_000)
    return f"{cmd}\nHALO_EV t=9500000 trace count={len(events)} t_us=9500000 ev={ev}"


def test_trace_passes_for_64_paired_events() -> None:
    ok, detail = run([trace_line(trace_events())])["trace"]
    assert ok, detail
    assert "64 events" in detail


def test_trace_fails_on_an_unknown_kind() -> None:
    ok, detail = run([trace_line(trace_events(kind=9))])["trace"]
    assert not ok
    assert "unknown kind(s): 9" in detail


def test_trace_fails_on_an_unknown_thread_id() -> None:
    ok, detail = run([trace_line(trace_events(thread=9))])["trace"]
    assert not ok
    assert "unknown thread id(s): 9" in detail


def test_trace_fails_on_an_unpaired_isr_exit() -> None:
    ok, detail = run([trace_line(trace_events(bad_pair=True))])["trace"]
    assert not ok
    assert "ISR exit without enter" in detail


def test_trace_fails_on_fewer_than_64_events() -> None:
    ok, detail = run([trace_line(trace_events()[:63])])["trace"]
    assert not ok
    assert "count=63 events=63" in detail


def test_trace_fails_on_non_monotonic_timestamps() -> None:
    events = trace_events()
    events[5] = (events[4][0] - 1, events[5][1], events[5][2], events[5][3])
    ok, detail = run([trace_line(events)])["trace"]
    assert not ok
    assert "before" in detail