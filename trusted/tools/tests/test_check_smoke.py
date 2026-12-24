"""check_smoke.py against the smoke dump in smoke_ref/.

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests

smoke_ref/ is a passing 20 s smoke dump (n0 the BMU, n1..n4 the CMUs, n5 the PDU). Every test
runs one item on a clean copy of it (all items pass), then breaks one thing in a copy and
checks the item, and only that item, fails.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_smoke  # noqa: E402
import pack_ref  # noqa: E402


@pytest.fixture(autouse=True)
def recorded_stimulus(monkeypatch: pytest.MonkeyPatch) -> None:
    """smoke_ref/ was recorded when the true pack started at 72 % and the drive with 5 A; its
    replay must too."""
    monkeypatch.setattr(pack_ref, "PACK_DEFAULT_SOC", 0.72)
    monkeypatch.setattr(pack_ref, "DRIVE_FIRST_TICK_A", 5.0)


REF = Path(__file__).resolve().parent / "smoke_ref"
ITEMS = ("addressed", "served", "read_rate", "records", "truth_replay", "hop_hold", "balance",
         "pdu")


def load(directory: Path) -> dict[int, list[check_smoke.Event]]:
    return {unit: check_smoke.events(directory / f"n{unit}.log") for unit in (0, 1, 2, 3, 4, 5)}


def run_item(name: str, logs: dict[int, list[check_smoke.Event]]) -> tuple[bool, str]:
    checker = {
        "addressed": check_smoke.check_addressed,
        "served": check_smoke.check_served,
        "read_rate": check_smoke.check_read_rate,
        "records": check_smoke.check_records,
        "truth_replay": check_smoke.check_truth,
        "hop_hold": check_smoke.check_hold,
        "balance": check_smoke.check_balance,
        "pdu": check_smoke.check_pdu,
    }[name]
    return checker(logs)


def edit_line(path: Path, predicate, replace) -> None:
    lines = path.read_text().splitlines()
    for i, line in enumerate(lines):
        if predicate(line):
            lines[i] = replace(line)
            path.write_text("\n".join(lines) + "\n")
            return
    raise AssertionError(f"no line to edit in {path.name}")


@pytest.mark.parametrize("item", ITEMS)
def test_smoke_ref_passes(item: str) -> None:
    ok, detail = run_item(item, load(REF))
    assert ok, detail


def test_addressed_fails_when_a_cmu_missed_auto_address(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n2.log", lambda l: l.startswith("RX UP") and " a503010002" in l,
              lambda l: "ADDRESSED")
    ok, detail = run_item("addressed", load(tmp_path / "dump"))
    assert not ok and "n2" in detail


def test_served_fails_without_a_ping_answer(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n0.log", lambda l: l.startswith("RSP cmd=6 addr=3 st=3"), lambda l: "")
    ok, detail = run_item("served", load(tmp_path / "dump"))
    assert not ok and "PING 3" in detail


def test_read_rate_fails_when_a_read_all_is_missing(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log",
              lambda l: l.startswith("RX UP") and " a5020300" in l,
              lambda l: "")
    ok, detail = run_item("read_rate", load(tmp_path / "dump"))
    assert not ok and ("spacing" in detail or "due" in detail)


def test_records_fail_when_a_snap_differs_from_its_record(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n2.log", lambda l: l.startswith("SNAP seq=10 "),
              lambda l: l.replace("tick=", "mv=1 1 1 1 dc=0 0 tick="))
    ok, detail = run_item("records", load(tmp_path / "dump"))
    assert not ok and "seq 10" in detail


def test_truth_replay_fails_when_a_truth_line_is_wrong(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log", lambda l: l.startswith("TRUTH tick=100 "),
              lambda l: "TRUTH tick=100 mv=1 1 1 1 dc=0 0 da=0 v10=0")
    ok, detail = run_item("truth_replay", load(tmp_path / "dump"))
    assert not ok and "tick 100" in detail


def test_hop_hold_fails_when_a_forwarded_frame_is_late(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    edit_line(tmp_path / "dump" / "n1.log",
              lambda l: l.startswith("TX DOWN") and " a5020300" in l,
              lambda l: "TX DOWN t_us=%s a5020300f7af" % (int(l.split()[2].split("=")[1]) + 100))
    ok, detail = run_item("hop_hold", load(tmp_path / "dump"))
    assert not ok and "n1" in detail


def test_balance_fails_when_a_cmu_leaves_the_mask_on(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    p = tmp_path / "dump" / "n3.log"
    lines = p.read_text().splitlines()
    lines = [line for line in lines if not line.startswith("BALANCE state=0")]
    p.write_text("\n".join(lines) + "\n")
    ok, detail = run_item("balance", load(tmp_path / "dump"))
    assert not ok and "n3 never cleared" in detail


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def frame_hex(cmd: int, payload: bytes = b"", addr: int = 0) -> str:
    body = bytes([len(payload) + 2, cmd, addr]) + payload
    crc = crc16(body)
    return (b"\xa5" + body + bytes([crc >> 8, crc & 0xFF])).hex()


def pdu_log_lines() -> list[str]:
    """A small passing PDU story on n5: CONTACTORS 1 at 0.6 s, 0 at 1.0 s, 1 at 1.2 s, 2 at
    1.38 s once GET_BUS shows the bus at 92 % of the pack; LIMITS every 100 ms from 0.5 s
    applied 20 ms later on the PHYS ticks. The frames are merged with the 10 ms PHYS ticks
    (tick k at k * 10 ms) in time order, as n5 writes them."""
    pack = 6231  # 62.31 V in 10 mV, as the CMU 1 record in smoke_ref carries
    frames: list[tuple[int, str]] = []
    cont: list[tuple[int, int, int]] = []  # (time, state, bus)

    def rx_tx(t_us: int, cmd: int, payload: bytes = b"", rsp: int | None = None) -> None:
        frames.append((t_us, f"RX t_us={t_us} {frame_hex(cmd, payload)}"))
        if rsp is not None:
            frames.append((t_us + 200, f"TX t_us={t_us + 200} {frame_hex(0x80 | cmd, rsp)}"))

    rx_tx(600_000, 0x10, bytes([1]), bytes([1, 0, 0]))
    cont.append((600_200, 1, 0))
    rx_tx(1_000_000, 0x10, bytes([0]), bytes([0, 0, 0]))
    cont.append((1_000_200, 0, 0))
    rx_tx(1_200_200, 0x10, bytes([1]), bytes([1, 0, 0]))
    cont.append((1_200_400, 1, 0))
    for k in range(48):
        t = 500_000 + k * 100_000
        # the first two LIMITS carry the run's initial limits (600 / 120); the rest alternate
        dis, chg = (600, 120) if k < 2 else ((550, 110) if k % 2 == 0 else (600, 120))
        rx_tx(t, 0x11, bytes([dis >> 8, dis & 0xFF, chg >> 8, chg & 0xFF]),
              bytes([dis >> 8, dis & 0xFF, chg >> 8, chg & 0xFF]))
        rx_tx(t + 1_000, 0x12, bytes([0x02, 0xC8, 0x0D, 0x48, 0x0F, 0x3C, 0x00, 0xFD, 0x00]),
              bytes([0x00, 0x00]))
    for k in range(20):
        bus = min(pack, int(pack * (1 - (5 / 6) ** (k + 1))))
        rx_tx(1_300_000 + k * 10_000, 0x13, b"", bytes([bus >> 8, bus & 0xFF, 0, 0]))
    bus_at_close = 5800  # 58.00 V in 10 mV, 93 % of the 62.31 V pack
    rx_tx(1_380_000, 0x10, bytes([2]), bytes([2, bus_at_close >> 8, bus_at_close & 0xFF]))
    cont.append((1_380_200, 2, bus_at_close))
    applied: list[tuple[int, int, int]] = []
    for j in range(48):
        at = 500_000 + j * 100_000 + 20_000
        dis, chg = (600, 120) if j < 2 else ((550, 110) if j % 2 == 0 else (600, 120))
        applied.append((at, dis, chg))
    items: list[tuple[int, int, str]] = [(t, 1, text) for t, text in frames]
    items += [(t, 0, f"CONT state={s} bus={b}") for t, s, b in cont]
    for k in range(2000):
        now = k * 10_000
        dis, chg = 600, 120
        for at, d, c in applied:
            if now >= at:
                dis, chg = d, c
        state = 0
        for t, s, _b in cont:
            if now >= t:
                state = s
        items.append((now, 2, f"PHYS tick={k} c={state} dis={dis} chg={chg}"))
    items.sort(key=lambda item: (item[0], item[1]))
    return ["*** Booting Zephyr OS build v4.4.1 ***", "C READY"] + [text for _, _, text in items]


def clean_pdu_logs(tmp_path: Path) -> dict[int, list[check_smoke.Event]]:
    """The smoke_ref logs for n0..n4 and a small written PDU story for n5."""
    shutil.copytree(REF, tmp_path / "dump")
    (tmp_path / "dump" / "n5.log").write_text("\n".join(pdu_log_lines()) + "\n")
    return load(tmp_path / "dump")


def test_pdu_passes_on_a_clean_f6_retry(tmp_path: Path) -> None:
    ok, detail = run_item("pdu", clean_pdu_logs(tmp_path))
    assert ok, detail


def test_pdu_fails_when_inrush_blocked_is_logged(tmp_path: Path) -> None:
    logs = clean_pdu_logs(tmp_path)
    logs[5].append(check_smoke.Event(None, "INRUSH_BLOCKED"))
    ok, detail = run_item("pdu", logs)
    assert not ok and "INRUSH_BLOCKED" in detail


F5_US = 10_010_000
F5_GRID_READS = (10_009_000, 10_109_001)


def f5_logs(tmp_path: Path) -> dict[int, list[check_smoke.Event]]:
    """The passing smoke_ref logs with an F5 bad-CRC READ_ALL answer at 10.01 s in n4's log,
    and n1's two grid READ_ALLs around it (10.009 s before it, 10.109 s after it)."""
    shutil.copytree(REF, tmp_path / "dump")
    with (tmp_path / "dump" / "n4.log").open("a") as f:
        f.write(f"FAULT F5 t={F5_US}\n")
    n1 = tmp_path / "dump" / "n1.log"
    lines = [line for line in n1.read_text().splitlines()
             if not (line.startswith(("RX UP", "TX DOWN")) and "a5020300f7af" in line
                     and F5_GRID_READS[0] <= int(line.split("t_us=")[1].split()[0]) <= F5_GRID_READS[1])]
    n1.write_text("\n".join(lines) + "\n")
    for t_us in F5_GRID_READS:
        insert_line(n1, t_us, "RX UP")
        insert_line(n1, t_us + 200, "TX DOWN")
    return load(tmp_path / "dump")


def insert_line(path: Path, t_us: int, text: str) -> None:
    """Insert one log line in time order (before the first line stamped later). The frame is a
    valid READ_ALL command, like the BMU sends it."""
    lines = path.read_text().splitlines()
    new = f"{text} t_us={t_us} {frame_hex(0x03)}"
    for i, line in enumerate(lines):
        if line.startswith(("RX", "TX")) and "t_us=" in line and \
                int(line.split("t_us=")[1].split()[0]) > t_us:
            lines.insert(i, new)
            break
    else:
        lines.append(new)
    path.write_text("\n".join(lines) + "\n")


def test_f5_is_found_in_the_cmu_log(tmp_path: Path) -> None:
    logs = f5_logs(tmp_path)
    assert check_smoke.find_f5(logs) == F5_US
    assert check_smoke.find_f5(load(REF)) is None


def read_read_rate_after(tmp_path: Path, inserts: list[tuple[int, str]]) -> tuple[bool, str]:
    f5_logs(tmp_path)
    for t_us, text in inserts:
        insert_line(tmp_path / "dump" / "n1.log", t_us, text)
        if text == "RX UP":
            insert_line(tmp_path / "dump" / "n1.log", t_us + 200, "TX DOWN")
    logs = load(tmp_path / "dump")
    return check_smoke.check_read_rate(logs, check_smoke.find_f5(logs))


def test_read_rate_allows_one_reread_within_100ms_after_f5(tmp_path: Path) -> None:
    # F5 at 10.01 s; the grid READ_ALLs around it are at 10.009 s and 10.109 s. The BMU
    # re-reads at 10.05 s: that one extra READ_ALL is allowed.
    ok, detail = read_read_rate_after(tmp_path, [(10_050_000, "RX UP")])
    assert ok, detail
    assert "1 re-read" in detail


def test_read_rate_allows_the_missing_seq_at_f5(tmp_path: Path) -> None:
    """The F5 bad-CRC READ_ALL answer is dropped on its way up (n3 logs BAD_FRAME CRC), so the
    grid READ_ALL at 10.009 s is unanswered at n1; the next answered one carries seq 92 after
    90, the seq the SNAPSHOT behind the lost answer took."""
    f5_logs(tmp_path)
    n1 = tmp_path / "dump" / "n1.log"
    lines = [line for line in n1.read_text().splitlines()
             if not (line.startswith("TX UP") and line.split()[3].startswith("a5428304")
                     and F5_GRID_READS[0] <= int(line.split("t_us=")[1].split()[0]) <= F5_GRID_READS[1])]
    n1.write_text("\n".join(lines) + "\n")
    logs = load(tmp_path / "dump")
    ok, detail = check_smoke.check_read_rate(logs, check_smoke.find_f5(logs))
    assert ok, detail


def test_read_rate_rejects_a_second_reread_within_100ms(tmp_path: Path) -> None:
    ok, detail = read_read_rate_after(tmp_path, [(10_040_000, "RX UP"), (10_070_000, "RX UP")])
    assert not ok and "extra READ_ALLs" in detail


def test_read_rate_rejects_an_unanswered_read_later_than_100ms_after_f5(tmp_path: Path) -> None:
    ok, detail = read_read_rate_after(tmp_path, [(10_130_000, "RX UP")])
    assert not ok and "spacing" in detail


def test_read_rate_is_strict_on_the_grid_without_f5(tmp_path: Path) -> None:
    shutil.copytree(REF, tmp_path / "dump")
    insert_line(tmp_path / "dump" / "n1.log", 10_060_000, "RX UP")
    ok, detail = check_smoke.check_read_rate(load(tmp_path / "dump"), None)
    assert not ok and "spacing" in detail


def test_bench_only_checks_skip_for_a_bmu_without_the_bench_script() -> None:
    results = check_smoke.smoke_results(load(REF), test_bmu=False)
    by_name = {name: (ok, detail) for name, ok, detail in results}
    for name in ("served", "balance"):
        ok, detail = by_name[name]
        assert ok and detail == "SKIP bench script only (BMU_DIR is not the test BMU)"
    assert by_name["addressed"][0] and by_name["read_rate"][0] and by_name["records"][0]
    assert by_name["truth_replay"][0] and by_name["hop_hold"][0] and by_name["pdu"][0]


def test_bench_only_checks_still_judge_the_test_bmu() -> None:
    results = check_smoke.smoke_results(load(REF), test_bmu=True)
    by_name = {name: (ok, detail) for name, ok, detail in results}
    for name in ("served", "balance"):
        ok, detail = by_name[name]
        assert ok and "SKIP" not in detail