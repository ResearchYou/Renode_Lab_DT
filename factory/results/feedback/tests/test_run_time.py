"""Run-time phases read from a run directory."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_time as rt  # noqa: E402

DAY = 86400 * 20000  # container start at 00:00:00 UTC of some day


def make_run(root: Path, name: str, *, log: str = "", results: dict | None = None, **metrics) -> Path:
    run = root / name
    (run / "output").mkdir(parents=True)
    (run / "log.txt").write_text(log)
    (run / "metrics.json").write_text(json.dumps({
        "cmd": rt.ENTRY, "exit_code": 0, "cmd_seconds": 100.0, "wall_seconds": 135.0, "queue_seconds": 30.0,
        "quota_wait_seconds": 500.0, "container_started": DAY + 3600, "cpu": "2",
        "image": "10.0.0.1:5000/renode-lab/tank:t1", "cpu_usec": 2e8, **metrics}))
    if results is not None:
        (run / "output" / "results.json").write_text(json.dumps({"checks": [], **results}))
    return run


def generated(seconds: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(DAY + 3600 + seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.mark.parametrize("text, seconds", [("1:20.80", 80.8), ("0:59.39", 59.39), ("1:02:03", 3723)])
def test_clock_keeps_minutes_and_hours(text, seconds):
    assert rt.clock(text) == pytest.approx(seconds)


def test_stamps_split_the_run_and_beat_a_wrong_record(tmp_path):
    make_run(tmp_path, "a", log="01:00:25.5000 [INFO] Loaded monitor commands\n",
             results={"generated_at": generated(98), "run": {"renode_wall_s": 20.8, "virtual_seconds": 30}})
    row, = rt.collect(tmp_path)["tank:t1"]
    assert (row["before"], row["twin"]) == (25.5, 72.5)
    assert row["virtual"] == 30


def test_quota_wait_is_not_taken_off_the_pod_overhead(tmp_path):
    make_run(tmp_path, "a")
    assert rt.collect(tmp_path)["tank:t1"][0]["pod"] == 5.0


def test_record_is_used_without_stamps_and_nothing_is_invented(tmp_path):
    make_run(tmp_path, "a", log="Elapsed (wall clock) time (h:mm:ss or m:ss): 1:10.00\n")
    make_run(tmp_path, "b")
    rows = rt.collect(tmp_path)["tank:t1"]
    assert [(r["before"], r["twin"]) for r in rows] == [(30.0, 70.0), (None, None)]


def test_flights_multiply_virtual_time(tmp_path):
    make_run(tmp_path, "a", results={"run": {"virtual_seconds": 50.0, "flights": 2}})
    assert rt.collect(tmp_path)["tank:t1"][0]["virtual"] == 100.0


def test_failed_and_other_commands_are_left_out_and_limits_are_separate_rows(tmp_path):
    for i in range(3):
        make_run(tmp_path, f"two{i}")
        make_run(tmp_path, f"four{i}", cpu="4", cmd_seconds=80.0)
    make_run(tmp_path, "failed", exit_code=1)
    make_run(tmp_path, "shell", cmd="ls")
    runs = rt.collect(tmp_path)
    assert len(runs["tank:t1"]) == 6
    text = rt.render(runs, None)
    assert text.count("| `tank:t1` | 2 | 3 | 100 |") == 2
    assert text.count("| `tank:t1` | 4 | 3 | 80 |") == 2


def test_host_red_counts_build_and_native_failures(tmp_path):
    for name, checks in (("r01", [{"id": "native-tests", "passed": False}]),
                         ("r02", [{"id": "poll-period", "passed": False}, {"id": "build", "passed": True}])):
        make_run(tmp_path / "t1--ana--x" / "private" / "runs", name, results={"checks": checks}, exit_code=1)
    row = rt.host_would_have_told(tmp_path)["t1"]
    assert (row["failed"], row["host"], row["host_seconds"]) == (2, 1, 100.0)
