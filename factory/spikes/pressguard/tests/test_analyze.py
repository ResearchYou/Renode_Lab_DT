"""analyze.py on small hand-written logs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analyze  # noqa: E402

RUN = "base_100us_s5"
BOOT = {"n0": "0a", "n1": "0b", "n2": "02", "n3": "03", "n4": "04"}


def line(tag: str, t_us: int, body: str) -> str:
    return f"t_us={t_us} {body} {tag}\r\n"


def write_run(root: Path, logs: dict[str, list[str]], name: str = RUN) -> Path:
    run = root / name
    run.mkdir(parents=True)
    for tag, role in BOOT.items():
        lines = [f"*** Booting Zephyr OS build v4.4.1 ***\r\n", line(tag, 0, f"BOOT role={role} exp=0")]
        (run / f"{tag}.log").write_text("".join(lines + logs.get(tag, [])))
    (run / "time.txt").write_text(
        "\tElapsed (wall clock) time (h:mm:ss or m:ss): 0:12.50\n"
        "\tMaximum resident set size (kbytes): 2048\n"
        "\tExit status: 0\n")
    return run


def test_percentiles_median_and_max() -> None:
    assert analyze.percentiles([1, 2, 3, 4, 5]) == {"count": 5, "p50": 3, "p99": 4, "max": 5}
    assert analyze.percentiles([]) == {"count": 0, "p50": None, "p99": None, "max": None}


def test_scan_jitter_is_deviation_from_the_slot() -> None:
    jitter = analyze.jitter([2000, 4010, 6000, 8050], 2000)

    assert jitter["count"] == 4
    assert jitter["p50"] == 0.005
    assert jitter["max"] == 0.05


def test_tx_latency_pairs_first_receiver_frame_with_the_seq() -> None:
    sender = [{"tag": "plant", "t": 100, "event": "TX", "fields": {"type": "01", "seq": "7", "t_tx_us": "100"}}]
    receiver = [{"tag": "A", "t": 104, "event": "RX", "fields": {"seq": "7", "ok": "1"}},
                {"tag": "A", "t": 200, "event": "RX", "fields": {"seq": "7", "ok": "1"}}]

    assert analyze.tx_latency(sender, receiver, "51a00001") == [0.004]


def test_partner_lost_reports_the_burst_latency() -> None:
    logs = {"A": [{"tag": "A", "t": 21_000, "event": "PARTNER_LOST", "fields": {"last_rx_us": "1000"}},
                  {"tag": "A", "t": 21_500, "event": "PARTNER_LOST", "fields": {"last_rx_us": "1000"}}]}

    lost = analyze.partner_lost(logs)

    assert lost["A"]["latency_us"] == 20_500
    assert lost["A"]["within_budget_us"] == 500
    assert lost["B"]["latency_us"] is None


def test_halted_channel_is_found_from_the_last_scan(tmp_path: Path) -> None:
    run = write_run(tmp_path, {"n1": [line("B", 800, "SCAN 40")]})

    halt = analyze.halted_channel(analyze.parse_run(run)[0], 5)

    assert halt["B"] == {"last_scan_at_us": 800, "last_scan_n": 40, "quiet_from_us": None}


def test_silent_channel_without_a_halt_time_is_reported_quiet_from_its_last_event(tmp_path: Path) -> None:
    run = write_run(tmp_path, {"n1": [line("B", 800, "SCAN 40"), line("B", 900, "TX dst=10 type=02 seq=1")]})

    halt = analyze.halted_channel(analyze.parse_run(run)[0], None)

    assert halt["B"]["quiet_from_us"] == 900


def test_a_rerun_boots_the_role_again(tmp_path: Path) -> None:
    run = write_run(tmp_path, {"n1": [line("B", 100, "BOOT role=0b exp=0")]})

    analysis, _logs = analyze.analyze_run(run)

    assert analysis["boots"]["n1"] == 2
    assert not analysis["errors"]


def test_a_wrong_role_word_is_an_error(tmp_path: Path) -> None:
    run = write_run(tmp_path, {})
    (run / "n1.log").write_text("*** Booting Zephyr OS build v4.4.1 ***\r\n" + line("B", 0, "BOOT role=02 exp=0"))

    analysis, _logs = analyze.analyze_run(run)

    assert analysis["errors"] == ["n1 boots as 'plant'"]


def test_analyze_run_reports_plant_load_and_output_after_the_halt(tmp_path: Path) -> None:
    run = write_run(tmp_path, {
        "n2": [line("plant", 1000, "LOAD busy_us=200 steps=7 late=0"),
               line("plant", 9000, "RXOUT conn=51a00012 seq=4 ctrl=02 t_us=9004")],
        "n1": [line("B", 2000, "TX dst=10 type=02 seq=1 t_tx_us=2000")],
    })

    analysis, _logs = analyze.analyze_run(run)

    assert analysis["plant"]["load_busy_us"] == [200]
    assert analysis["plant"]["rxout_last_us"] == {"A": None, "B": 9000}


def test_summary_names_every_question(tmp_path: Path) -> None:
    write_run(tmp_path, {})

    summary = json.loads(analyze.summarize(tmp_path))

    assert set(summary["questions"]) == set(analyze.QUESTIONS)


@pytest.mark.parametrize("name", ["base_100us_s5", "halt_100us_s5_q3.2", "inject_1000us_s5_e1",
                                  "base_100us_s100_k2"])
def test_run_names_are_accepted(name: str) -> None:
    assert analyze.RUN_RE.match(name)


@pytest.mark.parametrize("name", ["base_100us", "base_us_s5", "n0.usart1"])
def test_other_directories_are_skipped(name: str) -> None:
    assert analyze.RUN_RE.match(name) is None