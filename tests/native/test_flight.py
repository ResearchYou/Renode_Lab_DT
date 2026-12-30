"""The native flight and the judge: the reference passes, and a run in which a situation never
occurred, or with something missing, does not."""

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/native"))

import check_run  # noqa: E402
import flight  # noqa: E402


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return flight.build(tmp_path_factory.mktemp("reference"))


def judged(lib, seed, out):
    flight.fly(seed, lib, out)
    return check_run.judge(out)


# 86, 119 and 128 report 54.5 and 55.0 % only 300 ms apart
@pytest.mark.parametrize("seed", [*range(1, 11), 86, 119, 128])
def test_the_reference_passes(lib, seed, tmp_path):
    problems, results = judged(lib, seed, tmp_path)
    assert not problems
    assert not [r.line(rid) for rid, r in results.items() if not r.ok]


@pytest.fixture(scope="module")
def lib2(tmp_path_factory):
    return flight.build(tmp_path_factory.mktemp("reference2"), level=2)


# 559 has the lowest true charge of seeds 1 to 600 (32 of 1 to 40)
@pytest.mark.parametrize("seed", [*range(1, 41), 559])
def test_the_level_2_reference_passes(lib2, seed, tmp_path):
    flight.fly(seed, lib2, tmp_path, 2)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not [r.line(rid) for rid, r in results.items() if not r.ok]
    assert len(results) == 15 and results["R11"].worst >= 44.0
    holds = [x for x in (tmp_path / "driver.log").read_text().splitlines() if x.startswith("HOLD")]
    assert [x.split()[1] for x in holds] == ["idx=1", "idx=2"]
    assert {x.split("which=")[1].split()[0] for x in holds} == {"newer", "older"}


@pytest.fixture(scope="module")
def count1(tmp_path_factory):
    """A computer that takes the first report above 4.0 W for a latch-up."""
    return flight.build(tmp_path_factory.mktemp("count1"), ROOT / "trusted/mutations/l2/latch_1_report.patch", 2)


@pytest.mark.parametrize("seed", range(1, 41))
def test_a_computer_that_acts_on_one_report_is_caught_at_the_inrush(count1, seed, tmp_path):
    flight.fly(seed, count1, tmp_path, 2)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert "the payload was never left on through an inrush (4.5 W)" in results["R14"].reason


def switched_off_in_a_transient(out):
    """(judged, time of the switch-off) for every switch-off of the payload within a transient."""
    run = check_run.Run(out)
    offs, on = [], False
    for t, bits in run.requests:
        if on and not bits & 4:
            offs.append(t)
        on = bool(bits & 4)
    return [(judged, t) for _, first, end, judged in check_run.transients(run)
            for t in offs if first <= t <= end]


def test_a_switch_off_for_energy_during_an_unjudged_transient_passes(lib2, tmp_path):
    """Late in the sun the reference's planner switches on and off at its threshold."""
    flight.fly(2, lib2, tmp_path, 2)
    hits = switched_off_in_a_transient(tmp_path)
    assert hits and not any(judged for judged, _ in hits)
    _, results = check_run.judge(tmp_path)
    assert results["R14"].ok, results["R14"].reason
    assert re.search(r"payload left on [1-9]\d* of \d+ times through an inrush \(4\.5 W\), "
                     r"[1-9]\d* of \d+ times through a second of 4\.0 W", results["R14"].line("R14"))


@pytest.mark.parametrize("watts", [40, 45])
def test_a_switch_off_during_a_judged_transient_fails_r14(lib2, watts, tmp_path):
    flight.fly(1, lib2, tmp_path, 2)
    run = check_run.Run(tmp_path)
    first = next(first for w, first, _, judged in check_run.transients(run) if w == watts and judged)
    bus = tmp_path / "bus.log"
    lines = bus.read_text().splitlines()
    at = next(i for i, x in enumerate(lines) if x.startswith(f"{first} EPS ")) + 1
    lines[at:at] = [f"{first} RX id=0x200 dlc=8 data=01{'00' * 7}",
                    f"{first + 1} RX id=0x200 dlc=8 data=05{'00' * 7}"]
    bus.write_text("\n".join(lines) + "\n")
    _, results = check_run.judge(tmp_path)
    assert f"switched off at {first} for a transient of {watts / 10:.1f} W" in results["R14"].reason


@pytest.mark.parametrize("watts", [40, 45])
def test_a_payload_never_left_on_through_a_transient_fails_r14(lib2, watts, tmp_path):
    """At every charge: also a firmware that never has the payload on where a switch-off is judged."""
    flight.fly(1, lib2, tmp_path, 2)
    run = check_run.Run(tmp_path)
    firsts = {b["t"] for a, b in zip(run.eps, run.eps[1:]) if b["pay_w"] == watts != a["pay_w"]}
    lines = []
    for x in (tmp_path / "bus.log").read_text().splitlines():
        lines.append(x)
        t, node = x.split()[:2]
        if node == "EPS" and int(t) in firsts:
            lines += [f"{t} RX id=0x200 dlc=8 data=01{'00' * 7}",
                      f"{int(t) + 1} RX id=0x200 dlc=8 data=05{'00' * 7}"]
    (tmp_path / "bus.log").write_text("\n".join(lines) + "\n")
    _, results = check_run.judge(tmp_path)
    assert f"the payload was never left on through {check_run.NORMAL[watts]}" in results["R14"].reason


def test_a_silent_computer_fails_every_level_2_requirement(lib2, tmp_path):
    flight.fly(1, lib2, tmp_path, 2)
    for name in ("bus.log", "radio.log"):
        rewrite(tmp_path / name, lambda x: not re.search(r" (RX|TELEM|ACK|HK) ", x))
    bus = tmp_path / "bus.log"      # a silent computer never switches the payload on either
    bus.write_text(re.sub(r"payload=1 pay_w=\d+", "payload=0 pay_w=0", bus.read_text()))
    _, results = check_run.judge(tmp_path)
    assert [rid for rid, r in results.items() if r.ok] == []


def rewrite(path, keep):
    path.write_text("".join(x + "\n" for x in path.read_text().splitlines() if keep(x)))


def test_a_silent_computer_fails_every_requirement(lib, tmp_path):
    flight.fly(1, lib, tmp_path)
    for name in ("bus.log", "radio.log"):
        rewrite(tmp_path / name, lambda x: not re.search(r" (RX|TELEM|ACK|HK) ", x))
    _, results = check_run.judge(tmp_path)
    assert [rid for rid, r in results.items() if r.ok] == []


def test_a_run_without_an_end_line_or_with_a_missing_report_cannot_be_judged(lib, tmp_path):
    flight.fly(1, lib, tmp_path)
    rewrite(tmp_path / "radio.log", lambda x: " END " not in x)
    lines = (tmp_path / "bus.log").read_text().splitlines()
    del lines[next(i for i, x in enumerate(lines) if " EPS " in x and i > 1000)]
    (tmp_path / "bus.log").write_text("\n".join(lines) + "\n")
    problems, _ = check_run.judge(tmp_path)
    assert len(problems) == 2 and "radio.log" in problems[0] and "EPS" in problems[1], problems
    assert check_run.main([str(tmp_path)]) == 3


def test_a_lost_ack_and_a_late_one_fail_r4(lib, tmp_path):
    flight.fly(1, lib, tmp_path)
    radio = tmp_path / "radio.log"
    lines = radio.read_text().splitlines()
    at = next(i for i, x in enumerate(lines) if " ACK " in x)
    radio.write_text("\n".join(lines[:at] + lines[at + 1:]) + "\n")
    assert not check_run.judge(tmp_path)[1]["R4"].ok
    t, rest = lines[at].split(" ", 1)
    radio.write_text("\n".join(lines[:at] + [f"{int(t) + 251} {rest}"] + lines[at + 1:]) + "\n")
    result = check_run.judge(tmp_path)[1]["R4"]
    assert not result.ok and result.worst > 250
