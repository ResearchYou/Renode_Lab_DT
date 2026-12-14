"""analyze.py on synthetic 3-node logs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analyze  # noqa: E402

MACHINES = 3
BYTE_US = 573


def line(node: int, time: int, event: str, rest: str = "") -> str:
    return f"N{node} t={time} {event}{(' ' + rest) if rest else ''}"


def run_dir(path: Path, logs: dict[int, list[str]], wall: float = 1.5, rss_kib: int = 1234) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for node, lines in logs.items():
        (path / f"n{node}.log").write_text("".join(f"{entry}\n" for entry in lines))
    (path / "time.txt").write_text(
        f"\tCommand being timed: \"renode\"\n\tElapsed (wall clock) time (h:mm:ss or m:ss): 00:00:{wall:05.2f}\n"
        f"\tMaximum resident set size (kbytes): {rss_kib}\n\tExit status: 0\n")
    return path


def burst_run(path: Path) -> Path:
    """Two bursts a0..a3 every 50 ms; the hub copies every byte to the other nodes 100 us later."""
    sent = [10_000, 60_000]
    logs: dict[int, list[str]] = {node: [line(node, 1_000, "BOOT", f"role=n{node} exp=1")] for node in range(MACHINES)}
    for start in sent:
        for offset, byte in enumerate(range(0xA0, 0xA4)):
            logs[0].append(line(0, start + offset * BYTE_US, "TX", f"b={byte:02x}"))
            for receiver in range(1, MACHINES):
                logs[receiver].append(line(receiver, start + offset * BYTE_US + 100, "RX", f"b={byte:02x}"))
    return run_dir(path, logs)


def test_delivery_ratio_is_one_to_every_node_but_zero_to_the_sender(tmp_path: Path) -> None:
    result = analyze.analyze_run(burst_run(tmp_path))

    assert result["bytes_sent"] == {"0": 8, "1": 0, "2": 0}
    assert result["delivery"]["0"] == {"0": 0.0, "1": 1.0, "2": 1.0}
    assert result["own_byte_puts"] == 0


def test_latency_is_measured_per_receiver(tmp_path: Path) -> None:
    result = analyze.analyze_run(burst_run(tmp_path))

    assert result["latency_us"]["1"] == {"count": 8, "min_us": 100, "median_us": 100.0, "max_us": 100}
    assert result["latency_us"]["2"]["count"] == 8


def test_burst_spacing_is_compared_with_the_baud_rate(tmp_path: Path) -> None:
    result = analyze.analyze_run(burst_run(tmp_path))

    spacing = result["tx_spacing_us"]
    assert spacing["median_us"] == BYTE_US
    assert spacing["nominal_us"] == round(analyze.BYTE_US, 1)


def test_missing_rx_lowers_the_ratio_of_that_receiver(tmp_path: Path) -> None:
    path = burst_run(tmp_path)
    text = (path / "n2.log").read_text().split("\n")
    (path / "n2.log").write_text("\n".join(line_ for line_ in text if "RX b=a1" not in line_))

    result = analyze.analyze_run(path)

    assert result["delivery"]["0"] == {"0": 0.0, "1": 1.0, "2": 0.75}


def test_self_echo_counts_a_put_of_the_own_byte_that_nobody_else_sent(tmp_path: Path) -> None:
    logs = {
        0: [line(0, 1_000, "BOOT", "role=n0 exp=1"),
            *[line(0, 10_000 + i * BYTE_US, "TX", f"b={0xA0 + i:02x}") for i in range(2)],
            line(0, 10_000, "RX", "b=a0")],  # echoed own byte, timestamped like the TX
        1: [line(1, 1_000, "BOOT", "role=n1 exp=1"),
            *[line(1, 10_100 + i * BYTE_US, "RX", f"b={0xA0 + i:02x}") for i in range(2)]],
        2: [line(2, 1_000, "BOOT", "role=n2 exp=1")],
    }

    result = analyze.analyze_run(run_dir(tmp_path, logs))

    assert result["own_byte_puts"] == 1
    assert result["own_byte_puts_per_node"]["0"] == 1
    assert result["delivery"]["0"]["0"] == 0.5


def test_a_late_rx_leaves_a_gap_at_the_receiver(tmp_path: Path) -> None:
    """Commanded gaps 100/500/2000 us; receiver 1 sees the 2000 us gap as 1900 us."""
    commanded = [10_000, 10_100, 10_600, 12_600]
    logs = {
        0: [line(0, 1_000, "BOOT", "role=n0 exp=2"), *[line(0, t, "TX", f"b={0x90 + i:02x}")
                                                       for i, t in enumerate(commanded)]],
        1: [line(1, 1_000, "BOOT", "role=n1 exp=2"),
            line(1, 10_200, "RX", "b=90"), line(1, 10_300, "RX", "b=91"), line(1, 10_800, "RX", "b=92"),
            line(1, 12_700, "RX", "b=93")],
        2: [line(2, 1_000, "BOOT", "role=n2 exp=2")],
    }

    gaps = analyze.analyze_run(run_dir(tmp_path, logs))["gaps"]

    assert [entry["commanded_us"] for entry in gaps["samples"]] == [100, 500, 2000]
    assert [entry["measured_us"] for entry in gaps["samples"]] == [100, 500, 1900]
    assert [entry["within_tolerance"] for entry in gaps["samples"]] == [True, True, True]
    assert [entry["controlled"] for entry in gaps["samples"]] == [True, True, True]
    assert gaps["all_within_tolerance"] is True


def test_collision_sequences_are_reported(tmp_path: Path) -> None:
    """Two nodes collide every 50 ms; a listener sees both bytes of the first collision."""
    logs = {
        0: [line(0, 1_000, "BOOT", "role=n0 exp=4")]
        + [line(0, start, "TX", "b=a0") for start in (100_000, 150_000, 200_000)],
        1: [line(1, 1_000, "BOOT", "role=n1 exp=4")]
        + [line(1, start, "TX", "b=b1") for start in (100_000, 150_000, 200_000)],
        2: [line(2, 1_000, "BOOT", "role=n2 exp=4"), line(2, 100_000, "RX", "b=a0"),
            line(2, 100_050, "RX", "b=b1"), line(2, 3_000_000, "COLLISION", "rx=2 tx=0")],
    }
    for node in (0, 1):
        logs[node].append(line(node, 3_000_000, "COLLISION", "rx=4 tx=6"))

    result = analyze.analyze_run(run_dir(tmp_path, logs))

    assert result["collision_sequence"]["2"] == [0xA0, 0xB1]
    assert result["collision_tx_per_node"] == {"0": 3, "1": 3, "2": 0}
    assert result["errors"] == []


def test_wall_time_and_peak_memory_are_read(tmp_path: Path) -> None:
    result = analyze.analyze_run(run_dir(tmp_path, {0: [line(0, 1_000, "BOOT", "role=n0 exp=4")]},
                                         wall=12.34, rss_kib=524288))

    assert result["exit_code"] == 0
    assert result["wall_seconds"] == 12.34
    assert result["max_rss_kib"] == 524288


def test_identical_copy_pair_is_reported_identical(tmp_path: Path) -> None:
    first = run_dir(tmp_path / "q100_exp3_s5_k1", {0: [line(0, 1_000, "BOOT", "role=n0 exp=3")]})
    run_dir(tmp_path / "q100_exp3_s5_k2", {0: [line(0, 1_000, "BOOT", "role=n0 exp=3")]})

    assert analyze.compare(first, tmp_path / "q100_exp3_s5_k2")["identical"] is True


def test_copies_that_differ_report_the_first_difference(tmp_path: Path) -> None:
    first = run_dir(tmp_path / "a", {0: [line(0, 1_000, "BOOT"), line(0, 2_000, "RX", "b=a0")]})
    second = run_dir(tmp_path / "b", {0: [line(0, 1_000, "BOOT"), line(0, 1_900, "RX", "b=a0")]})

    result = analyze.compare(first, second)

    assert result["identical"] is False
    assert result["first_difference"]["line"] == 2


def test_run_without_logs_reports_the_error(tmp_path: Path) -> None:
    assert analyze.analyze_run(tmp_path)["errors"] == ["no node logs"]


def test_a_put_nobody_sent_is_reported_unmatched(tmp_path: Path) -> None:
    logs = {
        0: [line(0, 1_000, "BOOT"), line(0, 10_000, "TX", "b=a0")],
        1: [line(1, 1_000, "BOOT"), line(1, 10_100, "RX", "b=a0"), line(1, 20_000, "RX", "b=55")],
        2: [line(2, 1_000, "BOOT")],
    }

    result = analyze.analyze_run(run_dir(tmp_path, logs))

    assert result["unmatched_puts"] == [{"t_us": 20_000, "b": 0x55, "node": 1}]


def test_main_writes_json_for_matching_directories(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_dir(tmp_path / "q100_exp1_s5", {0: [line(0, 1_000, "BOOT")]})
    run_dir(tmp_path / "renode-logs", {0: [line(0, 1_000, "BOOT")]})
    run_dir(tmp_path / "q100_exp1_s5_k1", {0: [line(0, 1_000, "BOOT")]})
    run_dir(tmp_path / "q100_exp1_s5_k2", {0: [line(0, 1_000, "BOOT")]})
    original_argv = sys.argv
    sys.argv = ["analyze.py", str(tmp_path)]
    try:
        analyze.main()
    finally:
        sys.argv = original_argv

    report = json.loads(capsys.readouterr().out)
    assert list(report["runs"]) == ["q100_exp1_s5", "q100_exp1_s5_k1", "q100_exp1_s5_k2"]
    assert report["determinism"]["q100_exp1_s5"]["identical"]["identical"] is True