"""A run that ended early is never judged, and the firmware is blamed only on evidence of its own."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from labkit import Results
from labkit.completion import AWAKE, CHECK_ID, LATE_FACTOR, TrustedLog, judge, turned_dear

TABLE = [{"id": "build", "title": "Build", "group": "build"}, {"id": "no-flood", "title": "No flood", "weight": 3},
         {"id": CHECK_ID, "title": "x"}]
FINISHED = {"exit_code": 0, "wall_seconds": 61.0, "cpu_seconds": 70.0, "cpu_budget_seconds": 200.0,
            "timed_out": False, "cpu_exceeded": False, "end_reached": True, "planned_seconds": 30.0}
KILLED = {**FINISHED, "exit_code": 124, "timed_out": True, "end_reached": False}


def node_text() -> str:
    """VanGate's n0 in the shape of run vg04: a frame every 100 ms by its own clock, others in between."""
    lines = ["*** Booting Zephyr OS build v4.4.1 ***", "N0 BOOT t=100 role=0 seed=7 level=2 can_rc=0"]
    for k in range(1, 301):
        lines += [f"N0 TX t={k * 100000} id=0x101 dlc=8 data=020bb83000000028",
                  f"N0 RX t={k * 100000 + 100} id=0x300 dlc=8 data=2ca12807c1000000"]
    return "\n".join(lines) + "\n"


def bench_text() -> str:
    return "BENCH boot\n" + "".join(f"BENCH step={k}\n" for k in range(20)) + "BENCH end steps=20\n"


@pytest.fixture
def trusted(tmp_path: Path) -> list[TrustedLog]:
    (tmp_path / "n0.log").write_text(node_text())
    (tmp_path / "bench.log").write_text(bench_text())
    return [TrustedLog("dashboard", tmp_path / "n0.log", stamp=r"N0 TX t=(\d+) ", within_s=0.5, boot=r"N0 BOOT "),
            TrustedLog("bench", tmp_path / "bench.log", end=r"BENCH end ", boot="BENCH boot")]


def cut(log: TrustedLog, share: float) -> None:
    raw = Path(log.path).read_bytes()
    Path(log.path).write_bytes(raw[: int(len(raw) * share)])


def test_a_finished_run_is_judged(trusted, tmp_path) -> None:
    ending = judge(FINISHED, trusted)
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")

    assert ending.complete and ending.reached_s == 30.0
    assert ending.stop(results, TABLE, tmp_path / "out") is None
    assert not (tmp_path / "out").exists()
    assert results.to_dict()["checks"][-1]["id"] == CHECK_ID and results.passed()


@pytest.mark.parametrize("change, words", [
    ({"exit_code": 124, "timed_out": True, "end_reached": False}, "wall clock limit"),
    ({"exit_code": 137, "end_reached": False}, "exit code 137"),
    ({"exit_code": -11, "end_reached": False}, "exit code -11"),
    ({"exit_code": 1}, "exit code 1"),
    ({"end_reached": False}, "stopped before its end marker"),
    ({"end_reached": None, "planned_seconds": 30.0}, "no end marker"),
])
def test_renode_that_did_not_finish_voids_the_run(trusted, tmp_path, change, words) -> None:
    """X1's experiment: the logs are cut, no line in them is bad."""
    for log in trusted:
        cut(log, 0.9)
    ending = judge({**FINISHED, **change}, trusted)
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")

    assert ending.cause == "platform" and words in ending.text and "at about 27" in ending.text
    assert ending.stop(results, TABLE, tmp_path) == 3
    doc = json.loads((tmp_path / "results.json").read_text())
    assert doc["verdict"] == "void" and doc["infrastructure_error"]["text"] == ending.text
    assert {c["id"]: c["passed"] for c in doc["checks"]} == {"build": True, CHECK_ID: None, "no-flood": None}


def test_an_exit_code_of_zero_does_not_hide_a_killed_run(trusted) -> None:
    assert judge({**KILLED, "exit_code": 0}, trusted).cause == "platform"


ABORT = {"machine": "", "pc": "0x60000000",
         "line": "[ERROR] cpu: CPU abort [PC=0x60000000]: Trying to execute code outside RAM or ROM at 0x60000000."}


@pytest.mark.parametrize("machine, participants, cause", [
    ("", None, "firmware"),
    ("", r"node|gateway", "firmware"),
    ("node", r"node|gateway", "firmware"),
    ("gateway-2", r"node|station-\d+", "platform"),
    ("gateway-2", None, "platform"),
    ("node-1", r"node", "platform"),
])
def test_a_cpu_abort_is_the_firmwares_only_on_a_participant_machine(trusted, machine, participants, cause) -> None:
    ending = judge({**KILLED, "cpu_abort": {**ABORT, "machine": machine}}, trusted, participants=participants)
    assert ending.cause == cause
    if cause == "firmware":
        assert "0x60000000" in ending.text and "at about 30.0 s of 30 s" in ending.text
        assert "neither RAM nor flash" in ending.text and "Renode" not in ending.text
        assert "function pointer that was never set" in ending.text
        assert "return address overwritten by a stack that is too small" in ending.text
        assert "array written past its end" in ending.text
    else:
        assert machine in ending.text and "0x60000000" in ending.text


def test_a_firmware_cpu_abort_fails_run_completes(trusted, tmp_path) -> None:
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")
    ending = judge({**KILLED, "cpu_abort": {**ABORT, "machine": "node"}}, trusted, participants=r"node")
    assert ending.stop(results, TABLE, tmp_path) == 1
    doc = json.loads((tmp_path / "results.json").read_text())
    check = next(row for row in doc["checks"] if row["id"] == CHECK_ID)
    assert doc["verdict"] == "fail" and check["passed"] is False and "0x60000000" in check["detail"]
    assert check["evidence"] == [ABORT["line"]]


def test_a_trusted_machine_cpu_abort_stays_void(trusted, tmp_path) -> None:
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")
    ending = judge({**KILLED, "cpu_abort": {**ABORT, "machine": "gateway-2"}}, trusted,
                   participants=r"node|station-\d+")
    assert ending.cause == "platform" and "gateway-2" in ending.text
    assert ending.stop(results, TABLE, tmp_path) == 3
    assert json.loads((tmp_path / "results.json").read_text())["verdict"] == "void"


def test_an_abort_is_judged_before_budget_wall_limit_and_exit_code(trusted) -> None:
    abort = {**ABORT, "machine": "node"}
    for base in (KILLED, OVER, {**FINISHED, "exit_code": 152, "cpu_exceeded": True},
                 {**FINISHED, "exit_code": -11, "end_reached": False}, FINISHED):
        assert judge({**base, "cpu_abort": abort}, trusted, participants=r"node").cause == "firmware"


def test_an_old_dictionary_without_cpu_abort_is_judged_as_before(trusted) -> None:
    assert "cpu_abort" not in FINISHED and "cpu_abort" not in KILLED
    assert judge(FINISHED, trusted).complete
    assert judge(KILLED, trusted).cause == "platform"


def test_the_processor_budget_blames_the_firmware(trusted, tmp_path) -> None:
    cut(trusted[0], 0.4)
    cut(trusted[1], 0.4)
    ending = judge({**KILLED, "timed_out": False, "exit_code": 152, "cpu_exceeded": True, "cpu_seconds": 200.3}, trusted)
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")

    assert ending.cause == "firmware" and "used 200 s of processor time, the limit is 200 s" in ending.text
    assert ending.stop(results, TABLE, tmp_path) == 1
    doc = json.loads((tmp_path / "results.json").read_text())
    states = {c["id"]: (c["passed"], c.get("not_run", False)) for c in doc["checks"]}
    assert doc["verdict"] == "fail" and doc["score"]["earned"] == 1
    assert states == {"build": (True, False), CHECK_ID: (False, False), "no-flood": (None, True)}


OVER = {**KILLED, "timed_out": False, "exit_code": 152, "cpu_exceeded": True, "cpu_seconds": 200.3}


def stopped_at(trusted, seconds: float) -> None:
    """The dashboard's last stamp is at ``seconds`` of the 30 planned; neither node logged its end."""
    Path(trusted[0].path).write_text(f"N0 BOOT t=100\nN0 TX t={round(seconds * 1e6)} id=0x101\n")
    cut(trusted[1], 0.5)


def test_a_budget_used_up_below_the_pace_blames_the_firmware(trusted) -> None:
    stopped_at(trusted, 14.9)
    ending = judge(OVER, trusted)
    assert ending.cause == "firmware" and "never sleeps" in ending.text and "14.9 s of 30 s" in ending.text
    assert "No trusted log" not in ending.text


@pytest.mark.parametrize("seconds", [15.0, 27.0])
def test_a_budget_used_up_at_the_pace_or_above_it_voids(trusted, tmp_path, seconds) -> None:
    stopped_at(trusted, seconds)
    ending = judge(OVER, trusted)
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")

    assert ending.cause == "platform" and "used 200 s of processor time, the limit is 200 s" in ending.text
    assert f"{seconds:.1f} s of 30 s" in ending.text and "probably busy: run it again" in ending.text
    assert "every time" in ending.text
    assert ending.stop(results, TABLE, tmp_path) == 3
    assert json.loads((tmp_path / "results.json").read_text())["verdict"] == "void"


def test_the_pace_is_the_callers(trusted) -> None:
    stopped_at(trusted, 15.0)
    assert judge(OVER, trusted, pace=0.6).cause == "firmware"


def test_a_budget_used_up_with_no_time_known_blames_the_firmware(trusted) -> None:
    cut(trusted[1], 0.5)
    ending = judge(OVER, [trusted[1]])
    assert ending.cause == "firmware" and "No trusted log says how far" in ending.text


def test_a_budget_used_up_with_no_planned_end_blames_the_firmware(trusted) -> None:
    cut(trusted[1], 0.5)
    ending = judge({**OVER, "planned_seconds": None}, [trusted[1]])
    assert ending.cause == "firmware" and "No trusted log says how far" in ending.text


def test_a_run_that_reached_its_end_is_complete_whatever_it_used(trusted) -> None:
    ending = judge({**OVER, "end_reached": True}, trusted)
    assert ending.complete and ending.reached_s == 30.0


def test_an_end_marker_without_the_logs_endings_is_no_end(trusted) -> None:
    stopped_at(trusted, 29.0)
    assert judge({**OVER, "end_reached": True}, trusted).cause == "platform"


@pytest.mark.parametrize("which", [0, 1])
def test_a_node_the_firmware_stopped_fails_the_run(trusted, which) -> None:
    cut(trusted[which], 0.5)
    ending = judge(FINISHED, trusted)
    assert ending.cause == "firmware" and trusted[which].name in ending.text
    assert ending.evidence and all(line.startswith(trusted[which].name) for line in ending.evidence)


def test_a_node_the_firmware_cannot_reach_voids_the_run(trusted) -> None:
    cut(trusted[0], 0.5)
    cut(trusted[1], 0.5)
    alone = TrustedLog("bench", trusted[1].path, end="BENCH end ", boot="BENCH boot", reached=False)
    assert judge(FINISHED, [trusted[0], alone]).cause == "platform"


@pytest.mark.parametrize("content", [None, "", "*** Booting Zephyr OS build v4.4.1 ***\n", "BENCH bo"])
def test_a_node_that_never_booted_voids_the_run(trusted, content) -> None:
    path = Path(trusted[1].path)
    path.unlink()
    if content is not None:
        path.write_text(content)
    assert judge(FINISHED, trusted).cause == "platform"


def test_a_line_cut_in_the_middle_is_no_ending(trusted) -> None:
    path = Path(trusted[1].path)
    path.write_text(path.read_text().rstrip("\n"))
    assert judge(FINISHED, trusted).cause == "firmware"


def test_a_stamp_cut_in_the_middle_is_not_read(trusted) -> None:
    path = Path(trusted[0].path)
    path.write_text("N0 BOOT t=100\nN0 TX t=100000 id=0x101\nN0 TX t=29999999 id")
    assert judge(FINISHED, trusted).reached_s == 0.1


def test_the_window_before_the_planned_end(trusted) -> None:
    path = Path(trusted[0].path)
    path.write_text("N0 BOOT t=100\nN0 TX t=29500000 id=0x101\n")
    assert judge(FINISHED, trusted).complete
    path.write_text("N0 BOOT t=100\nN0 TX t=29499999 id=0x101\n")
    assert not judge(FINISHED, trusted).complete


def test_a_scenario_must_name_its_endings(tmp_path) -> None:
    with pytest.raises(ValueError, match="at least one"):
        judge(FINISHED, [])
    with pytest.raises(ValueError, match="either end or stamp"):
        TrustedLog("n", tmp_path)
    with pytest.raises(ValueError, match="group 1"):
        TrustedLog("n", tmp_path, stamp="t=")


def void_run(out: Path, firmware: Path, trusted: list[TrustedLog], previous: Path | None) -> dict:
    results = Results("demo", "Demo")
    results.firmware(firmware)
    assert judge(KILLED, trusted).stop(results, TABLE, out, previous=previous) == 3
    return json.loads((out / "results.json").read_text())


def test_a_second_void_of_the_same_firmware_is_a_finding(trusted, tmp_path, capsys) -> None:
    good, bad = tmp_path / "good.elf", tmp_path / "bad.elf"
    good.write_bytes(b"\x7fELF good")
    bad.write_bytes(b"\x7fELF bad")
    first = void_run(tmp_path / "r1", bad, trusted, None)
    assert "findings" not in first and first["voids"][0]["count"] == 1

    other = Results("demo", "Demo")  # a judged run of another firmware in between hides nothing
    other.firmware(good)
    other.check("build", "Build", True)
    assert other.write(tmp_path / "r2", previous=tmp_path / "r1/results.json") == 0
    capsys.readouterr()

    third = void_run(tmp_path / "r3", bad, trusted, tmp_path / "r2/results.json")
    assert third["verdict"] == "void" and third["findings"][0]["id"] == "void-repeated"
    assert third["findings"][0]["count"] == 2 and third["findings"][0]["firmware"] == first["firmware"]["sha256"]
    assert "FINDING void-repeated" in capsys.readouterr().out
    assert "ended 2 runs void" in (tmp_path / "r3/report.html").read_text()
    assert "findings" not in void_run(tmp_path / "r4", good, trusted, tmp_path / "r3/results.json")


@pytest.mark.parametrize("reached_seconds, cause, says_no_log", [
    (3.18, "firmware", False),
    (7.42, "platform", False),
    (5.29, "firmware", False),
    (5.31, "platform", False),
    (None, "firmware", True),
    (0.0, "firmware", False),
    (True, "firmware", True),
])
def test_the_run_records_reached_seconds_judges_a_budget_stop(
        tmp_path, reached_seconds, cause, says_no_log) -> None:
    log = tmp_path / "node.log"
    log.write_text("NODE BOOT\n")
    trusted = [TrustedLog("node", log, end="NODE END", boot="NODE BOOT")]
    run = {"exit_code": 152, "cpu_exceeded": True, "end_reached": False, "timed_out": False,
           "planned_seconds": 10.6, "cpu_seconds": 200.3, "cpu_budget_seconds": 200.0,
           "reached_seconds": reached_seconds}
    ending = judge(run, trusted)
    assert ending.cause == cause
    assert ("No trusted log says how far" in ending.text) is says_no_log


def test_the_largest_of_a_stamp_log_and_the_run_record_decides(tmp_path) -> None:
    log = tmp_path / "node.log"
    log.write_text("NODE T=3000\n")
    trusted = [TrustedLog("node", log, stamp=r"NODE T=(\d+)", unit_s=0.001)]
    base = {"exit_code": 152, "cpu_exceeded": True, "end_reached": False, "timed_out": False,
            "planned_seconds": 10.6, "cpu_seconds": 200.3, "cpu_budget_seconds": 200.0}
    first = judge({**base, "reached_seconds": 7.42}, trusted)
    assert first.cause == "platform" and first.reached_s == 7.42
    log.write_text("NODE T=7000\n")
    second = judge({**base, "reached_seconds": 2.0}, trusted)
    assert second.cause == "platform" and second.reached_s == 7.0


def test_a_busy_exceeded_run_fails_run_completes(trusted, tmp_path) -> None:
    run = {**FINISHED, "exit_code": 155, "end_reached": False,
           "busy_exceeded": {"machine": "c0", "share": 1.0, "at": 6.0}, "busy_limit": 0.6}
    ending = judge(run, trusted, participants="c0")
    assert ending.cause == "firmware"
    assert ending.text == ("the simulation was stopped at 6.0 s of 30: until then this firmware kept the processor "
                           "of c0 busy 100 % of the time, the limit is 60 %. It has to sleep or wait for an event when "
                           "there is nothing to do; a loop that polls never lets the processor sleep.")
    results = Results("demo", "Demo")
    results.check("build", "Build", True, group="build")
    assert ending.stop(results, TABLE, tmp_path) == 1


@pytest.mark.parametrize("machine, counted, participants, cause", [
    ("c0", ["c0", "c1"], "c0", "firmware"),
    ("c0", ["c0"], None, "firmware"),
    ("c0", ["c0", "c1"], None, "platform"),
    ("c1", ["c0", "c1"], "c0", "platform"),
])
def test_whose_the_busy_machine_is(trusted, machine, counted, participants, cause) -> None:
    run = {**FINISHED, "exit_code": 155, "end_reached": False, "busy": dict.fromkeys(counted, 1.0),
           "busy_exceeded": {"machine": machine, "share": 1.0, "at": 6.0}, "busy_limit": 0.6}
    ending = judge(run, trusted, participants=participants)
    assert ending.cause == cause and machine in ending.text


def test_a_processor_budget_stop_with_asleep_firmware_is_void_below_half(trusted) -> None:
    stopped_at(trusted, 9.0)  # of 30, after a quarter
    run = {**OVER, "busy": {"c0": 0.02}, "busy_last": {"c0": 0.6}, "busy_limit": 0.6}
    ending = judge(run, trusted)
    assert ending.cause == "platform" and "the grading machine was busy: run it again" in ending.text
    assert ending.reached_s == 9.0


def test_a_busy_last_share_above_the_limit_leaves_the_half_plan_rule(trusted) -> None:
    stopped_at(trusted, 5.0)
    run = {**OVER, "busy": {"c0": 0.02}, "busy_last": {"c0": 0.61}, "busy_limit": 0.6}
    ending = judge(run, trusted)
    assert ending.cause == "firmware" and "never sleeps" in ending.text


@pytest.mark.parametrize("voids", ["x", [1], [{"firmware": 3, "count": 1}], [{"firmware": "a", "count": "9"}],
                                   [{"firmware": "a", "count": True}], [{"firmware": "a", "count": -4}]])
def test_a_spoiled_history_is_ignored(trusted, tmp_path, voids) -> None:
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"scenario": {"id": "demo"}, "checks": [], "voids": voids}))
    assert [row["count"] for row in void_run(tmp_path / "out", elf, trusted, old)["voids"]] == [1]


def flat_log(tmp_path: Path, name: str = "node.log") -> TrustedLog:
    path = tmp_path / name
    path.write_text("NODE BOOT\n", encoding="utf-8")
    return TrustedLog("node", path, end="NODE END", boot="NODE BOOT")


def overdue(**extra) -> dict:
    return {**OVER, "planned_seconds": 20.0, "cpu_seconds": 180.3, "cpu_budget_seconds": 180.0, **extra}


def test_a_late_loop_fails_with_the_numbers_of_the_record(tmp_path) -> None:
    assert LATE_FACTOR == 5.0 and AWAKE == 0.5
    node = flat_log(tmp_path)
    ending = judge(overdue(slice_cpu=[4.5, 4.5], last_mark_s=4.0, open_cpu=171.0, reached_seconds=4.0), [node])
    assert ending.cause == "firmware" and ending.reached_s == 4.0
    assert ending.text == (
        "the simulation was stopped at about 4.0 s of 20 s: until 4.0 s it had used 9 s of processor time, "
        "then 171 s without getting 2 s further. From there on the firmware did something over and over that "
        "hardly lets virtual time pass: it resets itself again and again, it lives in an interrupt or a fault "
        "that comes back at once, or it polls in a loop with k_yield() and never sleeps.")


def test_a_loop_that_begins_inside_a_slice_fails_though_its_cost_is_split(tmp_path) -> None:
    """TurnKeeper's resets from 5.3 s on (bn11rev-l1): neither the slice nor the open stretch alone is the
    budget's half and five times the dearest slice, and labkit 1.10.0 voided the run every time."""
    slices = [5.1, 0.6, 0.6, 0.6, 0.6, 0.6, 16.0]
    ending = judge(overdue(planned_seconds=8.0, cpu_seconds=50.1, cpu_budget_seconds=50.0, slice_cpu=slices,
                           last_mark_s=5.6, open_cpu=26.0, reached_seconds=6.1,
                           busy={"n0": 0.014}, busy_last={"n0": 0.0}, busy_limit=0.9), [flat_log(tmp_path)])
    assert ending.cause == "firmware"
    assert ending.text.startswith("the simulation was stopped at about 6.1 s of 8 s: until 4.8 s it had used 8 s of "
                                  "processor time, then 42 s for the next 1.3 s. From there on the firmware did")


@pytest.mark.parametrize("slices, open_cpu, expected", [
    ([5.0, 1.0, 1.0, 9.0, 9.0, 9.0], 5.0, 3),       # an awake second half, each slice under half the budget
    ([5.0, 1.0, 1.0, 9.0, 1.0, 1.0], 46.0, 6),      # one dear slice is no turn; the open stretch is
    ([5.0, 1.0, 1.0, 9.0, 9.0, 1.0], 20.0, None),   # it came back to its old pace
    ([5.0, 1.0, 9.0, 9.0, 9.0], 9.0, 2),            # the first slice carries Renode's start: one other is enough (1.17.0)
    ([5.0, 9.0, 9.0, 9.0, 9.0], 9.0, None),         # nothing but the first slice to compare with
    ([1.0, 1.0, 9.0, 9.0, 9.0], 9.0, 2),
    ([5.0, 1.0, 1.0, 6.0, 6.0], 5.0, None),         # dear, but the late part is under half the budget
    ([5.0, 0.0, 0.0, 9.0, 9.0], 20.0, None),        # nothing to compare with
])
def test_where_a_run_turned_dear(slices, open_cpu, expected) -> None:
    assert turned_dear(slices, open_cpu, 50.0) == expected


def test_the_slice_a_loop_began_in_does_not_hide_it(tmp_path) -> None:
    """VoltChain's resets 200 ms apart from 27.3 s on (bms18-reset2, labkit 1.14.0: void). Each reset clears the count of
    executed instructions, so no share tells them, and 213 s is not five times the 90 s of the slice they began in."""
    slices = [31.6, 23.68, 24.06, 22.01, 23.57, 22.15, 89.99, 213.47, 221.66]
    assert turned_dear(slices, 187.87, 860.0) == 6
    assert turned_dear(slices[:7], 530.0, 860.0) == 7   # nothing finished after it, and the open stretch is dear enough alone
    assert turned_dear(slices[:7], 440.0, 660.0) == 6
    assert turned_dear([*slices[:7], 24.0, 23.0], 187.87, 860.0) is None  # one dear slice, then the old pace
    ending = judge(overdue(planned_seconds=41.0, cpu_seconds=860.1, cpu_budget_seconds=860.0, slice_cpu=slices, open_cpu=187.87,
                           last_mark_s=36.9, reached_seconds=36.9, busy={"n0": 0.014}, busy_last={"n0": 0.02}, busy_limit=0.6,
                           slice_busy={"n0": [0.013] * 6 + [0.037, 0.008, 0.02]}), [flat_log(tmp_path)])
    assert ending.cause == "firmware" and "until 24.6 s it had used 147 s" in ending.text
    assert "it resets itself again and again" in ending.text


def test_one_slice_after_renodes_start_is_enough_to_compare_with(tmp_path) -> None:
    """GhostTag's resets from the third slice on (gt29c, labkit 1.16.0: void, "run it again", each time). The slices grow
    slowly, and the only dear one before them is the first, which carries Renode's start."""
    slices = [10.75, 2.22, 12.7, 18.42, 23.11, 22.86, 28.73]
    assert turned_dear(slices, 1.275, 120.0) == 2
    assert turned_dear([10.75, 2.49, 12.0, 11.0, 12.3], 60.0, 120.0) is None  # under five times the second slice
    ending = judge(overdue(planned_seconds=8.0, cpu_seconds=120.065, cpu_budget_seconds=120.0, slice_cpu=slices, open_cpu=1.275,
                           last_mark_s=6.0, reached_seconds=6.0, busy={"tag-2": 0.004}, busy_last={"tag-2": 0.0023}, busy_limit=0.6,
                           slice_busy={"tag-2": [0.0083, 0.0005, 0.0028, 0.0047, 0.0049, 0.002, 0.0023]}), [flat_log(tmp_path)])
    assert ending.cause == "firmware" and "it resets itself again and again" in ending.text


def asleep_then_awake(**extra) -> dict:
    """UndaVerde's shape: a loop from 40 of 60 s on, an awake slice two and a half times as dear as a sleeping one."""
    return overdue(**{"planned_seconds": 60.0, "cpu_seconds": 315.2, "cpu_budget_seconds": 315.0, "reached_seconds": 54.0,
                      "slice_cpu": [24.0] + [20.0] * 5 + [33.0, 52.0, 52.0], "last_mark_s": 54.0, "open_cpu": 54.0,
                      "busy": {"c0": 0.27}, "busy_last": {"c0": 1.0}, "busy_limit": 0.9,
                      "slice_busy": {"c0": [0.02] * 6 + [0.35, 1.0, 1.0]}, **extra})


def test_a_loop_whose_slices_are_not_five_times_as_dear_is_told_by_its_shares(tmp_path) -> None:
    ending = judge(asleep_then_awake(), [flat_log(tmp_path)])
    assert ending.cause == "firmware"
    assert ending.text.endswith(
        "Until 42.0 s the firmware slept between its events. From there on the processor of c0 was busy 100 % of the "
        "time and used 158 s of the budget: something after that moment polls in a loop and never sleeps.")


@pytest.mark.parametrize("change", [
    {"slice_busy": {"c0": [0.02] * 6 + [0.35, 1.0, 0.1]}},       # it sleeps again
    {"slice_busy": {"c0": [0.02] * 8 + [1.0]}, "open_cpu": 20.0},  # one awake slice, not half of the budget
    {"slice_busy": {"c0": [0.02] * 3}},                            # not one share a slice
    {"slice_busy": {}}, {"slice_busy": {"c0": ["x"] * 9}}, {"slice_busy": None}])
def test_without_shares_that_stay_high_the_run_is_void(tmp_path, change) -> None:
    assert judge(asleep_then_awake(**change), [flat_log(tmp_path)]).cause == "platform"


def test_a_scenario_says_from_which_share_on_a_processor_is_awake(tmp_path) -> None:
    """TimeCage's own design is awake for 54 % of the time."""
    run = asleep_then_awake(slice_busy={"c0": [0.54] * 9}, busy={"c0": 0.54}, busy_last={"c0": 0.54})
    assert judge(run, [flat_log(tmp_path)]).cause == "firmware"
    assert judge(run, [flat_log(tmp_path)], awake=0.75).cause == "platform"


def test_a_trusted_machine_that_stays_awake_is_not_the_participants(tmp_path) -> None:
    run = asleep_then_awake(slice_busy={"c0": [0.02] * 9, "bench": [0.02] * 6 + [1.0] * 3}, busy={"c0": 0.02, "bench": 0.3})
    assert judge(run, [flat_log(tmp_path)], participants="c[0-9]").cause == "platform"
    assert judge(run, [flat_log(tmp_path)], participants="bench").cause == "firmware"


def test_a_right_firmware_on_a_loaded_machine_is_never_told_it_loops() -> None:
    """Every slice of a right run, each up to two and a half times as dear as the next, on a machine that takes up
    to twice the seconds from any moment on: stopped anywhere, the run never turned dear."""
    draw = random.Random(11)
    for _ in range(4000):
        load = [1.0 if at < (since := draw.randrange(10)) else draw.uniform(1.0, 2.0) for at in range(10)]
        slices = [draw.uniform(1.0, 2.49) * factor for factor in load]
        slices[0] += draw.uniform(0.0, 6.0)
        stop = draw.randrange(1, 10)
        assert turned_dear(slices[:stop], slices[stop], sum(slices[: stop + 1])) is None, (since, slices, stop)


def test_every_run_keeps_what_its_slices_cost(tmp_path) -> None:
    for run, complete in ((overdue(slice_cpu=[4.5, 4.5], last_mark_s=4.0, open_cpu=171.0), False),
                          ({**overdue(slice_cpu=[4.5, 4.5], last_mark_s=4.0, open_cpu=2.0), "cpu_exceeded": False,
                            "exit_code": 0, "end_reached": True}, True)):
        node = flat_log(tmp_path)
        if complete:
            Path(node.path).write_text("NODE BOOT\nNODE END\n", encoding="utf-8")
        ending = judge(run, [node])
        assert ending.complete is complete
        results = Results("demo", "Demo")
        ending.stop(results, [], tmp_path / "out")
        kept = results._run
        assert "renode_slice_busy" not in kept
        assert kept["renode_slice_cpu"] == [4.5, 4.5] and kept["renode_open_cpu"] == run["open_cpu"]


def test_a_late_loop_is_told_in_whole_seconds(tmp_path) -> None:
    ending = judge(overdue(slice_cpu=[7.4, 2.813, 4.01, 14.41], last_mark_s=69.864, open_cpu=151.448,
                           reached_seconds=69.864), [flat_log(tmp_path)])
    assert "until 69.9 s it had used 29 s of processor time, then 151 s without getting 17.5 s further." in ending.text


def test_a_loaded_node_whose_slices_are_twice_as_dear_voids_as_before(tmp_path) -> None:
    node = flat_log(tmp_path)
    ending = judge(overdue(planned_seconds=100.0, reached_seconds=70.0, cpu_seconds=100.3,
                           cpu_budget_seconds=100.0, slice_cpu=[25.0, 25.0], last_mark_s=70.0, open_cpu=50.0), [node])
    assert ending.cause == "platform" and "probably busy: run it again" in ending.text
    assert "resets itself" not in ending.text


@pytest.mark.parametrize("slices", [[], [0.0]])
def test_without_a_finished_slice_the_old_answer_stays(tmp_path, slices) -> None:
    node = flat_log(tmp_path)
    ending = judge(overdue(slice_cpu=slices, last_mark_s=4.0, open_cpu=171.0, reached_seconds=15.0), [node])
    assert ending.cause == "platform" and "probably busy: run it again" in ending.text


def test_an_old_record_without_the_keys_gets_the_old_text(tmp_path) -> None:
    node = flat_log(tmp_path)
    with_keys = judge(overdue(slice_cpu=[4.5, 4.5], last_mark_s=4.0, open_cpu=171.0, reached_seconds=4.0), [node])
    old = judge(overdue(reached_seconds=4.0), [node])
    assert with_keys.cause == old.cause == "firmware"
    assert old.text == (
        "the simulation was stopped at about 4.0 s of 20 s: with this firmware it used 180 s of processor time, "
        "the limit is 180 s. Firmware that never sleeps makes a simulation this slow, and so does one that reads the clock "
        "or a device register again and again between its sleeps.")
    assert "resets itself" in with_keys.text and "resets itself" not in old.text


def test_an_awake_firmware_at_the_pace_fails_though_the_machine_is_loaded(tmp_path) -> None:
    node = flat_log(tmp_path)
    run = {**OVER, "planned_seconds": 30.0, "reached_seconds": 21.0, "busy": {"c0": 0.7},
           "busy_last": {"c0": 0.7}, "busy_limit": 0.9}
    ending = judge(run, [node])
    assert ending.cause == "firmware"
    assert "its processor was busy 70 % of the time" in ending.text
    assert "not the machine's fault" in ending.text


def test_an_asleep_firmware_at_the_pace_voids_as_before(tmp_path) -> None:
    node = flat_log(tmp_path)
    run = {**OVER, "planned_seconds": 30.0, "reached_seconds": 21.0, "busy": {"c0": 0.3},
           "busy_last": {"c0": 0.3}, "busy_limit": 0.6}
    ending = judge(run, [node])
    assert ending.cause == "platform"
    assert "Every share of the processor at the pace marks was at or under" in ending.text
    assert "If this happens every time, your firmware keeps the processor busy somewhere." in ending.text


def test_a_trusted_machine_awake_is_not_the_firmwares(tmp_path) -> None:
    node = flat_log(tmp_path)
    run = {**OVER, "planned_seconds": 30.0, "reached_seconds": 21.0, "busy": {"c0": 0.2, "c1": 0.9},
           "busy_last": {"c0": 0.2, "c1": 0.9}, "busy_limit": 0.95}
    ending = judge(run, [node], participants="c0")
    assert ending.cause == "platform"
    assert "Every share of the processor at the pace marks was at or under" in ending.text
    assert "its processor was busy" not in ending.text


def test_no_marks_with_a_budget_stop_is_judged_as_1_9_0(tmp_path) -> None:
    node = flat_log(tmp_path)
    run = {**OVER, "planned_seconds": 30.0, "reached_seconds": 21.0}
    ending = judge(run, [node])
    assert ending.cause == "platform" and "probably busy: run it again" in ending.text
    assert "Every share" not in ending.text and "resets itself" not in ending.text


def test_a_share_of_0_7_under_a_limit_of_0_9_is_the_firmwares_now(tmp_path) -> None:
    node = flat_log(tmp_path)
    run = {**OVER, "planned_seconds": 30.0, "reached_seconds": 21.0, "busy": {"c0": 0.7},
           "busy_last": {"c0": 0.7}, "busy_limit": 0.9}
    ending = judge(run, [node])
    assert ending.cause == "firmware" and "its processor was busy 70 % of the time" in ending.text
    # In 1.9.0 the shares rule came first and voided this run.
    old = judge({**run, "busy": {"c0": 0.7, "c1": 0.7}}, [node])
    assert old.cause == "platform" and "grading machine was busy" in old.text
    assert "If this happens every time, your firmware keeps the processor busy somewhere." in old.text


def loop_counter(**extra) -> dict:
    """GridSync's loop_counter@11 on gs09-l1 (labkit 1.10.0): asleep by its shares, 8 of 40 s in 130 s."""
    shares = {"pmu1": 0.10992, "pmu2": 0.109912, "pmu3": 0.10993}
    return {**OVER, "planned_seconds": 40.02, "reached_seconds": 8.004, "cpu_seconds": 130.14,
            "cpu_budget_seconds": 130.0, "busy_limit": 0.6, "busy": shares, "busy_last": shares,
            "slice_cpu": [86.74, 34.57], "last_mark_s": 8.004, "open_cpu": 8.83, **extra}


def test_a_sleeping_firmware_that_is_dear_to_simulate_fails(tmp_path) -> None:
    ending = judge(loop_counter(), [flat_log(tmp_path)], participants=r"pmu\d")
    assert ending.cause == "firmware"
    assert "Less than a quarter of the run was reached" in ending.text
    assert "busy only 11 % of the time" in ending.text and "reads a device register" in ending.text
    assert "run it again" not in ending.text


@pytest.mark.parametrize("reached, cause", [(10.0, "firmware"), (10.01, "platform"), (30.0, "platform")])
def test_from_a_quarter_of_the_plan_on_a_sleeping_run_is_void(tmp_path, reached, cause) -> None:
    run = loop_counter(reached_seconds=reached, last_mark_s=reached)
    assert judge(run, [flat_log(tmp_path)], participants=r"pmu\d").cause == cause


@pytest.mark.parametrize("reached, cause", [(13.2, "platform"), (13.21, "firmware"), (19.2, "firmware")])
def test_a_run_that_goes_on_long_past_its_plan_waits_for_the_firmware(tmp_path, reached, cause) -> None:
    """SlideStage ss10: the script ends with the last move, 8.8 s with a right firmware; one that got stuck in
    the middle of a move stood at 19.2 s when the budget was gone. Its limit of 200 % stands for "no limit"."""
    run = overdue(planned_seconds=8.8, reached_seconds=reached, last_mark_s=reached, slice_cpu=[20.0] * 6, open_cpu=5.0,
                  busy={"cpu": 0.366}, busy_last={"cpu": 1.0}, busy_limit=2.0)
    ending = judge(run, [flat_log(tmp_path)])
    assert ending.cause == cause and "200 %" not in ending.text
    if cause == "firmware":
        assert "the run is over at about 8.8 s" in ending.text and "run it again" not in ending.text


def test_a_sleeping_run_that_no_log_times_is_still_void(tmp_path) -> None:
    run = loop_counter(reached_seconds=None, planned_seconds=None)
    node = tmp_path / "empty.log"
    node.write_text("boot\n")
    ending = judge(run, [TrustedLog("plant", node, end="done")], planned_s=None, participants=r"pmu\d")
    assert ending.cause == "platform"
