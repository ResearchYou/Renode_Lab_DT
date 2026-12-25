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


# 8 has the lowest payload share of seeds 1 to 40, 32 the lowest true charge (559: of seeds 1 to 600)
@pytest.mark.parametrize("seed", [1, 2, 8, 14, 15, 22, 32, 559])
def test_the_level_2_reference_passes(lib2, seed, tmp_path):
    flight.fly(seed, lib2, tmp_path, 2)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not [r.line(rid) for rid, r in results.items() if not r.ok]
    assert len(results) == 15 and results["R11"].worst >= 50.0
    holds = [x for x in (tmp_path / "driver.log").read_text().splitlines() if x.startswith("HOLD")]
    assert [x.split()[1] for x in holds] == ["idx=1", "idx=2"]
    assert {x.split("which=")[1].split()[0] for x in holds} == {"newer", "older"}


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
