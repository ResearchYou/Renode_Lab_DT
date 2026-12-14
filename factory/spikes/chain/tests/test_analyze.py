"""Tests of analyze.py on synthetic logs in the firmware's format (node/src/main.c)."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import analyze  # noqa: E402

LINK_US = 100
HOLD_US = 200


def xor(frame: list[int]) -> list[int]:
    x = 0
    for b in frame:
        x ^= b
    return frame + [x]


def hexs(frame: list[int]) -> str:
    return " ".join(f"{b:02x}" for b in frame)


def chain_logs(seqs: range, lost: set[int] = frozenset(), drift_n4: int = 0) -> dict[int, list[str]]:
    """E1 traffic as the firmware logs it: n0 sends every 50 ms, every hop adds 1."""
    logs: dict[int, list[str]] = {n: ["*** Booting Zephyr OS build v4.4.1 ***"] for n in range(5)}
    path = [(1, "3", "1"), (2, "3", "1"), (3, "3", "1"), (4, "3", "3"),
            (3, "1", "3"), (2, "1", "3"), (1, "1", "3")]
    for s in seqs:
        t = 50_000 * (s + 1)
        logs[0].append(f"3 t_us={t} TX {hexs(xor([s >> 8, s & 0xFF, 0]))}")
        if s in lost:
            continue
        for hop, (node, rx_line, tx_line) in enumerate(path):
            t += LINK_US
            skew = drift_n4 if node == 4 else 0
            logs[node].append(f"{rx_line} t_us={t + skew} RX {hexs(xor([s >> 8, s & 0xFF, hop]))}")
            t += HOLD_US
            logs[node].append(f"{tx_line} t_us={t + skew} TX {hexs(xor([s >> 8, s & 0xFF, hop + 1]))}")
        t += LINK_US
        logs[0].append(f"3 t_us={t} RX {hexs(xor([s >> 8, s & 0xFF, 7]))}")
    for n in range(5):
        logs[n] += [f"T n{n} t_us={k * 1_000_000}" for k in (1, 2)]
    return logs


def write_run(root: pathlib.Path, name: str, logs: dict[int, list[str]], seconds: float = 10.0,
              quantum: int = 100) -> pathlib.Path:
    run = root / name
    run.mkdir(parents=True)
    for n, lines in logs.items():
        (run / f"n{n}.log").write_text("\n".join(lines) + "\n")
    (run / "meta").write_text(f"{seconds:g} {quantum} 15.0 800000 0\n")
    return run


def test_parse_reads_events_ticks_and_drops() -> None:
    text = "C READY n1 exp=1 lines=011\n3 t_us=50100 RX 00 00 00 00\nT n1 t_us=1000000\nDROPPED 4\n"
    log = analyze.parse(text)
    assert log["events"] == [("3", 50100, "RX", bytes(4))]
    assert log["ticks"] == [1_000_000]
    assert log["dropped"] == 4


def test_round_trip_hold_and_link(tmp_path: pathlib.Path) -> None:
    res = analyze.analyze_run(write_run(tmp_path, "e1q100", chain_logs(range(199))))
    c = res["chain"]
    assert c["round_trips"] == c["due"] == 197  # the last two are in flight at 10 s
    assert c["lost"] == [] and c["bad_frames_at_n0"] == 0
    assert c["round_trip_us"]["median"] == 7 * HOLD_US + 8 * LINK_US
    assert c["hold_us"]["min"] == c["hold_us"]["max"] == HOLD_US
    assert c["link_us"]["median"] == LINK_US
    assert res["wall_s_per_virtual_s"] == 1.5


def test_hold_is_on_each_nodes_own_clock(tmp_path: pathlib.Path) -> None:
    """n4's clock is off by 5 ms: its hold stays 200 us, the round trip does not change."""
    res = analyze.analyze_run(write_run(tmp_path, "e1q100", chain_logs(range(50), drift_n4=-5000),
                                        seconds=3.0))
    assert res["chain"]["hold_us_per_node"][4]["median"] == HOLD_US
    assert res["chain"]["round_trip_us"]["max"] == 7 * HOLD_US + 8 * LINK_US


def test_lost_round_trips_and_break_window(tmp_path: pathlib.Path) -> None:
    lost = set(range(99, 115))  # sent from 5.0 s to 5.75 s
    res = analyze.analyze_run(write_run(tmp_path, "e3", chain_logs(range(159), lost), seconds=8.0))
    assert res["chain"]["lost"] == sorted(lost)
    b = res["break"]
    assert b["lost_sent_us"][0] == 5_000_000
    assert b["last_good_before"] == {"seq": 98, "sent_us": 4_950_000}
    assert b["first_good_after"] == {"seq": 115, "sent_us": 5_800_000}
    assert b["short_frames"] == {}


def test_short_frame_is_reported(tmp_path: pathlib.Path) -> None:
    logs = chain_logs(range(159))
    logs[3].append("3 t_us=5000300 SHORT 00 63")
    res = analyze.analyze_run(write_run(tmp_path, "e3", logs, seconds=8.0))
    assert res["break"]["short_frames"] == {3: [("3", 5_000_300, "0063")]}


def test_bad_return_frame_is_not_a_round_trip(tmp_path: pathlib.Path) -> None:
    logs = chain_logs(range(10))
    logs[0] = [line.replace("RX 00 03 07 04", "RX 00 03 07 05") for line in logs[0]]
    res = analyze.analyze_run(write_run(tmp_path, "e1q100", logs, seconds=1.0))
    assert res["chain"]["bad_frames_at_n0"] == 1
    assert 3 in res["chain"]["lost"]


def phys_logs(sent: int, drop: dict[int, set[int]] | None = None, dup: int | None = None) -> dict:
    logs: dict[int, list[str]] = {n: [] for n in range(1, 6)}
    for s in range(sent):
        t = 10_000 * (s + 1)
        frame = xor([0, 0, s >> 8, s & 0xFF, 0x04, 0xD2, 0])
        logs[5].append(f"0 t_us={t} TX {hexs(frame)}")
        for n in range(1, 5):
            if s in (drop or {}).get(n, set()):
                continue
            logs[n].append(f"0 t_us={t + 100} RX {hexs(frame)}")
            if s == dup and n == 2:
                logs[n].append(f"0 t_us={t + 100} RX {hexs(frame)}")
    return logs


def test_physics_counts_loss_duplicates_and_period(tmp_path: pathlib.Path) -> None:
    res = analyze.analyze_run(write_run(tmp_path, "e2-1", phys_logs(500, {1: {7, 8}}, dup=40),
                                        seconds=5.0))
    p = res["physics"]
    assert p["sent"] == 500
    assert p["receivers"][1]["lost"] == 2
    assert p["receivers"][2]["duplicates"] == 1 and p["receivers"][2]["out_of_order"] == 1
    assert p["receivers"][3]["period_us"]["median"] == 10_000
    assert p["receivers"][4]["rx_minus_tx_us"]["median"] == 100
    assert p["bad"] == 0


def test_pdu_round_trip(tmp_path: pathlib.Path) -> None:
    logs = {**chain_logs(range(20)), **phys_logs(100)}
    logs[0] = list(logs[0])
    logs[5] = list(logs[5])
    for k in range(300):  # the 8-bit seq wraps after 256
        t = 100_000 * (k + 1)
        logs[0] += [f"1 t_us={t} TX 5a {k % 256:02x}", f"1 t_us={t + 300} RX a5 {k % 256:02x}"]
        logs[5] += [f"1 t_us={t + 100} RX 5a {k % 256:02x}", f"1 t_us={t + 200} TX a5 {k % 256:02x}"]
    logs[0].sort(key=lambda line: int(line.split("t_us=")[1].split()[0]) if "t_us=" in line else 0)
    res = analyze.analyze_run(write_run(tmp_path, "e4-1", logs, seconds=1.0))
    assert res["pdu"]["requests"] == res["pdu"]["answers"] == res["pdu"]["answered_by_n5"] == 300
    assert res["pdu"]["round_trip_us"]["max"] == 300


def test_missing_log_is_an_error(tmp_path: pathlib.Path) -> None:
    logs = chain_logs(range(5))
    del logs[2]
    assert "missing logs [2]" in analyze.analyze_run(write_run(tmp_path, "e1q100", logs))["error"]


def test_identical_runs(tmp_path: pathlib.Path) -> None:
    a = write_run(tmp_path, "e2-1", phys_logs(50), seconds=1.0)
    b = write_run(tmp_path, "e2-2", phys_logs(50), seconds=1.0)
    c = write_run(tmp_path, "e2-3", phys_logs(50, {3: {5}}), seconds=1.0)
    assert analyze.identical([a, b]) is True
    assert analyze.identical([a, b, c]) is False
    assert analyze.identical([a]) is None
